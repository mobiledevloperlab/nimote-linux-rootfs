# Release policy

## Channels

| Channel | Version | Tag | GitHub state | Key | Environment |
| --- | --- | --- | --- | --- | --- |
| QA | `rYYYY.MM.DD.N` | `qa-rootfs-rYYYY.MM.DD.N` | Pre-release | QA | `rootfs-qa` |
| Stable | `rYYYY.MM.DD` | `rootfs-rYYYY.MM.DD` | Release | Stable | `rootfs-production` |

QA and stable public keys, private-key secrets, manifests, environments and
release notes are separate. A manifest signed for one channel must fail in the
other channel's client.

## Required assets

Each release contains, for each selected distribution, both architectures:

- two `.tgz` archives and a signed `manifest-<distro>.json`;
- for Alpine, `alpine-license-audit.json` and `alpine-license-audit.md`;
- the corresponding `SOURCE-BUNDLE-<distro>.tar.gz` and `source-delivery-<distro>.json`;
- `SHA256SUMS`, `inventory.json`, `release-notes.md`;
- `channel-index-qa.json` signed by the QA key for QA releases;
- per-image notices, package inventory, SBOM, source manifest and compliance
  summary;
- the channel public key, `LICENSE`, `NOTICE`, `COMPLIANCE.md`.

The release notes index the compliance result; they do not replace it.

## Mandatory gates

1. The version matches the channel pattern and is not already used.
2. The source commit is reviewed and is the commit the tag points at.
3. The configured base URLs are HTTPS and their SHA-256 values match.
4. Archive inspection passes: no devices/FIFOs, no PRoot artifacts, required
   executables, correct ELF machine, `/etc/os-release` identity and client size
   limits.
5. Every manifest verifies with the selected channel public key; the key
   fingerprint equals `config/channels.json`.
6. Both architecture entries, archive sizes, extracted sizes and SHA-256 values
   match the signed payload.
7. `SHA256SUMS` covers every required release file.
8. Inventory matches the archives and contains exactly the selected distributions × two ABIs.
9. Notices, package inventory, SBOM, source manifest and compliance summary
   exist for every image.
10. Public QA and Stable require every compliance summary `overall = pass`
    and a verified corresponding-source bundle. Alpine also requires a reviewed
    per-package audit (`status = pass`) and both audit assets; otherwise the
    binary and source archives are not published.
11. Stable promotes the exact archive bytes from an accepted QA release; it
    must not rebuild them.
12. The release bundle is verified before publication. For QA, the signed
    channel index is present and matches every manifest.
13. The published bytes are downloaded again and re-verified. Stable requires
    the `rootfs-production` authorization gate and the `PROMOTE_STABLE` input.
14. No private-key marker exists in any staged or published file.
15. GitHub immutable releases and tag rules are enabled; the policy is not just
    documentation.

## Immutability

Published tags and release assets are never moved, replaced or re-uploaded.
Failed or withdrawn versions are not reused. Remediation is a new version with
a newer `issuedAt`. See [`FAILURE-AND-ROLLBACK.md`](FAILURE-AND-ROLLBACK.md).

## Authorization

Creating or publishing a release, changing client download settings, moving the
stable key or touching another repository requires the owner's explicit
authorization. Production private keys remain offline except for the protected
GitHub environment secret used by the signing job.

## Current production verdict

See the [current release status](../README.md). Do not mark a distribution
production-ready until all applicable gates above are evidenced.
