# Required GitHub settings

These are owner/admin operations. The repository cannot configure them from a
pull request. Use **Audit GitHub production settings** (`settings-audit.yml`) or
`python3 scripts/check_github_settings.py` for a read-only check.

This setup is intentionally sized for a small maintainer team: one maintainer can
authorize a release; no second-person review or team dependency is required.

## 1. Immutable releases

Enable **Settings → General → Releases → Immutable releases**.

Immutable releases prevent asset replacement and tag movement after publication.
If a published release is bad, use the deletion-based withdrawal procedure in
[`FAILURE-AND-ROLLBACK.md`](FAILURE-AND-ROLLBACK.md); do not try to patch assets.

## 2. Branch protection for `master`

```sh
gh api -X PUT repos/OWNER/REPO/branches/master/protection --input - <<'JSON'
{
  "required_status_checks": {
    "strict": true,
    "contexts": ["Verify repository metadata"]
  },
  "enforce_admins": false,
  "required_pull_request_reviews": null,
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "required_conversation_resolution": true
}
JSON
```

A maintainer can merge directly, but the verification check must pass and force
pushes/deletions are disabled.

## 3. Immutable release tags

```sh
gh api -X POST repos/OWNER/REPO/rulesets --input - <<'JSON'
{
  "name": "immutable-rootfs-release-tags",
  "target": "tag",
  "enforcement": "active",
  "conditions": {
    "ref_name": {
      "include": ["refs/tags/qa-rootfs-r*", "refs/tags/rootfs-r*"],
      "exclude": []
    }
  },
  "rules": [
    {"type": "deletion"},
    {"type": "non_fast_forward"}
  ]
}
JSON
```

Do not block creation of the first tag; the workflows refuse to reuse an
existing version.

## 4. Environments

Only two environments are required:

```sh
gh api -X PUT repos/OWNER/REPO/environments/rootfs-qa --input - <<'JSON'
{
  "wait_timer": 0,
  "deployment_branch_policy": null
}
JSON

gh api -X PUT repos/OWNER/REPO/environments/rootfs-production --input - <<'JSON'
{
  "wait_timer": 0,
  "deployment_branch_policy": {
    "protected_branches": false,
    "custom_branch_policies": true
  }
}
JSON
```

Restrict `rootfs-production` deployment branches to `master` in the environment
settings. Required reviewers are optional; the manual authorization gate is the
`confirm` input on the Stable promotion workflow plus maintainer-only dispatch.

## 5. Secrets

Set the signing secrets in the protected environments, never in Git:

```sh
# Paste the Base64 raw Ed25519 seed when prompted.
gh secret set ROOTFS_QA_ED25519_PRIVATE_KEY_B64 --env rootfs-qa
gh secret set ROOTFS_STABLE_ED25519_PRIVATE_KEY_B64 --env rootfs-production
```

Do not pass secrets with `-b`; that can leave them in shell history or process
listings. Stable signing is only allowed after the offline key ceremony.

## 6. Actions permissions

- Keep the default workflow token read-only; release workflows request
  `contents: write` explicitly.
- Disable Actions on forked pull requests that need secrets.
- Keep secret scanning and push protection enabled.

## Checklist

- [ ] `immutable_releases = true`
- [ ] `master` protected; verification check required; no force push/deletion
- [ ] tag ruleset blocks deletion and force update for release tags
- [ ] `rootfs-qa` environment exists
- [ ] `rootfs-production` environment exists, restricted to `master`
- [ ] QA private-key secret exists in `rootfs-qa`
- [ ] Stable public key and fingerprint committed
- [ ] Stable private-key secret exists in `rootfs-production`
