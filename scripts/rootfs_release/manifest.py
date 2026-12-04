#!/usr/bin/env python3
"""Schema-v1 RootFS manifest signing and verification.

The Android client verifies the Ed25519 signature over the exact decoded
payload bytes.  Nothing in this module re-encodes a payload before verification:
the producer signs canonical JSON, and the verifier checks that the bytes it
verified are also canonical JSON.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .common import (
    ARCHITECTURES,
    ReleaseError,
    allowed_download_hosts,
    archive_name,
    b64decode,
    b64encode,
    canonical,
    ensure_hex64,
    fail,
    is_https,
    load_json,
    require,
    sha256_bytes,
    sha256_file,
    tag_for,
    write_json,
)


def _crypto():
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,
            Ed25519PublicKey,
        )
    except ImportError as error:  # pragma: no cover - environment dependent
        fail("Python cryptography is required: pip install cryptography")
        raise error
    return serialization, Ed25519PrivateKey, Ed25519PublicKey


def load_private_key_from_bytes(data: bytes):
    serialization, Ed25519PrivateKey, _ = _crypto()
    stripped = data.strip()
    if stripped.startswith(b"-----BEGIN"):
        key = serialization.load_pem_private_key(stripped, password=None)
        if not isinstance(key, Ed25519PrivateKey):
            fail("signing key is not Ed25519")
        return key
    raw = b64decode(stripped.decode("ascii"), "private key")
    if len(raw) == 32:
        return Ed25519PrivateKey.from_private_bytes(raw)
    if len(raw) == 64:
        # Some offline ceremonies export seed+public.  The first 32 bytes are
        # the Ed25519 seed understood by cryptography.
        return Ed25519PrivateKey.from_private_bytes(raw[:32])
    fail("private key must be a PEM key or a Base64 raw 32-byte Ed25519 seed")


def load_private_key(path: Path | None = None, env_name: str | None = None):
    if env_name:
        value = os.environ.get(env_name)
        if not value:
            fail(f"signing secret {env_name} is not configured")
        return load_private_key_from_bytes(value.encode("ascii"))
    require(path is not None, "no signing key was supplied")
    require(Path(path).is_file(), f"missing signing key: {path}")
    mode = Path(path).stat().st_mode & 0o777
    if mode & 0o077:
        fail(f"signing key mode is {mode:o}; expected 0600")
    return load_private_key_from_bytes(Path(path).read_bytes())


def generate_keypair(out_dir: Path) -> dict:
    """Create a new offline Ed25519 keypair without overwriting existing files."""
    from cryptography.hazmat.primitives import serialization
    _, Ed25519PrivateKey, _ = _crypto()
    out_dir = Path(out_dir)
    private_path = out_dir / "ed25519-private.pem"
    public_path = out_dir / "ed25519-public.b64"
    require(not private_path.exists() and not public_path.exists(),
            f"refusing to overwrite an existing key in {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_dir.chmod(0o700)
    private = Ed25519PrivateKey.generate()
    private_path.write_bytes(private.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ))
    private_path.chmod(0o600)
    public_path.write_text(private_key_public_b64(private) + "\n")
    public_path.chmod(0o644)
    return {
        "privateKey": str(private_path),
        "publicKey": str(public_path),
        "fingerprintSha256": public_key_fingerprint(private.public_key()),
        "publicKeyBase64": private_key_public_b64(private),
    }


def load_public_key_bytes(data: bytes):
    serialization, _, Ed25519PublicKey = _crypto()
    stripped = data.strip()
    if stripped.startswith(b"-----BEGIN"):
        key = serialization.load_pem_public_key(stripped)
        if not isinstance(key, Ed25519PublicKey):
            fail("public key is not Ed25519")
        return key
    raw = b64decode(stripped.decode("ascii"), "public key")
    if len(raw) != 32:
        fail("public key must be a raw 32-byte Ed25519 key")
    return Ed25519PublicKey.from_public_bytes(raw)


def load_public_key(path: Path):
    require(Path(path).is_file(), f"missing public key: {path}")
    return load_public_key_bytes(Path(path).read_bytes())


def raw_public_bytes(public_key) -> bytes:
    from cryptography.hazmat.primitives import serialization
    return public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )


def public_key_fingerprint(public_key) -> str:
    return sha256_bytes(raw_public_bytes(public_key))


def private_key_public_b64(private_key) -> str:
    from cryptography.hazmat.primitives import serialization
    raw = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return b64encode(raw)


def envelope_for(payload: dict, private_key) -> dict:
    payload_bytes = canonical(payload)
    signature = private_key.sign(payload_bytes)
    return {
        "schemaVersion": 1,
        "algorithm": "Ed25519",
        "payload": b64encode(payload_bytes),
        "signature": b64encode(signature),
    }


def verify_envelope(envelope: dict, public_key) -> dict:
    require(isinstance(envelope, dict), "manifest envelope must be an object")
    require(envelope.get("schemaVersion") == 1, "unsupported manifest schemaVersion")
    require(envelope.get("algorithm") == "Ed25519", "unsupported manifest algorithm")
    payload_bytes = b64decode(envelope.get("payload", ""), "manifest payload")
    signature = b64decode(envelope.get("signature", ""), "manifest signature")
    require(len(signature) == 64, "manifest signature must be 64 bytes")
    try:
        public_key.verify(signature, payload_bytes)
    except Exception as error:
        fail(f"manifest signature verification failed: {error}")
    try:
        payload = json.loads(payload_bytes)
    except Exception as error:
        fail(f"manifest payload is not JSON: {error}")
    require(canonical(payload) == payload_bytes, "manifest payload is not canonical JSON")
    return payload


def _validate_version_string(value: Any, label: str) -> str:
    text = str(value or "")
    require(bool(text) and len(text) <= 100 and
            all(ch.isalnum() or ch in "._-" for ch in text),
            f"{label} is invalid")
    return text


def validate_payload(payload: dict, config: dict, channel: str, version: str,
                     *, public_key=None, archive_dir: Path | None = None,
                     repository: str | None = None) -> None:
    require(payload.get("schemaVersion") == 1, "manifest payload schemaVersion must be 1")
    distro = payload.get("id")
    require(distro in config["distributions"], f"unknown distribution in manifest: {distro}")
    spec = config["distributions"][distro]
    require(payload.get("name") == spec["name"], f"{distro} manifest name mismatch")
    require(payload.get("version") == spec["version"], f"{distro} manifest version mismatch")
    require(payload.get("releaseVersion") == version,
            f"{distro} manifest releaseVersion mismatch")
    min_app = payload.get("minAppVersionCode")
    require(isinstance(min_app, int) and not isinstance(min_app, bool) and min_app >= 0,
            f"{distro} minAppVersionCode is invalid")
    issued_at = payload.get("issuedAt")
    require(isinstance(issued_at, int) and not isinstance(issued_at, bool) and issued_at >= 0,
            f"{distro} issuedAt is invalid")
    architectures = payload.get("architectures")
    require(isinstance(architectures, dict), f"{distro} architectures must be an object")
    require(set(architectures) == set(ARCHITECTURES),
            f"{distro} must describe exactly arm64 and amd64")
    hosts = allowed_download_hosts(config, repository)
    expected_tag = tag_for(channel, version)
    for architecture in ARCHITECTURES:
        item = architectures[architecture]
        require(isinstance(item, dict), f"{distro}/{architecture} entry must be an object")
        for key in ("archiveUrl", "sha256", "compressedSize", "extractedSize",
                    "rootfsVersion", "packageManager", "defaultShell", "initScript"):
            require(key in item, f"{distro}/{architecture} is missing {key}")
        url = str(item["archiveUrl"])
        require(is_https(url), f"{distro}/{architecture} archive URL must be HTTPS")
        expected_name = archive_name(config, distro, architecture)
        require(url.endswith("/" + expected_name),
                f"{distro}/{architecture} archive URL must end in {expected_name}")
        require(f"/{expected_tag}/" in url,
                f"{distro}/{architecture} archive URL does not identify {expected_tag}")
        from .common import url_allowed
        require(url_allowed(url, hosts), f"{distro}/{architecture} archive host is not allowlisted")
        require(bool(ensure_hex64(str(item["sha256"]), "manifest sha256")), "invalid sha256")
        size = item["compressedSize"]
        extracted = item["extractedSize"]
        require(isinstance(size, int) and size > 0, f"{distro}/{architecture} size is invalid")
        require(isinstance(extracted, int) and extracted >= size,
                f"{distro}/{architecture} extractedSize is invalid")
        require(_validate_version_string(item["rootfsVersion"], "rootfsVersion"),
                "invalid rootfsVersion")
        require(item["packageManager"] == spec["packageManager"],
                f"{distro}/{architecture} packageManager mismatch")
        require(item["defaultShell"] == spec["defaultShell"],
                f"{distro}/{architecture} defaultShell mismatch")
        require(item["initScript"] == spec["initScript"],
                f"{distro}/{architecture} initScript mismatch")
        if public_key is not None:
            pass
        if archive_dir is not None:
            archive = Path(archive_dir) / archive_name(config, distro, architecture)
            require(archive.is_file(), f"missing archive: {archive}")
            require(archive.stat().st_size == size, f"size mismatch: {archive}")
            require(sha256_file(archive) == item["sha256"], f"SHA-256 mismatch: {archive}")


def build_payload(config: dict, distro: str, version: str, issued_at: int,
                  base_url: str, metadata_dir: Path, archive_dir: Path,
                  min_app_version_code: int) -> dict:
    spec = config["distributions"][distro]
    require(is_https(base_url), "release base URL must be HTTPS")
    base_url = base_url.rstrip("/")
    payload = {
        "schemaVersion": 1,
        "id": distro,
        "name": spec["name"],
        "version": spec["version"],
        "releaseVersion": version,
        "minAppVersionCode": min_app_version_code,
        "issuedAt": issued_at,
        "architectures": {},
    }
    for architecture in ARCHITECTURES:
        archive = Path(archive_dir) / archive_name(config, distro, architecture)
        metadata_path = Path(metadata_dir) / f"{distro}-{architecture}.json"
        require(archive.is_file(), f"missing archive: {archive}")
        require(metadata_path.is_file(), f"missing build metadata: {metadata_path}")
        metadata = load_json(metadata_path)
        require(metadata.get("distro") == distro, f"metadata distro mismatch: {metadata_path}")
        require(metadata.get("architecture") == architecture,
                f"metadata architecture mismatch: {metadata_path}")
        digest = sha256_file(archive)
        size = archive.stat().st_size
        require(metadata.get("sha256") == digest, f"metadata SHA-256 mismatch: {metadata_path}")
        require(int(metadata.get("compressedSize", -1)) == size,
                f"metadata size mismatch: {metadata_path}")
        extracted = int(metadata.get("extractedSize", -1))
        require(extracted >= size, f"invalid extracted size in {metadata_path}")
        rootfs_version = str(metadata.get("rootfsVersion") or "").format(arch=architecture)
        if not rootfs_version:
            rootfs_version = spec["rootfsVersionTemplate"].format(arch=architecture)
        rootfs_version = _validate_version_string(rootfs_version, "rootfsVersion")
        payload["architectures"][architecture] = {
            "archiveUrl": f"{base_url}/{archive_name(config, distro, architecture)}",
            "rootfsVersion": rootfs_version,
            "sha256": digest,
            "compressedSize": size,
            "extractedSize": extracted,
            "packageManager": spec["packageManager"],
            "defaultShell": spec["defaultShell"],
            "initScript": spec["initScript"],
        }
    return payload


def build_manifests(config: dict, channel: str, version: str, issued_at: int,
                    base_url: str, metadata_dir: Path, archive_dir: Path,
                    output_dir: Path, min_app_version_code: int,
                    private_key) -> dict[str, dict]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    payloads = {}
    for distro in config["distributions"]:
        payload = build_payload(
            config, distro, version, issued_at, base_url, metadata_dir,
            archive_dir, min_app_version_code,
        )
        validate_payload(payload, config, channel, version)
        envelope = envelope_for(payload, private_key)
        write_json(output_dir / f"manifest-{distro}.json", envelope)
        payloads[distro] = payload
    return payloads


def verify_manifest_file(path: Path, config: dict, channel: str, version: str,
                         public_key, archive_dir: Path | None = None,
                         repository: str | None = None) -> dict:
    payload = verify_envelope(load_json(path), public_key)
    validate_payload(payload, config, channel, version, public_key=public_key,
                     archive_dir=archive_dir, repository=repository)
    return payload
