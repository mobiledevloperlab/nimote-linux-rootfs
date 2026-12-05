#!/usr/bin/env python3
"""Command line entry point for RootFS release operations."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .archive import inspect_and_write
from .common import (
    ARCHITECTURES,
    DISTRIBUTIONS,
    ROOT,
    ReleaseError,
    archive_name,
    load_configs,
    load_json,
    manifest_asset_name,
    normalize_version,
    release_date,
    require,
    tag_for,
    write_json,
)
from .compliance import generate as generate_compliance
from .index import build_index, verify_index
from .inventory import build_inventory, build_inventory_from_payloads
from .manifest import (
    build_manifests,
    generate_keypair,
    load_private_key,
    load_public_key,
    private_key_public_b64,
    public_key_fingerprint,
    verify_manifest_file,
)
from .promote import promote_manifests
from .remote import verify_remote
from .sources import (
    alpine_apkbuild_sources,
    bundle,
    collect_entries,
    enrich_alpine_manifest,
)
from .verify import check_repository, verify_inventory, verify_release


def _config(args) -> dict:
    config = load_configs(Path(args.root) if getattr(args, "root", None) else ROOT)
    if args.distros:
        names = args.distros.split(",")
        require(len(set(names)) == len(names) and set(names).issubset(DISTRIBUTIONS),
                f"invalid distribution selection: {args.distros}")
        config["distributions"] = {name: config["distributions"][name] for name in names}
    return config


def cmd_check_repo(args) -> int:
    report = check_repository(Path(args.root) if args.root else ROOT)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


def cmd_inspect_archive(args) -> int:
    config = _config(args)
    metadata = inspect_and_write(
        Path(args.archive), args.distro, args.arch, config,
        args.release_version, Path(args.output_dir),
        rootfs_version=args.rootfs_version,
    )
    print(json.dumps(metadata, indent=2, sort_keys=True))
    return 0


def cmd_compliance(args) -> int:
    config = _config(args)
    summary = generate_compliance(
        Path(args.archive), args.distro, args.arch, args.release_version,
        config, Path(args.output_dir),
        source_manifest=Path(args.source_manifest) if args.source_manifest else None,
        license_audit=Path(args.license_audit) if args.license_audit else None,
        audit_materials=Path(args.audit_materials) if args.audit_materials else None,
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


def cmd_build_manifests(args) -> int:
    config = _config(args)
    private_key = load_private_key(
        Path(args.private_key) if args.private_key else None,
        args.private_key_env,
    )
    payloads = build_manifests(
        config, args.channel, args.version, args.issued_at, args.base_url,
        Path(args.metadata_dir), Path(args.archive_dir), Path(args.output_dir),
        args.min_app_version_code, private_key,
    )
    for distro, payload in payloads.items():
        print(f"signed {distro}: {payload['releaseVersion']}")
    return 0


def cmd_verify_release(args) -> int:
    config = _config(args)
    report = verify_release(
        Path(args.dir), config, args.channel, args.version,
        Path(args.public_key), repository=args.repository,
        require_compliance=args.require_compliance,
        require_source_bundles=args.require_source_bundles,
        require_channel_index=args.require_channel_index,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


def cmd_verify_remote(args) -> int:
    config = _config(args)
    token = args.token or os.environ.get("GH_TOKEN")
    report = verify_remote(
        args.repository, args.channel, Path(args.public_key),
        version=args.version, download_archives=not args.no_archives,
        token=token, config=config,
        require_compliance_assets=args.require_compliance_assets,
        require_source_bundles=args.require_source_bundles,
        require_channel_index=args.require_channel_index,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


def cmd_build_inventory(args) -> int:
    config = _config(args)
    inventory = build_inventory(
        Path(args.release_dir), Path(args.metadata_dir), config,
        args.channel, args.version,
    )
    print(json.dumps(inventory, indent=2, sort_keys=True))
    return 0


def cmd_verify_inventory(args) -> int:
    inventory = verify_inventory(Path(args.inventory),
                                 Path(args.assets_dir) if args.assets_dir else None,
                                 tuple(_config(args)["distributions"]))
    print(json.dumps({"assets": len(inventory.get("assets", []))}, indent=2))
    return 0


def cmd_source_bundle(args) -> int:
    config = _config(args)
    from .common import allowed_download_hosts
    manifests = [Path(item) for item in args.source_manifest]
    for path in manifests:
        packages = load_json(path).get("packages", [])
        missing = [item["binaryPackage"] for item in packages if not item.get("sourceFiles")]
        require(packages and not missing,
                f"{path}: missing verified source mapping for {', '.join(missing)}")
    entries = collect_entries(manifests)
    record = bundle(entries, Path(args.output_dir), args.name,
                    allowed_download_hosts(config, args.repository))
    print(json.dumps(record, indent=2, sort_keys=True))
    return 0


def cmd_alpine_sources(args) -> int:
    packages = load_json(Path(args.packages))["packages"]
    entries = alpine_apkbuild_sources(packages, args.tag)
    write_json(Path(args.output), {"schemaVersion": 1, "entries": entries})
    print(f"resolved {len(entries)} Alpine source entries")
    return 0


def cmd_promote_manifests(args) -> int:
    config = _config(args)
    private_key = load_private_key(
        Path(args.private_key) if args.private_key else None,
        args.private_key_env,
    )
    payloads = promote_manifests(
        Path(args.qa_dir), config, args.qa_version, args.stable_version,
        args.issued_at, args.base_url,
        load_public_key(Path(args.qa_public_key)), private_key,
        Path(args.output_dir),
    )
    print(json.dumps({"promoted": sorted(payloads),
                      "stableVersion": args.stable_version}, indent=2))
    return 0


def cmd_build_index(args) -> int:
    config = _config(args)
    public_key = load_public_key(Path(args.public_key))
    release_dir = Path(args.release_dir)
    payloads = {}
    for distro in config["distributions"]:
        payloads[distro] = verify_manifest_file(
            release_dir / manifest_asset_name(distro), config, args.channel,
            args.version, public_key, archive_dir=release_dir,
        )
    private_key = load_private_key(
        Path(args.private_key) if args.private_key else None,
        args.private_key_env,
    )
    payload = build_index(
        config, args.channel, args.version, args.tag, release_dir, payloads,
        private_key, prerelease=args.channel == "qa",
    )
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


def cmd_verify_index(args) -> int:
    config = _config(args)
    payload = verify_index(
        Path(args.index), config, args.channel, args.version, args.tag,
        load_public_key(Path(args.public_key)),
        release_dir=Path(args.release_dir) if args.release_dir else None,
    )
    print(json.dumps({"tag": payload["tag"],
                      "compliance": payload["compliance"]}, indent=2))
    return 0


def cmd_build_inventory_from_manifests(args) -> int:
    config = _config(args)
    public_key = load_public_key(Path(args.public_key))
    release_dir = Path(args.release_dir)
    payloads = {}
    for distro in config["distributions"]:
        payloads[distro] = verify_manifest_file(
            release_dir / manifest_asset_name(distro), config, args.channel,
            args.version, public_key, archive_dir=release_dir,
        )
    inventory = build_inventory_from_payloads(
        release_dir, config, args.channel, args.version, payloads)
    print(json.dumps({"assets": len(inventory["assets"])}, indent=2))
    return 0


def cmd_enrich_alpine(args) -> int:
    config = _config(args)
    apk = config["distributions"]["alpine"]["upstream"]["apk"]
    require(args.tag == apk["aportsTag"], "Alpine aports tag does not match config")
    source = enrich_alpine_manifest(
        Path(args.source_manifest), Path(args.packages),
        apk["aportsArchive"], apk["distfilesBase"], apk.get("aportsArchiveOverrides"))
    print(json.dumps({
        "sourceDelivery": source.get("sourceDelivery"),
        "unresolved": len(source.get("unresolvedPackages", [])),
    }, indent=2))
    return 0


def cmd_config_get(args) -> int:
    config = _config(args)
    value = config
    for part in args.path.split("."):
        if isinstance(value, list):
            try:
                value = value[int(part)]
            except (IndexError, ValueError):
                if args.default is not None:
                    print(args.default)
                    return 0
                raise ReleaseError(f"config path not found: {args.path}")
        else:
            if part not in value:
                if args.default is not None:
                    print(args.default)
                    return 0
                raise ReleaseError(f"config path not found: {args.path}")
            value = value[part]
    if args.json:
        print(json.dumps(value))
    elif isinstance(value, (dict, list)):
        print(json.dumps(value))
    else:
        print(value)
    return 0


def cmd_build_plan(args) -> int:
    config = _config(args)
    version = normalize_version(args.version, args.channel)
    matrix = []
    for distro in config["distributions"]:
        spec = config["distributions"][distro]
        for architecture in ARCHITECTURES:
            base = spec["upstream"]["base"][architecture]
            matrix.append({
                "distro": distro,
                "arch": architecture,
                "version": spec["version"],
                "archive": archive_name(config, distro, architecture),
                "base_url": base.get("url", ""),
                "base_sha256": base.get("sha256", ""),
                "base_oci_image": base.get("ociImage", ""),
                "base_oci_digest": base.get("ociDigest", ""),
                "base_oci_platform": base.get("ociPlatform", ""),
                "rootfs_version": spec["rootfsVersionTemplate"].format(arch=architecture),
                "aports_tag": spec["upstream"].get("apk", {}).get("aportsTag", ""),
            })
    print(json.dumps({"include": matrix, "version": version,
                      "tag": tag_for(args.channel, version)}, indent=2))
    return 0


def cmd_public_fingerprint(args) -> int:
    import base64
    from cryptography.hazmat.primitives import serialization

    key = load_public_key(Path(args.public_key))
    raw = key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    print(json.dumps({
        "fingerprintSha256": public_key_fingerprint(key),
        "publicKeyBase64": base64.b64encode(raw).decode("ascii"),
    }, indent=2))
    return 0


def cmd_private_public(args) -> int:
    key = load_private_key(
        Path(args.private_key) if args.private_key else None,
        args.private_key_env,
    )
    print(json.dumps({"publicKeyBase64": private_key_public_b64(key)}, indent=2))
    return 0


def cmd_keygen(args) -> int:
    print(json.dumps(generate_keypair(Path(args.out)), indent=2))
    return 0


def cmd_check_key(args) -> int:
    import base64
    from cryptography.hazmat.primitives import serialization

    key = load_private_key(
        Path(args.private_key) if args.private_key else None,
        args.private_key_env,
    )
    config = _config(args)
    channel = args.channel
    public_path = ROOT / config["channels"][channel]["publicKey"]
    committed = load_public_key(public_path)
    committed_b64 = base64.b64encode(committed.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )).decode("ascii")
    require(private_key_public_b64(key) == committed_b64,
            f"private key does not match {public_path}")
    print(json.dumps({"channel": channel,
                      "fingerprintSha256": public_key_fingerprint(committed),
                      "matches": True}, indent=2))
    return 0


def cmd_render_notes(args) -> int:
    config = _config(args)
    version = normalize_version(args.version, args.channel)
    tag = tag_for(args.channel, version)
    lines = [
        f"# Nimote RootFS {args.channel.upper()} {version}",
        "",
        f"Release: `{tag}`",
        f"Channel: `{args.channel}`",
        "Published artifacts: " + ", ".join(config["distributions"]) + ",",
        f"for `arm64` and `amd64`, signed with the {args.channel} Ed25519 key.",
        "",
        "## Verification",
        "",
        "Every archive is pinned by size and SHA-256 in a signed schema-v1 manifest.",
        "The client verifies the Ed25519 signature, both architecture entries and the",
        "archive hash before extraction. This repository's post-release job downloads",
        "the published bytes again and repeats those checks.",
        "",
        "## Compliance status",
        "",
    ]
    if args.compliance_dir:
        found = False
        for distro in config["distributions"]:
            for architecture in ARCHITECTURES:
                path = Path(args.compliance_dir) / f"compliance-{distro}-{architecture}.json"
                if not path.is_file():
                    continue
                found = True
                summary = load_json(path)
                status = summary.get("status", {})
                lines.append(f"- `{distro}/{architecture}`: overall={status.get('overall')}; "
                             f"licences={status.get('licenseTexts')}; "
                             f"source={status.get('sourceDelivery')}")
        if not found:
            lines.append("- Compliance summaries were not attached to this draft.")
    else:
        lines.append("- Compliance summaries are generated by the release pipeline.")
    lines += ["", "## Notes", ""]
    for distro in config["distributions"]:
        disclosure = config["distributions"][distro].get("upstream", {}).get(
            "osReleaseDisclosure")
        if disclosure:
            lines.append(f"- `{distro}`: {disclosure}")
    lines += [
        "",
        "This release does not claim ARM64 real-device acceptance unless evidence is",
        "attached to the release. QA releases are prereleases and must not be used as",
        "the stable client channel.",
        "",
    ]
    Path(args.output).write_text("\n".join(lines), encoding="utf-8")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", help="repository root (defaults to this checkout)")
    parser.add_argument("--distros", help="comma-separated distribution scope (default: all)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check-repo")
    p.set_defaults(func=cmd_check_repo)

    p = sub.add_parser("inspect-archive")
    p.add_argument("--archive", required=True)
    p.add_argument("--distro", required=True, choices=DISTRIBUTIONS)
    p.add_argument("--arch", required=True, choices=ARCHITECTURES)
    p.add_argument("--release-version", required=True)
    p.add_argument("--rootfs-version")
    p.add_argument("--output-dir", required=True)
    p.set_defaults(func=cmd_inspect_archive)

    p = sub.add_parser("compliance")
    p.add_argument("--archive", required=True)
    p.add_argument("--distro", required=True, choices=DISTRIBUTIONS)
    p.add_argument("--arch", required=True, choices=ARCHITECTURES)
    p.add_argument("--release-version", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--source-manifest")
    p.add_argument("--license-audit")
    p.add_argument("--audit-materials")
    p.set_defaults(func=cmd_compliance)

    p = sub.add_parser("build-manifests")
    p.add_argument("--channel", required=True, choices=("qa", "stable"))
    p.add_argument("--version", required=True)
    p.add_argument("--issued-at", type=int, required=True)
    p.add_argument("--base-url", required=True)
    p.add_argument("--min-app-version-code", type=int, required=True)
    p.add_argument("--metadata-dir", required=True)
    p.add_argument("--archive-dir", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--private-key")
    p.add_argument("--private-key-env")
    p.set_defaults(func=cmd_build_manifests)

    p = sub.add_parser("verify-release")
    p.add_argument("--dir", required=True)
    p.add_argument("--channel", required=True, choices=("qa", "stable"))
    p.add_argument("--version", required=True)
    p.add_argument("--public-key", required=True)
    p.add_argument("--repository")
    p.add_argument("--require-compliance", action="store_true")
    p.add_argument("--require-source-bundles", action="store_true")
    p.add_argument("--require-channel-index", action="store_true")
    p.set_defaults(func=cmd_verify_release)

    p = sub.add_parser("verify-remote")
    p.add_argument("--repository", required=True)
    p.add_argument("--channel", required=True, choices=("qa", "stable"))
    p.add_argument("--public-key", required=True)
    p.add_argument("--version")
    p.add_argument("--token")
    p.add_argument("--no-archives", action="store_true")
    p.add_argument("--require-compliance-assets", action="store_true")
    p.add_argument("--require-source-bundles", action="store_true")
    p.add_argument("--require-channel-index", action="store_true")
    p.set_defaults(func=cmd_verify_remote)

    p = sub.add_parser("build-inventory")
    p.add_argument("--release-dir", required=True)
    p.add_argument("--metadata-dir", required=True)
    p.add_argument("--channel", required=True, choices=("qa", "stable"))
    p.add_argument("--version", required=True)
    p.set_defaults(func=cmd_build_inventory)

    p = sub.add_parser("verify-inventory")
    p.add_argument("--inventory", required=True)
    p.add_argument("--assets-dir")
    p.set_defaults(func=cmd_verify_inventory)

    p = sub.add_parser("source-bundle")
    p.add_argument("--source-manifest", action="append", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--repository")
    p.set_defaults(func=cmd_source_bundle)

    p = sub.add_parser("alpine-sources")
    p.add_argument("--packages", required=True)
    p.add_argument("--tag", required=True)
    p.add_argument("--output", required=True)
    p.set_defaults(func=cmd_alpine_sources)

    p = sub.add_parser("promote-manifests")
    p.add_argument("--qa-dir", required=True)
    p.add_argument("--qa-version", required=True)
    p.add_argument("--stable-version", required=True)
    p.add_argument("--issued-at", type=int, required=True)
    p.add_argument("--base-url", required=True)
    p.add_argument("--qa-public-key", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--private-key")
    p.add_argument("--private-key-env")
    p.set_defaults(func=cmd_promote_manifests)

    p = sub.add_parser("build-channel-index")
    p.add_argument("--release-dir", required=True)
    p.add_argument("--channel", required=True, choices=("qa", "stable"))
    p.add_argument("--version", required=True)
    p.add_argument("--tag", required=True)
    p.add_argument("--public-key", required=True)
    p.add_argument("--private-key")
    p.add_argument("--private-key-env")
    p.set_defaults(func=cmd_build_index)

    p = sub.add_parser("verify-channel-index")
    p.add_argument("--index", required=True)
    p.add_argument("--channel", required=True, choices=("qa", "stable"))
    p.add_argument("--version", required=True)
    p.add_argument("--tag", required=True)
    p.add_argument("--public-key", required=True)
    p.add_argument("--release-dir")
    p.set_defaults(func=cmd_verify_index)

    p = sub.add_parser("build-inventory-from-manifests")
    p.add_argument("--release-dir", required=True)
    p.add_argument("--channel", required=True, choices=("qa", "stable"))
    p.add_argument("--version", required=True)
    p.add_argument("--public-key", required=True)
    p.set_defaults(func=cmd_build_inventory_from_manifests)

    p = sub.add_parser("enrich-alpine")
    p.add_argument("--source-manifest", required=True)
    p.add_argument("--packages", required=True)
    p.add_argument("--tag", required=True)
    p.set_defaults(func=cmd_enrich_alpine)

    p = sub.add_parser("config-get")
    p.add_argument("path")
    p.add_argument("--json", action="store_true")
    p.add_argument("--default", help="value to print when the path is absent")
    p.set_defaults(func=cmd_config_get)

    p = sub.add_parser("build-plan")
    p.add_argument("--channel", required=True, choices=("qa", "stable"))
    p.add_argument("--version", required=True)
    p.set_defaults(func=cmd_build_plan)

    p = sub.add_parser("public-fingerprint")
    p.add_argument("--public-key", required=True)
    p.set_defaults(func=cmd_public_fingerprint)

    p = sub.add_parser("private-public")
    p.add_argument("--private-key")
    p.add_argument("--private-key-env")
    p.set_defaults(func=cmd_private_public)

    p = sub.add_parser("keygen")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_keygen)

    p = sub.add_parser("check-key")
    p.add_argument("--channel", required=True, choices=("qa", "stable"))
    p.add_argument("--private-key")
    p.add_argument("--private-key-env")
    p.set_defaults(func=cmd_check_key)

    p = sub.add_parser("render-notes")
    p.add_argument("--channel", required=True, choices=("qa", "stable"))
    p.add_argument("--version", required=True)
    p.add_argument("--compliance-dir")
    p.add_argument("--output", required=True)
    p.set_defaults(func=cmd_render_notes)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ReleaseError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
