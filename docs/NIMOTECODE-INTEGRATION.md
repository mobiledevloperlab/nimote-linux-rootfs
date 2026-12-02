# NimoteCode integration

The existing client already supports schema-v1 Ed25519 envelopes containing
two architecture entries. It verifies the exact payload bytes, SHA-256, sizes,
minimum app version and per-distribution registry metadata. Installation,
recovery, extraction, SSH and multi-environment lifecycle logic do not need to
change.

Current URL resolution is:

```text
Ubuntu legacy override: LOCAL_LINUX_ROOTFS_MANIFEST_URL
All distributions:      LOCAL_LINUX_ROOTFS_RELEASE_BASE_URL/<id>/manifest.json
Public key:              LOCAL_LINUX_ROOTFS_PUBLIC_KEY
```

GitHub Release assets use a flat namespace and cannot directly expose the
required `<id>/manifest.json` paths. Two compatible choices exist:

1. Keep client logic unchanged and serve the four small signed manifests from
   an immutable raw-Git/tag or CDN directory tree; their `archiveUrl` fields
   point to large GitHub Release assets.
2. Make a narrowly scoped client URL-mapping change to flat assets such as
   `manifest-debian.json`. This preserves provider/manifest/install behavior
   but is still a client code/config change and is not authorized yet.

Recommended for zero runtime-logic change: option 1, with a versioned raw Git
tag URL as the release base. The production build pins that immutable base and
the stable public key; QA builds pin the QA base and QA public key. Do not use a
mutable `latest` URL.

No NimoteCode file or online download address was changed during this audit.
