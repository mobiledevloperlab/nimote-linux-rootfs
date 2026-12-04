# GitHub QA 环境、Secret 与发布权限检查（2026-12-04 UTC）

仓库：`mobiledevloperlab/nimote-linux-rootfs`
方式：使用已认证的 GitHub API 只读检查；未修改 Settings、Environment、Secret、Release 或 tag。
原始响应：[github-settings-audit.json](github-settings-audit.json)。

## 实际命令

```bash
repo=mobiledevloperlab/nimote-linux-rootfs
PATH=/tmp/bin:$PATH python3 scripts/check_github_settings.py --repository "$repo"
for p in \
  repos/$repo/immutable-releases \
  repos/$repo/branches/master/protection \
  repos/$repo/rulesets \
  repos/$repo/environments \
  repos/$repo/actions/secrets \
  repos/$repo/environments/rootfs-qa/secrets \
  repos/$repo/environments/rootfs-production/secrets \
  repos/$repo/actions/permissions/workflow; do
  gh api "$p"
done
```

`/tmp/bin/gh` 只是把已认证的 `gh api` 调用转发到 GitHub REST；没有创建或读取任何 Secret 值。

## 实际结果

| 检查项 | 结果 | 状态 |
| --- | --- | --- |
| `immutable-releases` | `{"enabled": false, "enforced_by_owner": false}` | **BLOCKER** |
| `branches/master/protection` | HTTP 404 / `Branch not protected` | **BLOCKER** |
| `rulesets` | `[]` | **BLOCKER** |
| `environments` | `total_count: 0` | **BLOCKER** |
| `environments/rootfs-qa/secrets` | HTTP 404 | **BLOCKER** |
| `environments/rootfs-production/secrets` | HTTP 404 | **BLOCKER** |
| 仓库级 `actions/secrets` | `total_count: 0` | 未使用仓库级 Secret |
| `actions/permissions/workflow` | `default_workflow_permissions: read` | 符合最小权限 |
| 仓库权限 | `admin/maintain/push` 均为 true | 可读配置，但 Secret 值仍不可读 |

`scripts/check_github_settings.py` 输出：

```text
BLOCKER: branch master is not protected
BLOCKER: no repository ruleset protects release tags
BLOCKER: environment rootfs-qa is missing
BLOCKER: environment rootfs-production is missing
```

（脚本对 `immutable_releases` 给出 warning，因为该字段未出现在 `repos/{repo}` 响应中；单独的 `/immutable-releases` 端点明确返回 `enabled: false`。）

## 签名 Secret 状态

`create-qa-draft.yml` 在签名前执行：

```bash
test -n "$ROOTFS_QA_ED25519_PRIVATE_KEY_B64" || {
  echo "ROOTFS_QA_ED25519_PRIVATE_KEY_B64 is not configured" >&2
  exit 2
}
```

并派生公钥与 `keys/qa-ed25519-public.b64` 比较。当前：

- GitHub Environments 为 0，因此 `rootfs-qa` 的 Environment Secret 不存在。
- 仓库级 Secrets 也为 0。
- 当前环境没有 `ROOTFS_QA_ED25519_PRIVATE_KEY_B64`，也没有找到与已提交 QA 公钥指纹 `9eb9f82652b3e3847f7c6561999131bb061e013304ec863a4f6eb34b10d3f2de` 匹配的离线私钥。
- 按 SETUP.md，必须使用**已有** QA 私钥，不能生成新 QA 密钥替代；因此本环境无法补建该 Secret。
- Secret 值写入后不可读回；没有私钥就无法通过“生成一个 Secret 值”来绕过。

## 结论

**Debian QA Draft 未创建。** 不是构建代码失败，也不是 GitHub 401；而是发布前置条件缺失：没有 `rootfs-qa` Environment，没有可与已提交 QA 公钥匹配的 `ROOTFS_QA_ED25519_PRIVATE_KEY_B64`，且没有 Immutable Releases、master/tag 保护。

## 管理员操作步骤（不绕过权限）

```bash
repo=mobiledevloperlab/nimote-linux-rootfs
gh auth login
gh auth status
```

1. 在 **Settings → General → Releases** 启用 **Immutable Releases**。
2. 在 **Settings → Branches / Rulesets** 保护 `master`，要求 `Verify repository metadata`，禁止强推和删除；为 `refs/tags/qa-rootfs-r*`、`refs/tags/rootfs-r*` 建立限制更新/删除、不限制创建的规则。
3. 创建 **Environments → `rootfs-qa`**，仅允许 `master`（如使用 tag 触发，也允许 `qa-rootfs-r*` tag）。
4. 从**既有离线 QA 私钥**（不得新生成）设置 Environment Secret：

