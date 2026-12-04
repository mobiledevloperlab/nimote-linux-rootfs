# Signed manifests

The release signing job generates four envelopes per release and uploads them as
flat GitHub Release assets:

```text
manifest-ubuntu.json
manifest-debian.json
manifest-alpine.json
manifest-kali.json
```

The Git tree keeps reviewed/historical copies at:

```text
manifests/<qa|stable>/<release-version>/<distribution>/manifest.json
```

New releases do not require a Git commit of the manifest to publish: the asset
and its `SHA256SUMS` entry are the immutable release record. Committing a copy is
optional and must be a reviewed metadata change. The existing QA manifests under
`manifests/qa/r2026.12.02.1/` are historical inputs for that legacy release.

`manifest-<distro>.json` is the name the current client requests. Do not add a
`manifest.json` alias; it is unused and creates ambiguity.

Verification:

```sh
python3 -m scripts.rootfs_release check-repo
```

This checks canonical payloads, channel signatures, the 4×2 matrix and the
archive-URL shape. Archive bytes are checked by the release workflow and by
`verify-remote` against the published assets.
