#!/usr/bin/env python3
"""Unit tests for the RootFS release tooling."""

from __future__ import annotations

import base64
import gzip
import io
import json
import os
import shutil
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from scripts.rootfs_release.archive import inspect_archive
from scripts.rootfs_release.common import (
    ROOT,
    ReleaseError,
    archive_name,
    canonical,
    load_configs,
    load_json,
    sha256_file,
)
from scripts.rootfs_release.compliance import generate as generate_compliance
from scripts.rootfs_release.index import build_index, verify_index
from scripts.rootfs_release.inventory import build_inventory, build_inventory_from_payloads
from scripts.rootfs_release.promote import promote_manifests, retag_compliance_summaries
from scripts.rootfs_release.manifest import (
    build_manifests,
    envelope_for,
    load_public_key_bytes,
    private_key_public_b64,
    raw_public_bytes,
    verify_envelope,
    verify_manifest_file,
)
from scripts.rootfs_release.remote import select_release
from scripts.rootfs_release.sources import (
    alpine_apkbuild_sources,
    bundle as build_source_bundle,
    collect_entries,
    parse_apkbuild,
)
from scripts.rootfs_release.verify import verify_release
from scripts.rootfs_release.common import write_sha256sums


def elf_bytes(machine: int) -> bytes:
    header = bytearray(64)
    header[0:6] = b"\x7fELF\x02\x01"
    header[18:20] = machine.to_bytes(2, "little")
    return bytes(header)


def make_tar(path: Path, files: dict[str, bytes]) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for name, data in sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = 0
            archive.addfile(info, io.BytesIO(data))


def fake_apt_archive(path: Path, distro: str = "debian",
                     architecture: str = "arm64") -> None:
    machine = 183 if architecture == "arm64" else 62
    files = {
        "etc/os-release": (b'ID=debian\nVERSION_ID="13"\n'
                           b'PRETTY_NAME="Debian GNU/Linux 13"\n'),
        "bin/sh": elf_bytes(machine),
        "bin/bash": elf_bytes(machine),
        "usr/bin/env": b"",
        "usr/bin/git": b"",
        "usr/sbin/sshd": b"",
        "usr/bin/ssh": b"",
        "usr/bin/ssh-keygen": b"",
        "usr/bin/apt": b"",
        "usr/bin/dpkg": b"",
        "etc/ssl/certs/ca-certificates.crt": b"ca",
        "var/lib/dpkg/status": (b"Package: bash\nVersion: 5.2-1\n"
                                b"Architecture: arm64\nSource: bash\n\n"),
        "usr/share/nimote/packages.tsv": (
            b"bash\t5.2-1\tarm64\tbash\t5.2-1\n"
            b"libc6\t2.36-1\tarm64\tglibc\t2.36-1\n"),
        "usr/share/nimote/sources.tsv": (
            b"bash\t5.2-1\thttps://example.org/bash_5.2-1.dsc\t"
            b"bash_5.2-1.dsc\t100\tSHA256:" + b"a" * 64 + b"\n"
            b"glibc\t2.36-1\thttps://example.org/glibc_2.36-1.dsc\t"
            b"glibc_2.36-1.dsc\t100\tSHA256:" + b"b" * 64 + b"\n"),
        "usr/share/doc/bash/copyright": b"GPL-3.0-or-later\n",
        "usr/share/doc/libc6/copyright": b"LGPL-2.1-or-later\n",
        "usr/share/pad": b"x" * 8192,
    }
    make_tar(path, files)


class ConfigTests(unittest.TestCase):
    def test_config_and_tag_helpers(self) -> None:
        config = load_configs(ROOT)
        self.assertEqual(set(config["distributions"]),
                         {"ubuntu", "debian", "alpine", "kali"})
        self.assertEqual(config["channels"]["qa"]["githubEnvironment"],
                         "rootfs-qa")

    def test_archive_names_are_stable(self) -> None:
        config = load_configs(ROOT)
        self.assertEqual(archive_name(config, "debian", "arm64"),
                         "debian-minimal-arm64.tgz")


class ManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_configs(ROOT)
        self.private = Ed25519PrivateKey.generate()
        self.public = self.private.public_key()

    def test_canonical_and_envelope_round_trip(self) -> None:
        payload = {"schemaVersion": 1, "id": "ubuntu", "value": "x"}
        envelope = envelope_for(payload, self.private)
        self.assertEqual(verify_envelope(envelope, self.public), payload)
        self.assertEqual(canonical(payload), canonical(verify_envelope(envelope, self.public)))

    def test_tampered_payload_is_rejected(self) -> None:
        payload = {"schemaVersion": 1, "id": "ubuntu"}
        envelope = envelope_for(payload, self.private)
        envelope["payload"] = base64.b64encode(canonical(
            {"schemaVersion": 1, "id": "debian"})).decode()
        with self.assertRaises(Exception):
            verify_envelope(envelope, self.public)

    def test_public_key_base64_round_trip(self) -> None:
        encoded = private_key_public_b64(self.private)
        self.assertEqual(raw_public_bytes(load_public_key_bytes(encoded.encode())),
                         raw_public_bytes(self.public))


class ComplianceTests(unittest.TestCase):
    def test_generate_notices_sbom_and_sources(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            temp_path = Path(temp)
            archive = temp_path / "debian-minimal-arm64.tgz"
            fake_apt_archive(archive)
            output = temp_path / "evidence"
            summary = generate_compliance(
                archive, "debian", "arm64", "r2026.12.02.1",
                load_configs(ROOT), output)
            self.assertEqual(summary["counts"]["packages"], 2)
            self.assertEqual(summary["status"]["notices"], "generated")
            self.assertEqual(summary["status"]["sbom"], "generated")
            self.assertEqual(summary["status"]["sourceManifest"], "complete")
            self.assertTrue((output / "THIRD_PARTY_NOTICES-debian-arm64.txt").is_file())
            sbom = load_json(output / "sbom-debian-arm64.cdx.json")
            self.assertEqual(sbom["bomFormat"], "CycloneDX")
            self.assertEqual(len(sbom["components"]), 2)


class ArchiveTests(unittest.TestCase):
    def test_inspect_required_files_and_sizes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "debian-minimal-arm64.tgz"
            fake_apt_archive(archive)
            metadata = inspect_archive(archive, "debian", "arm64",
                                       load_configs(ROOT), "r2026.12.02.1")
            self.assertEqual(metadata["packageCount"], 2)
            self.assertGreater(metadata["extractedSize"], metadata["compressedSize"])
            self.assertEqual(metadata["osReleaseId"], "debian")


class ReleaseTests(unittest.TestCase):
    def test_full_release_verification(self) -> None:
        self._verify_scope(("ubuntu", "debian", "alpine", "kali"))

    def test_single_distribution_and_reject_out_of_scope_archive(self) -> None:
        self._verify_scope(("debian",))

    def test_core_distribution_scope(self) -> None:
        self._verify_scope(("ubuntu", "debian", "kali"))

    def _verify_scope(self, distros: tuple[str, ...]) -> None:
        config = load_configs(ROOT)
        config["distributions"] = {name: config["distributions"][name] for name in distros}
        # This test uses an ephemeral key, so it must not compare against the
        # committed production fingerprint.
        config["channels"]["qa"]["publicKeyFingerprintSha256"] = ""
        private = Ed25519PrivateKey.generate()
        version = "r2026.12.02.1"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archives = root / "archives"
            metadata_dir = archives / "metadata"
            evidence = root / "evidence"
            release = root / "release"
            for directory in (archives, metadata_dir, evidence, release):
                directory.mkdir(parents=True, exist_ok=True)
            for distro in distros:
                for architecture in ("arm64", "amd64"):
                    path = archives / archive_name(config, distro, architecture)
                    path.write_bytes(os.urandom(256))
                    from scripts.rootfs_release.common import sha256_file
                    metadata = {
                        "distro": distro,
                        "architecture": architecture,
                        "sha256": sha256_file(path),
                        "compressedSize": path.stat().st_size,
                        "extractedSize": 4096,
                        "rootfsVersion": config["distributions"][distro][
                            "rootfsVersionTemplate"].format(arch=architecture),
                        "packageCount": 1,
                    }
                    (metadata_dir / f"{distro}-{architecture}.json").write_text(
                        json.dumps(metadata))
                    (release / path.name).write_bytes(path.read_bytes())
            base_url = "https://github.com/example/repo/releases/download/qa-rootfs-r2026.12.02.1"
            payloads = build_manifests(config, "qa", version, 1, base_url,
                                       metadata_dir, archives, release, 70, private)
            build_inventory(release, metadata_dir, config, "qa", version)
            (release / "release-notes.md").write_text(
                f"# QA {version}\nRelease: qa-rootfs-{version}\n")
            for distro in distros:
                for architecture in ("arm64", "amd64"):
                    manifest = load_json(release / f"manifest-{distro}.json")
                    payload = verify_envelope(manifest, private.public_key())
                    sha = payload["architectures"][architecture]["sha256"]
                    summary = {
                        "schemaVersion": 1,
                        "distribution": distro,
                        "distributionVersion": config["distributions"][distro]["version"],
                        "architecture": architecture,
                        "releaseVersion": version,
                        "archive": {"sha256": sha},
                        "status": {
                            "notices": "generated",
                            "sbom": "generated",
                            "sourceManifest": "complete",
                            "sourceDelivery": "complete",
                            "licenseTexts": "complete",
                            "overall": "pass",
                        },
                        "blockers": [],
                    }
                    stem = f"{distro}-{architecture}"
                    (release / f"THIRD_PARTY_NOTICES-{stem}.txt").write_text("notices\n")
                    (release / f"packages-{stem}.json").write_text("{}")
                    (release / f"source-manifest-{stem}.json").write_text("{}")
                    (release / f"sbom-{stem}.cdx.json").write_text("{}")
                    (release / f"compliance-{stem}.json").write_text(json.dumps(summary))
            build_index(config, "qa", version, f"qa-rootfs-{version}", release,
                        payloads, private, prerelease=True)
            public_key_path = root / "public.b64"
            public_key_path.write_text(private_key_public_b64(private))
            (release / "qa-ed25519-public.b64").write_bytes(public_key_path.read_bytes())
            for name in ("LICENSE", "NOTICE", "COMPLIANCE.md"):
                (release / name).write_text("test legal evidence\n")
            if "alpine" in distros:
                (release / "alpine-license-audit.json").write_text(
                    json.dumps({"status": "pass"}))
                (release / "alpine-license-audit.md").write_text(
                    "# Alpine licence audit\n")
            if distros == ("debian",):
                bundle = release / "SOURCE-BUNDLE-debian.tar.gz"
                make_tar(bundle, {"source.txt": b"source fixture"})
                (release / "source-delivery-debian.json").write_text(json.dumps({"bundle": {
                    "filename": bundle.name, "sha256": sha256_file(bundle), "size": bundle.stat().st_size,
                }}))
            names = [path.name for path in release.iterdir() if path.is_file()]
            write_sha256sums(release, names)
            report = verify_release(release, config, "qa", version, public_key_path,
                                    repository="example/repo", require_compliance=True,
                                    require_channel_index=True,
                                    require_source_bundles=(distros == ("debian",)))
            self.assertEqual(report["distributions"], len(distros))
            if distros == ("debian",):
                self._verify_stable_promotion(root, release, config, private, version)
            notice = release / "NOTICE"
            notice.unlink()
            with self.assertRaisesRegex(ReleaseError, "missing required files: NOTICE"):
                verify_release(release, config, "qa", version, public_key_path,
                               repository="example/repo", require_compliance=True,
                               require_channel_index=True,
                               require_source_bundles=(distros == ("debian",)))
            notice.write_text("test legal evidence\n")
            if "alpine" not in distros:
                (release / "alpine-minimal-arm64.tgz").write_bytes(b"out of scope")
                with self.assertRaisesRegex(ReleaseError, "archive scope mismatch"):
                    verify_release(release, config, "qa", version, public_key_path,
                                   repository="example/repo", require_compliance=True)

    def _verify_stable_promotion(self, root, qa_dir, config, qa_key, qa_version):
        stable_dir = root / "stable"
        shutil.copytree(qa_dir, stable_dir, ignore=shutil.ignore_patterns(
            "manifest-*.json", "channel-index-qa.json", "qa-ed25519-public.b64", "SHA256SUMS"))
        stable_version = "r2026.12.02"
        stable_key = Ed25519PrivateKey.generate()
        config["channels"]["stable"]["publicKeyFingerprintSha256"] = ""
        public = stable_dir / "stable-ed25519-public.b64"
        public.write_text(private_key_public_b64(stable_key))
        payloads = promote_manifests(
            qa_dir, config, qa_version, stable_version, 2,
            f"https://github.com/example/repo/releases/download/rootfs-{stable_version}",
            qa_key.public_key(), stable_key, stable_dir)
        build_inventory_from_payloads(stable_dir, config, "stable", stable_version, payloads)
        (stable_dir / "release-notes.md").write_text(f"Release: rootfs-{stable_version}\n")
        names = [path.name for path in stable_dir.iterdir()]
        write_sha256sums(stable_dir, names)
        options = dict(repository="example/repo", require_compliance=True, require_source_bundles=True)
        with self.assertRaisesRegex(ReleaseError, "compliance releaseVersion mismatch"):
            verify_release(stable_dir, config, "stable", stable_version, public, **options)
        retag_compliance_summaries(stable_dir, ("debian",), qa_version, stable_version)
        write_sha256sums(stable_dir, names)
        verify_release(stable_dir, config, "stable", stable_version, public, **options)
        bundle = "SOURCE-BUNDLE-debian.tar.gz"
        self.assertEqual(sha256_file(qa_dir / bundle), sha256_file(stable_dir / bundle))
        for arch in ("arm64", "amd64"):
            name = archive_name(config, "debian", arch)
            self.assertEqual(sha256_file(qa_dir / name), sha256_file(stable_dir / name))
            summary = load_json(stable_dir / f"compliance-debian-{arch}.json")
            self.assertEqual(summary["qaReleaseVersion"], qa_version)
            self.assertEqual(summary["status"], load_json(qa_dir / f"compliance-debian-{arch}.json")["status"])


class PromotionTests(unittest.TestCase):
    def test_retag_compliance_changes_only_version_metadata(self) -> None:
        qa_version = "r2026.12.04.12"
        stable_version = "r2026.12.05"
        original = {
            "schemaVersion": 1,
            "distribution": "debian",
            "distributionVersion": "13",
            "architecture": "arm64",
            "releaseVersion": qa_version,
            "archive": {"sha256": "a" * 64, "compressedSize": 123},
            "counts": {"packages": 202},
            "status": {"overall": "pass", "sourceDelivery": "complete"},
            "blockers": [],
        }
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp)
            for architecture in ("arm64", "amd64"):
                path = directory / f"compliance-debian-{architecture}.json"
                path.write_text(json.dumps({**original, "architecture": architecture}))
            retag_compliance_summaries(directory, ("debian",), qa_version, stable_version)
            summary = load_json(directory / "compliance-debian-arm64.json")
            self.assertEqual(summary["releaseVersion"], stable_version)
            self.assertEqual(summary["qaReleaseVersion"], qa_version)
            for key in ("distribution", "distributionVersion", "architecture",
                        "archive", "counts", "status", "blockers", "schemaVersion"):
                self.assertEqual(summary[key], original[key])
            with self.assertRaisesRegex(ReleaseError, "expected the verified QA version"):
                retag_compliance_summaries(directory, ("debian",), qa_version, stable_version)

    def test_promote_preserves_archive_hashes_and_index(self) -> None:
        config = load_configs(ROOT)
        config["channels"]["stable"]["publicKeyFingerprintSha256"] = ""
        qa_key = Ed25519PrivateKey.generate()
        stable_key = Ed25519PrivateKey.generate()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            qa_dir = root / "qa"
            stable_dir = root / "stable"
            qa_dir.mkdir()
            stable_dir.mkdir()
            payloads = {}
            for distro in ("ubuntu", "debian", "alpine", "kali"):
                payload = {
                    "schemaVersion": 1,
                    "id": distro,
                    "name": config["distributions"][distro]["name"],
                    "version": config["distributions"][distro]["version"],
                    "releaseVersion": "r2026.12.02.1",
                    "minAppVersionCode": 70,
                    "issuedAt": 1,
                    "architectures": {},
                }
                for architecture in ("arm64", "amd64"):
                    name = archive_name(config, distro, architecture)
                    path = qa_dir / name
                    path.write_bytes(os.urandom(128))
                    from scripts.rootfs_release.common import sha256_file
                    payload["architectures"][architecture] = {
                        "archiveUrl": "https://github.com/example/repo/releases/download/"
                                      f"qa-rootfs-r2026.12.02.1/{name}",
                        "rootfsVersion": "test-1",
                        "sha256": sha256_file(path),
                        "compressedSize": path.stat().st_size,
                        "extractedSize": 4096,
                        "packageManager": config["distributions"][distro]["packageManager"],
                        "defaultShell": config["distributions"][distro]["defaultShell"],
                        "initScript": config["distributions"][distro]["initScript"],
                    }
                payloads[distro] = payload
                envelope = envelope_for(payload, qa_key)
                (qa_dir / f"manifest-{distro}.json").write_text(json.dumps(envelope))
            stable_payloads = promote_manifests(
                qa_dir, config, "r2026.12.02.1", "r2026.12.02", 2,
                "https://github.com/example/repo/releases/download/rootfs-r2026.12.02",
                qa_key.public_key(), stable_key, stable_dir,
            )
            for distro in stable_payloads:
                for architecture in ("arm64", "amd64"):
                    name = archive_name(config, distro, architecture)
                    (stable_dir / name).write_bytes((qa_dir / name).read_bytes())
                    self.assertEqual(
                        stable_payloads[distro]["architectures"][architecture]["sha256"],
                        payloads[distro]["architectures"][architecture]["sha256"])
            build_index(config, "stable", "r2026.12.02", "rootfs-r2026.12.02",
                        stable_dir, stable_payloads, stable_key, prerelease=False)
            verify_index(stable_dir / "channel-index-stable.json", config,
                         "stable", "r2026.12.02", "rootfs-r2026.12.02",
                         stable_key.public_key(), release_dir=stable_dir)


