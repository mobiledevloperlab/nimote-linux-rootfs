# Kali ARM64 OpenSSH 安装失败（单独记录）

日期：2026-12-04 UTC
工作流：`Build RootFS candidate matrix`
失败包：`openssh-server 1:10.6p2-1`（Kali rolling，arm64）
相关命令：`apt-get install ... openssh-server openssh-client git`

## 失败 1：QEMU user-mode

运行：[47336295738](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47336295738)
Job：`145052499899` / `build (kali, arm64, rolling, kali-minimal-arm64.tgz)`
Runner：`ubuntu-latest`（x86_64），QEMU `10.0.13+ds-0+deb13u1`
QEMU 包 SHA-256：`ca6ede739327a20ae5a3498230c8a3a9a072c586e131bc6bcc1201eb1725e336`

实际日志：

```text
Setting up openssh-server (1:10.6p2-1) ...
dpkg: error processing package openssh-server (--configure):
 old openssh-server package postinst maintainer script subprocess failed with exit status 134
Errors were encountered while processing:
 openssh-server
E: Sub-process /usr/bin/dpkg returned an error code (1)
```

`exit status 134` 表示 postinst 子进程收到 `SIGABRT`（与同一轮日志中的 `Aborted (core dumped)` 一致）。

## 失败 2：原生 ARM64 runner 复验

运行：[47337496055](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47337496055)
Job：`145056563447` / `build (kali, arm64, rolling, kali-minimal-arm64.tgz)`
Runner：`ubuntu-24.04-arm`（原生 ARM64，非 QEMU）

实际日志：

```text
Setting up openssh-server (1:10.6p2-1) ...
dpkg: error processing package openssh-server (--configure):
 old openssh-server package postinst maintainer script subprocess failed with exit status 1
Errors were encountered while processing:
 openssh-server
E: Sub-process /usr/bin/dpkg returned an error code (1)
```

同一轮 Kali **amd64** job `145056563374` 通过，因此问题限定在 ARM64 的 `openssh-server` postinst；原生 ARM64 上 exit 1 而不是 134，说明不只是 QEMU 内存损坏。

## 日志中的附加上下文

```text
ucf failed to preconfigure, with exit status 128
```

该行出现在安装 `ucf` 时，随后 `openssh-server` postinst 失败。不能仅凭这一行判定根因；需要保留 postinst 的实际 stderr/维护者脚本输出并单独复现。

完整日志：

- [kali-arm64-qemu-job-145052499899.log](kali-arm64-qemu-job-145052499899.log)
- [kali-arm64-native-job-145056563447.log](kali-arm64-native-job-145056563447.log)

## 结论与边界

- Kali amd64 通过；Kali ARM64 两轮（QEMU 与原生）均在 `openssh-server` 配置阶段失败。
- 因此 Kali ARM64 不能作为本轮 QA 候选，也不能因为 Debian 通过而把 Kali 算作通过。
- 未修改 Kali 构建脚本、APT pin 或历史 Release；未发布 Kali 新 QA/Stable。
