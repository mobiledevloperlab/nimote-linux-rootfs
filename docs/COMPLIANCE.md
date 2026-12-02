# Compliance status

Publication is blocked until every row below is complete and independently
reviewed.

| Distro | Package inventory | Per-package licenses | Aggregate notices | Exact source mapping | Source delivery |
| --- | --- | --- | --- | --- | --- |
| Ubuntu 24.04 | present | present | present | previously generated | must be rebound to release |
| Debian 13 | present | in image | missing | missing | missing |
| Alpine 3.22 | present | package DB only | missing | missing | missing |
| Kali rolling | present | in image | missing | missing | missing |

The eventual release should include `THIRD_PARTY_NOTICES-<distro>.txt`, a
machine-readable package/license inventory for each ABI, and a checksummed
source manifest that identifies where corresponding source can be obtained.
Copyleft source obligations apply to the exact binaries distributed, not merely
to nominal package names.

Repository-authored code and documentation use Apache-2.0. Distribution images
and packages remain subject to their respective upstream licenses.