class RemoteSelectionTests(unittest.TestCase):
    def test_channel_and_asset_selection(self) -> None:
        config = load_configs(ROOT)
        base_assets = [
            {"name": "manifest-ubuntu.json"},
            {"name": "ubuntu-minimal-arm64.tgz"},
            {"name": "ubuntu-minimal-amd64.tgz"},
        ]
        stable = {"id": 1, "tag_name": "rootfs-r2026.12.02", "draft": False,
                  "prerelease": False, "published_at": "2026-12-02T00:00:00Z",
                  "assets": base_assets}
        qa = {"id": 2, "tag_name": "qa-rootfs-r2026.12.02.1", "draft": False,
              "prerelease": True, "published_at": "2026-12-02T01:00:00Z",
              "assets": base_assets}
        self.assertEqual(select_release([stable, qa], "stable", "ubuntu", config)["tag_name"],
                         stable["tag_name"])
        self.assertEqual(select_release([stable, qa], "qa", "ubuntu", config)["tag_name"],
                         qa["tag_name"])

    def test_missing_assets_and_drafts_are_ignored(self) -> None:
        config = load_configs(ROOT)
        draft = {"id": 1, "tag_name": "qa-rootfs-r2026.12.02.1", "draft": True,
                 "prerelease": True, "assets": []}
        no_archive = {"id": 2, "tag_name": "qa-rootfs-r2026.12.02.2", "draft": False,
                      "prerelease": True, "assets": [{"name": "manifest-ubuntu.json"}]}
        self.assertIsNone(select_release([draft, no_archive], "qa", "ubuntu", config))


