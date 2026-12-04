# Alpine 合规审计续查（2026-12-04 UTC）

状态：**仍为 `review`，不公开分发 Alpine RootFS 或源码归档。** 本轮只补充固定上游源码中的许可证声明证据，没有把任何包提升为 `pass`，也没有创建 Alpine QA/Stable。

## 固定输入

- aports：`https://gitlab.alpinelinux.org/alpine/aports/-/archive/v3.22.8/aports-v3.22.8.tar.gz`
- SHA-256：`36bc2ed3cefc6f74fefa956a75917dc09298609dabb4f2857a3265b817a06189`
- 本地已下载文件：`/tmp/aports-v3.22.8.tar.gz`（未修改）
- 审计输入与逐包表：`alpine-license-audit.json`、`alpine-license-audit.md`

## 实际命令

```bash
python3 - <<'PY'
import tarfile,hashlib
p='aports-v3.22.8.tar.gz'
want=['main/alpine-baselayout/APKBUILD','main/alpine-keys/APKBUILD','main/alpine-base/APKBUILD']
with tarfile.open(p) as t:
    for w in want:
        n='aports-v3.22.8/'+w
        data=t.extractfile(n).read()
        print(w, hashlib.sha256(data).hexdigest(),
              [l for l in data.decode().splitlines() if l.startswith('license=')])
PY
```

## 实际结果

| 源路径 | APKBUILD SHA-256 | 声明 |
| --- | --- | --- |
| `main/alpine-baselayout/APKBUILD` | `8909de40115e389d48f1d78315d9ffcbd2abc9c863b7d93782e78b51c6f0db00` | `license="GPL-2.0-only"` |
| `main/alpine-keys/APKBUILD` | `8b51c80bff0f2477f9be7bc9ff98aa760f5759dfcd3a5026ca518c20a89347c6` | `license="MIT"` |
| `main/alpine-base/APKBUILD` | `4a05b9273b4d709a29fb47742e28fa25925d17f1d46a1aada1721087efcf5509` | `license="MIT"` |

这三个 `main/<pkg>/` 目录中没有命名为 `LICENSE`、`COPYING`、`NOTICE` 等的文件；`alpine-base` 是元包，`package()` 只创建空目录。`alpine-baselayout` 的额外源码是配置文件、`group`/`passwd`、Debian netbase 的 `protocols`/`services`，没有许可证正文。

因此 `alpine-license-audit.json` 中这三个 origin 的 `candidates: []` 是固定上游输入的真实结果，不是下载或解析遗漏。发布前必须由合规复核决定如何随镜像提供 GPL-2.0-only / MIT 的标准许可证文本及归属信息；不能把 APKBUILD 的一行 `license=` 当作许可证正文。

## ca-certificates

`ca-certificates@20261020-r0` 的固定源码中有 3 个候选：

- `ca-certificates-20261020/c_rehash.c`
- `ca-certificates-20261020/certdata.txt`
- `ca-certificates-20261020/mk-ca-bundle.pl`

APK 声明为 `MPL-2.0 AND MIT`。这些候选是上下文/内联通知，仍需人工区分 MPL-2.0 与 MIT 覆盖范围；本轮未提升状态。

## 未改变

- 未上传或发布 Alpine RootFS/源码归档。
- 未修改历史 Release 或 tag。
- 未修改 `alpine-license-audit.json` 的 `overall: review`。
- 未把本记录当作 Alpine 合规通过或可分发证明。
