# Nimote Linux RootFS

Root filesystem releases for NimoteCode Local Linux. Git stores build code,
configuration, public keys and verification/compliance records. GitHub Release
assets deliver the RootFS archives and corresponding source bundles; temporary
Actions artifacts are not releases.

| Distribution | ABIs | Release status |
| --- | --- | --- |
| Ubuntu 24.04 LTS | `arm64`, `amd64` | Both built in past CI; intermittent ARM64 QEMU failure. No current public QA. |
| Debian 13 | `arm64`, `amd64` | [Public QA `r2026.12.04.12`](https://github.com/mobiledevloperlab/nimote-linux-rootfs/releases/tag/qa-rootfs-r2026.12.04.12), accepted on an ARM64 device and x86_64 emulator. |
| Alpine Linux 3.22 | `arm64`, `amd64` | Build and audit only; no public binary or source archive uploads while licence review is open. |
| Kali rolling | `arm64`, `amd64` | AMD64 built in CI; ARM64 OpenSSH installation failed, including on a native runner. No current public QA. |

There is **no published Stable release**. The Stable public key is provisioned;
production client pinning and end-to-end Stable promotion still need acceptance.
The historical `qa-rootfs-r2026.12.02.1` tag, signed manifests, inventory and legacy
QA key are retained. That tag is not currently listed as a public Release by
GitHub and must not be reused or promoted.

## Build and release scope

- **Build only:** run `rootfs-build.yml` for one distro or the full matrix.
  Alpine binaries and source bundles stay on the build runners; audit metadata
  can be retained as Actions artifacts.
- **QA:** use `create-qa-draft.yml` with `distribution=ubuntu`, `debian`, or
  `kali` for a single distro. `core` (also the tag-trigger default) builds and
  publishes Ubuntu, Debian and Kali together. All selected images must pass
  compliance. Use a distinct, unused QA version for each independent release.
- **Stable:** use `release-stable.yml` with the exact accepted QA scope. Start
  with verify-only; the workflow must not rebuild either archive. Publishing
  requires separate authorization. Use an unused Stable version (one tag per
  date under the existing protocol).

Each published distro has `<distro>-minimal-{arm64,amd64}.tgz`, a signed
`manifest-<distro>.json`, per-ABI notices/SBOM/package and source records, a
corresponding source bundle, and checksums covering the Release assets.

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
