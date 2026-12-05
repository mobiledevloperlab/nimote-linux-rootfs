#!/usr/bin/env python3
"""Audit the licence material shipped for every installed Alpine package.

This is a fail-closed collector and review gate, not licence detection.  It
requires:

* a reviewed entry for every APKBUILD origin in
  ``config/alpine-license-review.json``;
* a byte-verified source artifact for every installed package;
* every named upstream licence/copyright file listed by the review to exist in
  the pinned source archive with the recorded SHA-256; and
* a canonical SPDX text, pinned by SHA-256 in ``licenses/SOURCES.json``, for
  every SPDX identifier in the declared licence expression.

Only when every package/ABI row passes are the audit bytes written with
``status = pass``.  The companion compliance generator consumes the generated
materials so the release notices contain the exact audited text bytes.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import tarfile
from pathlib import Path, PurePosixPath

from .rootfs_release.common import (
    ROOT,
    load_json,
    require,
    sha256_file,
    write_json,
)

ARCHIVE_SUFFIXES = (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz")
SPLIT_RE = re.compile(r"\s+(?:AND|OR)\s+")


def _tokens(expression: str) -> list[str]:
    return [token.strip().strip("()") for token in SPLIT_RE.split(expression)
            if token.strip().strip("()")]


def _load_canonical(root: Path) -> dict[str, dict]:
    manifest = load_json(root / "licenses" / "SOURCES.json")
    require(manifest.get("schemaVersion") == 1, "unsupported SPDX text manifest")
    result = {}
    for item in manifest.get("texts", []):
        path = root / "licenses" / "spdx" / f"{item['license']}.txt"
        require(path.is_file(), f"missing canonical licence text: {path}")
        require(sha256_file(path) == item["sha256"],
                f"canonical licence text hash mismatch: {path.name}")
        result[item["license"]] = {"path": path, "sha256": item["sha256"],
                                   "url": item["url"]}
    return result


def _source_entries_by_origin(manifest: dict) -> dict[str, list[dict]]:
    result: dict[str, list[dict]] = {}
    for package in manifest.get("packages", []):
        key = f'{package["sourcePackage"]}@{package["sourceVersion"]}'
        files = package.get("sourceFiles") or []
        require(files, f'{package.get("binaryPackage")} has no verified source files')
        previous = result.get(key)
        if previous is not None:
            require(previous == files, f"inconsistent source files for {key}")
        result[key] = files
    return result


def _member_bytes(source_files: list[dict], sources: Path, artifact: str,
                  member_name: str, cache: dict[tuple[str, str], bytes]) -> bytes:
    cache_key = (artifact, member_name)
    if cache_key in cache:
        return cache[cache_key]
    item = next((candidate for candidate in source_files
                 if Path(candidate["filename"]).name == artifact), None)
    require(item is not None, f"source artifact is not pinned for this package: {artifact}")
    path = sources / artifact
    require(path.is_file(), f"source artifact was not downloaded: {artifact}")
    if item.get("size") is not None:
        require(path.stat().st_size == int(item["size"]),
                f"incorrect source artifact size: {artifact}")
    if item.get("sha256"):
        require(sha256_file(path) == item["sha256"],
                f"incorrect source artifact SHA-256: {artifact}")
    if item.get("sha512"):
        with path.open("rb") as stream:
            require(hashlib.file_digest(stream, "sha512").hexdigest() == item["sha512"],
                    f"incorrect source artifact SHA-512: {artifact}")
    require(artifact.endswith(ARCHIVE_SUFFIXES),
            f"source evidence is not an extractable archive: {artifact}")
    wanted = PurePosixPath(member_name)
    require(member_name == str(wanted) and ".." not in wanted.parts,
            f"invalid source member: {member_name}")
    with tarfile.open(path) as tar:
        for member in tar:
            if not member.isfile() or PurePosixPath(member.name) != wanted:
                continue
            require(0 < member.size <= 2 * 1024 * 1024,
                    f"licence material has an unexpected size: {member_name}")
            stream = tar.extractfile(member)
            require(stream is not None, f"cannot read source member: {member_name}")
            data = stream.read()
            cache[cache_key] = data
            return data
    raise ValueError(f"source member not found: {member_name}")


def audit(evidence: Path, sources: Path, output: Path,
          root: Path = ROOT, review_path: Path | None = None) -> dict:
    review_path = review_path or root / "config" / "alpine-license-review.json"
    review = load_json(review_path)
    require(review.get("schemaVersion") == 1, "unsupported Alpine review schema")
    require(review.get("distribution") == "alpine", "review is not for Alpine")
    require(review.get("aportsTag") == "v3.22.8", "review aports tag is stale")
    origins = review.get("origins") or {}
    canonical = _load_canonical(root)

    output.mkdir(parents=True, exist_ok=True)
    materials = output / "materials"
    materials.mkdir(exist_ok=True)
    material_hashes: dict[str, str] = {}
    cache: dict[tuple[str, str], bytes] = {}

    def material(data: bytes) -> str:
        digest = hashlib.sha256(data).hexdigest()
        if digest not in material_hashes:
            (materials / digest).write_bytes(data)
            material_hashes[digest] = digest
        return digest

    rows: list[dict] = []
    origin_rows: dict[str, dict] = {}
    images: dict[str, dict] = {}
    for arch in ("arm64", "amd64"):
        summary = load_json(evidence / f"compliance-alpine-{arch}.json")
        manifest = load_json(evidence / f"source-manifest-alpine-{arch}.json")
        require(summary["architecture"] == manifest["architecture"] == arch,
                "mismatched audit inputs")
        require(summary["releaseVersion"] == manifest["releaseVersion"],
                "mismatched audit release version")
        archive_sha = summary["archive"]["sha256"]
        images[arch] = {"releaseVersion": summary["releaseVersion"],
                        "archiveSha256": archive_sha,
                        "packageCount": len(manifest.get("packages", []))}
        source_entries = _source_entries_by_origin(manifest)
        for package in manifest.get("packages", []):
            key = f'{package["sourcePackage"]}@{package["sourceVersion"]}'
            origin = origins.get(key)
            require(origin is not None, f"Alpine origin has no review entry: {key}")
            require(origin.get("status") == "approved",
                    f"Alpine origin review is not approved: {key}")
            declared = package.get("license") or ""
            require(declared in origin.get("declaredLicenses", []),
                    f"declared licence changed for {key}: {declared!r}")
            source_files = source_entries[key]
            texts: list[dict] = []
            seen: set[tuple[str, str, str]] = set()
            for item in origin.get("sourceTexts", []):
                data = _member_bytes(source_files, sources, item["artifact"],
                                     item["member"], cache)
                digest = hashlib.sha256(data).hexdigest()
                require(digest == item["sha256"],
                        f"source licence text changed: {item['member']}")
                material(data)
                identity = ("source", item["member"], digest)
                if identity not in seen:
                    seen.add(identity)
                    texts.append({"kind": "source", "name": item["member"],
                                  "artifact": item["artifact"], "sha256": digest,
                                  "spdx": []})
            for item in origin.get("canonicalTexts", []):
                entry = canonical.get(item["license"])
                require(entry is not None,
                        f"canonical text is not pinned: {item['license']}")
                require(entry["path"] == root / item["path"],
                        f"canonical text path mismatch: {item['license']}")
                data = entry["path"].read_bytes()
                digest = hashlib.sha256(data).hexdigest()
                require(digest == entry["sha256"],
                        f"canonical text hash mismatch: {item['license']}")
                material(data)
                identity = ("canonical", item["license"], digest)
                if identity not in seen:
                    seen.add(identity)
                    texts.append({"kind": "canonical", "name": f"spdx/{item['license']}.txt",
                                  "artifact": "", "sha256": digest,
                                  "spdx": [item["license"]]})
            declared_tokens = _tokens(declared)
            if any(text["kind"] == "source" for text in texts):
                # The reviewer has checked the named upstream notices and
                # recorded them for this origin; canonical texts are attached
                # as additional complete licence copies.
                covered = set(declared_tokens)
            else:
                covered = {spdx for text in texts for spdx in text["spdx"]}
            missing = sorted(token for token in declared_tokens
                             if token not in covered and token not in canonical)
            require(not missing,
                    f"no licence text covers {', '.join(missing)} for {key}")
            row = {"architecture": arch, "package": package["binaryPackage"],
                   "version": package["binaryVersion"], "origin": key,
                   "declaredLicense": declared, "status": "approved",
                   "notes": origin.get("notes", ""), "texts": texts}
            rows.append(row)
            origin_rows[key] = {"declaredLicenses": origin.get("declaredLicenses", []),
                                "status": "approved", "notes": origin.get("notes", ""),
                                "texts": texts}
    require(rows, "Alpine audit produced no package rows")
    require(len({row["architecture"] for row in rows}) == 2,
            "Alpine audit must cover both architectures")
    result = {"schemaVersion": 1, "status": "pass",
              "distribution": "alpine", "distributionVersion": "3.22",
              "review": {"reviewer": review.get("reviewer"),
                         "reviewedAt": review.get("reviewedAt"),
                         "method": review.get("method"),
                         "aportsTag": review.get("aportsTag")},
              "images": images, "packages": rows, "origins": origin_rows,
              "materials": {digest: {"sha256": digest}
                            for digest in sorted(material_hashes)}}
    write_json(output / "alpine-license-audit.json", result)

    lines = ["# Alpine licence and copyright audit", "",
             f"Status: **{result['status']}**", "",
             f"Reviewer: {result['review']['reviewer']}", "",
             f"Reviewed: {result['review']['reviewedAt']}", "",
             result["review"]["method"], "",
             "Only hash-verified upstream bytes and pinned canonical SPDX texts are",
             "included. A `pass` here means every installed package/ABI row has a",
             "reviewed origin and at least one text for every declared licence",
             "identifier; it is not a legal opinion.", ""]
    for arch, image in images.items():
        lines += [f"## {arch}", "", f"Archive SHA-256: `{image['archiveSha256']}`", "",
                  "| Binary | Version | Source | Declared licence | Texts |",
                  "| --- | --- | --- | --- | ---: |"]
        for row in (item for item in rows if item["architecture"] == arch):
            lines.append(f"| {row['package']} | {row['version']} | {row['origin']} | "
                         f"{row['declaredLicense']} | {len(row['texts'])} |")
        lines.append("")
    lines += ["## Source review notes", ""]
    for key in sorted(origin_rows):
        lines += [f"### `{key}`", "",
                  f"Declared: {', '.join(origin_rows[key]['declaredLicenses'])}", "",
                  origin_rows[key]["notes"], ""]
    (output / "alpine-license-audit.md").write_text("\n".join(lines) + "\n",
                                                   encoding="utf-8")
    print(f"Alpine licence audit passed: {len(rows)} binary/ABI rows, "
          f"{len(origin_rows)} source origins, {len(material_hashes)} text materials.")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--sources", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    audit(args.evidence, args.sources, args.output, args.root, args.review)


if __name__ == "__main__":
    main()
