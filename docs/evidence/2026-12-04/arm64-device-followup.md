# ARM64 真机补验 — 2026-12-04 UTC

设备：PKG110 / Android 16（API 36）/ `arm64-v8a`。无线 ADB 已在线。仅安装并更新隔离测试包 `com.nimote.nimotecode.prootqa`；未清除数据，正式应用 `com.nimote.nimotecode` 的版本、安装时间和更新时间前后相同。NimoteCode 源码未改动。

| 测试 | 实际结果 |
| --- | --- |
| 公网 QA 发现和 manifest | 隔离下载版实际从 GitHub 发现历史 `qa-rootfs-r2026.12.02.1` 的 Ubuntu；从手机读取其缓存的签名 manifest，使用仓库 QA 公钥独立验签成功。 |
| 公网下载安装 | **失败。** 手机从公网下载到 `25,163,583 / 52,720,964` bytes 后报 `downloadFailed`，底层 `Software caused connection abort`。保留 `.part` 后重试，报 `networkUnavailable`：`Unable to resolve host "github.com"` / `EAI_NODATA`。没有把补验缓存当作公网下载通过。 |
| 官方归档缓存补验 | 将已验 SHA-256 的历史 Ubuntu ARM64 官方归档单独写入隔离 QA 下载缓存。手机侧 SHA-256 也匹配签名 manifest：`e306aa4a033205158590f47d037dc7e31b75a637aceb006bff8957909fbbc9ae`，`52,720,964` bytes。应用重新校验并解包，状态 `installed=true`，RootFS 版本 `ubuntu-base-24.04.3-arm64-20260905`，布局 `central-l2s-v1`。 |
| Guest 命令 | 使用隔离 APK 自带 PRoot 直接运行，通过：`uname -m` → `aarch64`，Git `2.43.0`，`dpkg --audit` 无输出，Perl 与 gzip/gunzip 往返。APK 升级后再次运行 guest 命令及 `sshd -t`，退出 0。 |
| App 启动与 SSH | **失败。** `EnvironmentSmokeQaActivity` 在缓存取包完成安装后报 `sshdStartupFailed`。独立诊断中，guest `sshd` 报告监听 `127.0.0.1`，但使用 App 原有严格主机密钥校验的 guest SSH 连接超时。未把配置检查或 socket listen 算作 SSH 登录/终端通过，测试监听进程已停止。 |
| APK 原地升级 | 通过**数据保留检查**：相同签名，`adb install -r` 将隔离 APK 从 versionCode `2070` 更新为 `2071`。Guest 校验标记、RootFS 版本、generation、ABI 与布局保留，升级后可执行 Guest 命令。这不是 RootFS 镜像升级，也不是 App SSH 功能通过。 |

APK SHA-256（调试验收包，非发布 APK）：

- `2070`: `99fac007c5e285a8e0560f4db2c81fb15a48e1bd086d6b5f97fd8f0892b31c22`
- `2071`: `5e29c470a7367d2cd7ec5c56b4c34de9e424236b0529035fc95bfe2420e602f7`

原始日志位于 `/tmp/nimote-device-followup/`，包括 `smoke-first-attempt.txt`、`smoke-second-attempt.txt`、`sideloaded-sha256.txt`、`smoke-cached.txt`、`guest-before-upgrade.txt`、`guest-after-upgrade.txt`、`qa-upgrade-adb.txt`、`ssh-loopback-standalone.txt`。

仍未验收：新 Debian QA（尚未发布）、完整公网下载/断点恢复、App SSH 登录和 PTY、其他发行版、重启手机、低磁盘、RootFS 升降级、x86_64 模拟器和 Stable。未改变设备全局网络设置，没有重启或填满测试手机。

## 追加诊断（2026-12-04 22:20–22:40 UTC）

设备再次在线时（`192.168.1.7:43141`，PKG110 / Android 16 / arm64-v8a），对隔离 QA 包 `com.nimote.nimotecode.prootqa` 的已安装 Ubuntu 环境做了一次只读启动复现。没有清除应用数据，没有修改正式包。

### 实际命令

```bash
adb shell am force-stop com.nimote.nimotecode.prootqa
adb exec-out run-as com.nimote.nimotecode.prootqa sh -c ': > files/local_linux/logs/runtime.log'
adb shell am start -n com.nimote.nimotecode.prootqa/com.nimote.nimotecode.linux.EnvironmentUpgradeQaActivity --es mode verify
adb exec-out run-as com.nimote.nimotecode.prootqa cat files/local_linux/logs/runtime.log
```

`EnvironmentSmokeQaActivity` 先调用 `runtime.status()` 再决定是否 `install`；在已安装环境上，runtime 初始化尚未完成时 `status()["installed"]` 为 false，随后 `install` 抛 `alreadyInstalled`（`LinuxEnvironmentRuntime.kt:370`）。这是 QA harness 的竞态，不是产品安装路径；本轮改用 `EnvironmentUpgradeQaActivity mode=verify` 直接调用生产 `start()`。

### 生产 start() 结果

`runtime.log` 实际记录（完整 5 次尝试，来自同一已安装环境的生产 `start()`）：

