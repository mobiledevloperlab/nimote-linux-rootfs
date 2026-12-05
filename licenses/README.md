# Canonical licence texts

`spdx/` contains unmodified canonical licence texts from
[SPDX license-list-data](https://github.com/spdx/license-list-data) tag
`v3.29.0`. `SOURCES.json` records each source URL, size and SHA-256.

These texts are used by the Alpine licence audit when an upstream APKBUILD
declares an SPDX identifier but the pinned source archive does not contain a
separate named licence file. The audit still records the upstream source
archive/member and hash for every notice file it can extract. Canonical texts
are not a substitute for source delivery and are not presented as package
copyright notices.

The files are not a legal opinion. See `config/alpine-license-review.json` for
the reviewed package-origin decisions and `docs/COMPLIANCE.md` for the release
gate.
