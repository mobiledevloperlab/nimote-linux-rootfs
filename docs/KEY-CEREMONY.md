# RootFS signing-key ceremony

QA and stable use **different** Ed25519 key pairs. A client build pins exactly
one channel key. A manifest signed for QA must fail in a stable client and vice
versa.

## What is committed

- `keys/qa-ed25519-public.b64` — current raw 32-byte QA public key, Base64.
- `keys/qa-ed25519-public-legacy.b64` — previous QA key retained for historical verification.
- `keys/stable-ed25519-public.b64` — only after the stable ceremony.
- `keys/qa-ed25519-public.sha256` — fingerprint of the decoded current QA key.
- `keys/qa-ed25519-public-legacy.sha256` — fingerprint of the legacy QA key.
- No private key, seed, password, recovery file or encrypted copy is committed.

Current QA fingerprint (rotated 2026-12-04):

```text
b899499df57778d1a24fb288c04db627f506cac8d09bbf77f65b77e0e337f015
```

Legacy QA fingerprint (historical verification only):

```text
9eb9f82652b3e3847f7c6561999131bb061e013304ec863a4f6eb34b10d3f2de
```

The current Stable public key is provisioned; see [keys](../keys/README.md).
Use the ceremony below only for authorized provisioning or rotation, never in CI.

## Stable-key ceremony (offline)

Perform this on a trusted, offline machine. A second reviewer is optional for a
solo maintainer; the repository tool is deliberately unable to overwrite an
existing key.

```sh
python3 -m scripts.rootfs_release keygen --out /secure/offline/nimote-rootfs-stable-2026
```

The command writes:

- `ed25519-private.pem` with mode `0600`;
- `ed25519-public.b64` with the raw public key;
- prints the SHA-256 fingerprint of the raw public key.

Back up the private key to at least two encrypted, access-controlled offline
media. Record the fingerprint and the media serial numbers in the key register.
Do not copy the private key to the repository, a chat, an issue, an artifact or
a shell argument.

## Publish the public key

1. Copy only `ed25519-public.b64` into `keys/stable-ed25519-public.b64`.
2. Put the decoded-key SHA-256 in `config/channels.json`
   (`channels.stable.publicKeyFingerprintSha256`).
3. Add the same fingerprint to `keys/README.md`.
4. For an optional second check, run:

   ```sh
   python3 -m scripts.rootfs_release public-fingerprint \
     --public-key keys/stable-ed25519-public.b64
   ```

   and confirm the fingerprint out of band.
5. Commit the public key and fingerprint. A solo maintainer may merge this
   directly after running the local verification; no second-person review is
   required.

## Store the private key in GitHub

Only after the fingerprint is verified:

```sh
gh secret set ROOTFS_STABLE_ED25519_PRIVATE_KEY_B64 \
  --env rootfs-production
```

Paste a Base64 encoding of the raw 32-byte Ed25519 seed (or a PEM private key).
Never use `-b` with the value; it appears in shell history and process listings.
The workflow imports the secret to a `0600` temporary file, compares the derived
public key with the committed key, signs, and deletes the file in an `always()`
step.

## QA key

The current QA key is stored as `ROOTFS_QA_ED25519_PRIVATE_KEY_B64` in the
`rootfs-qa` environment. It is a separate key and must never be used for a
stable release. If the QA key is rotated, publish a new QA public key and
fingerprint in a reviewed commit first; existing releases remain verifiable with
the key they were signed with.

## Rotation

A key rotation is a new client trust decision, not a server-only change:

1. Generate a new keypair offline.
2. Verify the fingerprint locally; an optional second reviewer may confirm it.
3. Commit the new public key and fingerprint.
4. Release a NimoteCode client that pins the new key and can verify the new
   channel public key. Until that client is shipped, the old key remains valid
   for old releases.
5. Move new releases to the new key only after the client rollout is confirmed.
6. Keep the old public key available for historical verification.
7. Revoke the old private key: remove the environment secret, destroy the
   offline copies according to the retention policy and record the revocation.

Clients enforce `issuedAt` monotonicity per architecture. An emergency rollback
must be re-signed with a newer `issuedAt`; old bytes cannot simply be re-uploaded
under a new version.

## Incident checklist

- Key suspected compromised: stop releases, remove the environment secret,
  publish a client update pinning the new key, mark affected releases as
  withdrawn, and document the timeline.
- Public key mismatch: the signing job must fail; do not "fix" it by replacing
  the committed public key unless that is the intended rotation.
- Private key in a log/artifact: treat as compromised, rotate, and purge the
  artifact. The workflow's private-key scan is a guard, not a recovery tool.
