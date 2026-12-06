# RootFS release operations

This runbook is the supported path for building, signing, verifying and
publishing a release. It assumes the GitHub settings in
[`GITHUB-SETTINGS.md`](GITHUB-SETTINGS.md) and keys in
[`KEY-CEREMONY.md`](KEY-CEREMONY.md) are in place.

## 1. Version and channel rules

| Channel | Version | Tag | GitHub release | Key / environment |
| --- | --- | --- | --- | --- |
| QA | `rYYYY.MM.DD.N` | `qa-rootfs-rYYYY.MM.DD.N` | Pre-release | `ROOTFS_QA_ED25519_PRIVATE_KEY_B64`, `rootfs-qa` |
| Stable | `rYYYY.MM.DD` | `rootfs-rYYYY.MM.DD` | Release | `ROOTFS_STABLE_ED25519_PRIVATE_KEY_B64`, `rootfs-production` |

A version and its tag are immutable. A withdrawn or failed version is never
reused; create the next suffix instead. Published releases are never overwritten
or re-uploaded.

## 2. Update the image pins

All upstream inputs are in [`../config/distributions.json`](../config/distributions.json):

- `upstream.base.<arch>.url` and `sha256` — immutable base archive.
- `upstream.apt.snapshotBase` and suites — Debian dated snapshots; Ubuntu archive/ports/security endpoints with every signed `InRelease` pinned by suite because `snapshot.ubuntu.com` is not operationally reliable.
- `upstream.apt.releaseSha256` — Kali `kali-rolling` `InRelease` SHA-256 pin.
- `upstream.apk.repositories`, `aportsTag`, `aportsArchive`, and
  `distfilesBase` — Alpine package, build-recipe, local-patch, and external
  source pins. The aports archive is size/SHA-256 verified before use.
- `rootfsVersionTemplate` — identity embedded in the signed manifest.

A pin change is a reviewed pull request. Do not point at `latest`, `current`, a
moving branch or an unverified URL. `check-repo` validates the shape and hashes;
the build downloads and verifies the base before extraction.

## 3. Publish a QA prerelease

The QA channel is automatic after an explicit tag or an explicit dispatch.

### Tag path

```sh
git tag -a qa-rootfs-r2026.12.03.1 <reviewed-commit> -m "QA RootFS r2026.12.03.1"
git push origin qa-rootfs-r2026.12.03.1
```

`create-qa-draft.yml` then:

1. Checks out the tagged commit and validates the repository.
2. Builds the selected scope: `core` is Ubuntu/Debian/Kali, `all` is all four
   distributions, and a single name builds one distribution; each has arm64
   and amd64 images on native ARM64/AMD64 runners. Alpine is included only
   when the reviewed licence audit passes.
3. Generates package inventory, notices, SBOM, source mapping and compliance
   summaries from the exact archive bytes.
4. Signs one schema-v1 manifest per selected distro with the QA key in `rootfs-qa`.
5. Creates a draft, verifies it, publishes it as a Pre-release, then downloads
   the published assets again and verifies signature, size and SHA-256.

### Manual path

Run **QA RootFS prerelease** with:

- `release_version`: an unused QA version (`rYYYY.MM.DD.N`)
- `source_commit`: the reviewed commit (defaults to the workflow ref)
- `distribution`: `ubuntu`, `debian`, `alpine`, `kali`, `core` (Ubuntu/Debian/Kali), or `all`
- `min_app_version_code`: the minimum compatible NimoteCode APK versionCode for these images
- `confirm`: `BUILD_QA`

The workflow refuses an existing release or a tag that points at another commit.

## 4. Promote QA to Stable

Stable **never rebuilds images**. It promotes the exact archive bytes from an
accepted QA prerelease.

1. Run **Promote a QA release to Stable** with:
   - `qa_version`: the accepted QA version (for example `r2026.12.03.1`);
   - `stable_version`: the new stable version (for example `r2026.12.03`);
   - `distribution`: exactly the scope of the accepted QA release;
   - `verify_only`: `true`, with `confirm=VERIFY_STABLE`. Only with separate
     publication authorization use `verify_only=false` and `confirm=PROMOTE_STABLE`.
2. The job enters `rootfs-production`, verifies the stable key against the
   committed public key, downloads the QA release and verifies its QA signatures,
   channel index, archive hashes and compliance.
3. It copies the exact QA archives, legal materials and source bundles. It
   re-signs the distro manifests with the Stable key, points the archive URLs
   at the Stable tag, and records the QA version in the copied compliance
   summaries. It checks the SHA-256 of each archive against the QA copy.
4. It requires every compliance summary to be `pass` and verifies the complete
   Stable bundle. Verify-only stops here without creating a tag or release.
