# Compliance status

This file describes the **generated** evidence and the remaining release
blockers. The build pipeline does not claim a compliance result that it cannot
derive from the image.

## What the build now generates

For every `distribution × architecture`, the build writes:

- `THIRD_PARTY_NOTICES-<distro>-<arch>.txt` — package identity, source location
  and every copyright/licence file actually shipped in the image.
- `packages-<distro>-<arch>.json` — machine-readable installed package list.
- `sbom-<distro>-<arch>.cdx.json` — CycloneDX 1.5 SBOM.
- `source-manifest-<distro>-<arch>.json` — source package identity, exact source
  artifact URLs/sizes/hashes when the build recorded them.
- `compliance-<distro>-<arch>.json` — counts, status and explicit blockers.

`source-bundle` can download the exact URLs, verify SHA-256/SHA-512 and create a
checksummed corresponding-source archive. It refuses to record a bundle for
bytes it did not download and verify. Each bundle must stay below GitHub's
per-asset limit; if a distribution's source set exceeds it, split the bundle and
record the additional parts in `source-delivery`.

## Release gate

`verify-release --require-compliance` requires `overall = pass` for all eight
images before the stable draft job can create a draft. `overall` is `pass` only
when:

1. notices and package inventory are generated;
2. an SBOM is generated;
3. every installed package has a shipped licence/copyright text;
4. every package maps to a source artifact with a verified hash;
5. the per-image compliance summary is `overall = pass`.

The candidate matrix generates `SOURCE-BUNDLE-<distro>.tar.gz` and
`source-delivery-<distro>.json` from both architectures. Public QA carries those
assets; Stable verifies and reuses the exact QA bundles. A missing or unresolved
mapping blocks source-bundle generation. Both new QA and Stable require `pass`
for every selected image.

Alpine has an additional fail-closed gate. Every installed binary/ABI row must
map to a reviewed APKBUILD origin in `config/alpine-license-review.json`; every
named upstream notice file must be extracted from the hash-verified source
archive; and every declared SPDX identifier must have a pinned canonical text
from `licenses/spdx` (hashes in `licenses/SOURCES.json`). The source job writes
`alpine-license-audit.json`/`.md`, regenerates audited notices and compliance for
both architectures, and publishes them with the RootFS and source bundle. If any
package is unreviewed, its declaration changes, or a text/hash is missing, the
build fails and no Alpine binary or source archive is published.

Anything else is `review`, with the blockers listed in the summary. The stable
workflow must fail rather than publish `review` evidence.

## Current matrix

| Distribution | QA release today | New pipeline capability | Stable gate |
| --- | --- | --- | --- |
| Ubuntu 24.04 | legacy QA has per-ABI notices and an Ubuntu source manifest | notices/SBOM/source manifest generated from the exact image | needs a fresh build with complete evidence |
| Debian 13 | `qa-rootfs-r2026.12.04.12` has per-ABI evidence, both `overall: pass`, and a corresponding-source bundle | notices/SBOM/source manifest generated from dpkg plus deb-src URLs | eligible for verify-only promotion; Stable has not been accepted |
| Alpine 3.22 | no aggregate notice or source bundle in the legacy QA release | notices/SBOM from the APK installed DB; source mapping from the SHA-256-pinned `v3.22.8` aports archive; per-package review with upstream notice bytes and pinned canonical SPDX texts; audit JSON/Markdown published as release assets | audited `pass` is required; unreviewed origins or missing text/hash fail closed |
| Kali rolling | no release-specific aggregate notice/source bundle in the legacy QA release | notices/SBOM/source manifest generated from the SHA-256-pinned `kali-rolling` InRelease plus its deb-src index | needs a fresh build and source bundle |

The historical `qa-rootfs-r2026.12.02.1` candidate was a prerelease and is
no longer listed by the public Release API. Its metadata is retained, but
it must not be promoted or re-signed as Stable.

## Legal distinction

Repository-authored code and documentation are Apache-2.0. Distribution images
and packages remain subject to their upstream licences. Apache-2.0 does not
replace GPL/LGPL/MPL obligations for the binaries inside the rootfs.

## Remaining blockers before stable

- Verify each generated notice against the exact release archives, not a
  nominal package list.
- Keep the Alpine per-package review current when the pinned aports tag or
  installed package versions change; the audit intentionally fails closed.
- Require a verified corresponding-source bundle and licence review for each
  selected distro, not for unrelated distributions. Alpine releases must carry
  `alpine-license-audit.json` and `.md`.
- Attach device acceptance evidence for the selected scope. Host/QEMU results are not a
  substitute and must not be recorded as device acceptance.
- Record the Ubuntu base version versus observed `/etc/os-release` version in
  the release notes for each release that has this difference.

Do not edit `compliance-*.json` to `pass` by hand. Rebuild or add the missing
verified evidence.