class SourceBundleTests(unittest.TestCase):
    def test_mirrored_source_entries_are_deduplicated_by_verified_filename(self) -> None:
        digest = "a" * 64
        with tempfile.TemporaryDirectory() as temp:
            paths = []
            for index, host in enumerate(("archive.example", "ports.example")):
                path = Path(temp) / f"manifest-{index}.json"
                path.write_text(json.dumps({"packages": [{"sourceFiles": [{
                    "url": f"https://{host}/source.tar.xz",
                    "filename": "source.tar.xz",
                    "size": 123,
                    "sha256": digest,
                }]}]}))
                paths.append(path)
            entries = collect_entries(paths)
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["filename"], "source.tar.xz")

    def test_verified_existing_source_file_is_reused(self) -> None:
        data = b"pinned source bytes"
        digest = __import__("hashlib").sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            work = output / "source-files"
            work.mkdir()
            (work / "source.tar.xz").write_bytes(data)
            entries = [{
                "url": "https://example.org/source.tar.xz",
                "filename": "source.tar.xz",
                "size": len(data),
                "sha256": digest,
            }]
            with patch("scripts.rootfs_release.sources._request",
                       side_effect=AssertionError("existing source was downloaded again")):
                record = build_source_bundle(
                    entries, output, "SOURCE-BUNDLE-test", ("example.org",))
            self.assertEqual(record["entries"][0]["sha256"], digest)
            self.assertTrue((output / "SOURCE-BUNDLE-test.tar.gz").is_file())