5. After explicit publication authorization, it creates a Stable draft at the
   QA tag commit, publishes it, and re-downloads the published bytes through
   the client discovery path.

If the QA release is missing an index, has `review` compliance or has incomplete
source evidence, no Stable draft is created. Review the [device acceptance evidence](ARM64-ACCEPTANCE.md)
for the exact scope and the `stable-archive-comparison` artifact before authorizing
publication. Expect identical QA and Stable hashes for 2 archive pairs per distro
(8 for `all`). Do not reuse a prior QA pass as evidence for a newer APK or tag.

## 5. What each job verifies

`scripts/rootfs_release` is the single source of truth:

- `check-repo` — configuration, key fingerprints, 4×2 inventory, committed
  manifests, URL allowlist and private-key scan.
- `inspect-archive` — archive safety, required executables, ELF machine,
  `/etc/os-release`, package count, size and SHA-256.
- `compliance` — notices, package inventory, CycloneDX SBOM, source manifest and
  per-image blockers from the real package database and shipped licence files.
- `build-manifests` — exact schema-v1 payloads consumed by the Android client.
- `verify-release` — all required files, `SHA256SUMS`, per-distro signatures, both
  architectures, inventory consistency and compliance status.
- `verify-remote` — the real GitHub discovery path, flat
  `manifest-<distro>.json` assets, downloaded archive size/SHA-256 and
  compliance asset presence.

The Android protocol is not changed by this repository. See
[`NIMOTECODE-INTEGRATION.md`](NIMOTECODE-INTEGRATION.md).

## 6. Add a new distribution

1. Add a distribution entry to `config/distributions.json` with name, version,
   version pattern, archive stem, package manager, shell, init script,
   rootfs-version template and pinned upstream bases.
2. Add `scripts/build/prepare-<distro>.sh` using an existing prepare script as
   the template. It must write package and source evidence.
3. Add the archive name to `REQUIRED` in `scripts/rootfs_release/archive.py` if
   the package manager is new.
4. Extend the Android client registry only in a separate, reviewed client
   change. This repository must not silently change the client protocol.
5. Add the distribution to the unit tests and run a QA release before any stable
   promotion.

The matrix and manifest contents come from config. Public workflow scopes
are explicit allowlists and must not be widened without compliance review.

## 7. Local dry checks before dispatch

```sh
python3 -m pip install cryptography PyYAML
bash scripts/verify-local.sh
python3 -m scripts.rootfs_release build-plan --channel qa --version r2026.12.03.1
```

For build-only CI, dispatch **Build RootFS candidate matrix** with a single
`distribution` (including `alpine`) or `all`. A `ci-rootfs-<distro>-r…` tag
also selects only that distro. This does not create a Release.

The local equivalent for one ABI uses the pinned PRoot 5.5 release. Production
ARM64 builds run on native ARM64 runners; `qemu-aarch64-static` is only a
fallback for local investigation. Repeat for the other ABI as needed:

```sh
bash scripts/build/build-rootfs.sh --distro debian --arch amd64 --version 13 \
  --release-version r2026.12.03.1 --output ./out/archive --work ./work/debian-amd64
python3 -m scripts.rootfs_release compliance --distro debian --arch amd64 \
  --archive ./out/archive/debian-minimal-amd64.tgz \
  --release-version r2026.12.03.1 --output-dir ./out/evidence
```

## 8. Evidence retained with each release

- two archives and one signed manifest per selected distro;
- `SHA256SUMS`, `inventory.json`, release notes;
- per-image `THIRD_PARTY_NOTICES-<distro>-<arch>.txt`;
- per-image `packages-<distro>-<arch>.json`;
- per-image `source-manifest-<distro>-<arch>.json`;
- per-image `sbom-<distro>-<arch>.cdx.json`;
- per-image `compliance-<distro>-<arch>.json`;
- `SOURCE-BUNDLE-<distro>.tar.gz` and `source-delivery-<distro>.json`;
- the channel public key, `LICENSE`, `NOTICE` and `COMPLIANCE.md`.

## 9. Ubuntu identity disclosure

The Ubuntu base pin is `ubuntu-base-24.04.3`, while the installed package set
may make `/etc/os-release` report a newer 24.04 patch (for example 24.04.4).
The manifest uses the supported family `24.04`; the generated release notes
include the configured disclosure. Do not describe the image as an untouched
24.04.3 tree if the observed `/etc/os-release` says otherwise.

## 10. Things this automation cannot do

It cannot invent a missing stable key, a real ARM64 device result,
licence text that is not shipped upstream, or a corresponding-source bundle
that does not exist. Those remain explicit blockers. It also cannot make a
moving distribution archive immutable; changing a pin requires a reviewed
config change.
