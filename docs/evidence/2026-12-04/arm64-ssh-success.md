# ARM64 真机 SSH 启动、登录、PTY、重连与生命周期复测

日期：2026-12-04 23:46–23:49 UTC
设备：PKG110 / Android 16 / API 36 / arm64-v8a
应用：隔离 QA 包 `com.nimote.nimotecode.prootqa`，versionCode `2071`，versionName `2.5.1`
RootFS：`ubuntu-base-24.04.3-arm64-20260905`，generation `4f0e6de7-57b6-4761-9074-1fe2767d1a1d`
设备状态：`isKeyguardShowing=false`，`mWakefulness=Awake`

结论：**SSH 启动、真实登录、PTY、断开重连、App 重启后重连、短时间后台均通过。**
此前 `sshdStartupFailed` 与设备锁屏/离线状态强相关；解锁/awake 后，同一 APK、同一
rootfs、同一 sshd 配置立即启动成功。没有修改 NimoteCode 源码，没有清除 Guest 数据。

## 实际命令与结果

### 1. 启动

```bash
adb shell am force-stop com.nimote.nimotecode.prootqa
adb shell am start -n com.nimote.nimotecode.prootqa/com.nimote.nimotecode.linux.EnvironmentUpgradeQaActivity --es mode verify
adb exec-out run-as com.nimote.nimotecode.prootqa cat files/local_linux/default/state.json
```

结果：`status=running`、`sshPort=22100`；`runtime.log` 记录：

```text
2026-12-04T15:46:25.242005Z sshd.start
2026-12-04T15:46:25.402918Z ssh.healthCheck
2026-12-04T15:46:25.918591Z running
```

进程表同时出现 `libproot.so ... /usr/sbin/sshd -D -e -f /etc/ssh/sshd_config.nimote`
和 `sshd ... [listener]`。

### 2. 真实 SSH 登录

使用 App guest 自己的 host key/known_hosts 和 `root/.ssh/nimote_ed25519`，
通过 `adb forward tcp:22100 tcp:22100` 连接：

```bash
ssh -F /dev/null -T -o BatchMode=yes -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile=/tmp/nimote-guest-known-hosts -o HostKeyAlias=nimote-linux \
  -i /tmp/nimote-guest-ed25519 -p 22100 root@127.0.0.1 \
  'echo LOGIN_OK; id; uname -m; . /etc/os-release; echo $PRETTY_NAME'
```

实际输出：

```text
LOGIN_OK
uid=0(root) gid=0(root) groups=0(root),3003(android_gid_3003),9997(android_gid_9997),20294(android_gid_20294),50294(android_gid_50294)
aarch64
Ubuntu 24.04.4 LTS
exit=0
```

### 3. PTY

```bash
ssh -F /dev/null -tt ... -p 22100 root@127.0.0.1 \
  'tty; test -t 0 && echo STDIN_TTY; test -t 1 && echo STDOUT_TTY; stty rows 40 cols 100; stty size; printf PTY_OK\n'
```

实际输出：

```text
/dev/pts/0
STDIN_TTY
STDOUT_TTY
40 100
PTY_OK
```

### 4. 断开与重连

打开一个 `sleep 30` 会话，确认 `SESSION_OPEN` 后终止本地 ssh 客户端，再重新连接：

```text
--- first session
SESSION_OPEN
--- reconnect
RECONNECT_OK
Fri Dec  4 15:48:29 UTC 2026
exit=0
```

### 5. App 进程被杀后重启

```bash
adb shell am force-stop com.nimote.nimotecode.prootqa
adb shell am start -n com.nimote.nimotecode.prootqa/com.nimote.nimotecode.linux.EnvironmentUpgradeQaActivity --es mode verify
```

- force-stop 后进程表中没有 `libproot.so`/`sshd`。
- 重新启动后，`runtime.log` 在 `2026-12-04T15:48:57.444984Z sshd.start` /
  `15:48:57.600586Z ssh.healthCheck` / `15:48:58.125963Z running` 记录成功。
- 新端口为 `22193`（端口选择会变化，不能硬编码）。
- 第一次 SSH 测试仍使用旧端口 `22016`，得到 `Connection closed`；读取新
  `state.json` 后改用 `22193`，得到：

```text
RESTART_LOGIN_OK
aarch64
/root
/root
exit=0
```

这说明 App 重启后会自动重新启动 sshd 并更新端口；测试必须读取新端口，不能复用旧端口。

### 6. 短时间后台

按 Home 键后等待 20 秒，状态仍为 `running`、`sshPort=22193`，PRoot/sshd 进程仍在，
SSH 仍可登录：

```text
BACKGROUND_OK
Fri Dec  4 15:49:26 UTC 2026
exit=0
```

随后已把 `EnvironmentUpgradeQaActivity` 带回前台。

## 说明

- `EnvironmentUpgradeQaActivity mode=verify` 在 SSH 启动后会执行升级 fixture 校验；
  本环境没有预置 `/workspace/upgrade-venv` 等 fixture，所以报告显示
  `bootstrapFailed`。这是该 QA Activity 的 fixture 前置条件，不是 SSH 启动失败。
  SSH 启动和 `ssh.healthCheck` 已在此之前完成。
- 本次真实登录使用主机 OpenSSH 客户端连接 App 的 guest sshd；App 内部的
  `SshBootstrap.healthCommand` 也已返回 `NIMOTE_LINUX_OK`。没有通过 UI 自动化
  驱动 Flutter 终端页面；这一点仍应单独记录，不能把 host SSH 结果冒充 UI 终端验收。
- 证据文件：[arm64-ssh/](arm64-ssh/)（runtime.log、state、进程表、登录/PTY/重连/重启/后台输出）。
