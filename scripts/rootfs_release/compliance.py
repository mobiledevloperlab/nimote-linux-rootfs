#!/usr/bin/env python3
"""Derive notices, SBOM and source-mapping records from a built RootFS.

This module never invents licence or source facts.  It records only files and
package-manager metadata actually present in the archive.  Missing licence text
or an unresolved source artifact is reported as a blocker instead of being
silently marked compliant.
"""

from __future__ import annotations

import re
import tarfile
import posixpath
from pathlib import Path
from typing import Any

from .common import (
    ReleaseError,
    fail,
    iso_utc,
    load_json,
    require,
    sha256_bytes,
    sha256_file,
    write_json,
)


MAX_LICENSE_BYTES = 256 * 1024 * 1024


def _normalise(name: str) -> str:
    return posixpath.normpath(name.removeprefix("./"))


def _parse_deb_status(text: str) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    current: dict[str, str] = {}
    last = None
    for raw in text.splitlines():
        if not raw.strip():
            if current:
                records.append(current)
                current = {}
                last = None
            continue
        if raw.startswith((" ", "\t")) and last:
            current[last] += "\n" + raw.strip()
            continue
        if ":" not in raw:
            continue
        key, value = raw.split(":", 1)
        last = key.strip()
        current[last] = value.strip()
    if current:
        records.append(current)
    return records


def _parse_dpkg_packages(records: list[dict[str, str]]) -> list[dict[str, str]]:
    packages = []
    for record in records:
        name = record.get("Package", "").strip()
        if not name:
            continue
        version = record.get("Version", "").strip()
        architecture = record.get("Architecture", "").strip()
        source = record.get("Source", "").strip()
        source_version = version
        match = re.match(r"^([^\s(]+)(?:\s+\(([^)]+)\))?$", source)
        if match:
            source = match.group(1)
            source_version = match.group(2) or version
        packages.append({
            "binaryPackage": name,
            "binaryVersion": version,
            "architecture": architecture,
            "sourcePackage": source or name,
            "sourceVersion": source_version,
        })
    return packages


def _parse_packages_tsv(text: str, package_manager: str) -> list[dict[str, str]]:
    result = []
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if package_manager == "apt" and len(parts) >= 5:
            result.append({
                "binaryPackage": parts[0],
                "binaryVersion": parts[1],
                "architecture": parts[2],
                "sourcePackage": parts[3] or parts[0],
                "sourceVersion": parts[4] or parts[1],
            })
        elif package_manager == "apk" and len(parts) >= 4:
            result.append({
                "binaryPackage": parts[0],
                "binaryVersion": parts[1],
                "architecture": "",
                "sourcePackage": parts[3] or parts[0],
                "sourceVersion": parts[1],
                "license": parts[2],
            })
    return result


def _parse_apk_installed(text: str) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for raw in text.splitlines():
        if not raw.strip():
            if current:
                records.append(current)
                current = {}
            continue
        if len(raw) >= 2 and raw[1] == ":":
            current[raw[0]] = raw[2:].strip()
    if current:
        records.append(current)
    result = []
    for record in records:
        name = record.get("P", "")
        if not name:
            continue
        result.append({
            "binaryPackage": name,
            "binaryVersion": record.get("V", ""),
            "architecture": record.get("A", ""),
            "sourcePackage": record.get("o", name),
            "sourceVersion": record.get("V", ""),
            "license": record.get("L", ""),
            "aportsCommit": record.get("c", ""),
        })
    return result


def _parse_sources_tsv(text: str) -> dict[tuple[str, str], list[dict[str, str]]]:
    """Parse the build-time ``sources.tsv``.

    Expected columns are source, version, URL, filename, size, hash.  Older
    builds may only contain the raw ``apt-get source --print-uris`` output;
    accept its ``'URL' filename size SHA256:...`` shape as a fallback.
    """
    mapping: dict[tuple[str, str], list[dict[str, str]]] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) >= 6 and parts[0] and parts[1] and parts[2].startswith("https://"):
            source, version, url, filename, size, digest = parts[:6]
        elif len(parts) >= 5 and parts[0] and parts[1] and parts[2].startswith("https://"):
            source, version, url, filename, digest = parts[:5]
            size = ""
        else:
            match = re.match(r"^'?(https://[^'\s]+)'?\s+(\S+)\s+(\d+)\s+(\S+)$", line.strip())
            if not match:
                continue
            url, filename, size, digest = match.groups()
            source, version = "", ""
        entry = {
            "url": url,
            "filename": filename,
            "size": int(size) if str(size).isdigit() else None,
            "sha256": digest.split(":", 1)[1].lower()
            if digest.lower().startswith("sha256:") else None,
            "sha512": digest.split(":", 1)[1].lower()
            if digest.lower().startswith("sha512:") else None,
        }
        mapping.setdefault((source, version), []).append(entry)
    return mapping


