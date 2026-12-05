# ARM64 真机验收

**状态：Debian 13 ARM64 QA 已端到端通过。** PKG110 / Android 16 真机使用隔离 QA APK 2074 发现了 `qa-rootfs-r2026.12.04.12`，完成 Debian arm64 公网下载、SHA-256 校验、解包、bootstrap、sshd 启动、真实 SSH 登录、PTY、断开重连、App 重启后登录，以及 2073→2074 原地升级数据保留。Debian amd64 仅完成发布/签名/哈希/compliance 验证，未做 Android x86_64 运行验收；设备端刻意的下载中断/断点续传/DNS 恢复仍未复测。见 [Debian QA 真机验收](evidence/2026-12-05/debian-qa-device-acceptance.md) 和 [SSH 复测](evidence/2026-12-04/arm64-ssh-success.md)。

## 准备和执行记录

使用可丢弃的、已授权的物理 Android ARM64 测试机和 QA **download-mode** APK。保留当前历史 QA Release。每份记录写入：设备代号（对外脱敏）、型号、Android/API、ABI、应用 commit/versionCode、APK SHA-256、所选 Release tag 和 RootFS SHA-256、操作时间、结果和日志路径。

```bash
adb devices -l
# 将 SERIAL 设置为已授权且状态为 device 的物理设备
adb -s "$SERIAL" get-state
adb -s "$SERIAL" shell getprop ro.product.cpu.abilist
adb -s "$SERIAL" shell getprop ro.build.version.sdk
adb -s "$SERIAL" shell df -k /data
sha256sum "$QA_APK"
adb -s "$SERIAL" install -r "$QA_APK"
```

要求 ABI 包含 `arm64-v8a`；断开/重连 USB、解锁、确认授权以后再尝试。不要通过删除用户数据来清理正式应用。收集应用导出的 Linux 诊断记录、脱敏截图和相应 `adb logcat` 时间窗口；上传前删除会话、文件路径、密钥及凭据。

## 测试矩阵（Ubuntu / Debian / Kali / Alpine 均执行）

| 场景 | 通过标准 |
| --- | --- |
| 首装 / 发现 | 使用新 QA 公网 prerelease，不使用内置或手填 URL；UI 选中的 distro/tag/app versionCode 正确。记录下载字节数、签名/哈希与 release 报告对应。 |
| 中断 / 恢复 | 断网、取消、杀进程后重试；恢复或从头完成均须验签/验哈希，不能启动不完整 RootFS。 |
| 启动 / SSH | 启动、终端执行 `uname -m`、`id`、`git --version`、`ssh -V`，验证 loopback SSH 及 PTY resize；正常停止。 |
| 包管理 | `apt-get update` 或 `apk update`，记录错误/仓库快照可用性；避免在基准测试里任意升级系统包。 |
| 重启 / 离线 | 重启手机后重启已安装环境，断网时本地终端和 loopback SSH 可用；确认用户文件、Git 工作树、配置保留。 |
| APK 升级 | 同应用 ID、同签名，新 versionCode；`adb install -r` 后旧 RootFS、数据与 PRoot layout 保留，无隐式重装。 |
| RootFS 版本升级 / 回退 | 分别测试新用户下载最新 QA、已有用户仍能启动旧环境；不将 APK 保留数据测试当作就地 RootFS 更新。若产品要求无损就地替换，当前未验收，先定义迁移/备份策略。客户端拒绝早于已接受 `issuedAt` 的签名；真正回退需较新签名版本，不改写旧 tag。 |
| 空间不足 / 回滚清理 | 在可丢弃测试机上接近客户端空间门槛时尝试下载/解包，应明确报错、不破坏既有环境、可恢复；恢复空间后再次安装。取消/删除仅影响选中的环境。 |
| Stable | 评审的 Stable APK 必须只发现 Stable 并拒绝 QA 签名；真实联网安装及升级需要可用的 Stable 发布，本次禁止发布，因此保持 blocker。 |

## 自动化能力和边界

- RootFS `verify-remote`：使用公网 GitHub API/下载验证版本选择、签名、字节数和 SHA-256；不是 Android 测试。
- NimoteCode Gradle 单测：`GitHubReleaseIndexTest`、`RemoteRootfsSourceTest`、`RootfsReleaseTest`、`RootfsInstallerTest` 覆盖选择、传输/拒绝、签名、安装逻辑；不是 CI 矩阵/真机结果。
- NimoteCode 已有原地 APK 升级脚本，在 **隔离、无旧 QA 报告** 的测试应用实例上执行。两个 APK 须为含 debug 测试 Activity 的 `com.nimote.nimotecode.prootqa`，签名相同。保存 seed/verify 两条 `PASS` 和 Activity 报告。该工具测试当前默认发行版实例（本轮为 Ubuntu），不涵盖其他 distro、低磁盘、全部公网发现和回退场景。

```bash
# NimoteCode checkout
bash scripts/test_local_linux_apk_upgrade.sh "$OLD_QA_APK" "$NEW_QA_APK" "$SERIAL"
```

- 尚无覆盖四个发行版、所有场景的一键设备套件；其他场景按上表执行并各自留证。另在 x86_64 Android emulator 重复四 distro 安装/启动/SSH/升级，不代替 ARM64。
