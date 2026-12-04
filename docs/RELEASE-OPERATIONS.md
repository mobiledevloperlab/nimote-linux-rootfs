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
2. Builds eight images (`4 distributions × arm64/amd64`) from the pinned bases.
3. Generates package inventory, notices, SBOM, source mapping and compliance
   summaries from the exact archive bytes.
4. Signs four schema-v1 manifests with the QA key in `rootfs-qa`.
5. Creates a draft, verifies it, publishes it as a Pre-release, then downloads
   the published assets again and verifies signature, size and SHA-256.

### Manual path

Run **QA RootFS prerelease** with:

- `release_version`: e.g. `r2026.12.03.1`
- `source_commit`: the reviewed commit
- `min_app_version_code`: normally `70`
- `confirm`: `BUILD_QA`

The workflow refuses an existing release or a tag that points at another commit.

## 4. Promote QA to Stable

Stable **never rebuilds images**. It promotes the exact archive bytes from an
accepted QA prerelease.

1. Run **Promote a QA release to Stable** with:
   - `qa_version`: the accepted QA version (for example `r2026.12.03.1`);
   - `stable_version`: the new stable version (for example `r2026.12.03`);
   - `confirm`: `PROMOTE_STABLE`.
2. The job enters `rootfs-production`, verifies the stable key against the
   committed public key, downloads the QA release and verifies its QA signatures,
   channel index, archive hashes and compliance.
3. It copies the QA archives and evidence, re-signs only the manifests and
   channel index with the stable key, and points the archive URLs at the stable
   tag. The archive bytes are unchanged.
4. It generates corresponding-source bundles from the QA evidence, requires every
   compliance summary to be `pass`, and verifies the complete stable bundle.
5. It creates a stable draft at the QA tag commit, verifies it, publishes it, and
   re-downloads the published bytes through the client discovery path.

If the QA release is missing an index, has `review` compliance or has incomplete
source evidence, no stable draft is created. The `confirm` input is the manual
maintainer authorization; no second-person review is required.

## 5. What each job verifies

`scripts/rootfs_release` is the single source of truth:

- `check-repo` — configuration, key fingerprints, 4×2 inventory, committed
  manifests, URL allowlist and private-key scan.
- `inspect-archive` — archive safety, required executables, ELF machine,
  `/etc/os-release`, package count, size and SHA-256.
- `compliance` — notices, package inventory, CycloneDX SBOM, source manifest and
  per-image blockers from the real package database and shipped licence files.
- `build-manifests` — exact schema-v1 payloads consumed by the Android client.
- `verify-release` — all required files, `SHA256SUMS`, four signatures, both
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

The build matrix and release manifests are generated from the config, so no
workflow edit is needed for another apt/apk distribution with the same shape.

## 7. Local dry checks before dispatch

```sh
python3 -m pip install cryptography
bash scripts/verify-local.sh
python3 -m scripts.rootfs_release build-plan --channel qa --version r2026.12.03.1
```

The build itself requires PRoot 5.4 and `qemu-aarch64-static` for ARM64.
GitHub's `ubuntu-latest` runner installs QEMU and builds PRoot 5.4 in the
workflow; the older distro PRoot 5.1 package has a `statx` path-translation bug
that breaks `ucf`/`openssh-server` configuration. For a local all-distribution
build and optional signed bundle verification:

```sh
bash scripts/build/build-all.sh \
  --release-version r2026.12.03.1 \
  --output /tmp/rootfs-build --work /tmp/rootfs-work
```

## 8. Evidence retained with each release

- eight archives and four signed manifests;
- `SHA256SUMS`, `inventory.json`, release notes;
- per-image `THIRD_PARTY_NOTICES-<distro>-<arch>.txt`;
- per-image `packages-<distro>-<arch>.json`;
- per-image `source-manifest-<distro>-<arch>.json`;
- per-image `sbom-<distro>-<arch>.cdx.json`;
- per-image `compliance-<distro>-<arch>.json`;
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