```bash
python3 -m scripts.rootfs_release check-key --channel qa --private-key "$QA_PRIVATE_KEY_FILE"
gh secret set ROOTFS_QA_ED25519_PRIVATE_KEY_B64 -R "$repo" --env rootfs-qa < "$QA_PRIVATE_KEY_FILE"
```

5. 创建 **Environments → `rootfs-production`**，仅允许 `master`；Stable Secret 在独立离线密钥就绪后再设置（本轮不发布 Stable）。
6. 复核：

```bash
python3 scripts/check_github_settings.py --repository "$repo"
```

7. 配置完成后，选择未使用的 QA 版本，优先 Debian：

```bash
qa=rYYYY.MM.DD.N
gh workflow run create-qa-draft.yml -R "$repo" --ref master \
  -f release_version="$qa" -f distribution=debian \
  -f min_app_version_code=70 -f confirm=BUILD_QA
```

在 Secret 就绪前触发会停在 `Import the QA signing key`，不会产生可用 Release；本轮没有触发该失败路径。

## 2026-12-04 15:13 UTC 配置结果（更新）

使用已登录的 `gh`（管理员权限，token scopes 含 `repo`, `workflow`）实际执行了非 Secret 的发布保护配置：

```bash
repo=mobiledevloperlab/nimote-linux-rootfs
gh api -X PUT "repos/$repo/immutable-releases"
gh api -X PUT "repos/$repo/environments/rootfs-qa" --input env-qa.json
gh api -X PUT "repos/$repo/environments/rootfs-production" --input env-prod.json
gh api -X POST "repos/$repo/environments/rootfs-qa/deployment-branch-policies" -f name=master -f type=branch
gh api -X POST "repos/$repo/environments/rootfs-qa/deployment-branch-policies" -f name='qa-rootfs-r*' -f type=tag
gh api -X POST "repos/$repo/environments/rootfs-production/deployment-branch-policies" -f name=master -f type=branch
gh api -X PUT "repos/$repo/branches/master/protection" --input branch-protection.json
gh api -X POST "repos/$repo/rulesets" --input tag-ruleset.json
```

实际结果：

- `immutable-releases`: `{"enabled": true, "enforced_by_owner": false}`
- `rootfs-qa` 与 `rootfs-production`: 已创建，`custom_branch_policies: true`
- `rootfs-qa` policies: `master` (branch)、`qa-rootfs-r*` (tag)
- `rootfs-production` policies: `master` (branch)
- `master` protection: required check `Verify repository metadata`，`strict: true`，`enforce_admins: true`，禁止强推/删除
- tag ruleset `28758797` `Protect release tags`: `active`，`refs/tags/qa-rootfs-r*`、`refs/tags/rootfs-r*`，rules `deletion` + `update`，`bypass_actors: []`
- `python3 scripts/check_github_settings.py --repository "$repo"`：**exit 0，blockers=[]**（仅保留 API 不暴露 `immutable_releases` 字段的 warning）

原始响应：[github-settings-after-config.json](github-settings-after-config.json)。

## 仍然阻断：QA 签名 Secret

配置后再次读取：

```text
repos/{repo}/environments/rootfs-qa/secrets        total_count=0
repos/{repo}/environments/rootfs-production/secrets total_count=0
repos/{repo}/actions/secrets                       total_count=0
```

当前环境仍没有 `ROOTFS_QA_ED25519_PRIVATE_KEY_B64`，也没有找到与已提交 QA 公钥指纹 `9eb9f82652b3e3847f7c6561999131bb061e013304ec863a4f6eb34b10d3f2de` 匹配的既有私钥。按 SETUP.md 不得生成新 QA 密钥替代。

因此：**发布保护已就绪，但 Debian QA Draft 仍不能创建。** 管理员只需用既有离线 QA 私钥设置 `rootfs-qa` 的 `ROOTFS_QA_ED25519_PRIVATE_KEY_B64`，然后即可 dispatch Debian QA。

```bash
python3 -m scripts.rootfs_release check-key --channel qa --private-key "$QA_PRIVATE_KEY_FILE"
gh secret set ROOTFS_QA_ED25519_PRIVATE_KEY_B64 -R "$repo" --env rootfs-qa < "$QA_PRIVATE_KEY_FILE"
python3 scripts/check_github_settings.py --repository "$repo"
qa=rYYYY.MM.DD.N
gh workflow run create-qa-draft.yml -R "$repo" --ref master \
  -f release_version="$qa" -f distribution=debian \
  -f min_app_version_code=70 -f confirm=BUILD_QA
```
