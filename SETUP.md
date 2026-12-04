# SETUP — one-time and per-release operations

This is the shortest path to a working QA/Stable channel. Commands are for the
repository owner. No Stable release is authorized by running this file alone.

## 0. Prerequisites

- Repository: `mobiledevloperlab/nimote-linux-rootfs`
- `gh` authenticated with admin permission
- Python 3.12+ with `cryptography`
- An offline machine for the Stable key ceremony

```sh
git clone git@github.com:mobiledevloperlab/nimote-linux-rootfs.git
cd nimote-linux-rootfs
python3 -m pip install cryptography
bash scripts/verify-local.sh
```

## 1. Provision the Stable key (offline)

```sh
python3 -m scripts.rootfs_release keygen \
  --out /secure/offline/nimote-rootfs-stable-2026
```

Copy only the public key into the repository:

```sh
cp /secure/offline/nimote-rootfs-stable-2026/ed25519-public.b64 \
   keys/stable-ed25519-public.b64
python3 -m scripts.rootfs_release public-fingerprint \
  --public-key keys/stable-ed25519-public.b64
```

Put the printed `fingerprintSha256` into
`config/channels.json` → `channels.stable.publicKeyFingerprintSha256`, and record
it in `keys/README.md`. Commit and push this public-key change through a normal
review. Never copy the private key into the repository.

## 2. GitHub settings

### 2.1 Immutable releases

Repository **Settings → General → Releases → Immutable releases → Enable**.

### 2.2 Branch protection

```sh
gh api -X PUT repos/mobiledevloperlab/nimote-linux-rootfs/branches/master/protection --input - <<'JSON'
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

### 2.3 Immutable release tags

```sh
gh api -X POST repos/mobiledevloperlab/nimote-linux-rootfs/rulesets --input - <<'JSON'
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

### 2.4 Environments

```sh
gh api -X PUT repos/mobiledevloperlab/nimote-linux-rootfs/environments/rootfs-qa --input - <<'JSON'
{"wait_timer": 0, "deployment_branch_policy": null}
JSON

gh api -X PUT repos/mobiledevloperlab/nimote-linux-rootfs/environments/rootfs-production --input - <<'JSON'
{
  "wait_timer": 0,
  "deployment_branch_policy": {
    "protected_branches": false,
    "custom_branch_policies": true
  }
}
JSON
```

In **Settings → Environments → rootfs-production**, restrict deployment branches
to `master`. Required reviewers are optional; the release workflow requires the
`PROMOTE_STABLE` confirmation and is maintainer-dispatched.

### 2.5 Secrets

```sh
# Existing QA key (paste when prompted)
gh secret set ROOTFS_QA_ED25519_PRIVATE_KEY_B64 --env rootfs-qa

# Stable key after the offline ceremony (paste when prompted)
gh secret set ROOTFS_STABLE_ED25519_PRIVATE_KEY_B64 --env rootfs-production
```

Do not pass secrets with `-b`.

### 2.6 Verify settings

```sh
python3 scripts/check_github_settings.py
```

or run **Audit GitHub production settings** from Actions. All listed blockers
must be gone before Stable promotion.

## 3. Next QA release

Follow [`docs/NEXT-QA-RELEASE.md`](NEXT-QA-RELEASE.md). Summary:

```sh
# after the reviewed change is on master
git tag -a qa-rootfs-r2026.12.03.1 <reviewed-commit> \
  -m "QA RootFS r2026.12.03.1"
git push origin qa-rootfs-r2026.12.03.1
```

The tag runs **QA RootFS prerelease**, publishes a Pre-release and verifies the
published bytes. If the workflow fails, fix and use a new suffix; do not reuse the
tag.

## 3.5 Client trust switch

The current NimoteCode checkout still pins the QA key and channel `qa`. Before a
production client build can consume Stable, that client must be built with the
Stable public key and `LOCAL_LINUX_ROOTFS_RELEASE_CHANNEL=stable`. Do not change
the production client to Stable before the Stable key exists and a QA release
has passed. This repository does not modify the client protocol.

## 4. Stable promotion (only after QA passes)

Run **Promote a QA release to Stable** with:

```text
qa_version:      r2026.12.03.1
stable_version:  r2026.12.03
confirm:         PROMOTE_STABLE
```

This does not rebuild. It downloads the accepted QA archives, verifies them,
re-signs only the manifests/channel index with the Stable key, generates source
bundles, verifies the full bundle, creates a stable draft, publishes it, and
re-downloads it for acceptance.

Do not run this until the Stable key, GitHub settings, QA device acceptance and
compliance gate are complete.

## 5. Withdrawal

Use **Withdraw a RootFS release** with `action=delete-release` and
`confirm=WITHDRAW`. With immutable releases, deletion is the supported way to
stop the client from selecting a bad version; the tag is retained and the
version is never reused.

## Minimal command checklist

```sh
bash scripts/verify-local.sh
python3 scripts/check_github_settings.py
git tag -a qa-rootfs-rYYYY.MM.DD.N <commit> -m "QA RootFS ..."
git push origin qa-rootfs-rYYYY.MM.DD.N
# after QA passes and all SETUP items are done:
# run Promote a QA release to Stable
```
