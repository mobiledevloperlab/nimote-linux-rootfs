#!/usr/bin/env python3
"""Signed per-release channel index.

The current Android client discovers releases through the GitHub Releases API.
This index is an additional, explicitly signed channel record for update
management and for clients that want a single verifiable document. It does not
change the existing client protocol.
"""

from __future__ import annotations

from pathlib import Path

from .common import (
    ARCHITECTURES,
    canonical,
    ensure_hex64,
    fail,
    load_json,
    manifest_asset_name,
    now_epoch,
    require,
    sha256_file,
    tag_for,
    write_json,
)
from .manifest import envelope_for, verify_envelope


def _compliance_status(release_dir: Path, config: dict) -> tuple[str, list[str]]:
    blockers: list[str] = []
    statuses = []
    for distro in config["distributions"]:
        for architecture in ARCHITECTURES:
            path = release_dir / f"compliance-{distro}-{architecture}.json"
            if not path.is_file():
                statuses.append("missing")
                blockers.append(f"missing compliance-{distro}-{architecture}.json")
                continue
            summary = load_json(path)
            statuses.append(summary.get("status", {}).get("overall", "review"))
            blockers.extend(summary.get("blockers", []))
    overall = "pass" if statuses and all(item == "pass" for item in statuses) else "review"
    return overall, sorted(set(blockers))


def build_index(config: dict, channel: str, version: str, tag: str,
                release_dir: Path, payloads: dict, private_key,
                prerelease: bool) -> dict:
    release_dir = Path(release_dir)
    require(tag == tag_for(channel, version), "channel index tag does not match version")
    overall, blockers = _compliance_status(release_dir, config)
    payload = {
        "schemaVersion": 1,
        "channel": channel,
        "tag": tag,
        "version": version,
        "prerelease": prerelease,
        "generatedAt": now_epoch(),
        "compliance": {"overall": overall, "blockers": blockers},
        "distributions": {},
    }
    for distro in config["distributions"]:
        distro_payload = payloads[distro]
        manifest_path = release_dir / manifest_asset_name(distro)
        require(manifest_path.is_file(), f"missing manifest: {manifest_path}")
        entry = {
            "manifest": manifest_asset_name(distro),
            "manifestSha256": sha256_file(manifest_path),
            "architectures": {},
        }
        for architecture in ARCHITECTURES:
            item = distro_payload["architectures"][architecture]
            entry["architectures"][architecture] = {
                "archive": Path(item["archiveUrl"]).name,
                "sha256": item["sha256"],
                "compressedSize": item["compressedSize"],
                "extractedSize": item["extractedSize"],
                "rootfsVersion": item["rootfsVersion"],
            }
        payload["distributions"][distro] = entry
    envelope = envelope_for(payload, private_key)
    write_json(release_dir / f"channel-index-{channel}.json", envelope)
    return payload


def verify_index(path: Path, config: dict, channel: str, version: str,
                 tag: str, public_key, release_dir: Path | None = None) -> dict:
    envelope = load_json(path)
    payload = verify_envelope(envelope, public_key)
    require(payload.get("schemaVersion") == 1, "unsupported channel index schema")
    require(payload.get("channel") == channel, "channel index channel mismatch")
    require(payload.get("version") == version, "channel index version mismatch")
    require(payload.get("tag") == tag, "channel index tag mismatch")
    require(payload.get("prerelease") == (channel == "qa"),
            "channel index prerelease flag mismatch")
    require(set(payload.get("distributions", {})) == set(config["distributions"]),
            "channel index distribution matrix mismatch")
    for distro in config["distributions"]:
        entry = payload["distributions"][distro]
        require(set(entry.get("architectures", {})) == set(ARCHITECTURES),
                f"channel index {distro} architecture matrix mismatch")
        require(entry.get("manifest") == manifest_asset_name(distro),
                f"channel index {distro} manifest name mismatch")
        if release_dir is not None:
            manifest_path = Path(release_dir) / manifest_asset_name(distro)
            require(manifest_path.is_file(), f"missing manifest: {manifest_path}")
            require(entry.get("manifestSha256") == sha256_file(manifest_path),
                    f"channel index {distro} manifest hash mismatch")
            for architecture in ARCHITECTURES:
                item = entry["architectures"][architecture]
                ensure_hex64(str(item.get("sha256", "")), "index archive SHA-256")
                archive = Path(release_dir) / item["archive"]
                require(archive.is_file(), f"missing indexed archive: {archive}")
                require(archive.stat().st_size == int(item["compressedSize"]),
                        f"indexed size mismatch: {archive}")
                require(sha256_file(archive) == item["sha256"],
                        f"indexed SHA-256 mismatch: {archive}")
    return payload
