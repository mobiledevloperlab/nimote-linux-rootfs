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
- **设备：** 后续无线 ADB 已连接 ARM64 真机。隔离下载版发现历史 QA 并验签；公网下载中断，重试遇到 GitHub DNS 失败。使用等哈希的官方缓存验证了 Ubuntu 安装和 Guest 基本命令；App SSH 启动失败。隔离 APK 原地升级保留 Guest 数据。[真机补验记录](evidence/2026-12-04/arm64-device-followup.md)。本机未执行 x86_64 模拟器。

## 未完成 / Blockers

1. 没有全量矩阵成功记录。Ubuntu ARM64 刷新复验、Kali ARM64 包安装和对应源码包仍需通过。Alpine 保留构建，禁公开分发直到许可材料齐全并复核。分发行版发布不会因其他发行版失败而被挡住。
2. REST dispatch 最初返回 401；用 SSH 对构建 tag 已能真实执行，但无法凭 SSH 配置 GitHub API Secrets、Environment 和保护。公开 API 仍显示无 Environment / Ruleset；没有验证仓库级 Secret 或 Immutable Releases 开关。维护者须按 [SETUP.md](../SETUP.md) 登录并配置，随后优先选 `distribution=debian` 创建新 QA。新 tag 的签名、上传、公网下载、客户端发现及安装尚未验收。
3. ARM64 真机 SSH 已在解锁/awake 状态下通过（启动、真实登录、PTY、断开重连、App 重启、短时间后台）；此前失败与锁屏/离线状态强相关。手机完整公网下载/断点恢复仍需在新 QA 发布后重跑。x86_64 仍需可用模拟器主机。
4. 新 QA、设备证据和独立 Stable 公钥/Secret 未齐备。晋级 `verify_only=true` 路径尚未实跑，**0 对**已验收新 QA → Stable 哈希；按选定范围应核验 2 对或 6 对。Stable 配置见 [SETUP.md](../SETUP.md)；签名 Channel Index 不是首次 Stable 硬门槛。禁止正式发布 Stable。

## 2026-12-04 追加轮次（22:00–23:00 UTC）

本轮目标是把 Debian 13 作为首个完整 QA 候选。实际结果：Debian 构建与合规生成已通过，但 QA Draft 被签名 Secret 缺失阻断；真机 SSH 仍未通过，设备随后离线。

### 1. GitHub 配置与 Secret

只读 API 审计结果：`environments` 为 0，`actions/secrets` 为 0，`immutable-releases` 为 `enabled: false`，`master` 无分支保护，`rulesets` 为空，`rootfs-qa`/`rootfs-production` 均不存在。当前环境没有 `ROOTFS_QA_ED25519_PRIVATE_KEY_B64`，也没有找到与已提交 QA 公钥指纹 `9eb9f82652b3e3847f7c6561999131bb061e013304ec863a4f6eb34b10d3f2de` 匹配的既有私钥。按 SETUP.md 不得生成新 QA 密钥替代。

因此**没有触发 `create-qa-draft`，没有创建 Debian QA Draft，没有签名、上传或发布新 QA**。Secret 值不可读回，必须由管理员用既有离线 QA 私钥配置。完整命令、API 原始响应和管理员步骤见 [配置审计](evidence/2026-12-04/github-settings-and-secret-audit.md)。

发布列表复核：仓库仍只有历史 `qa-rootfs-r2026.12.02.1`（public/prerelease，21 个 assets，tag 对象 `f796e048b20171b1be87e8692ef52130c01615f3`）；没有新 Release，没有 Stable。本轮新建的 `ci-rootfs-debian-r2026.12.04.7` 只是 build-only tag，不产生 Release。

### 2. Debian build-only 真实 CI

新 tag `ci-rootfs-debian-r2026.12.04.7` 触发 [运行 47355451708](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47355451708)：

- `plan` success；
- Debian arm64 job `145118743499` success；
- Debian amd64 job `145118743593` success；
- `sources (debian)` job `145120641455` success。

两个架构的 compliance 均为 `overall: pass`、`blockers: []`，各 202 个包、202 个 SBOM components、202 个对应源码包、220 个许可证文件。归档 SHA-256：

