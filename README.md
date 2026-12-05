# Nimote Linux RootFS

Root filesystem releases for NimoteCode Local Linux. Git stores build code,
configuration, public keys and verification/compliance records. GitHub Release
assets deliver the RootFS archives and corresponding source bundles; temporary
Actions artifacts are not releases.

| Distribution | ABIs | Release status |
| --- | --- | --- |
| Ubuntu 24.04 LTS | `arm64`, `amd64` | [Combined Stable `r2026.12.12`](https://github.com/mobiledevloperlab/nimote-linux-rootfs/releases/tag/rootfs-r2026.12.12); snapshot-pinned, with ARM64 built on a native runner. |
| Debian 13 | `arm64`, `amd64` | [Combined Stable `r2026.12.12`](https://github.com/mobiledevloperlab/nimote-linux-rootfs/releases/tag/rootfs-r2026.12.12); accepted on an ARM64 device and x86_64 emulator. |
| Alpine Linux 3.22 | `arm64`, `amd64` | [Combined Stable `r2026.12.12`](https://github.com/mobiledevloperlab/nimote-linux-rootfs/releases/tag/rootfs-r2026.12.12); includes the required per-package licence/copyright audit. |
| Kali rolling | `arm64`, `amd64` | [Combined Stable `r2026.12.12`](https://github.com/mobiledevloperlab/nimote-linux-rootfs/releases/tag/rootfs-r2026.12.12); built from a pinned OCI image digest. |

The latest Stable release contains all four distributions and both supported ABIs.
Stable releases are signed with the public key in
[`keys/stable-ed25519-public.b64`](keys/stable-ed25519-public.b64). The historical
`qa-rootfs-r2026.12.02.1` tag, signed manifests, inventory and legacy QA key are
retained for verification and must not be reused or promoted.

## Build and release scope

- **Build only:** run `rootfs-build.yml` for one distro or the full matrix.
  Both architectures and the corresponding-source bundle are produced for
  every distribution. Alpine additionally requires the reviewed licence audit.
- **QA:** use `create-qa-draft.yml` with `distribution=ubuntu`, `debian`,
  `alpine` or `kali` for a single distro, `core` for Ubuntu/Debian/Kali, or
  `all` for all four. All selected images must pass compliance. Use a distinct,
  unused QA version for each independent release.
- **Stable:** use `release-stable.yml` with the exact accepted QA scope. Start
  with verify-only; the workflow must not rebuild either archive. Publishing
  requires separate authorization. Use an unused Stable version (one tag per
  date under the existing protocol).

Each published distro has `<distro>-minimal-{arm64,amd64}.tgz`, a signed
`manifest-<distro>.json`, per-ABI notices/SBOM/package and source records, a
corresponding source bundle, and checksums covering the Release assets. Alpine
releases also carry the reviewed per-package licence audit JSON and Markdown.
All ARM64 images are built on native ARM runners; QEMU is no longer used for
release builds.

## Verify locally

```sh
python3 -m pip install cryptography PyYAML
bash scripts/verify-local.sh
python3 -m scripts.rootfs_release --distros debian verify-remote \
  --repository mobiledevloperlab/nimote-linux-rootfs \
  --channel qa --version r2026.12.04.12 \
  --public-key keys/qa-ed25519-public.b64 \
  --require-compliance-assets --require-channel-index --require-source-bundles
```

For historical offline signature checks, use the public key in
[`keys/qa-ed25519-public-legacy.b64`](keys/qa-ed25519-public-legacy.b64).

## Maintainer documentation

- [Setup](SETUP.md) and [release operations](docs/RELEASE-OPERATIONS.md)
- [Release policy](docs/RELEASE-POLICY.md) and [compliance](docs/COMPLIANCE.md)
- [NimoteCode protocol](docs/NIMOTECODE-INTEGRATION.md) and
  [device acceptance](docs/ARM64-ACCEPTANCE.md)
- [Key management](keys/README.md), [security](SECURITY.md), and
  [failure and rollback](docs/FAILURE-AND-ROLLBACK.md)

Repository-authored code and documentation are Apache-2.0. Distribution
packages retain their upstream licences. See the notices, SBOM and corresponding
source delivery records for the exact published images.
