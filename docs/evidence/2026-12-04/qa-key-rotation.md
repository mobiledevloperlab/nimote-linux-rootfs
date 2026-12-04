# QA 密钥轮换与历史版本影响（2026-12-04 UTC）

授权：仓库所有者明确授权 QA 密钥轮换。

## 结论：已发布文件不变，但验签信任发生变化

- 历史 `qa-rootfs-r2026.12.02.1` 的归档字节、manifest 字节和 GitHub Release **没有被修改**。
- 历史 manifest 仍然由**旧 QA 私钥**签名，因此只能用**旧 QA 公钥**验证。
- 仓库保留旧公钥为 `keys/qa-ed25519-public-legacy.b64`；`check-repo` 对历史
  `r2026.12.02.1` 先试当前公钥，失败后回退到 legacy 公钥。
- 新 QA 使用**新 QA 私钥**签名，客户端必须信任新公钥。
- 新 QA APK 2072 同时包含新旧两把公钥，因此既能验证历史 QA，也能验证新 QA。
- 已安装的旧客户端（2071 及更早）只信任旧公钥，**不能验证新 QA**；必须升级到
  含新公钥的客户端。旧客户端仍可验证历史 QA，但不会自动安装新 QA。

因此，轮换不是“对已发布版本完全没有影响”：已发布文件本身不受影响，但客户端
信任根和验签路径发生变化。通过 legacy key + 双钥客户端，历史版本仍可验证。

## 密钥

| 角色 | 公钥文件 | 解码公钥 SHA-256 |
| --- | --- | --- |
| 当前 QA（2026-12-04 起） | `keys/qa-ed25519-public.b64` | `b899499df57778d1a24fb288c04db627f506cac8d09bbf77f65b77e0e337f015` |
| 旧 QA（历史验签） | `keys/qa-ed25519-public-legacy.b64` | `9eb9f82652b3e3847f7c6561999131bb061e013304ec863a4f6eb34b10d3f2de` |

当前 QA 公钥 Base64：

```text
SPPXTeO5CSMuNAQQs3HL577OxpN26HG8iWzbRwzeOao=
```

旧 QA 公钥 Base64：

```text
Mdx3wokRyJxVJOCsY201QPDDOjx6MJrS2/w/apVLzq4=
```

新 QA 私钥只存在于工作区之外：

```text
/home/dev/.nimote-keys/qa-rotation-2026-12-04/ed25519-private.pem   0600
```

没有把私钥写入 Git、Release、Artifact、聊天或命令行参数。

## 配置

- `config/channels.json`：
  - QA `publicKeyFingerprintSha256` 改为新指纹。
  - 新增 `legacyPublicKeys` 指向旧公钥及旧指纹。
  - 新增 `legacyVersions: ["r2026.12.02.1"]`，只有该历史版本允许 legacy 回退。
- `scripts/rootfs_release/verify.py`：历史 manifest 当前 key 失败后，仅对
  `legacyVersions` 中的版本尝试 legacy key。
- `scripts/rootfs_release/common.py`：校验 legacy key 路径、指纹和 legacy 版本格式。
- GitHub `rootfs-qa` Secret `ROOTFS_QA_ED25519_PRIVATE_KEY_B64` 已设置为新私钥，
  `check-key` 派生结果与当前公钥一致。
- 客户端 2072：`rootfs-public-key.b64` 为新 key，`rootfs-legacy-public-key.b64`
  为旧 key；`RemoteRootfsSource`/`RootfsReleaseManifest` 支持 primary + legacy 验签。

## 已执行的验证

- `python3 -m scripts.rootfs_release check-repo`：历史 4 个 manifest 均由
  `keys/qa-ed25519-public-legacy.b64` 验证通过，blockers=[]。
- 客户端 Gradle 定向测试：26 tests，0 failures/errors；新增
  `legacyPublicKeyVerifiesOnlyWhenConfigured` 覆盖“只有 legacy 配置时才接受旧签名”。
- QA APK 2071 → 2072 原地升级：Guest 标记、RootFS 版本、generation、PRoot 布局保留，
  SSH 重新启动并登录成功。证据见 [APK 升级记录](apk-upgrade-2071-2072.md)。

## 本轮 Debian QA 尝试

- `r2026.12.04.8`：Debian ARM64 在 QEMU 下 `double free or corruption`，失败。
- `r2026.12.04.9`：改用原生 ARM64 后，`openssh-server` postinst 报
  `ucf: do not have write privilege to the state data`，失败。
- 已修改 `prepare-debian.sh` / `prepare-kali.sh`：先单独安装 `ucf`，再重新设置
  `/var/lib/ucf` 权限，然后安装 `openssh-server`。等待下一次 CI 验证。

没有把失败运行当作 QA 通过，也没有创建 Stable。
