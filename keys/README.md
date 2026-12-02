# Signing keys

QA and stable use different Ed25519 key pairs.

Only raw 32-byte public keys encoded as Base64 may be committed here:

- `qa-ed25519-public.b64`
- `stable-ed25519-public.b64`

Private keys are generated and backed up offline. They must not be committed,
uploaded as workflow artifacts, printed to logs, or passed as command-line
arguments. Before any release, record the SHA-256 fingerprint of the decoded
public key and have a second release administrator verify it out of band.

The QA key was provisioned after explicit maintainer authorization:

- decoded public-key SHA-256: `9eb9f82652b3e3847f7c6561999131bb061e013304ec863a4f6eb34b10d3f2de`
- private key location: outside the repository under the local protected key
  store; mode `0600`

The production key remains unprovisioned.
