# RootFS 生产验收配置（仓库管理员）

**本次只验收，不发布 Stable。保留 `qa-rootfs-r2026.12.02.1`，不要改动、删除或复用该 tag。** 当前阻断项与执行记录见 [生产验收报告](docs/PRODUCTION-ACCEPTANCE.md)。

## 1. GitHub 配置

```bash
repo=mobiledevloperlab/nimote-linux-rootfs
gh auth login
gh auth status
bash scripts/verify-local.sh  # Python 3.12+、cryptography、PyYAML、actionlint、shellcheck
```

将验收变更通过 PR 合入 `master`。在 GitHub **Settings** 中配置：

| 位置 | 配置 |
| --- | --- |
| Branch protection / Branch ruleset | 保护 `master`，要求 PR 和 `Verify repository metadata` 通过，禁止强推、删除；管理员也遵守。 |
| Tag ruleset | Active，匹配 `refs/tags/qa-rootfs-r*` 和 `refs/tags/rootfs-r*`，限制 **更新及删除**，不限制创建，不给常规发布流程绕过权限。不要改写已有 tag。 |
| General → Releases | 开启 **Immutable Releases**。用新 QA Release 的 `immutable` 字段验证；此设置不会补锁历史 Release，不要为此重发历史 QA。 |
| Environments → `rootfs-qa` | 允许 `master` 手动发布；如保留 tag 触发方式，也允许 `qa-rootfs-r*` tag，仅由管理员给评审后的提交打 tag。建议加 required reviewer。 |
| Environments → `rootfs-production` | 仅 `master` 分支，不允许 tag；配置 required reviewer（有独立复核人时禁用自审），不允许管理员绕过可用的保护。 |
| Actions | 保持默认 token 最小权限；确认仓库策略允许 workflow 声明的 `contents: write`（QA/将来的正式发布）。候选构建只读。无需另建 PAT Secret，也不增加付费服务。 |

```bash
python3 scripts/check_github_settings.py --repository "$repo"
gh api "repos/$repo/rulesets"
gh api "repos/$repo/environments/rootfs-qa"
gh api "repos/$repo/environments/rootfs-production"
gh api "repos/$repo/branches/master/protection"
```

请逐项核对实际设置（含规则匹配、reviewers 和 Immutable Releases 开关）；审计脚本不覆盖全部字段。权限不足或功能不可用应记录为 blocker，而非放宽保护。

## 2. 签名密钥与 Environment Secrets

| Environment | Secret | 值 |
| --- | --- | --- |
| `rootfs-qa` | `ROOTFS_QA_ED25519_PRIVATE_KEY_B64` | 现有 QA 密钥；必须匹配 `keys/qa-ed25519-public.b64`。先检查匹配，不能替换公钥来通过。 |
| `rootfs-production` | `ROOTFS_STABLE_ED25519_PRIVATE_KEY_B64` | 独立 Stable 密钥；不得复用 QA。仅在离线仪式、评审和生产环境保护完成后设置。 |

在可信离线机器生成 Stable 密钥并做两份加密备份，私钥只读入授权的 Secret，不得出现在命令参数、Git、日志或 Artifact。工具接受 `0600` PEM 或 32 字节原始种子的 Base64：

```bash
# 离线执行（不要指向工作树）
python3 -m scripts.rootfs_release keygen --out /secure/offline/nimote-rootfs-stable
# 只把 ed25519-public.b64 安全转移至工作树的 keys/stable-ed25519-public.b64 后：
python3 -m scripts.rootfs_release public-fingerprint --public-key keys/stable-ed25519-public.b64
```

独立核对指纹，更新 `config/channels.json` 的 `channels.stable.publicKeyFingerprintSha256` 和 `keys/README.md`，只提交公钥与指纹。用已核对的本地密钥文件或安全输入设置 Secret（不使用 `-b`）：

```bash
gh secret set ROOTFS_QA_ED25519_PRIVATE_KEY_B64 -R "$repo" --env rootfs-qa < "$QA_PRIVATE_KEY_FILE"
gh secret set ROOTFS_STABLE_ED25519_PRIVATE_KEY_B64 -R "$repo" --env rootfs-production < "$STABLE_PRIVATE_KEY_FILE"
gh secret list -R "$repo" --env rootfs-qa
gh secret list -R "$repo" --env rootfs-production
```

