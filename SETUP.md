# RootFS 发布验收（仓库维护者）

本轮只发布经审核的新 **QA**，并验证 Stable 晋级；**不发布 Stable，不改历史 Release 或 tag**。Alpine 只构建和生成审计报告，合规通过前不上传 Alpine RootFS 或源码归档，也不发行新的公开 QA/Stable。`core` = Ubuntu、Debian、Kali；也可按单个发行版发布。

## 一次性配置

```bash
repo=mobiledevloperlab/nimote-linux-rootfs
gh auth login
gh auth status
```

SSH 可推送和触发 CI；`gh` 的 HTTPS 认证另外用于手动 dispatch、读取私有日志、配置 Settings 与 Secrets。用仓库管理员账户认证，不创建长期 PAT Secret，不使用付费外部服务。

| 位置 | 必需设置 |
| --- | --- |
| **General → Releases** | 启用 **Immutable Releases**。它不追溯历史版本；用新 QA Release 的 `immutable: true` 验证。 |
| **Branches / Rulesets** | 保护 `master`，要求 `Verify repository metadata` 通过、禁止强推及删除。Active tag 规则匹配 `refs/tags/qa-rootfs-r*` 和 `refs/tags/rootfs-r*`，限制更新、删除，不限制创建。 |
| **Environments → `rootfs-qa`** | 仅允许 `master` 手动发布；如用 SSH tag 方式，也允许 `qa-rootfs-r*` tag。 |
| **Environments → `rootfs-production`** | 仅允许 `master`，不允许 tag。独立 reviewer 可选；个人维护可用分支限制、显式确认和密钥隔离，不配置无法自审的门槛。 |
| **Actions** | 默认权限最小化；允许发布工作流按 jobs 声明申请 `contents: write`。只构建的 CI 不需密钥或写权限。 |

**只设置这两个 Environment Secrets：**

```bash
# 当前 QA 私钥；必须与 keys/qa-ed25519-public.b64 匹配。
# 旧 QA 公钥保留在 keys/qa-ed25519-public-legacy.b64，仅用于历史 manifest 验签。
python3 -m scripts.rootfs_release check-key --channel qa --private-key "$QA_PRIVATE_KEY_FILE"
gh secret set ROOTFS_QA_ED25519_PRIVATE_KEY_B64 -R "$repo" --env rootfs-qa < "$QA_PRIVATE_KEY_FILE"

# 独立 Stable 密钥，在离线机器生成；不要在工作树内生成。
python3 -m scripts.rootfs_release keygen --out /secure/offline/nimote-rootfs-stable
# 仅转移 ed25519-public.b64 到 keys/stable-ed25519-public.b64，核对指纹：
python3 -m scripts.rootfs_release public-fingerprint --public-key keys/stable-ed25519-public.b64
# 把公钥指纹写入 config/channels.json 的 channels.stable.publicKeyFingerprintSha256
# 和 keys/README.md，只提交公钥及指纹。
gh secret set ROOTFS_STABLE_ED25519_PRIVATE_KEY_B64 -R "$repo" --env rootfs-production < "$STABLE_PRIVATE_KEY_FILE"

python3 scripts/check_github_settings.py --repository "$repo"
```

私钥文件须 `0600`。工具接受 PEM 或 32 字节原始种子的 Base64。做两份加密离线备份；不用 `-b`，不把私钥放进 Git、日志、Artifact 或聊天。轮换时必须保留历史验签公钥（`keys/qa-ed25519-public-legacy.b64`），并同步更新客户端信任集合；旧客户端仍只信任旧 key，必须发布新客户端后才能验证新 QA。设置审计脚本不覆盖全部字段；核对 Settings 界面中的规则和 Environment 限制。

## 实际 CI（不发布）