def _source_page(config: dict, distro: str, package: dict[str, str]) -> str:
    source = package["sourcePackage"]
    version = package["sourceVersion"]
    if distro == "ubuntu":
        return f"https://launchpad.net/ubuntu/+source/{source}/{version}"
    if distro == "debian":
        return f"https://sources.debian.org/src/{source}/{version}/"
    if distro == "kali":
        return f"https://pkg.kali.org/pkg/{source}"
    apk = config["distributions"][distro]["upstream"].get("apk", {})
    tag = apk.get("aportsTag", "master")
    return f"https://gitlab.alpinelinux.org/alpine/aports/-/tree/{tag}"


def _license_files_for(package_name: str, license_files: dict[str, str]) -> list[str]:
    # dpkg-query's ${binary:Package} includes a :architecture qualifier for
    # Multi-Arch packages, while /usr/share/doc uses the unqualified name.
    package_name = package_name.split(":", 1)[0]
    prefix = f"usr/share/doc/{package_name}/"
    return [name for name in license_files if name.startswith(prefix)]


def _collect_evidence(archive: Path) -> dict[str, Any]:
    wanted = {
        "usr/share/nimote/packages.tsv",
        "usr/share/nimote/sources.tsv",
        "var/lib/dpkg/status",
        "lib/apk/db/installed",
    }
    files: dict[str, bytes] = {}
    license_files: dict[str, str] = {}
    total = 0
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar:
            if not member.isfile():
                continue
            name = _normalise(member.name)
            base = name.rsplit("/", 1)[-1].lower()
            is_license = name.startswith("usr/share/common-licenses/") or (
                name.startswith("usr/share/doc/") and
                any(word in base for word in ("copyright", "license", "copying", "notice"))
            )
            if name in wanted:
                stream = tar.extractfile(member)
                if stream is not None:
                    files[name] = stream.read()
                continue
            if not is_license:
                continue
            if total >= MAX_LICENSE_BYTES:
                fail("license evidence exceeds the allowed size")
            stream = tar.extractfile(member)
            if stream is None:
                continue
            data = stream.read()
            total += len(data)
            if total > MAX_LICENSE_BYTES:
                fail("license evidence exceeds the allowed size")
            license_files[name] = data.decode("utf-8", "replace")
    return {"files": files, "license_files": license_files}