class ApkbuildTests(unittest.TestCase):
    def test_pinned_aports_archive_covers_dynamic_and_local_sources(self) -> None:
        digest = "a" * 128
        local_digest = "b" * 128
        apkbuild = (
            "pkgname=example\npkgver=1.0\npkgrel=0\n"
            'source="$dynamic local.patch"\n'
            f'sha512sums="{digest}  example-1.0.tar.gz\n'
            f'    {local_digest}  local.patch"\n'
        ).encode()
        with tempfile.TemporaryDirectory() as temp:
            archive_path = Path(temp) / "aports.tar.gz"
            make_tar(archive_path, {
                "aports-test/main/example/APKBUILD": apkbuild,
                "aports-test/main/example/local.patch": b"patch",
            })
            data = archive_path.read_bytes()
            archive = {
                "url": "https://example.org/aports.tar.gz",
                "sha256": __import__("hashlib").sha256(data).hexdigest(),
                "size": len(data),
                "root": "aports-test",
            }
            packages = [{"sourcePackage": "example", "sourceVersion": "1.0-r0"}]
            with patch("scripts.rootfs_release.sources._request", return_value=data):
                entries = alpine_apkbuild_sources(
                    packages, archive, "https://distfiles.example/v1")
                packages[0]["sourceVersion"] = "1.0-r1"
                self.assertEqual(alpine_apkbuild_sources(
                    packages, archive, "https://distfiles.example/v1"), [])
        self.assertEqual([entry["filename"] for entry in entries],
                         ["aports.tar.gz", "example-1.0.tar.gz"])
        self.assertEqual(entries[1]["sha512"], digest)

    def test_simple_apkbuild_parser(self) -> None:
        text = (
            "pkgname=busybox\n"
            "pkgver=1.37.0\n"
            "pkgrel=20\n"
            'source="https://busybox.net/downloads/busybox-$pkgver.tar.bz2\n'
            '    0001-fix.patch"\n'
            'sha512sums="' + "a" * 128 + '  busybox-$pkgver.tar.bz2\n'
            '    ' + "b" * 128 + '  0001-fix.patch"\n'
        )
        entries = parse_apkbuild(text, "main", "busybox", "v3.22.8")
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["filename"], "busybox-1.37.0.tar.bz2")
        self.assertTrue(entries[1]["url"].endswith("/main/busybox/0001-fix.patch"))