- arm64 `9cc99e3787663def9c0fcbcf88edb8721d2a477c710a16288fe6ba3907e1aa43`（110,466,553 bytes）
- amd64 `cfafe16cd572aedce61dac3694306d29795063967763a8ac5e99d3c1eaa1cdb4`（110,722,239 bytes）

证据：[Debian build-only 记录](evidence/2026-12-04/debian-build-47355451708.md) 和 [evidence 文件](evidence/2026-12-04/debian-build-47355451708/)。这是 **build-only**，不是 QA Release；本环境未完整下载 109 MB archive artifact，归档 SHA-256 来自构建 job 的 compliance 输出，客户端安装与真机验收未执行。

### 3. 客户端定向测试

`cd android && ./gradlew --offline :app:testDebugUnitTest` 定向运行 6 个 Linux 测试套件：30 tests，0 failures，0 errors，1 skipped（`HostSshConfigurationTest` 因本机缺少可执行的 `/usr/sbin/sshd` 跳过）。覆盖下载断点/If-Range/镜像变更/回滚保护、sshd 配置、LAN SSH、多发行版和 PRoot 参数。见 [JUnit 摘要](evidence/2026-12-04/client-targeted-junit-2026-12-04.json) 与 [Gradle 日志](evidence/2026-12-04/client-targeted-gradle-2026-12-04.log)。

### 4. ARM64 真机 SSH

在已安装 Ubuntu 的隔离 QA 包上复现生产 `start()`：5 次尝试均 `sshd.start` 后约 25–30 秒 `proot.shutdown`，最终 `sshdStartupFailed`（`LinuxEnvironmentRuntime.kt:518`）。手工使用相同 PRoot/sshd 配置：host key 加载成功，`sshd -t` 通过，`/proc/net/tcp` 显示 `127.0.0.1:22495` LISTEN，但客户端连接收不到 `SSH-2.0-` banner，sshd 日志没有 `Connection from`。随后设备从 ADB 掉线，`adb connect` 多次失败。未完成真实 SSH 登录、PTY、断开重连。详见 [真机补验](evidence/2026-12-04/arm64-device-followup.md)。

### 5. 其他发行版单独记录

- Ubuntu ARM64 QEMU 内存损坏：[单独记录](evidence/2026-12-04/ubuntu-arm64-qemu-memory-corruption.md)，运行 47336295738 / job 145052500003，`double free or corruption`、exit 134；同 commit 较早运行 47334036536 的 Ubuntu ARM64 通过，属于间歇性问题。
- Kali ARM64 OpenSSH 安装失败：[单独记录](evidence/2026-12-04/kali-arm64-openssh-install.md)，QEMU job 145052499899 与原生 ARM64 job 145056563447 均在 `openssh-server 1:10.6p2-1` postinst 失败；amd64 通过。

### 6. Alpine

[续查记录](evidence/2026-12-04/alpine-audit-continuation.md)：`alpine-baselayout`、`alpine-keys`、`alpine-base` 的固定 aports 目录没有命名许可证正文，只有 APKBUILD 的 `license=` 声明；`ca-certificates` 的 MPL/MIT 覆盖仍需人工复核。两架构仍为 `review`，未公开分发 Alpine RootFS/源码，未提升任何状态。

### 本轮结论

Debian 13 的**构建、SBOM、notices、对应源码和合规门已通过真实 CI**，但**没有完成 QA 端到端验收**：缺 `rootfs-qa` Environment 和既有 QA 签名 Secret，因而无法生成签名 manifest、QA Draft、公网下载、客户端发现/安装和真机 SSH/PTY。真机 SSH 另有未解决故障，设备当前离线。没有创建新 QA/Stable，没有修改历史 `qa-rootfs-r2026.12.02.1`，没有修改 NimoteCode 源码或用户数据。

本轮证据提交 `60ac233` 已推送；`Verify repository metadata` 运行 [47358455993](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47358455993) 成功。

### 2026-12-04 15:13 UTC 发布保护配置更新

使用已登录的 `gh` 完成非 Secret 配置：

- Immutable Releases：`enabled: true`
- 创建 `rootfs-qa`、`rootfs-production` Environment
- `rootfs-qa` 允许 `master` 与 `qa-rootfs-r*` tag；`rootfs-production` 只允许 `master`
- `master` 分支保护：要求 `Verify repository metadata`，禁止强推/删除，管理员同样受限
- tag ruleset `28758797`：限制 `qa-rootfs-r*`、`rootfs-r*` 的更新和删除，不限制创建
- `scripts/check_github_settings.py`：exit 0，blockers=[]

