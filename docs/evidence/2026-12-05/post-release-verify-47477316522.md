# Post-release QA 归档复验（GitHub Actions）

日期：2026-12-05 04:11 UTC
工作流：`Post-release RootFS verification`
运行：[47477316522](https://github.com/mobiledevloperlab/nimote-linux-rootfs/actions/runs/47477316522)
Release：`qa-rootfs-r2026.12.04.12`
范围：Debian（`distribution=debian`）
下载归档：是（`download_archives=true`）

## 实际命令

```bash
gh workflow run post-release-verify.yml \
  -R mobiledevloperlab/nimote-linux-rootfs --ref master \
  -f channel=qa -f release_version=r2026.12.04.12 \
  -f distribution=debian -f download_archives=true
```

工作流执行：

```bash
python3 -m scripts.rootfs_release --distros debian verify-remote \
  --repository mobiledevloperlab/nimote-linux-rootfs \
  --channel qa --public-key keys/qa-ed25519-public.b64 \
  --version r2026.12.04.12
```

## 实际结果

`verify` job：**success**。日志中的 `verifiedSha256`：

```json
{
  "debian-minimal-amd64.tgz": "2f230d99d43e1fad9e9d6cab547d474e56a0c8985b8584b1ae2b1068136688fa",
  "debian-minimal-arm64.tgz": "4bdf42b0559fdc6844f06799f8c95f2849118e3ea5d93bf561a1e684d1c87fe6",
  "manifest-debian.json": "ecfcb76995b599ba63e2862631e4f20897cc218f1715814d2e72b5455757fd51"
}
```

这说明 GitHub Actions 实际下载了两个 Debian 归档，并用新 QA 公钥验证 manifest 签名、
channel index、compliance、对应源码包和归档 SHA-256，全部通过。

这补足了本机因 GitHub 下载速度过慢未完成的两架构归档字节复验；真机 arm64 的
公网下载/安装/SSH 已另行完成。amd64 仍只有归档/SHA/合规验证，没有 Android x86_64
运行验收。

日志：`/tmp/postverify.log`（本机临时），运行链接见上。
