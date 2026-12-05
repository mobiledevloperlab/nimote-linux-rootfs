#!/usr/bin/env python3
"""Post-publication acceptance checks and client-selection simulation."""

from __future__ import annotations

import json
import os
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .common import (
    ARCHITECTURES,
    ReleaseError,
    archive_name,
    fail,
    is_https,
    load_configs,
    read_sha256sums,
    require,
    sha256_file,
    tag_for,
)
from .index import verify_index
from .manifest import load_public_key, verify_envelope, validate_payload


def _request(url: str, token: str | None = None, timeout: int = 60) -> bytes:
    require(is_https(url), f"refusing non-HTTPS URL: {url}")
    headers = {"User-Agent": "NimoteRootFSVerify/1.0",
               "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        fail(f"HTTP {error.code} while fetching {url}")
    except Exception as error:
        fail(f"failed to fetch {url}: {error}")


def _download(url: str, target: Path, token: str | None = None,
              timeout: int = 300) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    headers = {"User-Agent": "NimoteRootFSVerify/1.0",
               "Accept": "application/octet-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response, \
                target.open("wb") as stream:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                stream.write(chunk)
    except urllib.error.HTTPError as error:
        fail(f"HTTP {error.code} while downloading {url}")
    except Exception as error:
        fail(f"failed to download {url}: {error}")


def select_release(releases: list[dict], channel: str, distro: str,
                   config: dict | None = None) -> dict | None:
    """Mirror GitHubReleaseIndex.kt selection rules without changing the client."""
    require(channel in {"qa", "stable"}, f"unknown channel: {channel}")
    config = config or load_configs()
    release_asset = f"manifest-{distro}.json"
    required = {release_asset, archive_name(config, distro, "arm64"),
                archive_name(config, distro, "amd64")}
    candidates = []
    for release in releases:
        if release.get("draft", True):
            continue
        prerelease = bool(release.get("prerelease", False))
        if channel == "stable" and prerelease:
            continue
        if channel == "qa" and not prerelease:
            continue
        tag = str(release.get("tag_name") or release.get("tag") or "")
        if not tag or len(tag) > 150:
            continue
        assets = {str(item.get("name", "")) for item in release.get("assets", [])}
        if not required.issubset(assets):
            continue
        published = str(release.get("published_at") or release.get("created_at") or "")
        candidates.append((published, int(release.get("id", 0)), tag, release))
    if not candidates:
        return None
    return max(candidates, key=lambda item: (item[0], item[1]))[3]


def release_asset_url(repository: str, tag: str, name: str) -> str:
    return f"https://github.com/{repository}/releases/download/{tag}/{name}"


def verify_remote(repository: str, channel: str, public_key_path: Path,
                  version: str | None = None, download_archives: bool = True,
                  token: str | None = None, config: dict | None = None,
                  require_compliance_assets: bool = False,
                  require_source_bundles: bool = False,
                  require_channel_index: bool = False) -> dict:
    config = config or load_configs()
    public_key = load_public_key(public_key_path)
    api = f"https://api.github.com/repos/{repository}/releases?per_page=20"
    # GitHub's release list can lag the publish API by a few seconds. Retry the
    # same selection rules used by the client instead of failing a successful
    # publish because the new assets are not indexed yet.
    selected = {}
    for attempt in range(6):
        releases = json.loads(_request(api, token))
        require(isinstance(releases, list), "GitHub releases response is not a list")
        selected = {}
        missing = []
        for distro in config["distributions"]:
            release = select_release(releases, channel, distro, config)
            if release is None:
                missing.append(distro)
            else:
                selected[distro] = release
        if not missing:
            break
        if attempt == 5:
            fail(f"no published {channel} release contains {', '.join(missing)}")
        time.sleep(min(5 * (attempt + 1), 30))
    tags = {release.get("tag_name") for release in selected.values()}
    if version:
        expected_tag = tag_for(channel, version)
        require(tags == {expected_tag},
                f"selected releases {sorted(tags)} do not match {expected_tag}")
    else:
        require(len(tags) == 1,
                f"distributions resolve to different releases: {sorted(tags)}")
    tag = next(iter(tags))
    if version:
        require(tag == tag_for(channel, version), f"unexpected release tag: {tag}")
    else:
        from .common import version_from_tag
        selected_channel, version = version_from_tag(tag)
        require(selected_channel == channel, f"selected tag {tag} is not in channel {channel}")

    with tempfile.TemporaryDirectory(prefix="nimote-remote-") as temp:
        temp_dir = Path(temp)
        payloads = {}
        verified_files = {}
        for distro in config["distributions"]:
            release = selected[distro]
            assets = {item.get("name"): item for item in release.get("assets", [])}
            manifest_name = f"manifest-{distro}.json"
            manifest_path = temp_dir / manifest_name
            _download(release_asset_url(repository, tag, manifest_name),
                      manifest_path, token)
            payload = verify_envelope(json.loads(manifest_path.read_text()), public_key)
            validate_payload(payload, config, channel, version or tag.split("-r", 1)[-1],
                             repository=repository)
            payloads[distro] = payload
            verified_files[manifest_name] = sha256_file(manifest_path)
            for architecture in ARCHITECTURES:
                name = archive_name(config, distro, architecture)
                expected_size = int(payload["architectures"][architecture]["compressedSize"])
                expected_sha = payload["architectures"][architecture]["sha256"]
                if download_archives:
                    target = temp_dir / name
                    _download(release_asset_url(repository, tag, name), target, token)
                    require(target.stat().st_size == expected_size,
                            f"published size mismatch: {name}")
                    actual_sha = sha256_file(target)
                    require(actual_sha == expected_sha, f"published SHA-256 mismatch: {name}")
                    verified_files[name] = actual_sha
                else:
                    asset = assets.get(name)
                    require(asset is not None, f"release is missing archive asset: {name}")
                    require(int(asset.get("size", -1)) == expected_size,
                            f"GitHub asset size mismatch: {name}")
                    digest = str(asset.get("digest") or "")
                    if digest.startswith("sha256:"):
                        require(digest.split(":", 1)[1] == expected_sha,
                                f"GitHub asset digest mismatch: {name}")
                if require_compliance_assets:
                    for prefix in ("THIRD_PARTY_NOTICES-", "source-manifest-",
                                   "sbom-", "compliance-"):
                        expected = f"{prefix}{distro}-{architecture}." + (
                            "txt" if prefix == "THIRD_PARTY_NOTICES-" else
                            "json" if prefix in ("source-manifest-", "compliance-") else
                            "cdx.json")
                        require(expected in assets,
                                f"published release is missing compliance asset: {expected}")
            if require_source_bundles:
                source_name = f"SOURCE-BUNDLE-{distro}.tar.gz"
                delivery_name = f"source-delivery-{distro}.json"
                require({source_name, delivery_name}.issubset(assets),
                        f"published release is missing {distro} source assets")
                if download_archives:
                    for source_asset in (delivery_name, source_name):
                        target = temp_dir / source_asset
                        _download(release_asset_url(repository, tag, source_asset), target, token)
                        verified_files[source_asset] = sha256_file(target)
                    bundle = json.loads((temp_dir / delivery_name).read_text())["bundle"]
                    require(bundle.get("filename") == source_name and
                            bundle.get("size") == (temp_dir / source_name).stat().st_size and
                            bundle.get("sha256") == verified_files[source_name],
                            f"published source delivery mismatch: {source_name}")
        if require_channel_index:
            index_name = f"channel-index-{channel}.json"
            index_path = temp_dir / index_name
            _download(release_asset_url(repository, tag, index_name), index_path, token)
            verified_files[index_name] = sha256_file(index_path)
            index = verify_index(index_path, config, channel, version, tag,
                                 public_key, release_dir=None)
            for distro in config["distributions"]:
                entry = index["distributions"][distro]
                manifest_path = temp_dir / f"manifest-{distro}.json"
                require(entry.get("manifestSha256") == sha256_file(manifest_path),
                        f"channel index {distro} manifest hash mismatch")
                for architecture in ARCHITECTURES:
                    item = entry["architectures"][architecture]
                    payload_item = payloads[distro]["architectures"][architecture]
                    require(item["sha256"] == payload_item["sha256"],
                            f"channel index {distro}/{architecture} hash mismatch")
                    require(int(item["compressedSize"]) ==
                            int(payload_item["compressedSize"]),
                            f"channel index {distro}/{architecture} size mismatch")
        if require_source_bundles and download_archives:
            sums_path = temp_dir / "SHA256SUMS"
            _download(release_asset_url(repository, tag, sums_path.name), sums_path, token)
            sums = read_sha256sums(sums_path)
            for name, digest in verified_files.items():
                require(sums.get(name) == digest, f"published SHA256SUMS mismatch: {name}")
        return {
            "repository": repository,
            "channel": channel,
            "tag": tag,
            "distributions": len(payloads),
            "architectures": len(ARCHITECTURES),
            "downloadArchives": download_archives,
            "verifiedSha256": verified_files,
        }
