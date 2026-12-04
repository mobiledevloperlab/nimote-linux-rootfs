# Ubuntu ARM64 QEMU 内存损坏（单独记录）

日期：2026-12-04 UTC
工作流：`Build RootFS candidate matrix`
运行：[47336295738](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47336295738)
失败 job：`145052500003` / `build (ubuntu, arm64, 24.04, ubuntu-minimal-arm64.tgz)`
失败步骤：`Build ubuntu/arm64`
Runner：`ubuntu-latest`（x86_64），ARM64 通过 QEMU user-mode 构建
QEMU：`8.2.2+ds-0ubuntu1.20`，`qemu-aarch64-static`
QEMU 包 SHA-256：`c01b8a0b2233ebe3b506f3275bf6c8c74f16c11e59d84cda69456eac1d37c87a`

## 实际命令

工作流实际执行的构建入口：

```bash
QEMU_AARCH64="$RUNNER_TEMP/qemu-8/usr/bin/qemu-aarch64-static" \
  bash scripts/build/build-rootfs.sh ...
```

失败行由 workflow 的失败摘要步骤提取：

```bash
while IFS= read -r line; do printf '::error::%s\n' "${line//%/%25}"; done < <(
  grep -Ei '^(E:|err:|error|failed)|killed|corruption|aborted|no space' rootfs-build.log | tail -n 5
)
```

## 实际结果

日志中重复出现：

```text
double free or corruption (out)
Aborted (core dumped)
malloc(): corrupted top size
Aborted (core dumped)
```

关键时间点：

```text
2026-12-04T12:42:05.3588609Z double free or corruption (out)
2026-12-04T12:42:05.6540272Z Aborted (core dumped)
2026-12-04T12:42:57.6937060Z double free or corruption (out)
2026-12-04T12:42:57.9639977Z Aborted (core dumped)
2026-12-04T12:46:02.7308143Z Aborted (core dumped)
2026-12-04T12:46:03.4391678Z ##[error]build-rootfs exited 134
```

最终 workflow 报 `Process completed with exit code 134`。

完整 job 日志：[ubuntu-arm64-qemu-job-145052500003.log](ubuntu-arm64-qemu-job-145052500003.log)

## 结论与边界

- 这是 **Ubuntu ARM64 在 QEMU user-mode 下** 的构建失败，不是 Debian。
- 同一仓库较早的运行 [47334036536](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47334036536) 中，Ubuntu ARM64 job `145044787313` 通过；因此该失败是间歇性/环境相关的，不能据此认定 Ubuntu ARM64 永久不可构建，也不能把较早的通过当作本轮全矩阵通过。
- 未修改 Ubuntu 构建脚本、QEMU pin 或历史 Release。
- 未在 x86_64 Android 模拟器或 ARM64 真机上复核此 QEMU 构建失败。
