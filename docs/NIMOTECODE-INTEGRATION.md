# NimoteCode integration

This document describes the protocol implemented by the current NimoteCode
client. The RootFS repository must remain compatible with it; it must not change
the client in order to make a release easier.

## Discovery

For a download-mode build the client uses the build-time settings:

```text
LOCAL_LINUX_ROOTFS_RELEASE_REPOSITORY=<owner>/<repo>
LOCAL_LINUX_ROOTFS_RELEASE_CHANNEL=qa|stable
LOCAL_LINUX_ROOTFS_PUBLIC_KEY=<pinned raw Ed25519 public key>
```

`LOCAL_LINUX_ROOTFS_RELEASE_BASE_URL` and the legacy
`LOCAL_LINUX_ROOTFS_MANIFEST_URL` remain supported as explicit overrides, but
the normal path is repository + channel.

`RemoteRootfsSource.kt` calls:

```text
GET https://api.github.com/repos/<owner>/<repo>/releases?per_page=20
```

`GitHubReleaseIndex.kt` selects the newest release that:

- is not a draft;
- is a prerelease for `qa`, or a non-prerelease for `stable`;
- contains `manifest-<distro>.json`;
- contains `<distro>-minimal-arm64.tgz` and `<distro>-minimal-amd64.tgz`.

It then fetches the flat asset:

```text
https://github.com/<owner>/<repo>/releases/download/<tag>/manifest-<distro>.json
```

The selection is cached per distribution for 10 minutes. The archive URLs in
the signed payload point at the same tag:

```text
https://github.com/<owner>/<repo>/releases/download/<tag>/<distro>-minimal-<arch>.tgz
```

There is no `<base>/<distro>/manifest.json` path in the current client for the
normal GitHub flow. Older documentation that described that layout is obsolete.
An explicit `RELEASE_BASE_URL` can still point at a CDN or raw-Git tree, but the
client then appends `<distro>/manifest.json`; the repository's default release
layout is the flat one above.

## Signed schema-v1 envelope

One envelope describes one distribution:

```json
{
  "schemaVersion": 1,
  "algorithm": "Ed25519",
  "payload": "<base64 of canonical JSON payload>",
  "signature": "<base64 Ed25519 signature over the decoded payload bytes>"
}
```

The client verifies the exact decoded payload bytes and then requires that the
bytes are canonical JSON (sorted keys, compact separators). The payload contains:

```json
{
  "schemaVersion": 1,
  "id": "debian",
  "name": "Debian",
  "version": "13",
  "releaseVersion": "r2026.12.02.1",
  "minAppVersionCode": 70,
  "issuedAt": 1796213295,
  "architectures": {
    "arm64": {
      "archiveUrl": "https://github.com/.../debian-minimal-arm64.tgz",
      "rootfsVersion": "debian-13-arm64-20261202",
      "sha256": "<64 lowercase hex>",
      "compressedSize": 111369577,
      "extractedSize": 361599805,
      "packageManager": "apt",
      "defaultShell": "/bin/bash",
      "initScript": "debian-bootstrap-v1"
    },
    "amd64": { "...": "..." }
  }
}
```

Client-side checks:

- `id`, `name` and `version` match the built-in distribution registry. The
  registry accepts patch versions such as `24.04.4` and `13.1`; the signed
  `version` is the family (`24.04`, `13`, `3.22`, `rolling`).
- Both `arm64` and `amd64` entries are present; the client verifies only the
  entry for the running ABI.
- `archiveUrl` is HTTPS, no user-info, valid host and allowed scheme.
- `compressedSize` is 1…256 MiB; `extractedSize` is at least the compressed size
  and at most 1 GiB.
- `rootfsVersion` matches `[A-Za-z0-9._-]{1,100}`.
- `packageManager`, `defaultShell` and `initScript` match the registry when
  present.
