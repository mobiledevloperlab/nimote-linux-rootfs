#!/usr/bin/env python3
"""Fail-closed verification for local and published RootFS releases."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .common import (
    ARCHITECTURES,
    CHANNELS,
    DISTRIBUTIONS,
    ReleaseError,
    archive_name,
    fail,
    file_sha256_map,
    load_configs,
    load_json,
    manifest_asset_name,
    read_sha256sums,
    require,
    sha256_file,
    tag_for,
    validate_configs,
    version_from_tag,
)
from .manifest import (
    load_public_key,
    public_key_fingerprint,
    raw_public_bytes,
    verify_manifest_file,
)
from .manifest import validate_payload
from .index import verify_index


_DASH = b"-" * 5
PRIVATE_MARKERS = tuple(
    _DASH + b"BEGIN " + label + _DASH
    for label in (b"PRIVATE KEY", b"RSA PRIVATE KEY",
                  b"OPENSSH PRIVATE KEY", b"EC PRIVATE KEY")
)
SKIP_PARTS = {".git", "staging", "__pycache__", "build", "dist", "work"}


def _scan_private_material(directory: Path) -> None:
    for path in directory.rglob("*"):
        relative = path.relative_to(directory)
        if any(part in SKIP_PARTS for part in relative.parts):
            continue
        if not path.is_file() or path.stat().st_size > 8 * 1024 * 1024:
            continue
        data = path.read_bytes()
        for marker in PRIVATE_MARKERS:
            if marker in data:
                fail(f"private key material found in release output: {path.name}")


def verify_inventory(inventory_path: Path, assets_dir: Path | None = None,
                     distributions: tuple[str, ...] = DISTRIBUTIONS) -> dict:
    inventory = load_json(inventory_path)
    require(inventory.get("schemaVersion") in (1, 2),
            "unsupported inventory schemaVersion")
    assets = inventory.get("assets", [])
    expected = {(distro, arch) for distro in distributions for arch in ARCHITECTURES}
    actual = {(item.get("distribution"), item.get("architecture")) for item in assets}
    require(actual == expected and len(assets) == len(expected),
            f"inventory matrix mismatch: {sorted(actual)}")
    names = [item.get("releaseName") or item.get("file", "").rsplit("/", 1)[-1]
             for item in assets]
    require(len(names) == len(set(names)), "duplicate inventory asset name")
    for item in assets:
        require(len(item.get("sha256", "")) == 64, "invalid inventory SHA-256")
        require(int(item.get("compressedSize", 0)) > 0, "invalid inventory size")
        require(int(item.get("extractedSize", 0)) >= int(item["compressedSize"]),
                "invalid inventory extracted size")
        name = item.get("releaseName") or item.get("file", "").rsplit("/", 1)[-1]
        if assets_dir is not None:
            path = Path(assets_dir) / name
            require(path.is_file(), f"missing inventory asset: {path}")
            require(path.stat().st_size == int(item["compressedSize"]),
                    f"inventory size mismatch: {path}")
            require(sha256_file(path) == item["sha256"],
                    f"inventory SHA-256 mismatch: {path}")
    return inventory


def verify_release(directory: Path, config: dict, channel: str, version: str,
                   public_key_path: Path, repository: str | None = None,
                   require_compliance: bool = False,
                   require_source_bundles: bool = False,
                   require_channel_index: bool = False) -> dict:
    directory = Path(directory)
    require(directory.is_dir(), f"release directory does not exist: {directory}")
    tag = tag_for(channel, version)
    public_key = load_public_key(public_key_path)
    channel_spec = config["channels"][channel]
    expected_fingerprint = channel_spec.get("publicKeyFingerprintSha256", "")
    if expected_fingerprint:
        require(public_key_fingerprint(public_key) == expected_fingerprint,
                f"{channel} public key fingerprint does not match config")

    expected: set[str] = {"SHA256SUMS", "release-notes.md", "inventory.json"}
    if require_compliance:
        expected.update({"LICENSE", "NOTICE", "COMPLIANCE.md", f"{channel}-ed25519-public.b64"})
    if require_channel_index:
        expected.add(f"channel-index-{channel}.json")
    distros = tuple(config["distributions"])
    for distro in distros:
        expected.add(manifest_asset_name(distro))
        if distro == "alpine":
            expected.add("alpine-license-audit.json")
            expected.add("alpine-license-audit.md")
        for architecture in ARCHITECTURES:
            expected.add(archive_name(config, distro, architecture))
            expected.add(f"THIRD_PARTY_NOTICES-{distro}-{architecture}.txt")
            expected.add(f"packages-{distro}-{architecture}.json")
            expected.add(f"source-manifest-{distro}-{architecture}.json")
            expected.add(f"sbom-{distro}-{architecture}.cdx.json")
            expected.add(f"compliance-{distro}-{architecture}.json")
        if require_source_bundles:
            expected.add(f"SOURCE-BUNDLE-{distro}.tar.gz")
            expected.add(f"source-delivery-{distro}.json")
    archive_files = {archive_name(config, distro, arch)
                     for distro in distros for arch in ARCHITECTURES}
    require({p.name for p in directory.glob("*.tgz")} == archive_files,
            "release archive scope mismatch")
    require({p.name for p in directory.glob("manifest-*.json")} ==
            {manifest_asset_name(distro) for distro in distros},
            "release manifest scope mismatch")
    missing = sorted(name for name in expected if not (directory / name).is_file())
    require(not missing, f"release is missing required files: {', '.join(missing)}")
    if require_compliance:
        allowed = expected | {f"channel-index-{channel}.json",
                            "alpine-license-audit.json",
                            "alpine-license-audit.md"}
        extra = {path.name for path in directory.iterdir()} - allowed
        require(not extra, f"unexpected assets in scoped release: {sorted(extra)}")
        included_key = load_public_key(directory / f"{channel}-ed25519-public.b64")
        require(raw_public_bytes(included_key) == raw_public_bytes(public_key),
                "included public key does not match the verification key")

    checksums = read_sha256sums(directory / "SHA256SUMS")
    require((expected - {"SHA256SUMS"}).issubset(set(checksums)),
            "SHA256SUMS does not cover every required release file")
    for name, digest in checksums.items():
        require(sha256_file(directory / name) == digest, f"SHA256SUMS mismatch: {name}")

    verify_inventory(directory / "inventory.json", directory, distros)
    if require_source_bundles:
        for distro in distros:
            record = load_json(directory / f"source-delivery-{distro}.json")
            bundle = record.get("bundle", {})
            require(bundle.get("filename") == f"SOURCE-BUNDLE-{distro}.tar.gz",
                    f"{distro} source delivery bundle name mismatch")
            require(bundle.get("sha256") ==
                    sha256_file(directory / f"SOURCE-BUNDLE-{distro}.tar.gz"),
                    f"{distro} source delivery SHA-256 mismatch")
            require(int(bundle.get("size", -1)) ==
                    (directory / f"SOURCE-BUNDLE-{distro}.tar.gz").stat().st_size,
                    f"{distro} source delivery size mismatch")
    payloads = {}
    for distro in distros:
        payload = verify_manifest_file(
            directory / manifest_asset_name(distro), config, channel, version,
            public_key, archive_dir=directory, repository=repository,
        )
        require(payload.get("releaseVersion") == version,
                f"{distro} manifest releaseVersion mismatch")
        payloads[distro] = payload

    if require_channel_index:
        verify_index(directory / f"channel-index-{channel}.json", config,
                     channel, version, tag, public_key, release_dir=directory)

    for distro in distros:
        for architecture in ARCHITECTURES:
            summary = load_json(directory / f"compliance-{distro}-{architecture}.json")
            require(summary.get("distribution") == distro, "compliance distro mismatch")
            require(summary.get("architecture") == architecture,
                    "compliance architecture mismatch")
            require(summary.get("releaseVersion") == version,
                    "compliance releaseVersion mismatch")
            require(summary.get("archive", {}).get("sha256") ==
                    payloads[distro]["architectures"][architecture]["sha256"],
                    "compliance archive hash mismatch")
            require(summary.get("status", {}).get("notices") == "generated",
                    "notices were not generated")
            require(summary.get("status", {}).get("sbom") == "generated",
                    "SBOM was not generated")
            require(summary.get("status", {}).get("sourceManifest") in
                    {"complete", "index-only"}, "source manifest was not generated")
            if require_compliance:
                require(summary.get("status", {}).get("overall") == "pass",
                        f"{distro}/{architecture} compliance is not pass: "
                        f"{summary.get('blockers')}")

    notes = (directory / "release-notes.md").read_text(encoding="utf-8")
    require(version in notes, "release notes do not mention the release version")
    require(tag in notes or "Release:" in notes,
            "release notes do not identify the release tag")

    _scan_private_material(directory)
    return {
        "tag": tag,
        "channel": channel,
        "version": version,
        "distributions": len(payloads),
        "architectures": len(ARCHITECTURES),
        "files": len(expected),
        "publicKeyFingerprintSha256": public_key_fingerprint(public_key),
    }


def check_repository(root: Path | None = None) -> dict:
    from .common import ROOT
    root = Path(root or ROOT)
    configs = load_configs(root)
    channels = configs["channels"]
    report: dict[str, Any] = {"channels": {}, "keys": {}, "manifests": []}

    legacy_by_channel: dict[str, list[tuple[str, Any]]] = {}
    for channel in CHANNELS:
        spec = channels[channel]
        key_path = root / spec["publicKey"]
        report["channels"][channel] = {"publicKey": spec["publicKey"], "present": key_path.is_file()}
        if not key_path.is_file():
            if channel == "qa":
                fail(f"QA public key is missing: {key_path}")
            report["channels"][channel]["status"] = "not-provisioned"
            continue
        public_key = load_public_key(key_path)
        fingerprint = public_key_fingerprint(public_key)
        expected = spec.get("publicKeyFingerprintSha256", "")
        if channel == "stable":
            require(bool(expected),
                    "stable public key exists but config/channels.json has no fingerprint")
        if expected:
            require(fingerprint == expected,
                    f"{channel} public key fingerprint mismatch")
        fingerprint_file = root / "keys" / f"{channel}-ed25519-public.sha256"
        if fingerprint_file.is_file():
            recorded = fingerprint_file.read_text().split()[0]
            require(recorded == fingerprint,
                    f"{channel} key fingerprint file is stale")
        report["keys"][channel] = fingerprint
        report["channels"][channel]["status"] = "provisioned"
        legacy_entries = []
        for entry in spec.get("legacyPublicKeys", []):
            legacy_path = root / entry["path"]
            require(legacy_path.is_file(), f"legacy public key is missing: {legacy_path}")
            legacy_key = load_public_key(legacy_path)
            legacy_fingerprint = public_key_fingerprint(legacy_key)
            expected_legacy = entry.get("fingerprintSha256", "")
            if expected_legacy:
                require(legacy_fingerprint == expected_legacy,
                        f"{channel} legacy public key fingerprint mismatch")
            require(legacy_fingerprint != fingerprint,
                    f"{channel} legacy public key must differ from the current key")
            legacy_entries.append({"path": entry["path"],
                                   "fingerprintSha256": legacy_fingerprint})
            legacy_by_channel.setdefault(channel, []).append((entry["path"], legacy_key))
        if legacy_entries:
            report["channels"][channel]["legacyPublicKeys"] = legacy_entries

    if "qa" in report["keys"] and "stable" in report["keys"]:
        require(report["keys"]["qa"] != report["keys"]["stable"],
                "QA and stable public keys must differ")
    if "stable" in report["keys"]:
        require(raw_public_bytes(load_public_key(root / channels["qa"]["publicKey"])) !=
                raw_public_bytes(load_public_key(root / channels["stable"]["publicKey"])),
                "QA and stable public keys must differ")

    inventory = load_json(root / "inventory" / "assets.json")
    verify_inventory(root / "inventory" / "assets.json")
    report["inventory"] = {"schemaVersion": inventory.get("schemaVersion"),
                           "assets": len(inventory.get("assets", []))}

    manifest_root = root / "manifests"
    if manifest_root.is_dir():
        for path in sorted(manifest_root.rglob("manifest.json")):
            relative = path.relative_to(manifest_root).parts
            if len(relative) < 4:
                fail(f"unexpected manifest path: {path}")
            channel, version, distro = relative[0], relative[1], relative[2]
            require(channel in CHANNELS, f"unknown manifest channel: {channel}")
            version = version_from_tag(("qa-rootfs-" if channel == "qa" else "rootfs-") + version)[1]
            spec = channels[channel]
            key_path = root / spec["publicKey"]
            if not key_path.is_file():
                fail(f"{channel} manifest exists without a public key: {path}")
            primary_key = load_public_key(key_path)
            try:
                payload = verify_manifest_file(
                    path, configs, channel, version, primary_key,
                )
                matched_key = spec["publicKey"]
            except ReleaseError as primary_error:
                payload = None
                matched_key = None
                legacy_candidates = (legacy_by_channel.get(channel, [])
                                     if version in spec.get("legacyVersions", [])
                                     else [])
                for legacy_path, legacy_key in legacy_candidates:
                    try:
                        payload = verify_manifest_file(
                            path, configs, channel, version, legacy_key,
                        )
                        matched_key = legacy_path
                        break
                    except ReleaseError:
                        continue
                if payload is None:
                    raise primary_error
            report["manifests"].append({"path": str(path.relative_to(root)),
                                        "channel": channel,
                                        "version": version,
                                        "distribution": distro,
                                        "releaseVersion": payload["releaseVersion"],
                                        "matchedPublicKey": matched_key})

    _scan_private_material(root)
    return report
