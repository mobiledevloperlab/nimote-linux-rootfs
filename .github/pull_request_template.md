## Summary

## Release impact

- [ ] No release input changed
- [ ] Distribution pin / version changed
- [ ] Signing key or fingerprint changed
- [ ] Workflow or GitHub setting changed
- [ ] Client protocol or asset naming changed (requires separate client review)

## Verification

- [ ] `python3 -m scripts.rootfs_release check-repo`
- [ ] `python3 -m unittest discover -s tests -v`
- [ ] actionlint passes
- [ ] No private key, secret or archive is included
- [ ] No existing tag or GitHub Release is modified
- [ ] Compliance evidence is real, not hand-edited to pass

## Notes for reviewers

Do not merge a stable-key change without the offline fingerprint verification
record described in `docs/KEY-CEREMONY.md`.
