# Android device acceptance

The [compatibility matrix](../README.md#nimotecode-compatibility) distinguishes archive publication from runtime acceptance. The [combined Stable verification run](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47530499942) checks release assets, not Android execution.

## Stable evidence: `rootfs-r2026.12.12`

On a physical PKG110 (Android 16, ARM64), isolated Stable download-mode APK 2084 installed and started each distribution. Host OpenSSH verified login, a real PTY (`40 × 100`), reconnection and login after restarting the app. This does not cover the Flutter terminal UI or a publicly shipped APK.

| Distribution | ARM64 evidence | AMD64 evidence |
| --- | --- | --- |
| Ubuntu | [Install, SSH, PTY and reconnect](evidence/2026-12-05/final-acceptance/arm64-ubuntu/) | [Stable bootstrap failure](evidence/2026-12-05/final-acceptance/amd64-ubuntu/install-report.txt) |
| Debian | [Install, SSH, PTY and reconnect](evidence/2026-12-05/final-acceptance/arm64-debian/) | [Earlier QA pass only](evidence/2026-12-05/debian-amd64-emulator-acceptance.md) |
| Alpine | [Install, SSH, PTY and reconnect](evidence/2026-12-05/final-acceptance/arm64-alpine/) | [Stable bootstrap failure on API 30](evidence/2026-12-05/final-acceptance/amd64-ap30-blocked/run-as-comparison.txt) |
| Kali | [Install, SSH, PTY and reconnect](evidence/2026-12-05/final-acceptance/arm64-kali/) | Stable runtime not verified |

### AMD64 blocker

- **Baseline:** Debian 13 QA `qa-rootfs-r2026.12.04.12` passed installation, startup, SSH, PTY and reconnection using APK 2075 (see the [APK hash and AVD context](evidence/2026-12-05/debian-amd64-emulator-acceptance.md)). Emulator 37.3.10 used Android 11/API 30 and `-accel off` (TCG). The exact APK is no longer available here, so its embedded PRoot binaries and launch trace cannot be compared byte for byte.
- **Comparison:** Later Stable APKs name the same PRoot `5.1.107.92`, NDK `28.2.13676358`, and native API target `24`, but their x86_64 `libproot.so` hashes differ (2077/2079/2100: `216d7ab1…`; 2084: `f7e1e3aa…`). Build inputs use Clang, `_FILE_OFFSET_BITS=64`, no 32-bit loader and 16 KiB ELF segment alignment. The client invokes `libproot_launcher.so` with `--kill-on-exit --link2symlink -0`, `/dev` and `/proc` binds, a clean guest environment and an explicit loader. `PROOT_NO_SECCOMP=1` disables PRoot's own tracing optimization, not the Android app syscall policy. These are current build/launch settings, not proof of an identical 2075 build.
- **Syscall path:** The pinned PRoot source maps the four x86_64 process-creation syscalls. It tracks child stops with ptrace fork/vfork/clone events, can translate vfork to clone when required, and handles clone and clone3 inputs separately. The API 30 app-side diagnostic saw basic clone, vfork and libc `fork()` succeed while clone3 returned `ENOSYS`; the shell still failed. A [same-AVD diagnostic under `run-as`](evidence/2026-12-05/final-acceptance/amd64-ap30-blocked/run-as-comparison.txt) later ran clone3 and an external shell child successfully. `run-as` is not the zygote-launched app context, and this is not a Stable install pass. The contrast and the earlier Debian pass rule out a blanket “TCG cannot fork” explanation; they do not isolate a specific PRoot bug, syscall policy rule, or TCG interaction.
- **Retest gate:** Opening `/dev/kvm` returns `EPERM` in this container; Android Emulator's acceleration check also fails. Reproduce with identical signed assets and APK/PRoot binaries on KVM or a physical x86_64 Android device. Compare the actual failing syscall, arguments, result and ptrace stops in the normal app context before changing runtime code. Do not relax Android security policy or signature verification. The root cause remains unconfirmed; no speculative runtime workaround was applied.

## Repeatable checklist

Use an authorized physical ARM64 test device, and a separate KVM-backed x86_64 AVD or physical device for AMD64. Use isolated download-mode builds with the correct channel pin and no manifest override. Record the app commit, versionCode, APK SHA-256, device/API/ABI, acceleration mode, selected tag, archive SHA-256 and results. Redact credentials and private paths before sharing logs.

1. Install from the real published release. Check tag and distro selection, download/resume, signature and checksum verification, extraction and bootstrap. Never start an incomplete archive.
2. Start the environment. Use SSH to verify `uname -m`, `id`, shell, Git and package-manager identity. Allocate a PTY, resize it, disconnect and reconnect. Stop/restart the app and log in again; confirm the same installation remains.
3. Exercise interruption and network recovery on isolated fixtures only. Verify an interrupted download resumes safely and an installed environment can start offline. For APK upgrade tests use the same application ID and signer, `adb install -r`, and verify existing data and PRoot layout are unchanged. Do not clear user data.
4. Check channel isolation and rollback rejection separately. Archive verification, unit tests, a historical QA result and a shell probe are not substitutes for the end-to-end runtime test. Record unavailable steps as **BLOCKED**.

For historical QA and earlier investigations, see [December 2026 acceptance history](PRODUCTION-ACCEPTANCE.md).
