#!/usr/bin/env python3
"""Shared helpers for the Nimote RootFS release tooling.

The tooling is intentionally dependency-light: only ``cryptography`` is needed
for signing/verification. Everything else uses the Python standard library so
it can run on a stock GitHub Actions runner and in local tests.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[2]
DISTRIBUTIONS = ("ubuntu", "debian", "alpine", "kali")
ARCHITECTURES = ("arm64", "amd64")
CHANNELS = ("qa", "stable")
SCHEMA_VERSION = 2

VERSION_RE = re.compile(r"^r[0-9]{4}\.[0-9]{2}\.[0-9]{2}(?:\.[0-9]+)?$")
QA_VERSION_RE = re.compile(r"^r[0-9]{4}\.[0-9]{2}\.[0-9]{2}\.[0-9]+$")
STABLE_VERSION_RE = re.compile(r"^r[0-9]{4}\.[0-9]{2}\.[0-9]{2}$")
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,150}$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class ReleaseError(Exception):
    """A fail-closed release error that is safe to show in CI logs."""


def fail(message: str) -> None:
    raise ReleaseError(message)


def load_json(path: Path | str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path | str, value: Any) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".tmp")
    temp.write_text(
        json.dumps(value, indent=2, sort_keys=False, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temp, target)


def atomic_write(path: Path | str, data: bytes | str, mode: int | None = None) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".tmp")
    if isinstance(data, str):
        temp.write_text(data, encoding="utf-8")
    else:
        temp.write_bytes(data)
    if mode is not None:
        temp.chmod(mode)
    os.replace(temp, target)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path | str) -> str:
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def b64encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def b64decode(value: str, label: str = "base64 value") -> bytes:
    try:
        return base64.b64decode(value.strip(), validate=True)
    except Exception as error:
        fail(f"invalid {label}: {error}")


def require(condition: bool, message: str) -> None:
    if not condition:
        fail(message)


def is_https(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None


def url_host(url: str) -> str:
    parsed = urlparse(url)
    return (parsed.hostname or "").lower()


def url_allowed(url: str, allowed_hosts: Iterable[str]) -> bool:
    if not is_https(url):
        return False
    host = url_host(url)
    return any(host == allowed or host.endswith("." + allowed)
               for allowed in (item.lower() for item in allowed_hosts))


def ensure_hex64(value: str, label: str) -> str:
    require(bool(HEX64_RE.fullmatch(value or "")), f"{label} must be 64 lowercase hex characters")
    return value


def ensure_safe_id(value: str, label: str) -> str:
    require(bool(SAFE_ID_RE.fullmatch(value or "")), f"{label} contains unsupported characters")
    return value


def now_epoch() -> int:
    return int(os.environ.get("SOURCE_DATE_EPOCH", time.time()))


def iso_utc(epoch: int | None = None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_epoch() if epoch is None else epoch))


def normalize_version(value: str, channel: str) -> str:
    """Accept a bare version, a tag, or the already-normalized form."""
    raw = (value or "").strip()
    if channel not in CHANNELS:
        fail(f"unsupported channel: {channel}")
    prefix = "qa-rootfs-" if channel == "qa" else "rootfs-"
    if raw.startswith(prefix):
        raw = raw[len(prefix):]
    pattern = QA_VERSION_RE if channel == "qa" else STABLE_VERSION_RE
    require(bool(pattern.fullmatch(raw)), f"invalid {channel} version: {value!r}")
    return raw


def tag_for(channel: str, version: str) -> str:
    version = normalize_version(version, channel)
    return ("qa-rootfs-" if channel == "qa" else "rootfs-") + version


def version_from_tag(tag: str) -> tuple[str, str]:
    for channel, prefix in (("qa", "qa-rootfs-"), ("stable", "rootfs-")):
        if tag.startswith(prefix):
            return channel, normalize_version(tag, channel)
    fail(f"unrecognized release tag: {tag!r}")


def release_date(version: str) -> str:
    """Return the YYYY-MM-DD part of a release version."""
    return "-".join(version.lstrip("r").split(".")[:3])


def archive_name(config: dict, distro: str, architecture: str) -> str:
    stem = config["distributions"][distro]["archiveStem"]
    return f"{stem}-{architecture}.tgz"


def manifest_asset_name(distro: str) -> str:
    return f"manifest-{distro}.json"


def load_configs(root: Path = ROOT) -> dict:
    distributions = load_json(root / "config" / "distributions.json")
    channels = load_json(root / "config" / "channels.json")
    validate_configs(distributions, channels)
    return {
        "distributions": distributions["distributions"],
        "release": distributions["release"],
        "architectures": distributions["architectures"],
        "channels": channels["channels"],
        "root": root,
    }


def validate_configs(distributions: dict, channels: dict) -> None:
    require(distributions.get("schemaVersion") == SCHEMA_VERSION,
            "unsupported distributions.json schemaVersion")
    require(channels.get("schemaVersion") == SCHEMA_VERSION,
            "unsupported channels.json schemaVersion")
    release = distributions.get("release", {})
    require(isinstance(release.get("minAppVersionCode"), int)
            and release["minAppVersionCode"] >= 0,
            "release.minAppVersionCode must be a non-negative integer")
    require(set(distributions.get("architectures", {})) == set(ARCHITECTURES),
            "distributions.json must describe arm64 and amd64")
    require(set(distributions.get("distributions", {})) == set(DISTRIBUTIONS),
            "distributions.json must describe ubuntu, debian, alpine and kali")

    for distro, spec in distributions["distributions"].items():
        for key in ("name", "version", "versionIdPattern", "archiveStem",
                    "packageManager", "defaultShell", "initScript",
                    "rootfsVersionTemplate", "upstream"):
            require(key in spec, f"{distro} is missing {key}")
        require(spec["packageManager"] in {"apt", "apk"},
                f"{distro} has an unsupported package manager")
        require(spec["defaultShell"].startswith("/"), f"{distro} defaultShell must be absolute")
        require(re.fullmatch(r"[a-z0-9-]{1,40}", spec["initScript"]) is not None,
                f"{distro} initScript is invalid")
        require("{arch}" in spec["rootfsVersionTemplate"],
                f"{distro} rootfsVersionTemplate must contain {{arch}}")
        for architecture in ARCHITECTURES:
            base = spec["upstream"].get("base", {}).get(architecture)
            require(isinstance(base, dict), f"{distro}/{architecture} has no upstream base")
            if base.get("ociImage"):
                require(bool(re.fullmatch(r"[A-Za-z0-9._/-]+(?::[A-Za-z0-9._-]+)?",
                                          base["ociImage"])),
                        f"{distro}/{architecture} OCI image reference is invalid")
                require(bool(re.fullmatch(r"sha256:[0-9a-f]{64}", base.get("ociDigest", ""))),
                        f"{distro}/{architecture} OCI digest is invalid")
                require(base.get("ociPlatform") in {"linux/arm64", "linux/amd64"},
                        f"{distro}/{architecture} OCI platform is invalid")
            else:
                require(is_https(base.get("url", "")),
                        f"{distro}/{architecture} base URL must be HTTPS")
                ensure_hex64(base.get("sha256", ""), f"{distro}/{architecture} base SHA-256")
        apt = spec["upstream"].get("apt")
        if apt:
            require(is_https(apt.get("snapshotBase", "")),
                    f"{distro} apt snapshot base must be HTTPS")
            for field in ("snapshotBaseByArch", "securitySnapshotBaseByArch"):
                for arch, url in (apt.get(field) or {}).items():
                    require(arch in ARCHITECTURES,
                            f"{distro} {field} has an unknown architecture")
                    require(is_https(url),
                            f"{distro}/{arch} {field} URL must be HTTPS")
            if apt.get("securitySnapshotBase"):
                require(is_https(apt["securitySnapshotBase"]),
                        f"{distro} apt security base must be HTTPS")
            require(bool(apt.get("suites")), f"{distro} apt suites are required")
            require(bool(apt.get("components")), f"{distro} apt components are required")
            if apt.get("releaseSha256"):
                ensure_hex64(apt["releaseSha256"], f"{distro} apt release SHA-256")
            release_pins = apt.get("releaseSha256BySuite") or {}
            known_suites = set(apt.get("suites", [])) | set(apt.get("securitySuites", []))
            require(set(release_pins).issubset(known_suites),
                    f"{distro} apt release pins contain an unknown suite")
            for suite, digest in release_pins.items():
                ensure_hex64(digest, f"{distro} apt {suite} InRelease SHA-256")
        apk = spec["upstream"].get("apk")
        if apk:
            require(bool(apk.get("repositories")), f"{distro} apk repositories are required")
            for repo in apk["repositories"]:
                require(is_https(repo), f"{distro} apk repository must be HTTPS")
            require(bool(apk.get("aportsTag")), f"{distro} aports tag is required")
            overrides = apk.get("aportsArchiveOverrides", {})
            for origin, override in overrides.items():
                require(bool(re.fullmatch(r"[0-9a-f]{40}", override.get("commit", ""))),
                        f"{distro}/{origin} aports override commit is invalid")
            for archive in [apk.get("aportsArchive") or {}, *overrides.values()]:
                require(is_https(archive.get("url", "")),
                        f"{distro} aports archive URL must be HTTPS")
                ensure_hex64(archive.get("sha256", ""),
                             f"{distro} aports archive SHA-256")
                require(isinstance(archive.get("size"), int) and archive["size"] > 0,
                        f"{distro} aports archive size is invalid")
                require(bool(archive.get("root")), f"{distro} aports archive root is required")
            require(is_https(apk.get("distfilesBase", "")),
                    f"{distro} distfiles base must be HTTPS")

    for channel, spec in channels.get("channels", {}).items():
        require(channel in CHANNELS, f"unsupported channel: {channel}")
        require(spec["tagPrefix"] in {"qa-rootfs-", "rootfs-"},
                f"{channel} tagPrefix is invalid")
        require(isinstance(spec.get("githubPrerelease"), bool),
                f"{channel} githubPrerelease must be boolean")
        require(spec.get("publicKey", "").startswith("keys/"),
                f"{channel} publicKey must live under keys/")
        require("privateKeySecret" in spec, f"{channel} privateKeySecret is required")
        require("githubEnvironment" in spec, f"{channel} githubEnvironment is required")
        pattern = spec.get("versionPattern", "")
        require(bool(pattern), f"{channel} versionPattern is required")
        # Learn the expected shape without executing user input as a language.
        try:
            compiled = re.compile(pattern)
        except re.error as error:
            fail(f"{channel} versionPattern is invalid: {error}")
        sample = "r2026.12.02.1" if channel == "qa" else "r2026.12.02"
        require(compiled.fullmatch(sample) is not None,
                f"{channel} versionPattern does not match {sample}")
        require(spec.get("publicKeyFingerprintSha256", "") == "" or
                bool(HEX64_RE.fullmatch(spec["publicKeyFingerprintSha256"])),
                f"{channel} publicKeyFingerprintSha256 is invalid")
        legacy = spec.get("legacyPublicKeys", [])
        require(isinstance(legacy, list), f"{channel} legacyPublicKeys must be a list")
        for entry in legacy:
            require(isinstance(entry, dict), f"{channel} legacy public key must be an object")
            require(str(entry.get("path", "")).startswith("keys/"),
                    f"{channel} legacy public key must live under keys/")
            require(entry.get("path") != spec["publicKey"],
                    f"{channel} legacy public key must differ from the current key path")
            fingerprint = entry.get("fingerprintSha256", "")
            require(fingerprint == "" or bool(HEX64_RE.fullmatch(fingerprint)),
                    f"{channel} legacy public key fingerprint is invalid")
        legacy_versions = spec.get("legacyVersions", [])
        require(isinstance(legacy_versions, list),
                f"{channel} legacyVersions must be a list")
        for version in legacy_versions:
            require(isinstance(version, str) and bool(QA_VERSION_RE.fullmatch(version)),
                    f"{channel} legacy version is invalid: {version}")

    require(channels["channels"]["qa"]["publicKey"] !=
            channels["channels"]["stable"]["publicKey"],
            "QA and stable must not share a public-key path")


def allowed_download_hosts(config: dict, repository: str | None = None) -> tuple[str, ...]:
    hosts = {"github.com", "objects.githubusercontent.com",
             "release-assets.githubusercontent.com", "raw.githubusercontent.com",
             "codeload.github.com", "gitlab.alpinelinux.org"}
    for distro in config["distributions"].values():
        for base in distro["upstream"].get("base", {}).values():
            if base.get("url"):
                hosts.add(url_host(base["url"]))
        apt = distro["upstream"].get("apt")
        if apt:
            hosts.add(url_host(apt["snapshotBase"]))
            for url in (apt.get("snapshotBaseByArch") or {}).values():
                hosts.add(url_host(url))
            if apt.get("securitySnapshotBase"):
                hosts.add(url_host(apt["securitySnapshotBase"]))
            for url in (apt.get("securitySnapshotBaseByArch") or {}).values():
                hosts.add(url_host(url))
        apk = distro["upstream"].get("apk")
        if apk:
            for repo in apk["repositories"]:
                hosts.add(url_host(repo))
            if apk.get("aportsArchive"):
                hosts.add(url_host(apk["aportsArchive"]["url"]))
            for override in apk.get("aportsArchiveOverrides", {}).values():
                hosts.add(url_host(override["url"]))
            if apk.get("distfilesBase"):
                hosts.add(url_host(apk["distfilesBase"]))
    if repository:
        hosts.add("github.com")
    return tuple(sorted(host for host in hosts if host))


def file_sha256_map(directory: Path, skip: Iterable[str] = ()) -> dict[str, str]:
    skipped = set(skip)
    result: dict[str, str] = {}
    for path in sorted(directory.rglob("*")):
        if not path.is_file() or path.name in skipped:
            continue
        result[path.relative_to(directory).as_posix()] = sha256_file(path)
    return result


def read_sha256sums(path: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        require(len(parts) >= 2, f"malformed SHA256SUMS line: {line!r}")
        digest, name = parts[0], " ".join(parts[1:]).lstrip("*")
        ensure_hex64(digest, "SHA256SUMS digest")
        require(name not in result, f"duplicate SHA256SUMS entry: {name}")
        result[name] = digest
    return result


def write_sha256sums(directory: Path, names: Iterable[str]) -> Path:
    lines = []
    for name in sorted(set(names)):
        path = directory / name
        require(path.is_file(), f"cannot checksum missing file: {name}")
        lines.append(f"{sha256_file(path)}  {name}")
    target = directory / "SHA256SUMS"
    atomic_write(target, "\n".join(lines) + "\n")
    return target


def temp_dir(prefix: str = "nimote-rootfs-") -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix=prefix)
