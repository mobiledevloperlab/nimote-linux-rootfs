# RootFS 实际发布验收 — 2026-12-04 UTC

**未就绪。** 实现和验收改动已推送到 `master`。已通过 GitHub SSH 认证并由新 `ci-rootfs-*` tag 触发真实 Actions；未授权的 GitHub REST 操作未绕过。未创建新 QA 或 Stable，也未修改历史 `qa-rootfs-r2026.12.02.1` 或 NimoteCode。

## 真实 GitHub Actions 结果

| 运行 | 结果 |
| --- | --- |
| [47334036536](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47334036536) | Ubuntu、Debian 各双架构构建及各自源码包 job 通过；两个源码 Artifact 可见。此次完整矩阵整体失败，Kali rolling 的固定 InRelease 已变更，Alpine GitLab 返回 418。 |
| [47336295738](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47336295738) | 全矩阵实际执行，**6/8 构建、2/4 源码包**通过。Debian 与 Alpine 各双架构和源码包通过；Ubuntu、Kali 的 ARM64 job 失败，因缺 ARM64 清单，两者的源码包 job 未通过。Alpine 没有上传 RootFS 或源码归档。 |
| [47337496055](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47337496055) | Kali 独立验收：amd64 通过；换原生 ARM64 runner 后，`openssh-server` 安装仍因 `dpkg` 错误失败，所以 Kali 的双架构源码包仍未通过。 |

[公开 GitHub Jobs API 的逐项摘要（含较早运行）](evidence/2026-12-04/github-ci-summary.json)。Ubuntu 在较早真实运行通过，随后 ARM64 QEMU 运行出现 `double free or corruption`/退出 134，不能当作当前矩阵已通过；Debian 在两轮中均双架构及源码包通过，是首个新 QA 候选范围。Kali ARM64 的失败不能归因于 Alpine，也不能仅归因于 QEMU。

## 其他已执行检查

- **许可与源码：** Alpine 两架构各审计 51 包，33 个唯一源码版本；收集 75 条候选（65 份原始文件），两架构仍为 `review`。`alpine-base`、`alpine-baselayout` 和 `alpine-keys` 的固定源码目录无命名许可文本，需从 Alpine 核实；`ca-certificates*` 的 MPL 和 MIT 组件需分别复核。`libexpat` 和 `zstd-libs` 的过期源码映射已纠正；之前用上游真实输入重新打包并回读验证 87/87 项（SHA-256 `e1474ea13dc75f40781b11ee1b51f98c9523353b1c9c4b3605463da5505892da`，对应旧 GitLab 的已核实归档）。本轮修复 GitLab 418：实际下载并核验官方 GitHub 镜像，tag 包的 34,691 项规范化条目与旧归档相同，两份 commit 包逐字节相同；之后 Actions 的 Alpine 源码包 job 通过。[逐包审计](evidence/2026-12-04/alpine-license-audit.md) · [JSON 溯源](evidence/2026-12-04/alpine-license-audit.json)。
- **公网 QA：** 历史 QA 实际下载验签 4 个 manifest、8/8 归档字节数及 SHA-256 核验通过，也与该 tag 的 `SHA256SUMS` 一致。另对历史 Debian 单范围实际请求 GitHub API、验签 manifest，核对两个资产的 GitHub 元数据（这次未下载归档）。[历史字节验证](evidence/2026-12-04/legacy-qa-verification.json)。这些不代表新 QA 已发布。
- **本地测试：** `PYTHONPATH=/tmp/pyyaml-target PATH=/tmp/bin:$PATH bash scripts/verify-local.sh` 退出 0，仓库单测 **16/16**；含单发行版验收和拒绝范围外 Alpine 归档。NimoteCode 既有 checkout 定向 Gradle 单测 **25/25**（[JUnit 摘要](evidence/2026-12-04/client-junit-summary.json)），未改 bundled/download 配置或用户数据。
- **设备：** 多次 `adb reconnect offline` 和 `adb get-state` 后设备仍 `offline`；此容器没有 `/dev/bus/usb`、Android Emulator 或 `/dev/kvm`，未执行真机/模拟器用例。[设备验收清单](ARM64-ACCEPTANCE.md)。

## 未完成 / Blockers

1. 没有全量矩阵成功记录。Ubuntu ARM64 刷新复验、Kali ARM64 包安装和对应源码包仍需通过。Alpine 保留构建，禁公开分发直到许可材料齐全并复核。分发行版发布不会因其他发行版失败而被挡住。
2. REST dispatch 最初返回 401；用 SSH 对构建 tag 已能真实执行，但无法凭 SSH 配置 GitHub API Secrets、Environment 和保护。公开 API 仍显示无 Environment / Ruleset；没有验证仓库级 Secret 或 Immutable Releases 开关。维护者须按 [SETUP.md](../SETUP.md) 登录并配置，随后优先选 `distribution=debian` 创建新 QA。新 tag 的签名、上传、公网下载、客户端发现及安装尚未验收。
3. ARM64 真机需在 ADB 主机恢复 USB 授权；x86_64 需可用模拟器主机，两者均需走真实 QA 下载版。
4. 新 QA、设备证据和独立 Stable 公钥/Secret 未齐备。晋级 `verify_only=true` 路径尚未实跑，**0 对**已验收新 QA → Stable 哈希；按选定范围应核验 2 对或 6 对。Stable 配置见 [SETUP.md](../SETUP.md)；签名 Channel Index 不是首次 Stable 硬门槛。禁止正式发布 Stable。
