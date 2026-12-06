# Debian 13 amd64 x86_64 模拟器验收 + 续传/断网恢复

日期：2026-12-05 04:31–05:29 UTC
主机：当前容器，x86_64，30 GiB RAM
模拟器：Android Emulator 37.3.10，`system-images;android-30;default;x86_64`
设备：`sdk_phone_x86_64` / Android 11 / API 30 / x86_64
加速：KVM 不可用（容器设备 cgroup 禁止打开 `/dev/kvm`），使用 TCG：
`ANDROID_I_WANT_MY_TCG=yes`、`-accel off -gpu swiftshader_indirect -no-window`
隔离 QA 包：`com.nimote.nimotecode.prootqa`
APK：versionCode `2075`，versionName `2.5.1`
APK SHA-256：`73068bbbc4021cb2afe8c688b3520b82f3b2cab3e5ce83f10a4a1fac5781d72e`

## 结论

这是历史 QA 结果，不代表当前 Stable 客户端通过。当前状态见 [设备验收矩阵](../../../README.md#nimotecode-compatibility)。

**Debian amd64 安装/启动/SSH/PTY/断开重连/App 重启登录已在 x86_64 模拟器通过。**
同时完成了真实下载中断→续传、断网失败→恢复的测试。

Flutter 主界面终端 UI 自动化**未完成**：模拟器 TCG 下 Flutter 主界面出现 ANR；
进入 Quick Terminal → Local Linux 后能看到 Debian 已安装/Stopped，但 Local Linux
管理页受付费 entitlement 限制（日志 `rcEntitled=false`、`canAccessPremium=false`、
`requiresOnlineVerification=true`），点击 Debian 未能打开终端。需要 entitled 测试账号/
测试 entitlement 构建，或 KVM 主机，才能完成 UI 级自动化。

## 1. 模拟器与安装

模拟器实际属性：

```text
ro.product.model=Android SDK built for x86_64
ro.build.version.release=11
ro.build.version.sdk=30
ro.product.cpu.abi=x86_64
sys.boot_completed=1
```

APK 2075 安装成功：

```text
package: com.nimote.nimotecode.prootqa
versionCode=2075
versionName=2.5.1
native-code: x86_64 (libproot.so/libproot_launcher.so/libproot_loader.so)
```

客户端发现：

```json
{"schemaVersion":1,"repository":"mobiledevloperlab/nimote-linux-rootfs","channel":"qa","tag":"qa-rootfs-r2026.12.04.12"}
```

Debian amd64 归档：

```json
{"id":"debian","version":"13","architecture":"amd64","rootfsVersion":"debian-13-amd64-20261202","sha256":"2f230d99d43e1fad9e9d6cab547d474e56a0c8985b8584b1ae2b1068136688fa","compressedSize":110727387}
```

安装/启动报告：

```text
PASS debian install/start
{phase=running, installed=true, sshPort=22077, distributionId=debian,
 distributionVersion=13, packageManager=apt, installSource=download,
 installedRootfsVersion=debian-13-amd64-20261202, installedArchitecture=amd64, ...}
```

## 2. 下载中断 / 续传

在真实下载过程中两次 `am force-stop`，保留 `.part` 后重启 `DebianInstallQaActivity`：

| 事件 | `.part` 实际大小 |
| --- | ---: |
| 第一次中断 | 1,489,113 |
| 续传后继续增长 | 3,586,265 |
| 第二次中断 | 4,700,377 |
| 续传后继续增长 | 5,610,265 → 6,047,513 |
| 网络故障前 | 15,810,965 |
| 最终完成 | 110,727,387（`.part` 删除，改为最终 `.tgz`） |

重启后 `.part` 从已有大小继续增长，没有回到 0；最终 App 校验 SHA-256
`2f230d99d43e1fad9e9d6cab547d474e56a0c8985b8584b1ae2b1068136688fa` 并解包。

## 3. 断网失败 / 恢复

在下载到 15,810,965 bytes 时：

```bash
adb -s emulator-5554 shell svc wifi disable
adb -s emulator-5554 shell svc data disable
adb -s emulator-5554 shell am force-stop com.nimote.nimotecode.prootqa
adb -s emulator-5554 shell am start -n .../DebianInstallQaActivity
```

实际错误：

```text
com.nimote.nimotecode.linux.EnvironmentFailure: networkUnavailable
  at RemoteRootfsSource.networkFailure(...)
  at RemoteRootfsSource.connect(...)
  at RemoteRootfsSource.downloadArchive(...)
```

`.part` 保留为 15,810,965 bytes。恢复网络并重新连接 Wi-Fi 后重试，App 从该大小继续，
最终完成 110,727,387 bytes 下载、SHA 校验和解包。这验证了断网后的恢复路径。

> 模拟器诊断中发现 Wi-Fi 的 IPv6 路由不稳定；通过一次性主机代理完成下载。
> 本地代理地址和端口已从公开记录中移除；该设置不影响真实设备。

## 4. amd64 SSH / PTY / 重连 / 重启

真实 SSH 登录：

```text
AMD64_LOGIN_OK
uid=0(root) ...
x86_64
Debian GNU/Linux 13 (trixie)
amd64
git version 2.47.3
OpenSSH_10.0p2 Debian-7+deb13u4, OpenSSL 3.5.9 29 Sep 2026
DPKG_AUDIT_DONE
```

PTY：

```text
/dev/pts/0
STDIN_TTY
STDOUT_TTY
40 100
AMD64_PTY_OK
```

断开重连：

```text
AMD64_SESSION_OPEN
--- reconnect
AMD64_RECONNECT_OK
Sat Dec  5 05:28:35 UTC 2026
```

App force-stop 后重启：

```text
state: sshPort=22595, status=running
AMD64_RESTART_LOGIN_OK
x86_64
Debian GNU/Linux 13 (trixie)
/root
```

generation `e7286b77-eb4c-4877-85f7-6b0d8abf3a71`、RootFS
`debian-13-amd64-20261202`、`central-l2s-v1` 保持不变。

## 5. Flutter 主界面终端 UI（未完成）

已实际启动 `MainActivity`，进入 Quick Terminal → Local Linux：

- Local Linux 页面显示 Debian 13 `316.6 MB · Stopped`（已安装）。
- 点击 Debian 未能进入管理/终端页面。
- 日志：

```text
[Subscription] apply_customer_info: allowed=false, rcEntitled=false,
  serverSource=none, serverIsSubscribed=false, serverCanAccess=false
[PremiumAccess] Premium status [guest_cache]: source=none,
  canAccessPremium=false, isSubscribed=false, trialUsed=false,
  requiresOnlineVerification=true
```

- 同时 TCG 下 Flutter 主界面出现 `NimoteCode isn't responding` ANR；
  点击 Wait 后页面可显示，但无法稳定完成 UI 操作。

因此 UI 级终端自动化需要：

1. 已登录且具备 Local Linux entitlement 的测试账号，或明确授权的测试 entitlement 构建；
2. 建议提供 KVM 可用的模拟器主机（当前 `/dev/kvm` 被容器 cgroup 禁止，TCG 性能不足）。

主机 OpenSSH 对 App guest sshd 的真实登录/PTY/重连已经通过，但这不能替代
Flutter 主界面终端页面的 UI 自动化。

## 证据文件

[debian-amd64-emulator/](debian-amd64-emulator/)：
`device.txt`、`release-index.json`、`config.json`、`state*.json`、`install-report.txt`、
`ssh-login.txt`、`ssh-pty.txt`、`ssh-reconnect.txt`、`ssh-restart.txt`。
