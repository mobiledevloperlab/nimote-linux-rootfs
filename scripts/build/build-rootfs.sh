#!/usr/bin/env bash
# Build one Nimote RootFS image from an immutable upstream base.
#
# This is the only supported CI build path. It pins the base image and package
# repositories, runs the distro prepare script under PRoot/QEMU, writes a
# deterministic gzip archive and emits the metadata consumed by the signing job.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DISTRO=""
ARCH=""
VERSION=""
RELEASE_VERSION=""
BASE_URL=""
BASE_SHA256=""
BASE_FILE=""
ROOTFS_VERSION=""
OUTPUT=""
WORK=""
SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(date -u +%s)}"
KEEP_WORK=0

usage() {
    cat >&2 <<'EOF'
usage: build-rootfs.sh --distro DISTRO --arch arm64|amd64 --version VERSION \
       --release-version rYYYY.MM.DD[.N] --output DIR [options]
options:
  --base-url URL --base-sha256 HEX  override the configured upstream base
  --base-file PATH                  use an already-materialised base tar
  --rootfs-version NAME             override the configured rootfs identity
  --work DIR --keep-work            keep the extracted staging tree
EOF
    exit 2
}

while (($#)); do
    case "$1" in
        --distro) DISTRO="${2:-}"; shift 2 ;;
        --arch) ARCH="${2:-}"; shift 2 ;;
        --version) VERSION="${2:-}"; shift 2 ;;
        --release-version) RELEASE_VERSION="${2:-}"; shift 2 ;;
        --base-url) BASE_URL="${2:-}"; shift 2 ;;
        --base-sha256) BASE_SHA256="${2:-}"; shift 2 ;;
        --base-file) BASE_FILE="${2:-}"; shift 2 ;;
        --rootfs-version) ROOTFS_VERSION="${2:-}"; shift 2 ;;
        --output) OUTPUT="${2:-}"; shift 2 ;;
        --work) WORK="${2:-}"; shift 2 ;;
        --keep-work) KEEP_WORK=1; shift ;;
        --source-date-epoch) SOURCE_DATE_EPOCH="${2:-}"; shift 2 ;;
        *) usage ;;
    esac
done

case "$DISTRO" in ubuntu|debian|alpine|kali) ;; *) usage ;; esac
[[ "$ARCH" == "arm64" || "$ARCH" == "amd64" ]] || usage
[[ -n "$VERSION" && -n "$RELEASE_VERSION" && -n "$OUTPUT" ]] || usage
[[ "$SOURCE_DATE_EPOCH" =~ ^[0-9]+$ ]] || { echo "SOURCE_DATE_EPOCH must be an integer" >&2; exit 2; }

export PYTHONPATH="$ROOT${PYTHONPATH:+:$PYTHONPATH}"
config_get() {
    python3 -m scripts.rootfs_release config-get "$@"
}

