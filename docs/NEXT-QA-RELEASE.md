# Next QA acceptance

[SETUP.md](../SETUP.md) is the source of truth for GitHub settings, signing keys and commands. The historical `qa-rootfs-r2026.12.02.1` is a public pre-release: keep it unchanged and never reuse its tag.

1. Pick `ubuntu`, `debian`, `kali`, or `core` (all three). Alpine is build-only until the missing licence and copyright materials have been resolved and reviewed. It produces no public RootFS or source archive.
2. Record the real GitHub Actions build and source job results for the selected scope. Require both architectures and a verified corresponding-source bundle for every selected distribution. The public release gate also requires every selected image to have `overall: pass`.
3. Publish a fresh QA pre-release and retain the record of public discovery, signed manifests, archive size/SHA-256, source bundle SHA-256, and the QA channel index. The install UI must discover this release for its selected distribution without a manifest override.
4. Perform [ARM64 device and x86_64 emulator acceptance](ARM64-ACCEPTANCE.md). Do not count a local build, APK unit test, or the historical release as proof for the new tag.
5. Once QA passes, use verify-only Stable promotion with exactly the QA scope. Verify 2 archive pairs for a single distribution or 6 for `core`. The first Stable candidate requires signed distro manifests, not a signed channel index. Do not create or publish a Stable release during this acceptance.

If a public QA validation fails, do not replace assets or reuse the tag. Fix the failure and use a new suffix. Any withdrawal of a historical release is out of scope.
