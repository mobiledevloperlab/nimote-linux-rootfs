# 生产验收报告 — 2026-12-04 UTC

**结论：未就绪。** 未改动历史 QA Release，未创建、签名或发布 Stable。本轮改动在本地工作树；现有 GitHub 运行记录不覆盖这些改动。

| 验收项 | 已核实结果 | 剩余 blocker |
| --- | --- | --- |
| Alpine 许可/版权 | 两份实际本地 RootFS 各审计 51 个二进制包，33 个唯一源码版本。两架构均 0 个已交付的逐包文本；收集 75 条原始源码候选（65 份唯一文件）并保留来源、路径、SHA-256；两份 `overall` 仍为 `review`。 | 逐包确认义务/版权、补齐已确认真实文本并在实际候选上重新审计。`alpine-base`（`alpine-release`）、`alpine-baselayout`（含 `-data`）、`alpine-keys` 的固定源码目录未检出命名许可文本；需从 Alpine 确认适用文本、持有人及范围。`ca-certificates*` 的 MPL 组件声明与 MIT 覆盖需分别核实；源码包中 `posixtz` 有 LGPL 声明，APKBUILD 将其安装到未出现在此次镜像清单的 `tzdata-utils`，不能把源码候选误当作已安装文件。其他命中亦不是合规批准。 |
| Alpine 对应源码 | 发现原先所谓完整映射把 `libexpat 2.11.0-r0` 和 `zstd-libs 1.6.0-r1` 指向 `2.10.0-r0` 和 `1.5.7-r0`。已按 APK DB 的 `c:` 固定两份 aports 提交归档并核对版本；两架构各 51/51 已解析。真实上游字节重新打包并回读验证 87/87 项，163,397,287 bytes，SHA-256 `e1474ea13dc75f40781b11ee1b51f98c9523353b1c9c4b3605463da5505892da`。 | 新 CI 需重新验证所有发行版的源码包；旧 Alpine 源码包不应当成对应源码证据。 |
| GitHub Actions 8+4 | 公网 API 确认 [47311235046](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47311235046) 成功，但仅是 `2050660` 的元数据检查。候选构建 workflow 的公开 runs API 返回 `total_count: 0`。实际 dispatch 请求返回 **HTTP 401**；工作区未提供可用的 GitHub 认证。 | 合入验收改动后由管理员 dispatch，记录 8 个 build、4 个 source job 和产物。没有用本地或模拟运行替代。 |
| QA 发布全链路 | 既有 QA 真实公网发现命中 `qa-rootfs-r2026.12.02.1`；下载并验签 4 个 manifest，8/8 归档字节数及 SHA-256 与签名 payload 和发布的 `SHA256SUMS` 一致。[逐项 SHA-256](evidence/2026-12-04/legacy-qa-verification.json)。 | 历史 QA 没有新签名 Channel Index、新合规材料和源码包，不能作为新 QA 的签名/上传或晋级证据。需配置 QA 密钥和环境，等许可审查后发新 QA，并验证真实客户端发现/安装。 |
| QA → Stable | `verify_only=true` 路径已接入原晋级工作流；复用 QA RootFS/源码包、重新签名元数据、输出 8 对 SHA-256，不创建 release/tag。 | 未执行，**0/8 实测比较**：无合格新 QA、无 Stable 公钥/密钥、无已配置的生产环境。 |
| NimoteCode | 只读检查 `e1f7f73c86bbd8c02085fa71a31ef6f01b036eec`。QA 构建配置钉 QA key；Stable 构建须绑定独立 Stable key。客户端走 GitHub Releases API + distro manifest，**不消费签名 Channel Index**。现有环境的 APK 升级与切换 RootFS 镜像是不同场景。客户端 Gradle 定向单测 **25/25** 通过。 | Stable APK、真实 Stable 在线发现/下载/安装/升级均未验收；不以单测或现有 QA 代替。若签名 Index 必须由客户端消费，需另立范围；未修改客户端。 |
| ARM64 / x86_64 设备 | ARM64 候选设备为 `offline`，`adb get-state` 报 `error: device offline`；已整理 [设备矩阵和自动化能力](ARM64-ACCEPTANCE.md)。 | ARM64 真机和 x86_64 emulator 的本次候选验收未执行。 |
| GitHub 发布保护 | 匿名 API：Environments 为空、Rulesets 为空，分支保护和 Immutable Releases 状态接口返回 401。既有 QA Release API 的 `immutable` 为 `false`（不代表新 Release 的仓库开关状态）。 | 管理员确认并配置 Secrets、Environment、Rulesets、分支保护、Immutable Releases；不能凭匿名查询判断 Secret 是否已在其他作用域配置。 |

## 执行记录

- `PYTHONPATH=/tmp/pyyaml-target PATH=/tmp/bin:$PATH bash scripts/verify-local.sh`：退出 0；单测 15/15，配置、Python、Shell、YAML 和 actionlint 检查通过。最初未加 PyYAML 路径的运行因缺依赖失败，修正环境后重跑。`git diff --check` 通过。
- 本机 Alpine 原始输入为 `/tmp/nimote-full/artifacts/alpine-{arm64,amd64}/alpine-minimal-*.tgz`。执行 `compliance`、`enrich-alpine`、`source-bundle`；随后对包内 87 项逐一核对大小/哈希，运行 `python3 -m scripts.audit_alpine_licenses --evidence /tmp/nimote-accept/alpine --sources /tmp/nimote-accept/sources/source-files --output /tmp/nimote-accept/audit`。证据：[逐包表](evidence/2026-12-04/alpine-license-audit.md)、[机器可读溯源](evidence/2026-12-04/alpine-license-audit.json)。未经修改的候选文本在本地 `/tmp/nimote-accept/audit/materials/`，可用上述命令从已验证的源码重生成；下次真实 CI 也会输出 `alpine-license-audit` Artifact。根文件系统 tar 清单未检出常见许可/版权文件名或 `/usr/share/doc/`，不是简单漏扫 Alpine 的 docs 路径。未使用通用 SPDX 模板替代包级声明。
- 公网复验：`python3 -m scripts.rootfs_release verify-remote --repository mobiledevloperlab/nimote-linux-rootfs --channel qa --version r2026.12.02.1 --public-key keys/qa-ed25519-public.b64`，退出 0；另下载同 tag 的 `SHA256SUMS` 并比较 8 项。
- NimoteCode `android/`：`./gradlew --offline :app:testDebugUnitTest --tests '*GitHubReleaseIndexTest' --tests '*RemoteRootfsSourceTest' --tests '*RootfsReleaseTest' --tests '*RootfsInstallerTest'`；实际执行 `:app:testDebugUnitTest`，JUnit XML 分别记录 2、6、4、13 个，0 failures/errors/skips，`BUILD SUCCESSFUL`。[JUnit 摘要](evidence/2026-12-04/client-junit-summary.json)。这是本地客户端单测，不是公网 App E2E。

管理员的实际配置及运行命令见 [SETUP.md](../SETUP.md)。
