#!/usr/bin/env bash
# Run the checks that do not require GitHub, signing keys or a device.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

python3 -m scripts.rootfs_release check-repo
python3 -m unittest discover -s tests -v
find scripts tests -name '*.py' -print0 | xargs -0 python3 -m py_compile
bash -n scripts/build/build-rootfs.sh scripts/build/prepare-*.sh
python3 - <<'PY'
import pathlib
import sys
import yaml
for path in sorted(pathlib.Path(".github/workflows").glob("*.yml")):
    yaml.safe_load(path.read_text())
    print(f"YAML OK {path}")
PY

if command -v actionlint >/dev/null; then
    actionlint -color
else
    echo "actionlint is not installed locally; CI installs v1.7.7" >&2
fi

if git ls-files | grep -E '\.(tgz|tar|tar\.gz|tar\.xz|tar\.zst)$'; then
    echo "RootFS archives must not be tracked by Git" >&2
    exit 1
fi
echo "Local verification passed."
