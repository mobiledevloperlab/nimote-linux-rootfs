# QA 私钥搜索记录（2026-12-04 UTC）

目标：在 `/workspace/nimotecode` 及相邻工作区寻找能派生已提交 QA 公钥的 Ed25519 私钥。

目标公钥（Base64）：

```text
Mdx3wokRyJxVJOCsY201QPDDOjx6MJrS2/w/apVLzq4=
```

目标指纹：

```text
9eb9f82652b3e3847f7c6561999131bb061e013304ec863a4f6eb34b10d3f2de
```

整个过程只做本地读取和公钥派生比对；没有打印、复制或上传任何候选私钥内容。

## 实际搜索

### 1. 文件名和 PEM 内容

```bash
find /workspace/nimotecode -type f \
  \( -iname '*private*' -o -iname '*.pem' -o -iname '*.key' \
     -o -iname '*qa*key*' -o -iname '*rootfs*key*' \
     -o -iname '*signing*key*' -o -iname '*ed25519*' \)
rg -l 'BEGIN (OPENSSH|ED25519|PRIVATE) private key' /workspace/nimotecode
```

结果：只有 `android/keys/upload_certificate.pem`、`android/key.properties`、测试 fixture 和构建缓存中的库字符串。没有 RootFS QA 私钥文件。

### 2. 工作区候选私钥派生比对

扫描 `/workspace/nimotecode` 中 3,681 个文件，提取 790 个 PEM/Base64 候选，逐个尝试 Ed25519 派生并联比目标公钥：

```text
scanned_files 3681 candidates 790 MATCHES 0
```

随后扩大到 `/workspace`（12,783 个文件、1,276 个候选），并补充 64 位十六进制、Base64URL 和小于 512 字节文件中的原始 32 字节窗口：

```text
files 12783 candidates 1276 matches 0
candidates 4465 matches 0 raw_matches 0
```

结果：没有匹配。

### 3. Git 历史与悬挂对象

对包含 `ed25519-private`、`BEGIN OPENSSH private key`、`privateKey` 的 89 个历史提交，扫描 2,477 个 blob：

```text
checked_blobs 2477 matches 0
```

对 `git fsck --lost-found` 的 25 个悬挂提交，扫描 6,467 个 blob：

```text
checked 6446 matches 0
```

结果：没有匹配。

### 4. 相邻密钥文件

| 文件 | 实际内容 | 是否匹配 QA 公钥 |
| --- | --- | --- |
| `android/keys/upload_certificate.pem` | RSA 2048 **公开证书** | 否，且不是私钥 |
| `android/key.properties` | `storeFile=/home/ubuntu/qa-tools/nimotecode-test.jks`；该 JKS 不存在 | 否，是 Android 上传签名配置 |
| `/home/dev/.ssh/id_ed25519` | SSH 认证私钥，公钥指纹 `SHA256:w0FwV5rI9DKkTgXZCokjUPKcFZGXdh+xFAIb/CwzxdI` | 否 |
| `nimotecode-linux-x64.tar.gz` | Linux 构建产物；含 libssh2/OpenSSL 的 `-----BEGIN OPENSSH private key-----` 字符串 | 否，不是密钥文件 |
| GitHub `rootfs-qa/secrets` | `total_count=0` | 否 |
| GitHub `actions/secrets` | `total_count=0` | 否 |

## 结论

**没有在 `/workspace/nimotecode`、`/workspace`、本地 Git 历史、悬挂对象或本地 SSH 密钥中找到与已提交 QA 公钥匹配的私钥。**

因此：

- 没有把任何候选密钥复制到 `keys/`。
- 没有设置 `ROOTFS_QA_ED25519_PRIVATE_KEY_B64`。
- 没有触发 Debian QA Draft。
- 本地受保护的私钥目录已创建于 `/home/dev/.nimote-keys`（0700），但其中只有说明文件，没有密钥。

使用不匹配的密钥会在 workflow 的 `check-key`/公钥派生比对处失败，并且会破坏历史 QA 验签，不能作为替代。

## 需要的外部输入

请把**既有 QA 私钥**放到工作区之外，例如：

```bash
install -m 600 /path/to/existing/qa-ed25519-private.pem \
  /home/dev/.nimote-keys/qa-ed25519-private.pem
```

然后执行：

```bash
python3 -m scripts.rootfs_release check-key --channel qa \
  --private-key /home/dev/.nimote-keys/qa-ed25519-private.pem
gh secret set ROOTFS_QA_ED25519_PRIVATE_KEY_B64 \
  -R mobiledevloperlab/nimote-linux-rootfs --env rootfs-qa \
  < /home/dev/.nimote-keys/qa-ed25519-private.pem
```

如果既有私钥确实丢失，只能由授权人明确决定是否进行 QA 密钥轮换；轮换会改变客户端信任根，必须另行走客户端更新和评审流程。
