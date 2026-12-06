# RootFS release acceptance history

This document is a compact historical summary. Detailed local device logs and generated evidence snapshots were intentionally removed from the repository. Release assets, signed manifests, compliance files, source bundles and workflow results remain the authoritative public records.

For the current release, see the [README](../README.md), the [Android acceptance matrix](ARM64-ACCEPTANCE.md), and [Stable `r2026.12.12`](https://github.com/mobiledevloperlab/nimote-linux-rootfs/releases/tag/rootfs-r2026.12.12).

## 2026-12-04 build and release preparation

The initial full-matrix attempts exposed independent upstream and architecture-specific failures:

| Workflow run | Historical result |
| --- | --- |
| [47334036536](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47334036536) | Ubuntu and Debian builds and source jobs passed; Kali and Alpine inputs required follow-up. |
| [47336295738](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47336295738) | Six of eight image builds and two of four source jobs passed. |
| [47337496055](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47337496055) | Kali ARM64 OpenSSH package installation failed while amd64 passed. |
| [47355451708](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47355451708) | Debian arm64, amd64 and corresponding-source jobs passed. This was build-only evidence, not a QA release. |

Repository protections, release environments and separate QA/Stable signing-key handling were subsequently configured. The QA key was rotated because the previous private key was unavailable; the legacy public key remains committed only for historical manifest verification.

ARM64 SSH startup, login, PTY allocation, reconnection and app-restart behavior were later accepted on the isolated test client. These results did not by themselves authorize a public release.

## 2026-12-05 QA acceptance

The Debian candidate `qa-rootfs-r2026.12.04.12` completed signed-manifest verification, archive checksum verification, installation, startup, SSH login, PTY and reconnection on ARM64. Debian amd64 subsequently passed the same runtime path on an Android x86_64 emulator, including interrupted-download resume and network recovery.

Post-release verification run [47477316522](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47477316522) downloaded and verified both Debian archives, signed manifests, compliance assets and corresponding-source delivery.

These QA results were historical candidate acceptance. They must not be treated as authorization to modify or re-sign an immutable release.

## Combined Stable release

The four-distribution candidate was built and published as QA `r2026.12.06.7`, then promoted without rebuilding archive bytes to Stable `r2026.12.12`.

- [QA `r2026.12.06.7`](https://github.com/mobiledevloperlab/nimote-linux-rootfs/releases/tag/qa-rootfs-r2026.12.06.7)
- [Stable `r2026.12.12`](https://github.com/mobiledevloperlab/nimote-linux-rootfs/releases/tag/rootfs-r2026.12.12)
- [Post-release Stable verification](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47530499942)

The Stable release contains all eight distribution/architecture archives together with signed manifests, checksums, SBOMs, package inventories, notices, compliance summaries and corresponding-source bundles.

ARM64 runtime acceptance covered Ubuntu, Debian, Alpine and Kali on a physical Android device. AMD64 Stable runtime remains blocked or unverified as described in [ARM64-ACCEPTANCE.md](ARM64-ACCEPTANCE.md); archive publication is not equivalent to Android runtime acceptance.

## Evidence retention policy

Do not commit raw device identifiers, credentials, private filesystem paths, private keys or unredacted operational logs. Generated compliance evidence intended for users belongs in the immutable GitHub Release assets. Repository documentation should link to public releases and workflow runs rather than retaining local evidence dumps.
