#!/bin/sh
# BUILD-TIME ONLY: executed inside the Debian staging rootfs under PRoot/QEMU.
set -eu
export DEBIAN_FRONTEND=noninteractive
test "$(. /etc/os-release; echo "$ID")" = debian
case "$(dpkg --print-architecture)" in arm64|amd64) ;; *) echo "unsupported Debian ABI" >&2; exit 1 ;; esac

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
# PRoot/QEMU can crash while openssh-server's postinst generates Ed25519 host
# keys. Empty build-time placeholders make postinst skip generation; all host
# keys are removed below and the client creates fresh keys on first boot.
mkdir -p /etc/ssh
: > /etc/ssh/ssh_host_rsa_key
: > /etc/ssh/ssh_host_ecdsa_key
: > /etc/ssh/ssh_host_ed25519_key

apt-get -o Acquire::Retries=3 update
# Debian 13's openssh-server invokes dh-runit.  The runit helper crashes
# under QEMU during image builds; install it first, remove the helper, then
# let openssh-server's postinst skip the runit action.  The helper is not
# needed on Android and the package remains in the inventory.
apt-get -o Acquire::Retries=3 -o Dpkg::Options::=--path-exclude=/usr/lib/runit-helper/runit-helper \
    install -y --no-install-recommends runit-helper || true
rm -f /usr/lib/runit-helper/runit-helper
# Install ucf first. Its postinst creates the state directory; on native ARM64
# PRoot it can reset /var/lib/ucf permissions during that step, so make the
# state writable again before openssh-server's postinst calls ucf.
apt-get -o Acquire::Retries=3 install -y --no-install-recommends ucf
mkdir -p /var/lib/ucf
chmod 777 /var/lib/ucf
touch /var/lib/ucf/hashfile /var/lib/ucf/registry
chmod 666 /var/lib/ucf/hashfile /var/lib/ucf/registry
# ucf's conservative `test -w` check is mis-evaluated by PRoot's access()
# emulation on native ARM64 even when the state file is 0666. The write below
# is still subject to normal permissions; bypass only this build-time check.
sed -i 's/\[ ! -w "\$statedir\/hashfile" \]/false/' /usr/bin/ucf
sed -i 's/\[ ! -w "\$statedir\/registry" \]/false/' /usr/bin/ucfr
# Current ucf versions combine the existence and write checks in one test.
sed -i 's/\[ -e "\$statedir\/hashfile" -a ! -w "\$statedir\/hashfile" \]/false/' /usr/bin/ucf
sed -i 's/\[ -e "\$statedir\/registry" -a ! -w "\$statedir\/registry" \]/false/' /usr/bin/ucfr
apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
    bash coreutils apt dpkg openssh-server openssh-client git openssl

dpkg-query -W -f='${binary:Package}\t${Version}\t${Architecture}\t${source:Package}\t${source:Version}\n' \
    > /usr/share/nimote/packages.tsv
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
# Do not access /etc/ld.so.preload here. PRoot's QEMU extension exposes a
# synthetic, non-removable path during emulation; it is not part of ROOTFS.
apt-get clean
rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/* /var/cache/debconf/* /var/cache/ldconfig/aux-cache
rm -rf /var/log/* /var/log/.[!.]* 2>/dev/null || true
rm -rf /usr/share/man /usr/share/info /usr/share/locale
find /usr/share/doc -type f ! -name copyright ! -iname '*license*' \
    ! -iname '*copying*' ! -iname '*notice*' -delete
printf 'NIMOTE_DEBIAN_ROOTFS_BUILD_OK\n'