- `appVersionCode >= minAppVersionCode`, otherwise `appUpdateRequired`.
- `issuedAt` is monotonic per distribution/architecture. An older signed value
  is rejected as `releaseRollback`; an equal value is accepted.
- The downloaded archive must match `compressedSize` and SHA-256 before
  extraction. Downloads are resumable with `Range`/`If-Range`; a changed mirror
  restarts from zero.

## File naming

| Asset | Name |
| --- | --- |
| Manifest | `manifest-<distro>.json` |
| Ubuntu archive | `ubuntu-minimal-<arch>.tgz` |
| Debian archive | `debian-minimal-<arch>.tgz` |
| Alpine archive | `alpine-minimal-<arch>.tgz` |
| Kali archive | `kali-minimal-<arch>.tgz` |

Do not add a `manifest.json` alias: it is not used by the current client and
creates ambiguity. The legacy QA release has one; new releases do not.

## Channel isolation

- QA manifests are signed with `ROOTFS_QA_ED25519_PRIVATE_KEY_B64`.
- Stable manifests are signed with `ROOTFS_STABLE_ED25519_PRIVATE_KEY_B64`.
- A stable client pins the stable public key and only follows non-prerelease
  releases. A QA client pins the QA key and only follows prereleases.
- A QA payload must not be signed with the Stable key unchanged. Promotion
  verifies the QA payload and archive, rewrites the release metadata for Stable,
  and signs with the independent Stable key without changing archive bytes.

## Current client trust state (important)

The current NimoteCode checkout is still configured for **QA**:

```text
LOCAL_LINUX_ROOTFS_RELEASE_CHANNEL=qa
LOCAL_LINUX_ROOTFS_PUBLIC_KEY=Mdx3wokRyJxVJOCsY201QPDDOjx6MJrS2/w/apVLzq4=
```

That Base64 value is the QA public key with SHA-256
`9eb9f82652b3e3847f7c6561999131bb061e013304ec863a4f6eb34b10d3f2de`.
It is not a stable key. A stable release cannot be consumed by this build even
if it is published: the client would reject the stable manifest signature and
would only follow prereleases because its channel is `qa`.

A future production client build must pin the stable public key and set
`LOCAL_LINUX_ROOTFS_RELEASE_CHANNEL=stable`. Do not switch the production
channel to stable before that build is ready; do not reuse the QA key for
Stable.

## Signed channel index

The QA workflow includes `channel-index-qa.json`, a signed envelope containing
its tag, version, per-distribution manifest hashes, archive hashes and
compliance status. The first Stable workflow requires signed per-distro
manifests, not a signed channel index.

The current client does **not** fetch this index; it still uses the GitHub
Releases API and `manifest-<distro>.json`. The index is additive, is verified by
the release workflows and post-release checks, and can be consumed by a future
client without changing the existing manifest schema. It does not create a
second source of truth for the current client.

## What the repository must not change

- Do not change asset names, payload field names, canonical JSON rules, key
  encoding or the discovery URL shape without a matching, reviewed client
  change.
- Do not make the client accept HTTP, skip SHA-256, ignore `issuedAt`, or accept
  a manifest without both architectures.
- Do not publish a `manifest.json` under a stable tag for compatibility with
  old documentation; the current client does not require it.

## Historical-version compatibility

Old releases remain published and discoverable through the GitHub API. The
current client selects the newest matching release for its channel; it does not
delete or migrate historical environments automatically. A client that already
accepted a newer `issuedAt` rejects an older envelope, so rollback must be a new
release with a newer `issuedAt`. Existing documented fields remain optional or
backward-compatible; new fields such as the channel index and source evidence
are additive assets.

## Post-release acceptance

`scripts/rootfs_release verify-remote` mirrors the discovery and download path
from a clean runner. It verifies the selected tag, every manifest signature,
both archive sizes and SHA-256 values, and the presence of the compliance
assets. This is the release gate that catches a successful upload that the
client would reject.
