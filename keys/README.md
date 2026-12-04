# Signing keys

QA and stable use different Ed25519 key pairs. Only raw 32-byte public keys
encoded as Base64 may be committed here:

- `qa-ed25519-public.b64` (current QA key)
- `qa-ed25519-public-legacy.b64` (previous QA key, retained for historical verification)
- `stable-ed25519-public.b64` (not provisioned yet)

Private keys are generated, backed up and used offline. They must not be
committed, uploaded as workflow artifacts, printed to logs, or passed as
command-line arguments. The release workflows accept them only through protected
GitHub environment secrets and write them to a `0600` temporary file that is
deleted in an `always()` step.

## QA

Current QA key (rotated 2026-12-04):

- decoded public-key SHA-256:
  `b899499df57778d1a24fb288c04db627f506cac8d09bbf77f65b77e0e337f015`
- GitHub environment: `rootfs-qa`
- secret: `ROOTFS_QA_ED25519_PRIVATE_KEY_B64`
- private key location outside the repository: local protected key store, mode `0600`

Legacy QA key (do not use for new signatures):

- file: `keys/qa-ed25519-public-legacy.b64`
- decoded public-key SHA-256:
  `9eb9f82652b3e3847f7c6561999131bb061e013304ec863a4f6eb34b10d3f2de`
- retained so historical `qa-rootfs-r2026.12.02.1` manifests remain verifiable
- `check-repo` tries the current QA key first and the legacy key for historical
  manifests only

## Stable

**Not provisioned.** No stable public key, private key, secret or fingerprint
exists in this repository. Do not generate or commit one to make CI green. The
stable draft workflow fails with a clear message until the offline ceremony in
[`../docs/KEY-CEREMONY.md`](../docs/KEY-CEREMONY.md) is complete.

Expected locations after the ceremony:

- public key: `keys/stable-ed25519-public.b64`
- fingerprint: `config/channels.json` →
  `channels.stable.publicKeyFingerprintSha256`
- signing secret: `ROOTFS_STABLE_ED25519_PRIVATE_KEY_B64` in
  `rootfs-production`

## Rules

- The two decoded public keys must differ. `check-repo` enforces this when both
  exist.
- The signing job must derive the public key from the secret and compare it with
  the committed public key before signing.
- A manifest signed with the QA key is invalid for the stable channel and vice
  versa.
- Key rotation and revocation follow [`../docs/KEY-CEREMONY.md`](../docs/KEY-CEREMONY.md).

## Private key storage (outside Git)

`keys/` is public-key-only. Do not place a private key here or anywhere in the
repository. The protected local key store created for this workspace is:

```text
/home/dev/.nimote-keys/   (mode 0700)
  README.md               (mode 0600, instructions only)
  qa-ed25519-private.*    (expected only after the authorised holder provides it)
```

The previous QA private key was not found in `/workspace/nimotecode`,
`/workspace`, the local Git history, dangling objects, or `/home/dev/.ssh`
(see [the search record](../docs/evidence/2026-12-04/qa-key-search.md)).
The owner authorised a QA key rotation on 2026-12-04. The new private key is
stored outside Git at:

```text
/home/dev/.nimote-keys/qa-rotation-2026-12-04/ed25519-private.pem   (0600)
```

The old public key remains committed as `keys/qa-ed25519-public-legacy.b64`
so historical releases still verify. Do not delete it until no supported client
needs to verify the historical QA release.
