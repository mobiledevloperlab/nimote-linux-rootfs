# Next QA release and device test checklist

This is the planned path for the next QA release. Do not reuse
`r2026.12.02.1`; it is a legacy prerelease.

## A. Preconditions

- [ ] `bash scripts/verify-local.sh` passes on the release commit.
- [ ] `python3 scripts/check_github_settings.py --repository mobiledevloperlab/nimote-linux-rootfs` has no blockers.
- [ ] The real GitHub Actions candidate matrix and licence-delivery review are complete; see [SETUP](../SETUP.md).
- [ ] QA secret `ROOTFS_QA_ED25519_PRIVATE_KEY_B64` exists in `rootfs-qa`.
- [ ] The config pins are reviewed: base URLs, snapshots, Kali `InRelease`,
      Alpine aports tag.
- [ ] No Stable key is needed for QA. QA remains a prerelease.

## B. Build and publish QA

Choose the next version, for example `r2026.12.03.1`.

### Option 1: tag push

```sh
git checkout master
git pull --ff-only
bash scripts/verify-local.sh
git tag -a qa-rootfs-r2026.12.03.1 <reviewed-commit> \
  -m "QA RootFS r2026.12.03.1"
git push origin qa-rootfs-r2026.12.03.1
```

### Option 2: manual dispatch

Run **QA RootFS prerelease** with:

```text
release_version:     r2026.12.03.1
source_commit:       <reviewed-commit>
min_app_version_code: 70
confirm:             BUILD_QA
```

The workflow must produce and upload:

- eight `*-minimal-<arch>.tgz` archives;
- four `manifest-<distro>.json` signatures;
- `channel-index-qa.json`;
- `inventory.json`, `SHA256SUMS`, `release-notes.md`;
- eight notices/SBOM/source-manifest/compliance groups and four verified corresponding-source bundles;
- the QA public key and Apache-2.0 licence/NOTICE.

It publishes a GitHub **Pre-release** and then downloads the published assets to
re-verify signatures, hashes and client selection.

## C. Required QA acceptance evidence

Do not promote to Stable on unit tests alone.

### C.1 Host verification (required)

- [ ] All eight archives match the signed size and SHA-256.
- [ ] All four manifests verify with `keys/qa-ed25519-public.b64`.
- [ ] `channel-index-qa.json` verifies and matches all manifests.
- [ ] Each image starts under `proot` with `qemu-aarch64-static` for ARM64 or
      natively for AMD64.
- [ ] `git --version`, `ssh -V`, package manager version and `dpkg --audit` (or
      `apk` equivalent) pass.

### C.2 Real ARM64 device (required before Stable)

At least one physical ARM64 Android device. Record:

- [ ] Device model, Android version, ABI, free storage.
- [ ] Install from the public QA channel (download mode, not bundled).
- [ ] First start of Ubuntu, Debian, Alpine and Kali.
- [ ] Terminal opens and runs `uname -m`, `id`, `git --version`.
- [ ] SSH local loopback login and PTY resize.
- [ ] Network access inside each environment (`apk update` or `apt-get update`).
- [ ] Reboot device and restart an existing environment.
- [ ] Low-disk preflight (repeat with <1.5× extracted size free).
- [ ] Update from the previous installed QA image.
- [ ] Cancel mid-download, resume, and verify hash.
- [ ] Remove environment; user data and other environments are unaffected.
- [ ] Logs/screenshots/serial evidence attached to the QA release notes or an
      evidence file.

If no physical ARM64 device is available, record QA as **host-only** and do not
promote to Stable.

### C.3 AMD64 emulator (required)

Repeat install/start/terminal/SSH/reboot/update for all four distributions on an
x86_64 emulator. This does not replace the ARM64 device result.

### C.4 Compliance review

- [ ] For each image, open `compliance-<distro>-<arch>.json`.
- [ ] `status.overall` is `pass` before Stable promotion.
- [ ] Notices list the real shipped packages and licence files.
- [ ] Source manifest maps every package to a verified source artifact.
- [ ] The Stable candidate reuses the verified QA source bundles unchanged.
- [ ] Alpine's missing in-image licence texts are either resolved with a real
      source/licence delivery or explicitly remain a Stable blocker.

## D. Expected failure handling

If any test fails:

1. Do not reuse the tag/version.
2. Withdraw the QA prerelease only if clients must stop selecting it.
3. Fix the cause and publish the next suffix, for example `r2026.12.03.2`.
4. Re-run the complete checklist.

## E. Stable promotion gate

Only after A–D pass:

```text
Workflow:  Promote a QA release to Stable
qa_version: r2026.12.03.1
stable_version: <unused-version>
verify_only: true
confirm: VERIFY_STABLE
```

The Stable workflow downloads the accepted QA archives and re-signs the
manifests/index; it must not rebuild images. Verify-only publishes neither a
release nor a tag. A public Stable release is out of scope for this acceptance.
