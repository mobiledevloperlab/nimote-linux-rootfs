# Signed manifests

Release-specific signed envelopes are committed before publication at:

```text
manifests/<qa|stable>/<release-version>/<distribution>/manifest.json
```

This directory shape preserves the client's existing
`<base>/<distribution>/manifest.json` lookup when `base` is an immutable raw-Git
tag URL ending at the release-version directory. Manifests are small Git
metadata; RootFS archives remain GitHub Release assets.

No manifest is present yet because neither channel public key has been
provisioned and the audited local envelopes are test artifacts.