class UpstreamPinTests(unittest.TestCase):
    def test_distribution_inputs_are_durable_and_pinned(self) -> None:
        config = load_configs(ROOT)
        ubuntu = config["distributions"]["ubuntu"]["upstream"]["apt"]
        self.assertTrue(ubuntu["snapshotBase"].startswith(
            "https://snapshot.ubuntu.com/ubuntu/20261202T000000Z"))
        self.assertEqual(ubuntu["securitySnapshotBase"], ubuntu["snapshotBase"])
        self.assertNotIn("snapshotBaseByArch", ubuntu)
        self.assertEqual(set(ubuntu["releaseSha256BySuite"]),
                         {"noble", "noble-updates", "noble-security"})

        for architecture in ("arm64", "amd64"):
            base = config["distributions"]["debian"]["upstream"]["base"][architecture]
            self.assertIn("/trixie/oci/blobs/rootfs.tar.gz", base["url"])
            self.assertRegex(base["url"], r"/[0-9a-f]{40}/")
            self.assertRegex(base["sha256"], r"^[0-9a-f]{64}$")
            kali = config["distributions"]["kali"]["upstream"]["base"][architecture]
            self.assertEqual(kali["ociImage"], "kalilinux/kali-rolling")
            self.assertRegex(kali["ociDigest"], r"^sha256:[0-9a-f]{64}$")
            self.assertEqual(kali["ociPlatform"], f"linux/{architecture}")

    def test_alpine_review_uses_pinned_license_texts(self) -> None:
        review = load_json(ROOT / "config/alpine-license-review.json")
        self.assertEqual(review["distribution"], "alpine")
        self.assertEqual(review["aportsTag"], "v3.22.8")
        self.assertTrue(review["origins"])

        sources = load_json(ROOT / "licenses" / "SOURCES.json")
        source_by_license = {item["license"]: item for item in sources["texts"]}
        for item in sources["texts"]:
            path = ROOT / "licenses" / "spdx" / f"{item['license']}.txt"
            self.assertEqual(sha256_file(path), item["sha256"])
            self.assertEqual(path.stat().st_size, item["size"])

        for origin, entry in review["origins"].items():
            self.assertEqual(entry["status"], "approved", origin)
            self.assertTrue(entry["declaredLicenses"], origin)
            self.assertTrue(entry["notes"], origin)
            self.assertTrue(
                entry["canonicalTexts"] or entry["sourceTexts"],
                f"{origin}: no licence material",
            )
            for text in entry["canonicalTexts"]:
                self.assertIn(text["license"], source_by_license, origin)
                path = ROOT / text["path"]
                self.assertTrue(path.is_file(), f"{origin}: {path}")
                self.assertEqual(
                    sha256_file(path),
                    source_by_license[text["license"]]["sha256"],
                    origin,
                )
            for text in entry["sourceTexts"]:
                self.assertTrue(text["artifact"], origin)
                self.assertTrue(text["member"], origin)
                self.assertRegex(text["sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
