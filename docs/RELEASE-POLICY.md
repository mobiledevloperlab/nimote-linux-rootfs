# Release policy

## Channels

- `qa-rootfs-rYYYY.MM.DD.N`: GitHub prerelease, signed only by the QA key.
- `rootfs-rYYYY.MM.DD`: stable release, signed only by the production key.

QA and stable public keys are distinct build-time inputs for QA and production
NimoteCode clients. A manifest signed for one channel must fail verification in
the other channel.

## Required assets

Each release contains eight `.tgz` archives, four signed schema-v1 distribution
manifests named `manifest-<distro>.json`, `SHA256SUMS`, the applicable public key, release notes, per-distro
notices, package inventories and a corresponding-source index.

## Mandatory gates

1. Tag does not already exist; releases and tags are immutable.
2. Inventory has exactly four distros × two architectures.
3. Size, SHA-256, distro version and ELF machine match.
4. Every manifest signature verifies with the selected channel public key.
5. Every manifest URL is HTTPS, immutable and points to the same bytes.
6. QA/stable key fingerprints differ.
7. No private-key marker exists in staged output.
8. Notice/source compliance is `pass` for every distro.
9. Runtime acceptance evidence is attached for both architectures.
10. Upload is followed by HTTPS re-download and full re-verification.

Any failed gate leaves no stable Release. A QA prerelease may remain only when
clearly marked failed and its assets are not referenced by a client. Stable
promotion always creates a new immutable tag; it never edits or overwrites an
existing Release. Historical releases are retained.

## Authorization

Creating a GitHub Release, uploading assets, pushing this repository, changing
client download configuration, or touching another repository requires the
owner's explicit authorization. Production private keys are never committed.
