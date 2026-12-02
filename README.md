# Nimote Linux RootFS

Independent release repository for NimoteCode Local Linux root filesystems.

Supported release matrix:

| Distribution | Version | Architectures |
| --- | --- | --- |
| Ubuntu | 24.04 LTS | `arm64`, `amd64` |
| Debian | 13 | `arm64`, `amd64` |
| Alpine Linux | 3.22 | `arm64`, `amd64` |
| Kali Linux | rolling | `arm64`, `amd64` |

Large rootfs archives belong in immutable GitHub Release assets, never in Git.
The repository stores release metadata, public keys, compliance records and
verification automation. Production private keys must never enter this
repository, workflow artifacts or command-line arguments.

Repository-authored code and documentation are licensed under Apache-2.0.
Linux distribution images and packages retain their respective upstream
licenses; see the release-specific third-party notices and source manifests.

## Current status

The repository is locally scaffolded but **not release-ready**. The audited
archives exist in the adjacent NimoteCode workspace and their byte hashes are
recorded in [`inventory/assets.json`](inventory/assets.json). Publication is
blocked until:

1. The production Ed25519 public key is provisioned and independently
   fingerprint-verified. The QA key is now provisioned.
2. Debian, Alpine and Kali notices/source-offer obligations are completed.
3. ARM64 device acceptance is completed; the current evidence is host/QEMU
   only.
4. The owner explicitly authorizes an upload or Release creation.

See [`docs/AUDIT-2026-12-02.md`](docs/AUDIT-2026-12-02.md) for the evidence and
[`docs/RELEASE-POLICY.md`](docs/RELEASE-POLICY.md) for the proposed gates.

## Repository layout

```text
.github/workflows/       read-only validation on every change
config/                  distribution and release-channel policy
docs/                    audit, release, compliance and client integration
inventory/               immutable asset facts (size, SHA-256, ABI, version)
keys/                    public-key documentation; never private keys
scripts/                 local verification utilities
```

## Local verification

From this repository, with the existing archives still in `../nimotecode`:

```sh
python3 scripts/verify_assets.py \
  --inventory inventory/assets.json \
  --asset-root ../nimotecode
```

This verifies archive size, SHA-256, distro identity, version family and ELF
machine. Signature verification is deliberately a separate gate and cannot
pass until the correct channel public key and signed release manifests exist.
