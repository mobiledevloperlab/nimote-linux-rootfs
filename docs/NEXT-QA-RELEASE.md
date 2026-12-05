# Next QA acceptance

[SETUP.md](../SETUP.md) is the source of truth for GitHub settings, signing keys and commands. Keep the historical `qa-rootfs-r2026.12.02.1` tag and verification records unchanged; never reuse its tag.

1. Pick `ubuntu`, `debian`, `alpine`, `kali`, `core` (Ubuntu/Debian/Kali), or `all`
   (all four). Alpine publish requires the reviewed per-package audit and its audit
   JSON/Markdown assets; an unreviewed package or missing text/hash fails the build.
2. Record the real GitHub Actions build and source job results for the selected
   scope. Require both architectures, a native ARM64 build, a verified
   corresponding-source bundle, and `overall: pass` for every selected image.
   For Alpine, also require the audit `status: pass` and both audit assets.
3. Publish a fresh QA pre-release and retain the record of public discovery, signed manifests, archive size/SHA-256, source bundle SHA-256, and the QA channel index. The install UI must discover this release for its selected distribution without a manifest override.
4. Perform [ARM64 device and x86_64 emulator acceptance](ARM64-ACCEPTANCE.md). Do not count a local build, APK unit test, or the historical release as proof for the new tag.
5. Once QA passes, use verify-only Stable promotion with exactly the QA scope. Verify 2 archive pairs for a single distribution or 6 for `core`. The first Stable candidate requires signed distro manifests, not a signed channel index. Do not create or publish a Stable release during this acceptance.

If a public QA validation fails, do not replace assets or reuse the tag. Fix the failure and use a new suffix. Any withdrawal of a historical release is out of scope.
