#!/usr/bin/env python3
"""Collect unmodified licence candidates from the verified Alpine source files.

Run as `python3 -m scripts.audit_alpine_licenses ...`. This is an audit aid,
not licence detection or a release gate; it never alters compliance evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import tarfile
from pathlib import Path, PurePosixPath

from .rootfs_release.common import load_json, require, sha256_file, write_json

NOTICE = re.compile(r"(?:licen[cs]e|copyright|copying|notice|legal|unlicense)(?:[._-].*)?", re.I)
SPECIAL = {
    "ca-certificates-20261020.tar.bz2": {"certdata.txt", "c_rehash.c", "mk-ca-bundle.pl"},
    "posixtz-0.5.tar.xz": {"posixtz.c", "main.c", "lua-posixtz.c"},
    "tzdata2026f.tar.gz": {"README"},
}
ARCHIVE_SUFFIXES = (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz")


def audit(evidence: Path, sources: Path, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    materials = output / "materials"
    materials.mkdir(exist_ok=True)
    rows, by_origin, snapshots = [], {}, {}
    checked = {}
    for arch in ("arm64", "amd64"):
        summary = load_json(evidence / f"compliance-alpine-{arch}.json")
        manifest = load_json(evidence / f"source-manifest-alpine-{arch}.json")
        require(summary["architecture"] == manifest["architecture"] == arch and
                summary["releaseVersion"] == manifest["releaseVersion"], "mismatched audit inputs")
        snapshots[arch] = {"sha256": summary["archive"]["sha256"],
                           "overall": summary["status"]["overall"]}
        for pkg in manifest["packages"]:
            key = f'{pkg["sourcePackage"]}@{pkg["sourceVersion"]}'
            items = pkg["sourceFiles"]
            if key in by_origin:
                require(items == by_origin[key]["sourceFiles"], f"inconsistent sources: {key}")
            else:
                found, skipped = [], []
                for item in items:
                    filename = item["filename"]
                    require(Path(filename).name == filename and filename not in {".", ".."},
                            f"invalid artifact name: {filename}")
                    require(item.get("sha256") or item.get("sha512"), f"missing hash: {filename}")
                    path = sources / filename
                    pin = (filename, item.get("size"), item.get("sha256"), item.get("sha512"))
                    if pin not in checked:
                        if pin[1] is not None:
                            require(path.stat().st_size == pin[1], f"incorrect size: {filename}")
                        if pin[2]:
                            require(sha256_file(path) == pin[2], f"incorrect SHA-256: {filename}")
                        if pin[3]:
                            with path.open("rb") as stream:
                                require(hashlib.file_digest(stream, "sha512").hexdigest() == pin[3],
                                        f"incorrect SHA-512: {filename}")
                        checked[pin] = True
                    if not filename.endswith(ARCHIVE_SUFFIXES):
                        continue
                    with tarfile.open(path) as tar:
                        for member in tar:
                            parts = PurePosixPath(member.name).parts
                            if not parts or not member.isfile():
                                continue
                            if filename.startswith("aports-") and not (
                                len(parts) >= 4 and parts[1] in {"main", "community"}
                                and parts[2] == pkg["sourcePackage"]
                            ):
                                continue
                            named_notice = bool(NOTICE.fullmatch(parts[-1]))
                            if not named_notice and parts[-1] not in SPECIAL.get(filename, set()):
                                continue
                            if not 0 < member.size <= 2 * 1024 * 1024:
                                skipped.append(f"{filename}:{member.name}")
                                continue
                            data = tar.extractfile(member).read()
                            digest = hashlib.sha256(data).hexdigest()
                            (materials / digest).write_bytes(data)
                            found.append({"artifact": filename, "member": member.name,
                                          "sha256": digest, "kind": "named-notice" if named_notice
                                          else "context-or-inline-notice"})
                by_origin[key] = {"sourceFiles": items, "candidates": found, "skipped": skipped}
            rows.append({"architecture": arch, "package": pkg["binaryPackage"],
                         "version": pkg["binaryVersion"], "origin": key,
                         "apkLicenseMetadata": pkg["license"], "imageTexts": pkg["licenseTexts"],
                         "disposition": "manual-review-required"})
    write_json(output / "alpine-license-audit.json", {"images": snapshots, "packages": rows,
                                                     "origins": by_origin})
    lines = ["# Alpine license and copyright audit", "",
             "Candidates are unmodified upstream bytes, not proof of coverage. See",
             "`alpine-license-audit.json` for archive/member paths and SHA-256, and",
             "`materials/<sha256>` for the bytes. No status was promoted.", ""]
    for arch, image in snapshots.items():
        lines += [f"## {arch} — {image['overall']}", "", f"Archive SHA-256: `{image['sha256']}`", "",
                  "| Binary | Version | Source | APK declaration | Image texts | Candidates |",
                  "| --- | --- | --- | --- | ---: | ---: |"]
        for row in (item for item in rows if item["architecture"] == arch):
            count = len(by_origin[row["origin"]]["candidates"])
            lines.append(f"| {row['package']} | {row['version']} | {row['origin']} | "
                         f"{row['apkLicenseMetadata']} | {len(row['imageTexts'])} | {count} |")
        lines.append("")
    (output / "alpine-license-audit.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Audited {len(rows)} binary/ABI rows and {len(by_origin)} source versions; no approvals.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("evidence", "sources", "output"):
        parser.add_argument(f"--{option}", required=True, type=Path)
    args = parser.parse_args()
    audit(args.evidence, args.sources, args.output)


if __name__ == "__main__":
    main()
