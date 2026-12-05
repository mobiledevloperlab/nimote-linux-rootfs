# Debian 13 ARM64 QA 真机端到端验收

日期：2026-12-05 04:02–04:08 UTC（设备本地时间 12:02–12:08）
Release：`qa-rootfs-r2026.12.04.12`
设备：PKG110 / Android 16 / API 36 / arm64-v8a
隔离 QA 包：`com.nimote.nimotecode.prootqa`
APK：versionCode `2074`，versionName `2.5.1`
状态：`isKeyguardShowing=false`，`mWakefulness=Awake`

## 结论

**Debian 13 ARM64 已通过真实客户端发现、公网下载、SHA-256、解包、
bootstrap、SSH 启动、真实登录、PTY、断开重连、App 重启后登录和
APK 原地升级数据保留。**

这是隔离 QA 包的真机验收，不是模拟器，也不是缓存取包。发布归档同时包含
arm64 和 amd64；本次真机运行的是 arm64，amd64 只做了发布元数据/签名/哈希验证，
没有 x86_64 Android 设备或模拟器运行记录。

## 1. Release 与签名

- `gh api repos/.../releases/tags/qa-rootfs-r2026.12.04.12`：
  `draft=false`、`prerelease=true`、`immutable=true`、23 个 assets。
- `manifest-debian.json` 用**新 QA 公钥** `keys/qa-ed25519-public.b64` 验签成功；
  用 legacy 公钥验证失败（符合轮换预期）。
- `channel-index-qa.json` 用 `--distros debian` 验签成功。
- GitHub Release asset digest 与签名 manifest、`SHA256SUMS` 全部一致。
- 两个 Debian 归档：

| 架构 | SHA-256 | bytes |
| --- | --- | ---: |
| arm64 | `4bdf42b0559fdc6844f06799f8c95f2849118e3ea5d93bf561a1e684d1c87fe6` | 110,471,745 |
| amd64 | `2f230d99d43e1fad9e9d6cab547d474e56a0c8985b8584b1ae2b1068136688fa` | 110,727,387 |

`compliance-debian-arm64.json` / `amd64.json` 均为 `overall=pass`、`blockers=[]`。

## 2. 客户端发现与公网下载

App 实际选择：

```json
{"schemaVersion":1,"repository":"mobiledevloperlab/nimote-linux-rootfs","channel":"qa","tag":"qa-rootfs-r2026.12.04.12"}
```

下载过程中实际观察到的 `.part` 大小：

```text
17,528,249 bytes
60,522,340 bytes
108,655,407 bytes
```

最终 `config.json`：

```json
{"id":"debian","version":"13","architecture":"arm64","rootfsVersion":"debian-13-arm64-20261202","sha256":"4bdf42b0559fdc6844f06799f8c95f2849118e3ea5d93bf561a1e684d1c87fe6","compressedSize":110471745,"extractedSize":361165744}
```

下载完成后 App 校验 SHA-256 与签名 manifest 一致，然后删除 `.part` 并解包。
没有使用预置缓存或手工替换归档。

## 3. 安装与启动

QA Activity 报告：

```text
PASS debian install/start
{phase=running, installed=true, sshPort=22355, distributionId=debian,
 distributionVersion=13, packageManager=apt, installSource=download,
 installedRootfsVersion=debian-13-arm64-20261202, ...}
```

`state.json`：

```json
{"distro":"debian","distroVersion":"13","architecture":"arm64","rootfsVersion":"debian-13-arm64-20261202","layoutVersion":1,"l2sLayout":"central-l2s-v1","generation":"63b41f53-18d3-4aa1-a202-ceb68968e543","sshPort":22355,"status":"running"}
```

`debian.log` 记录 `sshd.start`、`ssh.healthCheck`、`running`。

## 4. 真实 SSH 登录

```bash
ssh -F /dev/null -T -o BatchMode=yes -o StrictHostKeyChecking=yes \
  -o UserKnownHostsFile=/tmp/debian-guest-known-hosts -o HostKeyAlias=nimote-linux \
  -i /tmp/debian-guest-ed25519 -p 22355 root@127.0.0.1 \
  'echo DEBIAN_LOGIN_OK; id; uname -m; . /etc/os-release; echo $PRETTY_NAME; dpkg --print-architecture; git --version; ssh -V; dpkg --audit'
```

实际输出：

```text
DEBIAN_LOGIN_OK
uid=0(root) ...
aarch64
Debian GNU/Linux 13 (trixie)
arm64
git version 2.47.3
OpenSSH_10.0p2 Debian-7+deb13u4, OpenSSL 3.5.9 29 Sep 2026
DPKG_AUDIT_DONE
```

`dpkg --audit` 无输出，退出 0。

## 5. PTY

```text
/dev/pts/0
STDIN_TTY
STDOUT_TTY
40 100
DEBIAN_PTY_OK
```

## 6. 断开重连

```text
DEBIAN_SESSION_OPEN
--- reconnect
DEBIAN_RECONNECT_OK
Sat Dec  5 04:07:52 UTC 2026
```

## 7. App 重启后登录

force-stop 后重新启动 `DebianInstallQaActivity`：

```text
state: sshPort=22654, status=running
sshd.start / ssh.healthCheck / running
DEBIAN_RESTART_LOGIN_OK
aarch64
Debian GNU/Linux 13 (trixie)
/root
```

generation、RootFS 版本和 PRoot 布局均保持不变。

## 8. APK 原地升级

- 安装 Debian 的 APK：2073（新 QA 双公钥）。
- 升级到 2074（同一签名、同一包名）：`adb install -r` 成功。
- `firstInstallTime=2026-12-05 12:02:30`，`lastUpdateTime=2026-12-05 12:07:16`。
- generation `63b41f53-18d3-4aa1-a202-ceb68968e543`、RootFS
  `debian-13-arm64-20261202`、`central-l2s-v1` 保留。
- 升级后启动并 SSH 登录成功。

## 9. 范围与未执行项

- 真机是 arm64；**x86_64 Android 模拟器未运行**（本环境无 `/dev/kvm`、无 emulator/system-images）。
  因此 Debian amd64 只验证了构建、签名、哈希、compliance，未做 Android amd64 运行验收。
- 本次完整公网下载成功；没有在本次运行中刻意制造中断/断点续传。
  `RemoteRootfsSourceTest` 的断点/If-Range/镜像变更测试通过；设备端断点恢复
  仍是单独项。
- 没有发布 Stable；没有修改历史 `qa-rootfs-r2026.12.02.1`。
- 未修改正式包 `com.nimote.nimotecode`，未清理用户数据。

原始输出：[debian-qa-device/](debian-qa-device/)。
