# Container Build Validation — 2026-12-04

This record covers local builds performed inside the development container. It
is not GitHub Actions evidence and does not replace ARM64 real-device QA.

Build inputs used `SOURCE_DATE_EPOCH=1796169600`, PRoot 5.4, QEMU 8.2.2 for
Ubuntu/Debian/Alpine ARM64 and QEMU 10.0.13 for Kali ARM64, plus the pinned bases/repository metadata in
`config/distributions.json`. Ubuntu used archive/ports/security endpoints with
SHA-256-pinned signed `InRelease` files after `snapshot.ubuntu.com` repeatedly
returned 502/503 responses.

| Distribution | Architecture | Archive SHA-256 | Compressed bytes | Extracted bytes | Compliance |
| --- | --- | --- | ---: | ---: | --- |
| Ubuntu | arm64 | `1bf0a5c287e6697c255ae2d013e93e2a28c3cc62119cece395b0f5798a84831b` | 53,624,376 | 184,286,300 | pass |
| Ubuntu | amd64 | `335fff8e97e416a5167c9da05416f85d0da73020ca26c2e10cf6916ae06b6850` | 54,542,444 | 159,125,138 | pass |
| Debian | arm64 | `baa0da978f11619a297ccb36c057d0f24f5fdd961ad5a517cfb818d92dbc7d8b` | 110,460,088 | 361,165,819 | pass |
| Debian | amd64 | `6c9a7e6c91d13250ecb48560f82debc4eb9ccb650c0533c9381ae117283a9cf0` | 110,718,775 | 326,538,002 | pass |
| Alpine | arm64 | `e896f3080bb5fe46e4e33f2a954e17413fc80c6cae3cf3e1d8ada02af232b257` | 14,605,065 | 36,376,035 | review |
| Alpine | amd64 | `8f29f90ef772f4b428d633acae77be26cc97151d773eb42fdc054da9f6eedfac` | 14,262,839 | 32,486,180 | review |
| Kali | arm64 | `9ea95a3c3898ab37fd0d9f6a65021fc242d6491e8d84e219e210d5a3c95929f8` | 105,769,143 | 331,289,657 | pass |
| Kali | amd64 | `514b53e340cb991b721366ef3293a71d2a85598b30262ec847c1d3146b818b8e` | 109,152,935 | 302,455,338 | pass |

All eight archives passed gzip and tar traversal checks in addition to the
archive inspector's distro, version, ABI, required-file and size checks.
Debian's ARM64 build reached and completed the OpenSSH post-install step with
the build-time `runit-helper` executable exclusion in effect.

Compliance evidence was generated from each exact archive. Ubuntu, Debian and
Kali have complete observed licence-text and verified source-artifact mappings.
Alpine's source mapping is now complete: the SHA-256-pinned `v3.22.8` aports
archive supplies every APKBUILD and local patch, while checksum-listed external
artifacts come from Alpine's versioned distfiles mirror. This covers dynamic
APKBUILD source definitions without executing upstream shell code. Alpine
remains blocked only because its packages do not ship licence text in the image.
No licence or source facts were fabricated.

All four corresponding-source bundles were downloaded and verified locally:

| Distribution | Entries | Bundle bytes | Bundle SHA-256 |
| --- | ---: | ---: | --- |
| Ubuntu | 276 | 335,058,071 | `a20793c767c68e12c6b322342c9803647e7aadfbe766c1edd39267687650634e` |
| Debian | 415 | 463,712,871 | `7e18b5149c00e9c4fa891b33d0d57a7a9b1b787a36b5d6c84e06494a54f88566` |
| Kali | 386 | 488,833,141 | `f32728b927fd3d7e8fe56082ff00f40fc5e72a31879dff9f3c4f74e01d067554` |
| Alpine | 85 | 135,217,629 | `0f8c7b61e7e81b8c9670e221900a9f8b28fd6116102f8afd19ab6c3703df3599` |

Each delivery record, bundle SHA-256 and tar member count was checked.

Remaining production gates:

- Run the matrix in GitHub Actions with the committed workflow pins.
- Complete Alpine licence-text compliance.
- Provision the independent stable key and required GitHub settings.
- Perform QA acceptance and ARM64 real-device install/start/SSH/update/rollback tests.
- Exercise Stable promotion without rebuilding and compare every QA archive hash.
- Build the production client with the stable key and `stable` channel.

No Stable release was created or modified during this validation.
