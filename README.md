# Nimote Linux RootFS

Signed Linux root filesystems for NimoteCode Local Linux on Android. GitHub Actions builds Ubuntu, Debian, Alpine and Kali for ARM64 (`arm64-v8a`) and AMD64 (`x86_64`). Release assets use the architecture names `arm64` and `amd64`.

## Official downloads

**[Download Stable `r2026.12.12`](https://github.com/mobiledevloperlab/nimote-linux-rootfs/releases/tag/rootfs-r2026.12.12)** · [Latest Stable](https://github.com/mobiledevloperlab/nimote-linux-rootfs/releases/latest) · [All releases, including QA](https://github.com/mobiledevloperlab/nimote-linux-rootfs/releases)

The combined Stable release contains all eight archives. Each distribution has an Ed25519-signed manifest with the size and SHA-256 of each archive. A download-mode client verifies against its pinned public key before trusting the manifest, then checks archive size and SHA-256 before extraction.

## NimoteCode compatibility

This matrix reports **client runtime acceptance**, not just image availability. A pass covers installation, startup, SSH login, PTY, and reconnection, including after restarting the app.

| Distribution | ARM64 Stable image | ARM64 Android runtime | AMD64 Stable image | AMD64 Android runtime |
| --- | --- | --- | --- | --- |
| Ubuntu 24.04 LTS | Published | **PASS** · physical device | Published | **BLOCKED** · guest bootstrap failed |
| Debian 13 | Published | **PASS** · physical device | Published | **BLOCKED** · Stable runtime not verified; historical QA passed |
| Alpine 3.22 | Published | **PASS** · physical device | Published | **BLOCKED** · guest bootstrap failed |
| Kali rolling | Published | **PASS** · physical device | Published | **BLOCKED** · Stable runtime not verified |

See [device evidence and test scope](docs/ARM64-ACCEPTANCE.md). The ARM64 passes used an isolated Stable download-mode test APK. They do not claim Flutter terminal UI or public APK acceptance. The earlier Debian AMD64 pass applied to a different QA APK and release.

## Release and compliance

- **QA** prereleases validate a specific build and scope with a separate QA signing key. Stable clients do not follow QA prereleases or trust QA keys.
- **Stable** uses a separate Ed25519 key and production approval. Promotion reuses the verified QA archive bytes rather than rebuilding them.
- Every release includes `SHA256SUMS`, CycloneDX SBOMs, package inventories, license notices, source manifests, and corresponding source bundles. Alpine also includes its reviewed per-package license audit. See [compliance](docs/COMPLIANCE.md) and the [release policy](docs/RELEASE-POLICY.md).

## Verify, build and contribute

From a checkout with Python 3 and the verification dependencies installed:

```sh
python3 -m pip install cryptography PyYAML
bash scripts/verify-local.sh
python3 -m scripts.rootfs_release --distros ubuntu,debian,alpine,kali verify-remote \
  --repository mobiledevloperlab/nimote-linux-rootfs \
  --channel stable --version r2026.12.12 \
  --public-key keys/stable-ed25519-public.b64 \
  --require-compliance-assets --require-source-bundles
```

Follow the [release operations guide](docs/RELEASE-OPERATIONS.md) for local and CI builds, or [maintainer setup](SETUP.md) for repository configuration. Submit build and documentation changes via PR with test results; do not commit RootFS archives or private keys. See [client integration](docs/NIMOTECODE-INTEGRATION.md), [key management](keys/README.md), and [security reporting](SECURITY.md).

Repository code and documentation are Apache-2.0. Distribution packages retain their upstream licenses; use the notices and source bundle for the exact image you download.
