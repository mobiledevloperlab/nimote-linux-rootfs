#!/usr/bin/env python3
"""Backward-compatible wrapper for the release repository policy check."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.rootfs_release.verify import check_repository  # noqa: E402


def main() -> int:
    report = check_repository(ROOT)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
