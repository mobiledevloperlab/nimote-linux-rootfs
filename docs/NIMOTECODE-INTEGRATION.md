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

Release discovery in `RemoteRootfsSource.kt` and `GitHubReleaseIndex.kt` uses:

```text
GET https://api.github.com/repos/<owner>/<repo>/releases/latest
GET https://api.github.com/repos/<owner>/<repo>/releases?per_page=20
```

The combined Stable release contains all four distros, so the first endpoint
is sufficient today. The client closeout change (pending client merge) tries
`/releases/latest` only for Stable, then uses at most one list page if there is
no matching release in that response (including HTTP 404). QA only uses the list.
A transport failure, invalid signature or manifest rollback does not select an
older release via this fallback. On the list path the client selects the newest
matching release that:

- is not a draft;
- is a prerelease for `qa`, or a non-prerelease for `stable`;
- contains `manifest-<distro>.json`;
- contains `<distro>-minimal-arm64.tgz` and `<distro>-minimal-amd64.tgz`.

It then fetches the flat asset:

```text
https://github.com/<owner>/<repo>/releases/download/<tag>/manifest-<distro>.json
```

The selection is cached per repository, channel and distribution for 10 minutes.
The list is limited to 20 entries and a 512 KiB response. An infrequently
released distro can fall outside that window; prefer combined Stable releases
so ongoing discoveries do not depend on unbounded history. The archive URLs in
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

The client verifies the exact decoded payload bytes before parsing them. The
repository producer and verifier additionally use canonical JSON (sorted keys,
compact separators). The payload contains:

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

A current QA download build must use `qa` and pin
[`qa-ed25519-public.b64`](../keys/qa-ed25519-public.b64). A legacy-only QA
build cannot validate releases signed after rotation. The dual-key QA setup
accepts the legacy key only for `r2026.12.02.1`.

A Stable download build must use `stable` and pin
[`stable-ed25519-public.b64`](../keys/stable-ed25519-public.b64), with no QA
key fallback. Having a public key file does not establish that a production
APK actually embeds it. Bundled builds do not use this Release flow.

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

The client selects the newest matching release returned by GitHub for its
channel and distro. Historical tags are not necessarily discoverable if the
API does not return a Release. A client that accepted a newer `issuedAt`
rejects an older envelope. A rollback image intended for future installs must
therefore be published as a new release with a newer `issuedAt`.

`RootfsInstaller` bootstraps in staging, commits a fresh install by atomic
rename, and removes staging on failure. Non-fresh environments are rejected
with `alreadyInstalled` rather than overwritten. This protects existing user
data but is **not** in-place RootFS update or rollback of an installed image.
APK upgrades that preserve an existing RootFS are separate acceptance cases.

## Post-release acceptance

`scripts/rootfs_release verify-remote` mirrors the discovery and download path
from a clean runner. It verifies the selected tag, every manifest signature,
both archive sizes and SHA-256 values, and the presence of the compliance
assets. This is the release gate that catches a successful upload that the
client would reject.
