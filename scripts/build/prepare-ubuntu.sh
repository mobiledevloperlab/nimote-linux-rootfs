#!/bin/sh
# BUILD-TIME ONLY: executed inside the Ubuntu staging rootfs under PRoot/QEMU.
set -eu
export DEBIAN_FRONTEND=noninteractive
test "$(. /etc/os-release; echo "$ID")" = ubuntu
case "$(dpkg --print-architecture)" in arm64|amd64) ;; *) echo "unsupported Ubuntu ABI" >&2; exit 1 ;; esac

mkdir -p /run/sshd /workspace /root/.ssh /usr/share/nimote
chmod 755 /run
chmod 700 /root/.ssh
printf '#!/bin/sh\n# nimote build shim\nexit 0\n' > /usr/bin/systemctl
chmod 755 /usr/bin/systemctl
printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d
chmod 755 /usr/sbin/policy-rc.d
mkdir -p /etc/apt/apt.conf.d
printf 'APT::Sandbox::User "root";\n' > /etc/apt/apt.conf.d/99nimote-sandbox
mkdir -p /var/lib/ucf
chmod 777 /var/lib/ucf
touch /var/lib/ucf/hashfile /var/lib/ucf/registry
chmod 666 /var/lib/ucf/hashfile /var/lib/ucf/registry
# Avoid QEMU host-key generation crashes during openssh-server postinst. These
# placeholders are build-only and are removed before the archive is written.
mkdir -p /etc/ssh
: > /etc/ssh/ssh_host_rsa_key
: > /etc/ssh/ssh_host_ecdsa_key
: > /etc/ssh/ssh_host_ed25519_key

apt-get -o Acquire::Retries=5 update
# Install ucf first. Its postinst creates the state directory; PRoot's
# access() emulation can misreport the state files as unwritable even when they
# are 0666, which makes openssh-server's postinst fail. Recreate the state and
# bypass only ucf's build-time `test -w` checks; the actual writes still use
# normal filesystem permissions.
apt-get -o Acquire::Retries=5 install -y --no-install-recommends ucf
mkdir -p /var/lib/ucf
chmod 777 /var/lib/ucf
touch /var/lib/ucf/hashfile /var/lib/ucf/registry
chmod 666 /var/lib/ucf/hashfile /var/lib/ucf/registry
sed -i 's/\[ ! -w "\$statedir\/hashfile" \]/false/' /usr/bin/ucf
sed -i 's/\[ ! -w "\$statedir\/registry" \]/false/' /usr/bin/ucfr
# Current ucf versions combine the existence and write checks in one test.
sed -i 's/\[ -e "\$statedir\/hashfile" -a ! -w "\$statedir\/hashfile" \]/false/' /usr/bin/ucf
sed -i 's/\[ -e "\$statedir\/registry" -a ! -w "\$statedir\/registry" \]/false/' /usr/bin/ucfr
# Keep the pinned Ubuntu Base coherent instead of performing a full in-place
# distribution upgrade under QEMU. Installing the required packages below may
# still pull pinned security dependencies from the snapshot.
apt-get -o Acquire::Retries=5 install -y --no-install-recommends \
    bash coreutils apt dpkg openssh-server openssh-client git

dpkg-query -W -f='${binary:Package}\t${Version}\t${Architecture}\t${source:Package}\t${source:Version}\n' \
    > /usr/share/nimote/packages.tsv

# Record exact corresponding-source URIs while the deb-src indexes are still
# present.  A package without an entry is reported by the compliance gate.
: > /usr/share/nimote/sources.tsv
awk -F'\t' 'NF >= 5 {print $4 "\t" $5}' /usr/share/nimote/packages.tsv \
    | sort -u > /tmp/nimote-source-packages.txt
while IFS="$(printf '\t')" read -r src ver; do
    [ -n "$src" ] || continue
    out="$(apt-get source --print-uris -qq "$src=$ver" 2>/dev/null || true)"
    [ -n "$out" ] || out="$(apt-get source --print-uris -qq "$src" 2>/dev/null || true)"
    [ -n "$out" ] || continue
    printf '%s\n' "$out" | while read -r url file size hash; do
        url="${url#\'}"; url="${url%\'}"
        case "$url" in https://*) ;; *) continue ;; esac
        printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$src" "$ver" "$url" "$file" "$size" "$hash"
    done >> /usr/share/nimote/sources.tsv
done < /tmp/nimote-source-packages.txt

# Rebuild the CA store from the distribution package so the image does not
# contain the runner's build-time CA certificates.
if command -v update-ca-certificates >/dev/null 2>&1; then
    rm -rf /etc/ssl/certs
    mkdir -p /etc/ssl/certs
    update-ca-certificates --fresh >/dev/null 2>&1 || update-ca-certificates >/dev/null 2>&1 || true
fi
dpkg --audit
git --version
ssh -V
apt --version
test -s /etc/ssl/certs/ca-certificates.crt
test -x /usr/sbin/sshd
rm -f /etc/ssh/ssh_host_* /etc/ssh/nimote_host_* /root/.ssh/*
rm -f /usr/bin/systemctl
apt-get clean
rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/* /var/cache/debconf/* /var/cache/ldconfig/aux-cache
rm -rf /var/log/* /var/log/.[!.]* 2>/dev/null || true
rm -rf /usr/share/man /usr/share/info /usr/share/locale
find /usr/share/doc -type f ! -name copyright ! -iname '*license*' \
    ! -iname '*copying*' ! -iname '*notice*' -delete
printf 'NIMOTE_UBUNTU_ROOTFS_BUILD_OK\n'
