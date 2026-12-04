#!/usr/bin/env bash
# Build all configured distributions/architectures and optionally assemble a
# locally verifiable release bundle.
#
# This is the same path used by the GitHub build matrix. It does not publish.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
RELEASE_VERSION=""
OUTPUT=""
WORK=""
BASE_URL=""
CHANNEL="qa"
PRIVATE_KEY=""
PUBLIC_KEY=""
MIN_APP_VERSION_CODE=70

usage() {
    cat >&2 <<'EOF'
usage: build-all.sh --release-version rYYYY.MM.DD[.N] --output DIR --work DIR \
       [--channel qa|stable] [--base-url URL] [--private-key FILE] [--public-key FILE] \
       [--min-app-version-code N]
EOF
    exit 2
}

while (($#)); do
    case "$1" in
        --release-version) RELEASE_VERSION="${2:-}"; shift 2 ;;
        --output) OUTPUT="${2:-}"; shift 2 ;;
        --work) WORK="${2:-}"; shift 2 ;;
        --base-url) BASE_URL="${2:-}"; shift 2 ;;
        --channel) CHANNEL="${2:-}"; shift 2 ;;
        --private-key) PRIVATE_KEY="${2:-}"; shift 2 ;;
        --public-key) PUBLIC_KEY="${2:-}"; shift 2 ;;
        --min-app-version-code) MIN_APP_VERSION_CODE="${2:-}"; shift 2 ;;
        *) usage ;;
    esac
done
[[ -n "$RELEASE_VERSION" && -n "$OUTPUT" && -n "$WORK" ]] || usage
mkdir -p "$OUTPUT" "$WORK"
OUTPUT="$(cd "$OUTPUT" && pwd)"
WORK="$(cd "$WORK" && pwd)"
ARTIFACTS="$OUTPUT/artifacts"
RELEASE="$OUTPUT/release"
mkdir -p "$ARTIFACTS" "$RELEASE"

for distro in ubuntu debian alpine kali; do
    version="$(python3 -m scripts.rootfs_release config-get "distributions.$distro.version")"
    stem="$(python3 -m scripts.rootfs_release config-get "distributions.$distro.archiveStem")"
    for arch in arm64 amd64; do
        target="$ARTIFACTS/$distro-$arch"
        evidence="$target/evidence"
        mkdir -p "$target" "$evidence"
        bash "$ROOT/scripts/build/build-rootfs.sh" \
            --distro "$distro" --arch "$arch" --version "$version" \
            --release-version "$RELEASE_VERSION" --output "$target" \
            --work "$WORK/$distro-$arch"
        python3 -m scripts.rootfs_release compliance \
            --archive "$target/$stem-$arch.tgz" --distro "$distro" --arch "$arch" \
            --release-version "$RELEASE_VERSION" --output-dir "$evidence"
        aports_tag="$(python3 -m scripts.rootfs_release config-get \
            "distributions.$distro.upstream.apk.aportsTag" 2>/dev/null || true)"
        if [[ -n "$aports_tag" ]]; then
            python3 -m scripts.rootfs_release enrich-alpine \
                --source-manifest "$evidence/source-manifest-$distro-$arch.json" \
                --packages "$evidence/packages-$distro-$arch.json" \
                --tag "$aports_tag"
        fi
        cp "$target/$stem-$arch.tgz" "$RELEASE/"
        cp "$evidence"/* "$RELEASE/"
        mkdir -p "$RELEASE/metadata"
        cp "$target/metadata/$distro-$arch.json" "$RELEASE/metadata/"
    done
done

if [[ -z "$PRIVATE_KEY" ]]; then
    echo "Built all archives. No private key supplied, so no signed bundle was assembled."
    exit 0
fi
[[ -n "$PUBLIC_KEY" ]] || usage
[[ -n "$BASE_URL" ]] || usage
cp "$PUBLIC_KEY" "$RELEASE/"
cp "$ROOT/LICENSE" "$ROOT/NOTICE" "$ROOT/docs/COMPLIANCE.md" "$RELEASE/"
issued_at="$(date -u +%s)"
python3 -m scripts.rootfs_release build-manifests \
    --channel "$CHANNEL" --version "$RELEASE_VERSION" --issued-at "$issued_at" \
    --base-url "$BASE_URL" --min-app-version-code "$MIN_APP_VERSION_CODE" \
    --metadata-dir "$RELEASE/metadata" --archive-dir "$RELEASE" \
    --output-dir "$RELEASE" --private-key "$PRIVATE_KEY"
python3 -m scripts.rootfs_release build-inventory \
    --release-dir "$RELEASE" --metadata-dir "$RELEASE/metadata" \
    --channel "$CHANNEL" --version "$RELEASE_VERSION"
python3 -m scripts.rootfs_release build-channel-index \
    --release-dir "$RELEASE" --channel "$CHANNEL" --version "$RELEASE_VERSION" \
    --tag "$(python3 -m scripts.rootfs_release config-get "channels.$CHANNEL.tagPrefix")$RELEASE_VERSION" \
    --public-key "$PUBLIC_KEY" --private-key "$PRIVATE_KEY"
python3 -m scripts.rootfs_release render-notes \
    --channel "$CHANNEL" --version "$RELEASE_VERSION" \
    --compliance-dir "$RELEASE" --output "$RELEASE/release-notes.md"
(cd "$RELEASE" && sha256sum $(find . -maxdepth 1 -type f ! -name SHA256SUMS -printf '%f\n' | sort) > SHA256SUMS)
python3 -m scripts.rootfs_release verify-release \
    --dir "$RELEASE" --channel "$CHANNEL" --version "$RELEASE_VERSION" \
    --public-key "$PUBLIC_KEY" --require-channel-index
echo "Signed local bundle verified at $RELEASE"