轮换是客户端信任变更：先安排客户端换钉公钥，保留历史验签公钥，撤销旧 Secret。详见 [KEY-CEREMONY.md](docs/KEY-CEREMONY.md)。

## 3. 实际 CI 与 QA 发布验收

先在 `master` 执行无发布、无需签名密钥的真实 Actions。`qa` 变量用一个未使用的版本；不推旧 tag。为每个 `RUN_ID` 归档 Actions URL、jobs/steps、产物名和日志。

```bash
qa=rYYYY.MM.DD.N  # 替换成未使用的 QA 版本
# 预检：8 个构建 job、4 个 source job、Alpine audit artifact；不创建 Release
gh workflow run rootfs-build.yml -R "$repo" --ref master -f release_version="$qa"
gh run list -R "$repo" --workflow rootfs-build.yml --limit 5
gh run watch "$RUN_ID" -R "$repo" --exit-status
gh run view "$RUN_ID" -R "$repo" --log > "ci-$RUN_ID.log"
gh run download "$RUN_ID" -R "$repo" -n alpine-license-audit -D "audit-$RUN_ID"
```

仅在对应源码和许可交付经审核、预检成功且 QA 密钥就绪时，发新 QA。核对 Actions 的 `headSha` 是已评审提交，同样保留完整日志。设置实际客户端支持的 `min_app_version_code`（示例 `70`）。该流程会重新构建 **QA**，并验签、上传及重新下载验证发布后的内容。

```bash
gh workflow run create-qa-draft.yml -R "$repo" --ref master \
  -f release_version="$qa" -f min_app_version_code=70 -f confirm=BUILD_QA
gh run list -R "$repo" --workflow create-qa-draft.yml --limit 5
gh run watch "$QA_RUN_ID" -R "$repo" --exit-status
gh run view "$QA_RUN_ID" -R "$repo" --log > "qa-$QA_RUN_ID.log"
gh api "repos/$repo/releases/tags/qa-rootfs-$qa" --jq '{tag_name,draft,prerelease,immutable}'
python3 -m scripts.rootfs_release verify-remote --repository "$repo" \
  --channel qa --version "$qa" --public-key keys/qa-ed25519-public.b64 \
  --require-compliance-assets --require-source-bundles --require-channel-index \
  | tee "qa-$qa-verification.json"
```

然后在真实设备上完成 [ARM64 验收](docs/ARM64-ACCEPTANCE.md)（另做 AMD64 emulator，不以此代替 ARM64）。

## 4. QA → Stable 仅验收，不创建 Release

新 QA 的 8 份合规报告均为 `pass`、真机验收通过、独立 Stable key 和生产环境就绪后，**只允许运行 `verify_only=true` + `VERIFY_STABLE`**。它从 QA 下载并复用 8 个 RootFS 和 4 个源码归档，验证全部签名/校验和、重新生成 Stable 元数据并签名，逐个比较 8 对 SHA-256；不重建，不创建 tag/draft/release，也不上传 Stable 签名或包（只上传比较报告）。不使用历史 QA 做验证。

```bash
stable=rYYYY.MM.DD  # 替换成全新、未占用的 Stable 版本
# 不要使用正式发布的 confirmation
gh workflow run release-stable.yml -R "$repo" --ref master \
  -f qa_version="$qa" -f stable_version="$stable" -f verify_only=true -f confirm=VERIFY_STABLE
gh run list -R "$repo" --workflow release-stable.yml --limit 5
gh run watch "$PROMOTION_RUN_ID" -R "$repo" --exit-status
gh run download "$PROMOTION_RUN_ID" -R "$repo" -n stable-archive-comparison -D promotion-evidence
```

门槛是八个唯一归档均 `match: true`，Release 与 tag 均未创建。Stable 客户端构建应使用下载模式、`LOCAL_LINUX_ROOTFS_RELEASE_CHANNEL=stable`、`LOCAL_LINUX_ROOTFS_RELEASE_REPOSITORY=$repo` 和 `LOCAL_LINUX_ROOTFS_PUBLIC_KEY=<已复核的 Stable 原始公钥 Base64>`。不要让 CI 复用 QA 配置。当前客户端不读取签名 Channel Index；如果将它作为强制客户端验收项，需要单独立项。真实 Stable 在线发现/安装在禁止发布期间仍是 blocker。
