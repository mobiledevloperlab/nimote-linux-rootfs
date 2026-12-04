# Nimote Linux RootFS

Release repository for NimoteCode Local Linux root filesystems.

| Distribution | Version | Architectures | Client state |
| --- | --- | --- | --- |
| Ubuntu | 24.04 LTS | `arm64`, `amd64` | QA / experimental |
| Debian | 13 | `arm64`, `amd64` | QA / experimental |
| Alpine Linux | 3.22 | `arm64`, `amd64` | QA / experimental |
| Kali Linux | rolling (pinned `kali-rolling` InRelease) | `arm64`, `amd64` | QA / experimental |

Large rootfs archives are immutable GitHub Release assets, never Git files. The
repository stores release metadata, signed channel indexes, public keys,
compliance evidence, build pins and verification automation. Private keys never enter Git, workflow
artifacts or command-line arguments.

## Current status

**QA prerelease `qa-rootfs-r2026.12.02.1` is public and downloadable.** It is a
legacy candidate: the four manifests verify with the QA key and the eight
archives match their recorded SHA-256 values, but Debian, Alpine and Kali do not
yet have release-specific notices/source delivery. It must not be treated as
the stable channel.

**No stable release exists and the stable key is not provisioned.** The current
NimoteCode build pins the QA key and channel `qa`; a production client build must
pin the stable key and channel `stable` after the key ceremony. The Stable
workflow promotes the exact QA archive bytes, but fails closed until the stable
key, GitHub settings and compliance evidence are in place.

Current blockers are tracked in [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) and
[`docs/RELEASE-OPERATIONS.md`](docs/RELEASE-OPERATIONS.md):

1. Stable public/private key ceremony and fingerprint verification.
2. Debian, Alpine and Kali licence notices and verified corresponding-source
   delivery for the exact release bytes.
3. ARM64 real-device acceptance evidence for install/start/SSH/update/rollback.
4. GitHub immutable releases, branch/tag protection and maintainer authorization.
5. Owner authorization for the first stable upload.

## Release channels

- **QA** — tags `qa-rootfs-rYYYY.MM.DD.N`, GitHub Pre-release, QA key.
  `create-qa-draft.yml` builds all four distributions, signs the manifests,
  verifies the draft and publishes the prerelease automatically.
- **Stable** — tags `rootfs-rYYYY.MM.DD`, GitHub Release, stable key.
  `release-stable.yml` promotes the exact archive bytes from an accepted QA
  release, re-signs only the manifests/index, requires the compliance gate, and
  publishes under the `rootfs-production` maintainer authorization.

QA and stable keys, manifests and environments are isolated. A manifest signed
for one channel must fail verification in the other.

## Repository layout

```text
.github/workflows/       CI, QA, stable, post-release verification, withdrawal
config/                  distribution pins and channel policy
docs/                    runbooks, compliance, integration and key ceremony
inventory/               historical audited asset facts (schema v1)
keys/                    public keys only; private keys stay offline
manifests/               signed release manifests per channel/version/distro
scripts/build/           immutable-base RootFS build and prepare scripts
scripts/rootfs_release/  signing, verification, compliance, SBOM, post-check
tests/                   unit tests for the release tooling
```

## Local verification

```sh
python3 -m pip install cryptography PyYAML
bash scripts/verify-local.sh
```

Verify an existing signed manifest against local archives:

```sh
python3 scripts/verify_signed_manifest.py \
  --manifest manifests/qa/r2026.12.02.1/ubuntu/manifest.json \
  --public-key keys/qa-ed25519-public.b64 \
  --assets staging/qa-rootfs-r2026.12.02.1
```

Verify the public QA release through the same discovery path used by the app:

```sh
GH_TOKEN=... python3 -m scripts.rootfs_release verify-remote \
  --repository mobiledevloperlab/nimote-linux-rootfs \
  --channel qa --public-key keys/qa-ed25519-public.b64 \
  --no-archives
```

## Documentation

- [`SETUP.md`](SETUP.md) — one-time GitHub settings, secrets and key commands.
- [`docs/NEXT-QA-RELEASE.md`](docs/NEXT-QA-RELEASE.md) — next QA release and
  real-device acceptance checklist.
- [`docs/RELEASE-OPERATIONS.md`](docs/RELEASE-OPERATIONS.md) — build, sign,
  publish, update and add-distribution runbook.
- [`docs/GITHUB-SETTINGS.md`](docs/GITHUB-SETTINGS.md) — required GitHub
  settings, environment and secret templates.
- [`docs/KEY-CEREMONY.md`](docs/KEY-CEREMONY.md) — key generation, backup,
  fingerprint verification, rotation and revocation.
- [`docs/FAILURE-AND-ROLLBACK.md`](docs/FAILURE-AND-ROLLBACK.md) — failed
  release, withdrawal and emergency rollback.
- [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) — generated evidence and blockers.
- [`docs/NIMOTECODE-INTEGRATION.md`](docs/NIMOTECODE-INTEGRATION.md) — actual
  client discovery and verification protocol.
- [`docs/RELEASE-POLICY.md`](docs/RELEASE-POLICY.md) — immutable release gates.

Repository-authored code and documentation are Apache-2.0. Distribution images
and packages retain their upstream licences; see the release-specific notices,
SBOM and source manifests.