if [[ -z "$BASE_FILE" ]]; then
    if [[ -z "$BASE_URL" ]]; then BASE_URL="$(config_get "distributions.$DISTRO.upstream.base.$ARCH.url" --default '')"; fi
    [[ "$BASE_URL" == https://* ]] || { echo "--base-url must be HTTPS" >&2; exit 2; }
else
    [[ -f "$BASE_FILE" ]] || { echo "--base-file does not exist" >&2; exit 2; }
    BASE_FILE="$(cd "$(dirname "$BASE_FILE")" && pwd)/$(basename "$BASE_FILE")"
fi
if [[ -z "$BASE_SHA256" ]]; then BASE_SHA256="$(config_get "distributions.$DISTRO.upstream.base.$ARCH.sha256" --default '')"; fi
if [[ -z "$ROOTFS_VERSION" ]]; then
    ROOTFS_VERSION="$(config_get "distributions.$DISTRO.rootfsVersionTemplate")"
    ROOTFS_VERSION="${ROOTFS_VERSION//\{arch\}/$ARCH}"
fi
[[ "$BASE_SHA256" =~ ^[0-9a-f]{64}$ ]] || { echo "invalid --base-sha256" >&2; exit 2; }
[[ -n "$ROOTFS_VERSION" ]] || { echo "rootfs version is empty" >&2; exit 2; }

PROOT="${PROOT:-$(command -v proot || true)}"
[[ -n "$PROOT" ]] || { echo "proot is required (set PROOT=/path/to/proot)" >&2; exit 127; }
if [[ "$ARCH" == "arm64" && "$(uname -m)" != "aarch64" ]]; then
    QEMU="${QEMU_AARCH64:-$(command -v qemu-aarch64-static || true)}"
    [[ -n "$QEMU" ]] || { echo "qemu-aarch64-static is required for arm64" >&2; exit 127; }
else
    QEMU=""
fi

mkdir -p "$OUTPUT"
OUTPUT="$(cd "$OUTPUT" && pwd)"
WORK="${WORK:-$ROOT/build/rootfs-build/$DISTRO-$ARCH}"
mkdir -p "$WORK"
WORK="$(cd "$WORK" && pwd)"
BASE="$WORK/base.tar"
if [[ -n "$BASE_FILE" ]]; then BASE="$BASE_FILE"; fi
ROOTFS="$WORK/rootfs"
TMP="$WORK/tmp"
RUN="$WORK/run"
STAGING="$OUTPUT/$DISTRO-minimal-$ARCH.tgz"
METADATA="$OUTPUT/metadata"
mkdir -p "$METADATA"

cleanup() {
    if [[ "$KEEP_WORK" == "0" ]]; then rm -rf -- "$WORK"; fi
}
trap cleanup EXIT

if [[ -n "$BASE_FILE" ]]; then
    echo "$BASE_SHA256  $BASE" | sha256sum -c -
elif [[ ! -f "$BASE" ]] || ! echo "$BASE_SHA256  $BASE" | sha256sum -c - >/dev/null 2>&1; then
    rm -f -- "$BASE"
    echo "Downloading $BASE_URL"
    curl -fL --retry 3 --retry-delay 2 -o "$BASE.part" "$BASE_URL"
    echo "$BASE_SHA256  $BASE.part" | sha256sum -c -
    mv "$BASE.part" "$BASE"
fi

rm -rf -- "$ROOTFS"
mkdir -p "$ROOTFS" "$TMP" "$RUN"
tar -xf "$BASE" -C "$ROOTFS" --numeric-owner
shell=""
for candidate in bin/sh usr/bin/sh bin/bash usr/bin/bash; do
    probe="$ROOTFS/$candidate"
    if [[ -L "$probe" ]]; then
        target="$(readlink "$probe")"
        target="${target#/}"
        probe="$ROOTFS/$target"
    fi
    if [[ -x "$probe" ]]; then shell="$probe"; break; fi
done
[[ -n "$shell" ]] || { echo "base image has no executable shell" >&2; exit 1; }

# A minimal Docker/OCI base may ship only a bundle, without the hashed links
# GnuTLS expects, and it will not trust the runner's build proxy. Bootstrap the
# complete runner CA directory for the package-manager phase. The prepare
# script rebuilds /etc/ssl/certs from the distribution's own ca-certificates
# package before the archive is written, so no runner-specific CA is shipped.
mkdir -p "$ROOTFS/etc/ssl/certs"
cp -a /etc/ssl/certs/. "$ROOTFS/etc/ssl/certs/"

write_apt_sources() {
    local base="$1" security="$2" suites="$3" security_suites="$4"
    local components="$5" keyring="$6" release_sha="$7" release_pins_json="$8"
    rm -f "$ROOTFS/etc/apt/sources.list" "$ROOTFS"/etc/apt/sources.list.d/*.list \
          "$ROOTFS"/etc/apt/sources.list.d/*.sources
    mkdir -p "$ROOTFS/etc/apt/sources.list.d"
    {
        echo "Types: deb deb-src"
        echo "URIs: $base"
        echo "Suites: $suites"
        echo "Components: $components"
        if [[ -n "$keyring" && -f "$ROOTFS$keyring" ]]; then echo "Signed-By: $keyring"; fi
        echo
        if [[ -n "$security" ]]; then
            echo "Types: deb deb-src"
            echo "URIs: $security"
            echo "Suites: $security_suites"
            echo "Components: $components"
            if [[ -n "$keyring" && -f "$ROOTFS$keyring" ]]; then echo "Signed-By: $keyring"; fi
            echo
        fi
    } > "$ROOTFS/etc/apt/sources.list.d/nimote.sources"
    if [[ -n "$release_sha" ]]; then
        local suite="${suites%% *}"
        curl -fsSL --retry 3 --retry-delay 2 "$base/dists/$suite/InRelease" \
            -o "$WORK/InRelease-$suite"
        local actual
        actual="$(sha256sum "$WORK/InRelease-$suite" | awk '{print $1}')"
        [[ "$actual" == "$release_sha" ]] || {
            echo "$suite InRelease hash $actual does not match pinned $release_sha" >&2
            exit 2
        }
    fi
    while IFS="$(printf '\t')" read -r suite expected; do
        [[ -n "$suite" && -n "$expected" ]] || continue
        local uri="$base"
        if [[ " $security_suites " == *" $suite "* ]]; then uri="$security"; fi
        [[ -n "$uri" ]] || { echo "no repository URI for pinned suite $suite" >&2; exit 2; }
        curl -fsSL --retry 3 --retry-delay 2 "$uri/dists/$suite/InRelease" \
            -o "$WORK/InRelease-$suite"
        local actual
        actual="$(sha256sum "$WORK/InRelease-$suite" | awk '{print $1}')"
        [[ "$actual" == "$expected" ]] || {
            echo "$suite InRelease hash $actual does not match pinned $expected" >&2
            exit 2
        }
    done < <(python3 - "$release_pins_json" <<'PY'
import json, sys
for suite, digest in sorted(json.loads(sys.argv[1]).items()):
    print(f"{suite}\t{digest}")
PY
)
}

case "$DISTRO" in
    ubuntu|debian|kali)
        apt_base="$(config_get "distributions.$DISTRO.upstream.apt.snapshotBaseByArch.$ARCH" --default '')"
        if [[ -z "$apt_base" ]]; then
            apt_base="$(config_get "distributions.$DISTRO.upstream.apt.snapshotBase")"
        fi
        apt_security="$(config_get "distributions.$DISTRO.upstream.apt.securitySnapshotBaseByArch.$ARCH" --default '')"
        if [[ -z "$apt_security" ]]; then
            apt_security="$(config_get "distributions.$DISTRO.upstream.apt.securitySnapshotBase" --default '')"
        fi
        apt_suites="$(python3 - "$ROOT" "$DISTRO" <<'PY'
import json, sys
from pathlib import Path
root, distro = sys.argv[1], sys.argv[2]
data = json.loads((Path(root) / "config/distributions.json").read_text())
apt = data["distributions"][distro]["upstream"]["apt"]
print(" ".join(apt["suites"]))
PY
)"
        apt_security_suites="$(python3 - "$ROOT" "$DISTRO" <<'PY'
import json, sys
from pathlib import Path
root, distro = sys.argv[1], sys.argv[2]
data = json.loads((Path(root) / "config/distributions.json").read_text())
apt = data["distributions"][distro]["upstream"]["apt"]
print(" ".join(apt.get("securitySuites", [])))
PY
)"
        apt_components="$(python3 - "$ROOT" "$DISTRO" <<'PY'
import json, sys
from pathlib import Path
root, distro = sys.argv[1], sys.argv[2]
data = json.loads((Path(root) / "config/distributions.json").read_text())
apt = data["distributions"][distro]["upstream"]["apt"]
print(" ".join(apt["components"]))
PY
)"
        apt_keyring="$(config_get "distributions.$DISTRO.upstream.apt.keyring")"
        apt_release_sha="$(config_get "distributions.$DISTRO.upstream.apt.releaseSha256" --default '')"
        apt_release_pins="$(config_get "distributions.$DISTRO.upstream.apt.releaseSha256BySuite" --json --default '{}')"
        # Minimal Docker/OCI bases may not yet have update-ca-certificates'
        # hashed links. Point APT's HTTPS method at the verified bundle.
        mkdir -p "$ROOTFS/etc/apt/apt.conf.d"
        printf 'Acquire::https::CaInfo "/etc/ssl/certs/ca-certificates.crt";\n' \
            > "$ROOTFS/etc/apt/apt.conf.d/99nimote-ca"
        write_apt_sources "$apt_base" "$apt_security" "$apt_suites" \
            "$apt_security_suites" "$apt_components" "$apt_keyring" \
            "$apt_release_sha" "$apt_release_pins"
        ;;
    alpine)
        python3 - "$ROOT" "$DISTRO" "$ROOTFS/etc/apk/repositories" <<'PY'
import json, sys
from pathlib import Path
root, distro, output = sys.argv[1], sys.argv[2], sys.argv[3]
data = json.loads((Path(root) / "config/distributions.json").read_text())
repos = data["distributions"][distro]["upstream"]["apk"]["repositories"]
Path(output).write_text("\n".join(repos) + "\n")
PY
        ;;
esac

cp "$ROOT/scripts/build/prepare-$DISTRO.sh" "$ROOTFS/nimote-prepare.sh"
chmod 755 "$ROOTFS/nimote-prepare.sh"
rm -f "$ROOTFS/etc/resolv.conf"
cp /etc/resolv.conf "$WORK/resolv.conf"

PROOT_ARGS=(-r "$ROOTFS" -0 -w / -b /dev -b /proc
    -b "$WORK/resolv.conf:/etc/resolv.conf"
    -b "$TMP:/tmp" -b "$TMP:/var/tmp" -b "$RUN:/run")
if [[ -n "$QEMU" ]]; then PROOT_ARGS=(-q "$QEMU" "${PROOT_ARGS[@]}"); fi
export PROOT_NO_SECCOMP=1

echo "Preparing $DISTRO $VERSION ($ARCH)"
"$PROOT" "${PROOT_ARGS[@]}" /bin/sh /nimote-prepare.sh

echo "Verifying the prepared userspace"
"$PROOT" "${PROOT_ARGS[@]}" /bin/sh -c \
    'git --version >/dev/null && ssh -V >/dev/null 2>&1 && test -s /etc/ssl/certs/ca-certificates.crt'

echo "Writing deterministic archive"
rm -f -- "$STAGING"
tar -C "$ROOTFS" --numeric-owner --hard-dereference --sort=name \
    --mtime="@$SOURCE_DATE_EPOCH" --owner=0 --group=0 \
    --exclude=./dev --exclude=./proc --exclude=./sys --exclude=./out \
    --exclude=./host-rootfs --exclude=./run --exclude=./nimote-prepare.sh \
    --exclude='*/.l2s.*' -cf - . | gzip -n -9 > "$STAGING"

python3 -m scripts.rootfs_release inspect-archive \
    --archive "$STAGING" --distro "$DISTRO" --arch "$ARCH" \
    --release-version "$RELEASE_VERSION" --rootfs-version "$ROOTFS_VERSION" \
    --output-dir "$METADATA"

echo "Candidate rootfs: $STAGING"
echo "Metadata: $METADATA/$DISTRO-$ARCH.json"
