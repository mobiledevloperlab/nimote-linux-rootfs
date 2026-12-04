#!/usr/bin/env python3
"""Corresponding-source collection and verification.

A source bundle is only produced when every entry has a verifiable size/hash.
The tool never writes a source-delivery record for bytes it did not download.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import io
import json
import os
import re
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from .common import (
    ReleaseError,
    ensure_hex64,
    fail,
    is_https,
    load_json,
    require,
    sha256_file,
    url_allowed,
    write_json,
)


def _request(url: str, timeout: int = 30) -> bytes:
    require(is_https(url), f"refusing non-HTTPS source URL: {url}")
    # GitLab's public anti-abuse layer currently returns HTTP 418 for custom
    # crawler product tokens but accepts urllib's conventional agent.
    request = urllib.request.Request(
        url, headers={"User-Agent": "Python-urllib/3.12"})
    last_error: Exception | None = None
    for attempt in range(5):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            last_error = error
            if error.code < 500:
                fail(f"HTTP {error.code} while fetching {url}")
        except Exception as error:
            last_error = error
        if attempt < 4:
            time.sleep(2 ** attempt)
    fail(f"failed to fetch {url} after retries: {last_error}")


def collect_entries(source_manifests: list[Path]) -> list[dict[str, Any]]:
    entries: dict[str, dict[str, Any]] = {}
    for path in source_manifests:
        data = load_json(path)
        for package in data.get("packages", []):
            for item in package.get("sourceFiles", []):
                key = item.get("url", "")
                if not key:
                    continue
                if key in entries:
                    continue
                require(is_https(key), f"source URL is not HTTPS: {key}")
                require(item.get("filename"), f"source entry has no filename: {key}")
                require(item.get("sha256") or item.get("sha512"),
                        f"source entry has no verified hash: {key}")
                if item.get("sha256"):
                    ensure_hex64(item["sha256"], "source sha256")
                entries[key] = item
    # The same source bytes may be mirrored by architecture-specific Ubuntu
    # endpoints. A source bundle needs one verified copy, not duplicate archive
    # members with the same filename. Fail closed if equal names disagree.
    by_filename: dict[str, dict[str, Any]] = {}
    for key in sorted(entries):
        item = entries[key]
        filename = Path(item["filename"]).name
        previous = by_filename.get(filename)
        if previous is None:
            by_filename[filename] = item
            continue
        identity = (item.get("size"), item.get("sha256"), item.get("sha512"))
        previous_identity = (
            previous.get("size"), previous.get("sha256"), previous.get("sha512"))
        require(identity == previous_identity,
                f"conflicting source artifacts share filename: {filename}")
    return [by_filename[key] for key in sorted(by_filename)]


def bundle(entries: list[dict[str, Any]], output_dir: Path,
           name: str, allowlist: tuple[str, ...]) -> dict:
    require(entries, "no verified source entries were found")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    work = output_dir / "source-files"
    work.mkdir(parents=True, exist_ok=True)
    filenames = [Path(item["filename"]).name for item in entries]
    require(len(filenames) == len(set(filenames)),
            "source entries contain colliding filenames")

    def fetch(item: dict[str, Any]) -> dict[str, Any]:
        url = item["url"]
        require(url_allowed(url, allowlist), f"source host is not allowlisted: {url}")
        filename = Path(item["filename"]).name
        require(filename and filename not in {".", ".."}, "invalid source filename")
        target = work / filename

        def valid(data: bytes) -> bool:
            if item.get("size") is not None and len(data) != int(item["size"]):
                return False
            if item.get("sha256") and __import__("hashlib").sha256(data).hexdigest() != item["sha256"]:
                return False
            if item.get("sha512") and __import__("hashlib").sha512(data).hexdigest() != item["sha512"]:
                return False
            return True

        data = target.read_bytes() if target.is_file() else b""
        if not data or not valid(data):
            data = _request(url, timeout=300)
            require(valid(data), f"source size/hash mismatch: {filename}")
            target.write_bytes(data)
        return {
            "url": url,
            "filename": filename,
            "size": len(data),
            "sha256": __import__("hashlib").sha256(data).hexdigest(),
        }

    # Four workers substantially reduce release time while bounding memory: the
    # verifier intentionally hashes each complete source artifact before use.
    with ThreadPoolExecutor(max_workers=min(4, len(entries))) as executor:
        manifest_entries = list(executor.map(fetch, entries))
    bundle_path = output_dir / f"{name}.tar.gz"
    with bundle_path.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w",
                              format=tarfile.PAX_FORMAT) as archive:
                for item in sorted(manifest_entries,
                                   key=lambda value: value["filename"]):
                    path = work / item["filename"]
                    info = archive.gettarinfo(str(path), arcname=item["filename"])
                    info.uid = info.gid = 0
                    info.uname = info.gname = ""
                    info.mtime = 0
                    with path.open("rb") as stream:
                        archive.addfile(info, stream)
    record = {
        "schemaVersion": 1,
        "bundle": {
            "filename": bundle_path.name,
            "size": bundle_path.stat().st_size,
            "sha256": sha256_file(bundle_path),
        },
        "entries": manifest_entries,
    }
    write_json(output_dir / f"{name}.source-delivery.json", record)
    return record


def _shell_value(text: str, key: str) -> str | None:
    match = re.search(rf"^{re.escape(key)}=(['\"]?)(.*?)\1$", text, re.MULTILINE | re.DOTALL)
    if not match:
        return None
    return match.group(2)


def _expand(value: str, variables: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group(1) or match.group(2)
        return variables.get(name, match.group(0))
    return re.sub(r"\$\{([A-Za-z0-9_]+)\}|\$([A-Za-z0-9_]+)", replace, value)


def parse_apkbuild(text: str, repository: str, origin: str,
                   tag: str) -> list[dict[str, Any]]:
    """Extract source files from a simple APKBUILD.

    This parser deliberately handles only assignments used by the Alpine
    packages in this release matrix.  If a source cannot be paired with a
    sha512 entry, it is omitted and the caller records an unresolved package.
    """
    variables: dict[str, str] = {"origin": origin}
    for key in ("pkgname", "pkgver", "pkgrel"):
        value = _shell_value(text, key)
        if value is not None:
            variables[key] = value
    source_assignments = list(re.finditer(
        r"^source=(['\"])(.*?)\1\s*$", text, re.MULTILINE | re.DOTALL))
    sums_match = re.search(r"^sha512sums=(['\"])(.*?)\1\s*$", text,
                           re.MULTILINE | re.DOTALL)
    # Dynamic APKBUILDs append or rewrite source in shell code. This deliberately
    # conservative parser cannot prove those lists complete, so leave the
    # package unresolved instead of producing a partial corresponding-source
    # claim.
    if len(source_assignments) != 1 or not sums_match:
        return []
    source_match = source_assignments[0]
    sources = [_expand(item, variables) for item in source_match.group(2).split()]
    if any("$" in item for item in sources):
        return []
    sums = [_expand(item, variables) for item in sums_match.group(2).split()]
    hashes = {}
    for index in range(0, len(sums) - 1, 2):
        digest, filename = sums[index:index + 2]
        if re.fullmatch(r"[0-9a-f]{128}", digest):
            hashes[_expand(filename, variables)] = digest
    result = []
    for entry in sources:
        if entry.startswith(("http://", "https://", "ftp://")):
            if not entry.startswith("https://"):
                continue
            filename = entry.rstrip("/").rsplit("/", 1)[-1]
            digest = hashes.get(filename)
            if not digest or not re.fullmatch(r"[0-9a-f]{128}", digest):
                continue
            result.append({
                "url": entry,
                "filename": filename,
                "size": None,
                "sha512": digest,
            })
        elif re.fullmatch(r"[A-Za-z0-9._+-]+", entry):
            filename = entry
            digest = hashes.get(filename)
            if not digest or not re.fullmatch(r"[0-9a-f]{128}", digest):
                continue
            result.append({
                "url": f"https://gitlab.alpinelinux.org/alpine/aports/-/raw/{tag}/{repository}/{origin}/{filename}",
                "filename": filename,
                "size": None,
                "sha512": digest,
            })
    return result


def alpine_apkbuild_sources(
        packages: list[dict[str, str]], archive: dict[str, Any],
        distfiles_base: str,
        repositories: tuple[str, ...] = ("main", "community")) -> list[dict[str, Any]]:
    """Resolve Alpine source from a pinned aports archive and distfiles mirror.

    The archive supplies every APKBUILD and local patch. Alpine's distfiles
    mirror supplies checksum-listed external artifacts, including sources added
    dynamically by shell loops. This avoids executing upstream APKBUILD code.
    """
    archive_data = _request(archive["url"], timeout=300)
    require(len(archive_data) == int(archive["size"]),
            "aports archive size mismatch")
    require(hashlib.sha256(archive_data).hexdigest() == archive["sha256"],
            "aports archive SHA-256 mismatch")
    root = archive["root"].strip("/")
    members: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(archive_data), mode="r:gz") as tar:
        names = {member.name for member in tar.getmembers()}
        for origin in {pkg.get("sourcePackage") or pkg.get("binaryPackage") for pkg in packages}:
            for repository in repositories:
                path = f"{root}/{repository}/{origin}/APKBUILD"
                if path not in names:
                    continue
                member = tar.getmember(path)
                if member.isfile():
                    members[path] = tar.extractfile(member).read()

    archive_entry = {
        "url": archive["url"],
        "filename": archive.get("filename") or Path(urllib.parse.urlparse(archive["url"]).path).name,
        "size": int(archive["size"]),
        "sha256": archive["sha256"],
    }
    result: list[dict[str, Any]] = []
    seen = set()
    for package in packages:
        origin = package.get("sourcePackage") or package.get("binaryPackage")
        version = package.get("sourceVersion") or package.get("binaryVersion")
        if not origin or (origin, version) in seen:
            continue
        seen.add((origin, version))
        repository = ""
        text = ""
        for candidate in repositories:
            path = f"{root}/{candidate}/{origin}/APKBUILD"
            if path in members:
                repository = candidate
                text = members[path].decode("utf-8", "replace")
                break
        if not text or version != f"{_shell_value(text, 'pkgver')}-r{_shell_value(text, 'pkgrel')}":
            continue
        package_entries = [dict(archive_entry)]
        sums_match = re.search(r"^sha512sums=(['\"])(.*?)\1\s*$", text,
                               re.MULTILINE | re.DOTALL)
        if sums_match:
            sums = sums_match.group(2).split()
            for index in range(0, len(sums) - 1, 2):
                digest, filename = sums[index:index + 2]
                if not re.fullmatch(r"[0-9a-f]{128}", digest):
                    continue
                local_path = f"{root}/{repository}/{origin}/{filename}"
                if local_path in names:
                    continue
                package_entries.append({
                    "url": f"{distfiles_base.rstrip('/')}/{urllib.parse.quote(filename)}",
                    "filename": filename,
                    "size": None,
                    "sha512": digest,
                })
        for entry in package_entries:
            entry["sourcePackage"] = origin
            entry["sourceVersion"] = version or ""
            result.append(entry)
    return result


def enrich_alpine_manifest(source_manifest_path: Path, packages_path: Path,
                           archive: dict[str, Any], distfiles_base: str,
                           overrides: dict[str, dict] | None = None) -> dict:
    """Attach resolved aports source entries to an Alpine source manifest."""
    source = load_json(source_manifest_path)
    packages = load_json(packages_path).get("packages", [])
    overrides = overrides or {}
    groups = {origin: [] for origin in overrides}
    default = []
    for package in packages:
        origin = package["sourcePackage"]
        if origin in overrides:
            if package.get("aportsCommit") == overrides[origin]["commit"]:
                groups[origin].append(package)
        else:
            default.append(package)
    entries = alpine_apkbuild_sources(default, archive, distfiles_base) if default else []
    for origin, group in groups.items():
        if group:
            entries.extend(alpine_apkbuild_sources(group, overrides[origin], distfiles_base))
    by_origin: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for entry in entries:
        key = (entry.pop("sourcePackage"), entry["sourceVersion"])
        by_origin.setdefault(key, []).append(entry)
    unresolved = []
    for record in source.get("packages", []):
        key = (record["sourcePackage"], record["sourceVersion"])
        files = by_origin.get(key, [])
        record["sourceFiles"] = files
        record["sourceUrl"] = files[0]["url"] if files else record.get("sourceUrl", "")
        if not files:
            unresolved.append(record.get("binaryPackage", ""))
    source["unresolvedPackages"] = unresolved
    source["sourceDelivery"] = "complete" if not unresolved else "index-only"
    write_json(source_manifest_path, source)

    compliance_path = source_manifest_path.with_name(
        source_manifest_path.name.replace("source-manifest-", "compliance-"))
    if compliance_path.is_file():
        summary = load_json(compliance_path)
        summary.setdefault("counts", {})["resolvedSourcePackages"] = (
            len(source.get("packages", [])) - len(unresolved))
        summary.setdefault("status", {})["sourceManifest"] = source["sourceDelivery"]
        summary["status"]["sourceDelivery"] = source["sourceDelivery"]
        blockers = [item for item in summary.get("blockers", [])
                    if "source" not in item]
        if unresolved:
            blockers.append(f"{len(unresolved)} packages have no resolved source artifact")
        summary["blockers"] = blockers
        summary["status"]["overall"] = "pass" if not blockers else "review"
        write_json(compliance_path, summary)
    return source