def generate(archive: Path, distro: str, architecture: str, release_version: str,
             config: dict, output_dir: Path,
             source_manifest: Path | None = None,
             license_audit: Path | None = None,
             audit_materials: Path | None = None) -> dict:
    spec = config["distributions"][distro]
    evidence = _collect_evidence(Path(archive))
    files = evidence["files"]
    license_files = evidence["license_files"]

    packages = []
    if spec["packageManager"] == "apt":
        if "usr/share/nimote/packages.tsv" in files:
            packages = _parse_packages_tsv(
                files["usr/share/nimote/packages.tsv"].decode("utf-8", "replace"), "apt")
        if not packages and "var/lib/dpkg/status" in files:
            packages = _parse_dpkg_packages(_parse_deb_status(
                files["var/lib/dpkg/status"].decode("utf-8", "replace")))
        if not packages:
            fail(f"{distro} archive has no package inventory")
    else:
        if "lib/apk/db/installed" in files:
            packages = _parse_apk_installed(
                files["lib/apk/db/installed"].decode("utf-8", "replace"))
        if not packages and "usr/share/nimote/packages.tsv" in files:
            packages = _parse_packages_tsv(
                files["usr/share/nimote/packages.tsv"].decode("utf-8", "replace"), "apk")
        if not packages:
            fail("alpine archive has no package inventory")

    require(packages, f"{distro} package inventory is empty")
    source_map = _parse_sources_tsv(
        files.get("usr/share/nimote/sources.tsv", b"").decode("utf-8", "replace"))
    if source_manifest is not None:
        # Alpine's source mapping is resolved from the pinned aports archive and
        # distfiles mirror by the build/source job, not from a sources.tsv file.
        # Use the verified manifest as the source-of-truth mapping while still
        # deriving the package inventory from the archive itself.
        manifest = load_json(source_manifest)
        require(manifest.get("architecture") == architecture,
                "source manifest architecture mismatch")
        require(manifest.get("releaseVersion") == release_version,
                "source manifest release version mismatch")
        source_map = {}
        for record in manifest.get("packages", []):
            key = (record["sourcePackage"], record["sourceVersion"])
            source_map.setdefault(key, record.get("sourceFiles", []))

    # Debian-family copyright files are sometimes shipped once by a sibling
    # binary package from the same source (for example openssh-client carries
    # the openssh copyright file used by openssh-server). Reuse that observed
    # source-package evidence rather than inventing or downloading notice text.
    source_binaries: dict[str, set[str]] = {}
    for package in packages:
        source_binaries.setdefault(package["sourcePackage"], set()).add(
            package["binaryPackage"])

    source_records = []
    unresolved = []
    for package in packages:
        key = (package["sourcePackage"], package["sourceVersion"])
        source_files = source_map.get(key, [])
        source_url = _source_page(config, distro, package)
        if source_files:
            source_url = source_files[0]["url"]
        record = {
            "binaryPackage": package["binaryPackage"],
            "binaryVersion": package["binaryVersion"],
            "architecture": package.get("architecture", ""),
            "sourcePackage": package["sourcePackage"],
            "sourceVersion": package["sourceVersion"],
            "license": package.get("license", ""),
            "sourceUrl": source_url,
            "sourceFiles": source_files,
            "licenseTexts": [],
        }
        doc_candidates = {
            package["binaryPackage"],
            package["sourcePackage"],
            *source_binaries.get(package["sourcePackage"], set()),
        }
        docs = sorted({
            name
            for candidate in doc_candidates
            for name in _license_files_for(candidate, license_files)
        })
        record["licenseTexts"] = docs
        record["licenseEvidence"] = []
        if not source_files:
            unresolved.append(package["binaryPackage"])
        source_records.append(record)

    audited_materials: dict[str, bytes] = {}
    if license_audit is not None:
        require(distro == "alpine", "licence audits are only supported for Alpine")
        require(audit_materials is not None, "audit materials directory is required")
        audit = load_json(license_audit)
        require(audit.get("status") == "pass", "Alpine licence audit did not pass")
        require(audit.get("distribution") == distro, "licence audit distribution mismatch")
        image = (audit.get("images") or {}).get(architecture) or {}
        require(image.get("archiveSha256") == sha256_file(Path(archive)),
                "licence audit archive hash mismatch")
        rows = {row["package"]: row for row in audit.get("packages", [])
                if row.get("architecture") == architecture}
        require(set(rows) == {record["binaryPackage"] for record in source_records},
                "licence audit package set mismatch")
        for record in source_records:
            row = rows[record["binaryPackage"]]
            require(row.get("status") == "approved",
                    f"licence audit row is not approved: {record['binaryPackage']}")
            require(row.get("declaredLicense") == record["license"],
                    f"licence audit declaration mismatch: {record['binaryPackage']}")
            for text in row.get("texts", []):
                digest = text["sha256"]
                path = Path(audit_materials) / digest
                require(path.is_file(), f"missing audited licence material: {digest}")
                data = path.read_bytes()
                require(sha256_bytes(data) == digest,
                        f"audited licence material hash mismatch: {digest}")
                audited_materials[digest] = data
                display = f"audit/{digest[:16]}-{posixpath.basename(text['name'])}"
                if display not in record["licenseTexts"]:
                    record["licenseTexts"].append(display)
                    license_files[display] = data.decode("utf-8", "replace")
                record["licenseEvidence"].append({
                    "name": display, "sha256": digest, "kind": text["kind"],
                    "source": text.get("name", ""),
                    "spdx": text.get("spdx", []),
                })
            require(record["licenseTexts"],
                    f"no audited licence text for {record['binaryPackage']}")

    license_texts_complete = all(record["licenseTexts"] for record in source_records)
    source_files_complete = all(
        record["sourceFiles"] and
        all(item.get("sha256") or item.get("sha512") for item in record["sourceFiles"])
        for record in source_records
    )
    source_delivery = "complete" if source_files_complete else "index-only"

    notices_path = Path(output_dir) / f"THIRD_PARTY_NOTICES-{distro}-{architecture}.txt"
    source_path = Path(output_dir) / f"source-manifest-{distro}-{architecture}.json"
    sbom_path = Path(output_dir) / f"sbom-{distro}-{architecture}.cdx.json"
    packages_path = Path(output_dir) / f"packages-{distro}-{architecture}.json"
    compliance_path = Path(output_dir) / f"compliance-{distro}-{architecture}.json"
    notices_path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "NimoteCode RootFS third-party notices",
        f"Distribution: {spec['name']} {spec['version']} ({architecture})",
        f"Release: {release_version}",
        f"Archive SHA-256: {sha256_file(Path(archive))}",
        f"Package inventory: {len(packages)} installed packages",
        "",
        "This file was generated from the exact archive published in this release.",
        "Each package section identifies the observed binary version, source package,",
        "source location and every copyright/licence file shipped in the image.",
        "A missing licence text is reported in the compliance summary rather than",
        "being treated as evidence that no notice is required.",
    ]
    if license_audit is not None:
        lines += [
            "Alpine entries with an audit/ prefix come from the reviewed licence",
            "audit. Their SHA-256 covers the exact upstream source member or pinned",
            "canonical SPDX text; the audit JSON records the provenance.",
        ]
    lines.append("")
    for record in source_records:
        lines.append(f"===== {record['binaryPackage']} {record['binaryVersion']} =====")
        lines.append(f"Source package: {record['sourcePackage']} {record['sourceVersion']}")
        lines.append(f"Source location: {record['sourceUrl']}")
        if record["license"]:
            lines.append(f"Package licence metadata: {record['license']}")
        if not record["licenseTexts"]:
            lines.append("(No licence/copyright text was shipped under /usr/share/doc for this package.)")
        evidence = {item["name"]: item for item in record.get("licenseEvidence", [])}
        for name in record["licenseTexts"]:
            item = evidence.get(name)
            if item:
                lines.append(
                    f"--- {name} ({item['kind']}: {item['source']}; "
                    f"sha256={item['sha256']}) ---")
            else:
                lines.append(f"--- {name} ---")
            lines.append(license_files[name])
        lines.append("")
    notices_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    write_json(packages_path, {
        "schemaVersion": 1,
        "distribution": distro,
        "distributionVersion": spec["version"],
        "architecture": architecture,
        "releaseVersion": release_version,
        "packages": packages,
    })
    write_json(source_path, {
        "schemaVersion": 1,
        "distribution": distro,
        "distributionVersion": spec["version"],
        "architecture": architecture,
        "releaseVersion": release_version,
        "generatedAt": iso_utc(),
        "sourceDelivery": source_delivery,
        "unresolvedPackages": unresolved,
        "packages": source_records,
    })

    components = []
    for package in packages:
        licenses = []
        if package.get("license"):
            for token in re.split(r"\s+(?:AND|OR)\s+", package["license"]):
                if token.strip():
                    licenses.append({"license": {"name": token.strip()}})
        purl_type = "deb" if spec["packageManager"] == "apt" else "apk"
        namespace = "debian" if distro != "ubuntu" else "ubuntu"
        components.append({
            "type": "library",
            "name": package["binaryPackage"],
            "version": package["binaryVersion"],
            "purl": f"pkg:{purl_type}/{namespace}/{package['binaryPackage']}@{package['binaryVersion']}",
            "licenses": licenses,
        })
    write_json(sbom_path, {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "timestamp": iso_utc(),
            "component": {
                "type": "operating-system",
                "name": f"{spec['name']} {spec['version']}",
                "version": spec["version"],
                "hashes": [{"alg": "SHA-256", "content": sha256_file(Path(archive))}],
            },
        },
        "components": components,
    })

    blockers = []
    if not license_texts_complete:
        blockers.append("one or more packages have no shipped licence/copyright text")
    if not source_files_complete:
        blockers.append("one or more source packages have no verified source artifact mapping")
    if source_delivery != "complete":
        blockers.append("corresponding-source delivery is index-only, not a complete bundle")
    overall = "pass" if not blockers else "review"
    summary = {
        "schemaVersion": 1,
        "distribution": distro,
        "distributionVersion": spec["version"],
        "architecture": architecture,
        "releaseVersion": release_version,
        "archive": {
            "sha256": sha256_file(Path(archive)),
            "compressedSize": Path(archive).stat().st_size,
        },
        "counts": {
            "packages": len(packages),
            "licenseFiles": len(license_files),
            "auditedLicenseMaterials": len(audited_materials),
            "packagesWithLicenseText": sum(1 for record in source_records if record["licenseTexts"]),
            "resolvedSourcePackages": sum(1 for record in source_records if record["sourceFiles"]),
        },
        "status": {
            "notices": "generated",
            "packageInventory": "generated",
            "sbom": "generated",
            "sourceManifest": "complete" if source_files_complete else "index-only",
            "sourceDelivery": source_delivery,
            "licenseTexts": "complete" if license_texts_complete else "partial",
            "licenseAudit": "pass" if license_audit is not None else "not-required",
            "overall": overall,
        },
        "blockers": blockers,
        "files": {
            "notices": notices_path.name,
            "packages": packages_path.name,
            "sourceManifest": source_path.name,
            "sbom": sbom_path.name,
        },
    }
    write_json(compliance_path, summary)
    return summary
