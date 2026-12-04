#!/usr/bin/env python3
"""Inventory generation for a release bundle."""

from __future__ import annotations

from pathlib import Path

from .common import (
    ARCHITECTURES,
    DISTRIBUTIONS,
    archive_name,
    iso_utc,
    load_json,
    require,
    sha256_file,
    write_json,
)


def build_inventory_from_payloads(release_dir: Path, config: dict,
                                  channel: str, version: str,
                                  payloads: dict) -> dict:
    release_dir = Path(release_dir)
    assets = []
    for distro in DISTRIBUTIONS:
        spec = config["distributions"][distro]
        for architecture in ARCHITECTURES:
            archive = release_dir / archive_name(config, distro, architecture)
            item = payloads[distro]["architectures"][architecture]
            require(archive.is_file(), f"missing archive: {archive}")
            require(sha256_file(archive) == item["sha256"],
                    f"archive SHA-256 mismatch: {archive}")
            assets.append({
                "distribution": distro,
                "distributionVersion": spec["version"],
                "observedVersionId": "",
                "observedPrettyName": "",
                "architecture": architecture,
                "elfMachine": config["architectures"][architecture]["elfMachine"],
                "file": archive.name,
                "releaseName": archive.name,
                "rootfsVersion": item["rootfsVersion"],
                "compressedSize": int(item["compressedSize"]),
                "extractedSize": int(item["extractedSize"]),
                "sha256": item["sha256"],
                "packageCount": 0,
            })
    inventory = {
        "schemaVersion": 2,
        "releaseVersion": version,
        "channel": channel,
        "generatedAt": iso_utc(),
        "assets": assets,
    }
    write_json(release_dir / "inventory.json", inventory)
    return inventory


def build_inventory(release_dir: Path, metadata_dir: Path, config: dict,
                    channel: str, version: str) -> dict:
    release_dir = Path(release_dir)
    metadata_dir = Path(metadata_dir)
    assets = []
    for distro in DISTRIBUTIONS:
        spec = config["distributions"][distro]
        for architecture in ARCHITECTURES:
            archive = release_dir / archive_name(config, distro, architecture)
            metadata_path = metadata_dir / f"{distro}-{architecture}.json"
            require(archive.is_file(), f"missing archive: {archive}")
            require(metadata_path.is_file(), f"missing metadata: {metadata_path}")
            metadata = load_json(metadata_path)
            require(metadata.get("sha256") == sha256_file(archive),
                    f"metadata SHA-256 mismatch: {archive}")
            assets.append({
                "distribution": distro,
                "distributionVersion": spec["version"],
                "observedVersionId": metadata.get("observedVersionId", ""),
                "observedPrettyName": metadata.get("observedPrettyName", ""),
                "architecture": architecture,
                "elfMachine": config["architectures"][architecture]["elfMachine"],
                "file": archive_name(config, distro, architecture),
                "releaseName": archive_name(config, distro, architecture),
                "rootfsVersion": metadata.get("rootfsVersion", ""),
                "compressedSize": int(metadata["compressedSize"]),
                "extractedSize": int(metadata["extractedSize"]),
                "sha256": metadata["sha256"],
                "packageCount": int(metadata.get("packageCount", 0)),
            })
    inventory = {
        "schemaVersion": 2,
        "releaseVersion": version,
        "channel": channel,
        "generatedAt": iso_utc(),
        "assets": assets,
    }
    write_json(release_dir / "inventory.json", inventory)
    return inventory