```text
2026-12-04T13:53:28.767697Z sshd.start
2026-12-04T13:53:28.773678Z proot.start
2026-12-04T13:53:58.876171Z proot.shutdown
2026-12-04T13:54:05.515307Z sshd.start
2026-12-04T13:54:05.518726Z proot.start
2026-12-04T13:54:33.283837Z proot.shutdown
2026-12-04T13:54:38.892403Z sshd.start
2026-12-04T13:54:38.902413Z proot.start
2026-12-04T13:55:03.465556Z proot.shutdown
2026-12-04T13:55:08.889369Z sshd.start
2026-12-04T13:55:08.893173Z proot.start
2026-12-04T13:55:31.933440Z proot.shutdown
2026-12-04T13:55:36.233706Z sshd.start
2026-12-04T13:55:36.240411Z proot.start
2026-12-04T13:56:01.536058Z proot.shutdown
2026-12-04T13:56:01.537713Z error:sshdStartupFailed
2026-12-04T13:56:01.538662Z cause:EnvironmentFailure
2026-12-04T13:56:01.539304Z at:LinuxEnvironmentRuntime.kt:518
```

每次尝试约 25–30 秒；`sshd -t` 在每次 `sshd.start` 前均 `proot.exit:0`。失败发生在启动后的监听/握手阶段，最终由 `repeat(5)` 抛出 `sshdStartupFailed`。

随后用 `EnvironmentUpgradeQaActivity mode=verify` 复现，实际捕获到同样的首次尝试：

```text
2026-12-04T14:25:00.317341Z sshd.start
2026-12-04T14:25:00.326322Z proot.start
2026-12-04T14:25:29.884575Z proot.shutdown
```

### 手工 PRoot + sshd 复核

使用与 App 相同的 launcher、PRoot 参数、rootfs、环境和 sshd 配置，手工启动：

```bash
cd files/local_linux/default
N=/data/app/~~b2VPm5kReUaK5MZn6MVyJg==/com.nimote.nimotecode.prootqa-o21tEI1GR0lBYGvLsx1g7A==/lib/arm64
export PROOT_LOADER=$N/libproot_loader.so \
       PROOT_TMP_DIR=$PWD/tmp PROOT_NO_SECCOMP=1 TMPDIR=$PWD/tmp \
       PROOT_L2S_DIR=$PWD/rootfs/.l2s
$N/libproot_launcher.so $N/libproot.so --kill-on-exit --link2symlink -0 \
  -r $PWD/rootfs -b /dev -b /proc -w /root \
  /usr/bin/env -i HOME=/root USER=root LOGNAME=root SHELL=/bin/bash \
  TERM=xterm-256color LANG=C.UTF-8 LC_ALL=C.UTF-8 \
  PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
  /usr/sbin/sshd -D -e -ddd -f /etc/ssh/sshd_config.nimote
```

实际结果：

- sshd 读取配置并加载 host key：`private host key #0: ssh-ed25519 SHA256:1sxok2sebJh2xfNMJeWRx/7+nuelAL86POM9xpwAOrk`。
- sshd 成功绑定：`Bind to port 22495 on 127.0.0.1.` / `Server listening on 127.0.0.1 port 22495.`。
- 设备 `/proc/net/tcp` 实际显示监听：`0100007F:57DF ... 0A ... 10294`（0x57DF = 22495，uid 10294 = QA 包）。
- 从 adb shell 和 `adb forward tcp:22495 tcp:22495` 后的主机连接，TCP 可建立，但没有收到 `SSH-2.0-` banner；`ssh` 报 `Connection timed out during banner exchange`。
- sshd `-ddd` 日志没有出现 `Connection from ...`，也没有新的 accept/session 日志。
- 停止手工 listener 并尝试进一步用 guest Perl listener 复核后，设备从 ADB 掉线；随后 `adb connect 192.168.1.7:43141` 多次失败，mDNS 仍列出旧的 `adb-d0c093ca-en6WPW` 服务，但无法建立连接。

### 检查表

| 检查项 | 实际结果 | 判定 |
| --- | --- | --- |
| PRoot launcher/proot | `libproot.so` 进程存在，reader/exit 未记录 `proot.exit`，`sshd` listener 进程存在 | 启动成功 |
| OpenSSH host key | `/etc/ssh/nimote_host_ed25519` 加载，指纹 `SHA256:1sxok2...` | 配置有效 |
| sshd 配置 | `sshd -t` 退出 0；端口 22495、`ListenAddress 127.0.0.1`、`AuthenticationMethods publickey`、host key 均按预期解析 | 配置有效 |
| 监听地址/端口 | `/proc/net/tcp` 显示 `127.0.0.1:22495` LISTEN，uid 10294 | 监听成功 |
| 端口转发 | `adb forward` 可建立 TCP，但无 SSH banner；不是 App 内部端口转发（App 直接连 loopback） | 失败在 SSH 握手/accept |
| App 生命周期 | 5 次 start 尝试均约 25–30 秒后 shutdown；失败时未记录 keyguard/Doze 状态；随后设备掉线 | 未定论，需解锁后复测 |
| 真实 SSH/PTY/重连 | 未执行 | 未通过 |

### 结论

本轮**没有**修复或通过 `sshdStartupFailed`。已确认不是 host key、sshd 配置或监听地址错误，也不是 App 端口选择失败；失败点是 listener 已绑定后未完成 SSH banner/accept。设备随后离线，无法继续区分是 PRoot/sshd 子进程、Android 锁屏/Doze 生命周期，还是设备网络状态。此前项目记录过“锁屏时 start 失败、解锁后成功”的现象，但本次没有在失败时采集 keyguard/Doze 证据，不能据此断言根因。

恢复设备后必须先解锁、确认 `adb shell dumpsys window | grep -E 'mDreamingLockscreen|mShowingLockscreen'` 与 `dumpsys power` 状态，再重跑 `EnvironmentUpgradeQaActivity mode=verify`；若仍失败，保留 `runtime.log`、`logcat` 和手工 listener 的 accept 日志。未修改 NimoteCode 源码，未清除 Guest 数据，未覆盖正式包。
