#!/usr/bin/env python3
"""Verify audited RootFS archives without extracting them to the host."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import tarfile


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def member_map(archive: tarfile.TarFile) -> dict[str, tarfile.TarInfo]:
    return {item.name.removeprefix("./").rstrip("/"): item
            for item in archive.getmembers()}


def read_file(archive: tarfile.TarFile, members: dict[str, tarfile.TarInfo],
              names: tuple[str, ...]) -> bytes:
    for name in names:
        item = members.get(name)
        if item is not None and item.isfile():
            stream = archive.extractfile(item)
            if stream is not None:
                return stream.read()
    raise ValueError(f"missing regular file: {', '.join(names)}")


def os_release(data: bytes) -> dict[str, str]:
    result = {}
    for line in data.decode("utf-8", "replace").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            result[key] = value.strip().strip('"')
    return result


def elf_machine(data: bytes) -> int:
    if data[:4] != b"\x7fELF" or len(data) < 20:
        raise ValueError("architecture probe is not ELF")
    endian = "<" if data[5] == 1 else ">"
    return struct.unpack(endian + "H", data[18:20])[0]


def verify(root: Path, item: dict) -> None:
    path = root / item["file"]
    if not path.is_file():
        raise ValueError(f"missing asset: {path}")
    if path.stat().st_size != item["compressedSize"]:
        raise ValueError(f"size mismatch: {path}")
    if sha256(path) != item["sha256"]:
        raise ValueError(f"SHA-256 mismatch: {path}")
    with tarfile.open(path, "r:gz") as archive:
        members = member_map(archive)
        unsafe = [entry.name for entry in members.values()
                  if entry.isdev() or entry.isfifo()]
        if unsafe:
            raise ValueError(f"unsafe special files in {path}: {unsafe[:3]}")
        release = os_release(read_file(
            archive, members, ("etc/os-release", "usr/lib/os-release")))
        if release.get("ID") != item["distribution"]:
            raise ValueError(f"distribution mismatch: {path}")
        if release.get("VERSION_ID") != item["observedVersionId"]:
            raise ValueError(f"version mismatch: {path}")
        probe = read_file(archive, members, (
            "usr/bin/bash", "usr/bin/dash", "bin/busybox", "usr/bin/busybox"))
        if elf_machine(probe) != item["elfMachine"]:
            raise ValueError(f"ELF architecture mismatch: {path}")
    print(f"verified {item['distribution']}/{item['architecture']}: "
          f"{item['sha256']}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--asset-root", type=Path, required=True)
    args = parser.parse_args()
    inventory = json.loads(args.inventory.read_text())
    if inventory.get("schemaVersion") != 1:
        raise SystemExit("unsupported inventory schema")
    for item in inventory["assets"]:
        verify(args.asset_root, item)
    print(f"verified {len(inventory['assets'])} RootFS assets")


if __name__ == "__main__":
    main()