仍阻断：`rootfs-qa/secrets` 为 0，没有 `ROOTFS_QA_ED25519_PRIVATE_KEY_B64`，也没有匹配既有 QA 公钥的私钥。发布保护已就绪，但 Debian QA Draft 仍不能创建。已搜索 `/workspace/nimotecode`、`/workspace`、本地 Git 历史、悬挂对象和 `/home/dev/.ssh`，未找到匹配私钥；`nimotecode` 中只有 RSA 公开证书、指向不存在 JKS 的 Android 上传签名配置和不匹配的 SSH 私钥。详见 [配置审计](evidence/2026-12-04/github-settings-and-secret-audit.md)、[配置后响应](evidence/2026-12-04/github-settings-after-config.json) 和 [私钥搜索记录](evidence/2026-12-04/qa-key-search.md)。


### 2026-12-04 23:49 UTC ARM64 SSH 复测通过

设备 PKG110 / Android 16 / arm64-v8a，隔离 QA 包 `com.nimote.nimotecode.prootqa` versionCode 2071。设备 `isKeyguardShowing=false`、`mWakefulness=Awake`。

- 生产 `start()`：`state.json` 为 `status=running`、`sshPort=22100`；`runtime.log` 记录 `sshd.start`、`ssh.healthCheck`、`running`。
- 真实 SSH 登录：`LOGIN_OK`，`uid=0(root)`，`aarch64`，`Ubuntu 24.04.4 LTS`。
- PTY：`/dev/pts/0`、`STDIN_TTY`、`STDOUT_TTY`、`stty size` 为 `40 100`。
- 断开重连：`SESSION_OPEN` 后终止客户端，重新连接得到 `RECONNECT_OK`。
- App 进程被杀后重启：force-stop 后无 PRoot/sshd；重启后自动启动，新端口 22193，`RESTART_LOGIN_OK`。
- 短时间后台 20 秒：`status=running`、进程仍在、`BACKGROUND_OK`。
- 说明：`EnvironmentUpgradeQaActivity mode=verify` 在 SSH 启动后因未预置升级 fixture 报 `bootstrapFailed`，不是 SSH 启动失败；真实登录使用主机 OpenSSH 连接 App 的 guest sshd，未做 Flutter UI 终端自动化。

因此 SSH 启动 blocker 已解除；发布 blocker 仍是 `rootfs-qa` 缺少既有 QA 签名 Secret，新 Debian QA 仍未创建。证据：[SSH 复测](evidence/2026-12-04/arm64-ssh-success.md) 和 [原始输出](evidence/2026-12-04/arm64-ssh/)。

## 2026-12-05 Debian 13 ARM64 QA 端到端通过

新 QA `qa-rootfs-r2026.12.04.12` 已发布（immutable prerelease，23 assets）。PKG110 / Android 16 / arm64-v8a 真机使用隔离 QA APK 2074：

- 客户端发现 `qa-rootfs-r2026.12.04.12`，公网下载 Debian arm64 `110,471,745` bytes；
  SHA-256 `4bdf42b0559fdc6844f06799f8c95f2849118e3ea5d93bf561a1e684d1c87fe6`
  与签名 manifest 一致。
- 解包、bootstrap、sshd 启动、health check 通过，`state=running`。
- 真实 SSH 登录通过：Debian GNU/Linux 13 (trixie)、aarch64、OpenSSH 10.0p2、
  Git 2.47.3、`dpkg --audit` 无输出。
- PTY `/dev/pts/0`、`stty 40 100` 通过；断开重连通过。
- App force-stop 后重启，sshd 以新端口重新启动，`DEBIAN_RESTART_LOGIN_OK`。
- APK 2073→2074 原地升级成功，Debian environment、RootFS
  `debian-13-arm64-20261202`、generation `63b41f53-18d3-4aa1-a202-ceb68968e543`、
  `central-l2s-v1` 全部保留。
- 新 QA manifest 用新 QA 公钥验签成功，legacy 公钥验证失败（轮换预期）；
  channel index、SHA256SUMS 和 GitHub asset digest 全部匹配；两架构 compliance `pass`。

