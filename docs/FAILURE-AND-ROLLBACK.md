# Failed releases, withdrawal and rollback

## Principles

- Published versions and tags are immutable. Never overwrite an asset, move a
  tag, or re-upload a manifest under the same version.
- A withdrawn release must not be selected by the client. With immutable
  releases enabled, convert-to-draft is not available; **delete the Release
  object** while retaining the tag. The Releases API then stops returning it,
  so the client immediately selects the previous version. Clients also ignore
  drafts, but that path is only for mutable releases.
- The client rejects an envelope whose `issuedAt` is older than the last
  accepted value for that architecture. Emergency rollback is a **new signed
  release** with a newer `issuedAt`, not a re-upload of old bytes.
- A bad QA release can be withdrawn without affecting stable. A bad stable
  release requires a new stable version and an owner-approved incident record.

## Failed build / failed verification

The build and signing jobs fail before creating a release. No user-visible
change occurs. Re-run only after fixing the cause. If a draft exists, do not
reuse its version after publishing; use the next suffix (QA) or next date
(stable), or explicitly withdraw the draft with **Withdraw a RootFS release**.

## Withdraw a published release

Run **Withdraw a RootFS release** with:

- channel: `qa` or `stable`
- exact version
- action: `delete-release` (required for immutable releases) or `draft`
- confirm: `WITHDRAW`

The workflow enters the protected environment, does not move or delete the Git
tag, and verifies the resulting state. With immutable releases, the Release
object can be deleted but its assets cannot be edited; `draft` action fails with
an instruction to use `delete-release`. The tag name remains reserved and the
version is never reused.

After withdrawal:

1. Add the withdrawal reason and timestamp to the release notes or incident log.
2. Ensure no client configuration points at the withdrawn tag.
3. Publish a replacement with a **new** version and a newer `issuedAt`.
4. Run the post-release verification on the replacement.

## Emergency rollback to an older image

You cannot simply re-publish an old archive under its old version. Build or
retain the old archive, create a new release version, and sign its manifest with
an `issuedAt` newer than the currently accepted release. The new manifest may
point at the old image bytes only if those bytes are re-uploaded as assets of the
new release and their SHA-256 is re-recorded. The Android client then accepts it
as a forward-dated release.

Document:

- old and new release versions;
- reason for rollback;
- archive SHA-256 values;
- new `issuedAt`;
- approver and time.

## Failed post-release acceptance

If the published-byte check fails:

1. Immediately withdraw the release (or convert it to draft).
2. Do not patch the published assets in place.
3. Preserve CI logs and downloaded bytes as incident evidence.
4. Determine whether the cause is upload corruption, a wrong key, a manifest
   mismatch, a DNS/CDN issue, or a GitHub API problem.
5. Rebuild from the same pinned inputs, produce a new version, and verify from a
   clean runner.

## Client-side failure

The rootfs repository cannot fix an installed client. If the client rejects a
release with `signatureMismatch`, `releaseRollback`, `hashMismatch` or
`appUpdateRequired`, publish a corrected release through the normal channel and
coordinate a client update. Do not ask users to disable verification.

## Monitoring

Both release workflows run the **Post-release RootFS verification** path
automatically after publication. The same check can be run manually with a
specific channel and version. A failure is an operational incident, not a reason
to edit the release in place.
