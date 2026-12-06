# Maintainer setup

Configure the repository using the [GitHub settings checklist](docs/GITHUB-SETTINGS.md) and the [key ceremony](docs/KEY-CEREMONY.md). Use the existing channel keys; do not rotate keys as part of build or acceptance work.

```sh
repo=mobiledevloperlab/nimote-linux-rootfs
gh auth status
python3 scripts/check_github_settings.py --repository "$repo"
```

Use an authorized administrator for settings or secret changes. The script is a read-only audit; check any settings it does not cover in GitHub. Keep `master` protected by the metadata verification check, tag updates and deletions restricted, and immutable releases enabled. The `rootfs-qa` and `rootfs-production` environments have independent signing secrets. Never commit private keys or include them in logs or artifacts.

For builds, QA prereleases, verify-only promotion and separately authorized Stable publication, use the [release operations guide](docs/RELEASE-OPERATIONS.md). For an existing release, [verify the published assets](README.md#verify-build-and-contribute) and use the [device acceptance checklist](docs/ARM64-ACCEPTANCE.md); do not start a new build or republish simply to repeat acceptance.
