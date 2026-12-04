# Configuration

- `distributions.json` — the supported distribution matrix, immutable upstream
  pins, package-manager settings and release limits. The build matrix is
  generated from this file.
- `channels.json` — QA/stable tag patterns, public-key paths, fingerprints,
  protected environments and secret names.

Rules:

- Every base URL must be HTTPS and pinned by SHA-256.
- Every apt/apk repository must be a dated snapshot or a documented fixed
  release branch. A rolling repository is allowed only when its signed
  `InRelease` bytes are pinned and verified before package installation.
- Ubuntu uses the reliable archive/ports/security endpoints with a SHA-256 pin
  for every suite's signed `InRelease`; repository drift fails before APT runs.
  This replaces the intermittently unavailable `snapshot.ubuntu.com` endpoint
  without reverting to an unpinned live archive.
- Kali uses `kali-rolling` because the pinned LXC base is newer than
  `kali-last-snapshot`; its `InRelease` SHA-256 is pinned, so repository drift
  fails closed and requires a reviewed pin update.
- Alpine source mapping uses a size/SHA-256-pinned aports archive for APKBUILDs
  and local patches, plus the versioned Alpine distfiles mirror for every
  SHA-512-listed external artifact. APKBUILD shell code is never executed.
- Changing a key path or fingerprint is a key-rotation event; follow
  `../docs/KEY-CEREMONY.md`.
- `python3 -m scripts.rootfs_release check-repo` validates the schema, the 4×2
  matrix, key separation and committed manifests.
