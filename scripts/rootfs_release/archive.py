#!/usr/bin/env python3
"""RootFS archive inspection and metadata generation."""

from __future__ import annotations

import gzip
import io
import json
import posixpath
import struct
import tarfile
from pathlib import Path
from typing import Any, Iterable

from .common import (
    ARCHITECTURES,
    ReleaseError,
    fail,
    load_json,
    require,
    sha256_file,
    write_json,
)

DROP_PREFIXES = (
    "var/cache/debconf/",
    "var/cache/ldconfig/aux-cache",
    "var/cache/apk/",
    "var/lib/apt/lists/",
)

REQUIRED = {
    "apt": [
        "bin/sh", "bin/bash", "usr/bin/env", "usr/bin/git", "usr/sbin/sshd",
        "usr/bin/ssh", "usr/bin/ssh-keygen", "usr/bin/apt", "usr/bin/dpkg",
        "etc/ssl/certs/ca-certificates.crt", "var/lib/dpkg/status",
    ],
    "apk": [
        "bin/sh", "bin/ash", "bin/bash", "usr/bin/env", "usr/bin/git",
        "usr/sbin/sshd", "usr/bin/ssh", "usr/bin/ssh-keygen", "sbin/apk",
        "etc/ssl/certs/ca-certificates.crt",
    ],
}


def _is_proot_artifact(name: str) -> bool:
    return any(part.startswith(".l2s") for part in name.split("/"))


def _present(names: set[str], name: str) -> bool:
    if name in names:
        return True
    if name.startswith("bin/"):
        return "usr/" + name in names
    if name.startswith("sbin/"):
        return "usr/sbin/" + name[len("sbin/"):] in names
    return False


def _elf_machine(data: bytes) -> int:
    if len(data) < 20 or data[:4] != b"\x7fELF":
        fail("shell probe is not ELF")
    endian = "<" if data[5] == 1 else ">"
    return struct.unpack(endian + "H", data[18:20])[0]