```bash
qa=rYYYY.MM.DD.N  # 替换为未使用的 QA 版本
# 全量：4 distro × 2 ABI，及 4 份源码包生成；Alpine 不上传归档。
gh workflow run rootfs-build.yml -R "$repo" --ref master -f release_version="$qa"
# 无 REST 认证时可改用 SSH（两种方式择一）：
git -c core.sshCommand='ssh -o BatchMode=yes -o ProxyCommand=none' \
  push origin HEAD:"refs/tags/ci-rootfs-$qa"
# 单 distro 的只构建 tag 示例：ci-rootfs-debian-rYYYY.MM.DD.N

gh run watch "$RUN_ID" -R "$repo" --exit-status
gh run view "$RUN_ID" -R "$repo" --log > "ci-$RUN_ID.log"
```

`RUN_ID` 从 Actions 页面或 `gh run list` 取值。若全量未通过，可单独核对目标范围的两个 build job 和对应 source job；**不把范围外失败算作通过**。真实 CI 记录不能由本地单测替代。

## 新 QA 和设备验收

只在选定范围的双架构构建、源码生成和许可复核都通过、QA Secret 与保护配置就绪后操作。`dist` 允许 `core`、`ubuntu`、`debian`、`kali`，每个 QA tag/版本全局唯一。工作流要求范围内每份合规报告均 `pass`。

```bash
dist=core
gh workflow run create-qa-draft.yml -R "$repo" --ref master \
  -f release_version="$qa" -f distribution="$dist" \
  -f min_app_version_code=70 -f confirm=BUILD_QA
# 仅 core 可经 qa-rootfs-$qa tag 推送触发；ci-rootfs-* 不会发布。
gh run watch "$QA_RUN_ID" -R "$repo" --exit-status
gh api "repos/$repo/releases/tags/qa-rootfs-$qa" --jq '{tag_name,draft,prerelease,immutable}'
scope="$dist"; [[ "$dist" != core ]] || scope=ubuntu,debian,kali
python3 -m scripts.rootfs_release --distros "$scope" verify-remote --repository "$repo" \
  --channel qa --version "$qa" --public-key keys/qa-ed25519-public.b64 \
  --require-compliance-assets --require-source-bundles --require-channel-index
```

`70` 是示例，按实际测试 APK 的 versionCode 设置。保留运行日志，按 [设备清单](docs/ARM64-ACCEPTANCE.md)在已授权 ARM64 真机和 x86_64 Android emulator 上用 QA 下载版验收。先解除 ADB `offline`（解锁、重新插拔并确认 USB 调试授权）；模拟器主机需已有 Android Emulator/AVD 和可用的 `/dev/kvm`。不清理用户数据，不用模拟器替代真机。

## Stable 仅验收

前提：新 QA 在同一范围内通过设备验收，生产环境和独立 Stable 密钥就绪。**只运行 `verify_only=true` + `VERIFY_STABLE`。** 复用 QA 的 RootFS 和源码归档，签署 Stable distro manifest，不重建、不创建 tag 或 Release，只上传 SHA-256 对照报告。单发行版应有 2 对相同哈希，`core` 应有 6 对。签名 Channel Index 不是首次 Stable 验收门槛。

```bash
stable=rYYYY.MM.DD  # 替换为未使用的 Stable 版本
# dist 必须与 QA Release 的完整范围相同。
gh workflow run release-stable.yml -R "$repo" --ref master \
  -f qa_version="$qa" -f stable_version="$stable" -f distribution="$dist" \
  -f verify_only=true -f confirm=VERIFY_STABLE
gh run watch "$PROMOTION_RUN_ID" -R "$repo" --exit-status
gh run download "$PROMOTION_RUN_ID" -R "$repo" -n stable-archive-comparison -D promotion-evidence
```

Stable 下载版客户端构建须使用 `LOCAL_LINUX_ROOTFS_RELEASE_CHANNEL=stable`、`LOCAL_LINUX_ROOTFS_RELEASE_REPOSITORY=$repo`、`LOCAL_LINUX_ROOTFS_PUBLIC_KEY=<已复核的 Stable 原始公钥 Base64>`。不要改原有 bundled 构建或清除用户环境。没有公开 Stable 时，真实 Stable 在线发现与安装仍不可验收。
