# 隔离 QA APK 2071 → 2072 原地升级与数据保留

日期：2026-12-04 23:52 UTC（设备本地时间）
设备：PKG110 / Android 16 / arm64-v8a
包：`com.nimote.nimotecode.prootqa`（隔离 QA 包，不是正式包）
APK：`app-debug.apk`，versionCode `2072`，versionName `2.5.1`
APK SHA-256：`d52607101de48e378c40f78819522b220a15924961274e65d5035ac38da6f885`

## 目的

验证 APK 原地升级不会丢失 Guest 数据、RootFS 版本、PRoot 布局或 generation；
同时验证新 QA APK 已包含新 QA 公钥和旧 QA legacy 公钥。

## 升级前

```text
versionCode=2071
versionName=2.5.1
firstInstallTime=2026-12-04 21:41:57
lastUpdateTime=2026-12-04 21:56:50
```

`state.json`：

```json
{"generation":"4f0e6de7-57b6-4761-9074-1fe2767d1a1d","rootfsVersion":"ubuntu-base-24.04.3-arm64-20260905","layoutVersion":1,"l2sLayout":"central-l2s-v1","sshPort":22193,"status":"running"}
```

在 Guest 写入标记：

```bash
ssh ... -p 22193 root@127.0.0.1 \
  'printf "upgrade-marker-2072\n" > /workspace/upgrade-marker-2072.txt; cat /workspace/upgrade-marker-2072.txt'
```

输出：

```text
upgrade-marker-2072
Ubuntu 24.04.4 LTS
```

## 升级

```bash
adb install -r "$NIMOTECODE_CHECKOUT/build/app/outputs/flutter-apk/app-debug.apk"
```

实际输出：

```text
Performing Streamed Install
Success
```

升级后：

```text
versionCode=2072
versionName=2.5.1
firstInstallTime=2026-12-04 21:41:57
lastUpdateTime=2026-12-05 00:22:56
```

`firstInstallTime` 不变、版本号变为 2072，说明是原地更新而不是卸载重装。

## 升级后启动与验证

```bash
adb shell am force-stop com.nimote.nimotecode.prootqa
adb shell am start -n com.nimote.nimotecode.prootqa/com.nimote.nimotecode.linux.EnvironmentUpgradeQaActivity --es mode verify
```

新 `state.json`：

```json
{"generation":"4f0e6de7-57b6-4761-9074-1fe2767d1a1d","rootfsVersion":"ubuntu-base-24.04.3-arm64-20260905","layoutVersion":1,"l2sLayout":"central-l2s-v1","sshPort":22196,"status":"running"}
```

生成、RootFS 版本、布局版本和 `l2sLayout` 均未改变；只有 SSH 端口因重新启动变化。
PRoot/sshd 进程重新启动，SSH 登录后读取标记：

```text
upgrade-marker-2072
aarch64
Ubuntu 24.04.4 LTS
```

## 新 APK 的公钥

对 `app-debug.apk` 的 `classes*.dex` 做只读字符串检查，确认两把公钥都在包内：

```text
SPPXTeO5CSMuNAQQs3HL577OxpN26HG8iWzbRwzeOao=  (新 QA 当前公钥)
Mdx3wokRyJxVJOCsY201QPDDOjx6MJrS2/w/apVLzq4=  (legacy QA 公钥)
```

因此新客户端可以验证新 QA，同时保留历史 QA 的验签能力。

## 结论

- APK 2071 → 2072 原地升级成功，未清除数据。
- Guest 标记文件保留。
- RootFS 版本、generation、PRoot 布局和 central-l2s 布局保留。
- 升级后 SSH 重新启动并可登录。
- 没有修改正式包 `com.nimote.nimotecode`，没有清理用户数据。
- 这是 QA debug APK 的升级结果，不是 Stable/正式 APK 签名验证；正式签名仍需 release keystore。

原始输出：[apk-upgrade-2071-2072/](apk-upgrade-2071-2072/)。