def inspect_archive(path: Path, distro: str, architecture: str,
                    config: dict, release_version: str,
                    rootfs_version: str | None = None) -> dict:
    spec = config["distributions"][distro]
    require(architecture in ARCHITECTURES, f"unsupported architecture: {architecture}")
    require(Path(path).is_file(), f"missing archive: {path}")
    compressed = Path(path).stat().st_size
    max_compressed = int(config["release"]["maxCompressedBytes"])
    max_extracted = int(config["release"]["maxExtractedBytes"])
    require(0 < compressed <= max_compressed,
            f"compressed archive size {compressed} is outside the client limit")
    extracted = 0
    names: set[str] = set()
    shell_header: bytes | None = None
    package_count = 0
    os_release: dict[str, str] = {}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            name = posixpath.normpath(member.name.removeprefix("./"))
            if name == ".":
                continue
            require(not name.startswith("/") and not name.startswith("../"),
                    f"unsafe archive entry: {name}")
            require(name not in names, f"duplicate archive entry: {name}")
            names.add(name)
            require(not _is_proot_artifact(name),
                    f"PRoot artifact leaked into image: {name}")
            require(name != "host-rootfs" and not name.startswith("host-rootfs/"),
                    f"QEMU/proot host bind leaked into image: {name}")
            require(not any(name.startswith(prefix) for prefix in DROP_PREFIXES),
                    f"rebuildable cache leaked into image: {name}")
            require(member.isfile() or member.isdir() or member.issym() or member.islnk(),
                    f"unsupported archive entry (device/fifo/socket): {name}")
            extracted += int(member.size)
            if name in ("etc/os-release", "usr/lib/os-release") and member.isfile():
                stream = archive.extractfile(member)
                if stream is not None:
                    for line in stream.read().decode("utf-8", "replace").splitlines():
                        if "=" in line:
                            key, value = line.split("=", 1)
                            os_release[key] = value.strip().strip('"')
            if name in ("usr/share/nimote/packages.tsv",) and member.isfile():
                stream = archive.extractfile(member)
                if stream is not None:
                    package_count = len([line for line in stream.read().splitlines()
                                         if line.strip()])
            if name == "var/lib/dpkg/status" and member.isfile():
                stream = archive.extractfile(member)
                if stream is not None:
                    package_count = max(package_count,
                                        stream.read().count(b"\nPackage: "))
            if name == "lib/apk/db/installed" and member.isfile():
                stream = archive.extractfile(member)
                if stream is not None:
                    package_count = max(package_count,
                                        stream.read().count(b"\nP:"))
            if name in ("bin/sh", "bin/bash", "usr/bin/sh", "usr/bin/bash",
                        "bin/busybox", "usr/bin/busybox", "bin/dash",
                        "usr/bin/dash") and member.isfile() and shell_header is None:
                stream = archive.extractfile(member)
                if stream is not None:
                    shell_header = stream.read(20)
    require(extracted > compressed, "extracted size must exceed compressed size")
    require(extracted <= max_extracted, "extracted size is outside the client limit")
    missing = [name for name in REQUIRED[spec["packageManager"]]
               if not _present(names, name)]
    require(not missing, f"missing required files: {', '.join(missing)}")
    require(shell_header is not None, "no 64-bit ELF shell in image")
    require(shell_header[:6] == b"\x7fELF\x02\x01", "shell is not 64-bit little-endian ELF")
    expected_machine = int(config["architectures"][architecture]["elfMachine"])
    require(_elf_machine(shell_header) == expected_machine,
            "shell ELF architecture does not match the requested architecture")
    require(os_release.get("ID") == distro, f"archive os-release ID is not {distro}")
    require(spec["versionIdPattern"] and __import__("re").fullmatch(
        spec["versionIdPattern"], os_release.get("VERSION_ID", "")) is not None,
        f"archive VERSION_ID {os_release.get('VERSION_ID')!r} is not supported")
    rootfs_version = rootfs_version or spec["rootfsVersionTemplate"].format(arch=architecture)
    return {
        "schemaVersion": 1,
        "distro": distro,
        "distributionVersion": spec["version"],
        "architecture": architecture,
        "releaseVersion": release_version,
        "rootfsVersion": rootfs_version,
        "sha256": sha256_file(path),
        "compressedSize": compressed,
        "extractedSize": extracted,
        "packageCount": package_count,
        "observedVersionId": os_release.get("VERSION_ID", ""),
        "observedPrettyName": os_release.get("PRETTY_NAME", ""),
        "osReleaseId": os_release.get("ID", ""),
        "archive": Path(path).name,
    }


def inspect_and_write(path: Path, distro: str, architecture: str,
                      config: dict, release_version: str, output_dir: Path,
                      rootfs_version: str | None = None) -> dict:
    metadata = inspect_archive(path, distro, architecture, config, release_version,
                               rootfs_version=rootfs_version)
    write_json(Path(output_dir) / f"{distro}-{architecture}.json", metadata)
    return metadata


def read_members(path: Path, wanted: Iterable[str]) -> dict[str, bytes]:
    wanted = set(wanted)
    result: dict[str, bytes] = {}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            name = posixpath.normpath(member.name.removeprefix("./"))
            if name not in wanted or not member.isfile():
                continue
            stream = archive.extractfile(member)
            if stream is not None:
                result[name] = stream.read()
    return result


def iter_license_files(path: Path) -> dict[str, bytes]:
    result: dict[str, bytes] = {}
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            name = posixpath.normpath(member.name.removeprefix("./"))
            if not member.isfile():
                continue
            base = name.rsplit("/", 1)[-1].lower()
            if name.startswith("usr/share/common-licenses/") or (
                name.startswith("usr/share/doc/") and
                any(word in base for word in ("copyright", "license", "copying", "notice"))
            ):
                stream = archive.extractfile(member)
                if stream is not None:
                    result[name] = stream.read()
    return result