**Debian amd64 仍未做 Android x86_64 运行验收**（无模拟器/设备）；设备端刻意的下载中断/断点续传/DNS 故障恢复仍未复测。Stable 未发布。

证据：[Debian QA 真机验收](evidence/2026-12-05/debian-qa-device-acceptance.md)、[原始输出](evidence/2026-12-05/debian-qa-device/)、[密钥轮换影响](evidence/2026-12-04/qa-key-rotation.md)。

### 2026-12-05 post-release 归档复验

运行 [47477316522](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47477316522)（`Post-release RootFS verification`，`channel=qa`、`release_version=r2026.12.04.12`、`distribution=debian`、`download_archives=true`）成功。GitHub Actions 实际下载了两个 Debian 归档并验证签名 manifest、channel index、compliance、对应源码包和 SHA-256：

- arm64 `4bdf42b0559fdc6844f06799f8c95f2849118e3ea5d93bf561a1e684d1c87fe6`
- amd64 `2f230d99d43e1fad9e9d6cab547d474e56a0c8985b8584b1ae2b1068136688fa`

这补足了本机因下载速度过慢未完成的两架构归档字节复验。证据：[post-release 记录](evidence/2026-12-05/post-release-verify-47477316522.md)。

### 需要人工处理

1. Debian amd64 的 Android 运行验收：当前无 `/dev/kvm`、无 Android Emulator/system-images、无 x86_64 设备；需提供可用模拟器/设备安装 APK 2074 并跑 Debian QA Activity。
2. 设备端下载中断/断点续传/DNS 故障注入：PKG110 Wi-Fi 的 IPv6 无路由，App 访问 `api.github.com` 间歇 TLS abort；需要稳定 IPv4 网络或明确授权临时修改设备网络设置。
3. Flutter 终端 UI 自动化：已用主机 OpenSSH 完成真实登录/PTY/重连，但没有 UI 自动化驱动 Flutter 终端页面。
4. Stable：未发布、无独立 Stable key/Secret；需要单独 ceremony 和 `verify_only=true` + `VERIFY_STABLE` 授权。

## 2026-12-05 Debian amd64 x86_64 模拟器验收与故障恢复

使用 Android Emulator 37.3.10、`system-images;android-30;default;x86_64`（Android 11 / API 30 / x86_64），KVM 被容器设备 cgroup 禁止，使用 TCG（`ANDROID_I_WANT_MY_TCG=yes -accel off`）。隔离 QA APK 2075（x86_64）安装成功。

- 客户端发现 `qa-rootfs-r2026.12.04.12`，下载 Debian amd64 `110,727,387` bytes；
  SHA-256 `2f230d99d43e1fad9e9d6cab547d474e56a0c8985b8584b1ae2b1068136688fa` 与 manifest 一致。
- 下载中断→续传实测：`.part` 1,489,113 → 3,586,265 → 4,700,377 → 5,610,265 →
  15,810,965 bytes，重启后从已有大小继续，未归零。
- 断网恢复实测：关闭 Wi-Fi/移动数据后 App 报 `networkUnavailable`，`.part` 保留
  15,810,965 bytes；恢复网络后继续下载并完成。
- 安装/启动报告 `PASS debian install/start`，RootFS `debian-13-amd64-20261202`，
  generation `e7286b77-eb4c-4877-85f7-6b0d8abf3a71`。
- 真实 SSH 登录、PTY、断开重连、App 重启后登录全部通过：
  Debian 13 trixie、x86_64、OpenSSH 10.0p2、Git 2.47.3、`dpkg --audit` 无输出。
- Flutter 主界面终端 UI 自动化未完成：Local Linux 页面显示 Debian 已安装/Stopped，
  但点击进入终端受付费 entitlement 限制（`rcEntitled=false`、`canAccessPremium=false`、
  `requiresOnlineVerification=true`），且 TCG 下主界面出现 ANR。需要 entitled 测试账号/
  测试 entitlement 构建，或 KVM 主机。

证据：[Debian amd64 模拟器验收](evidence/2026-12-05/debian-amd64-emulator-acceptance.md)、[原始输出](evidence/2026-12-05/debian-amd64-emulator/)。
