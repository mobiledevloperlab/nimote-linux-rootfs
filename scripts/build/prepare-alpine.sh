#!/bin/sh
# BUILD-TIME ONLY: executed inside the Alpine staging rootfs under PRoot/QEMU.
set -eu
test "$(. /etc/os-release; echo "$ID")" = alpine
case "$(apk --print-arch)" in aarch64|x86_64) ;; *) echo "unsupported Alpine ABI" >&2; exit 1 ;; esac

mkdir -p /run/sshd /workspace /root/.ssh /usr/share/nimote
chmod 755 /run
chmod 700 /root/.ssh
printf '#!/bin/sh\nexit 101\n' > /sbin/policy-rc.d
chmod 755 /sbin/policy-rc.d

apk update
apk add --no-cache bash coreutils ca-certificates openssh openssh-client git tzdata tar

# The installed database carries the licence and origin fields.  The compliance
# collector reads /lib/apk/db/installed directly; this file is a readable
# secondary inventory for humans and older tooling.
apk info -v > /usr/share/nimote/packages.tsv
printf '%s\n' "$(cat /etc/alpine-release 2>/dev/null || true)" > /usr/share/nimote/alpine-release

# Rebuild the CA store from the distribution package so the image does not
# contain the runner's build-time CA certificates.
if command -v update-ca-certificates >/dev/null 2>&1; then
    rm -rf /etc/ssl/certs
    mkdir -p /etc/ssl/certs
    update-ca-certificates --fresh >/dev/null 2>&1 || update-ca-certificates >/dev/null 2>&1 || true
fi
git --version
ssh -V
apk --version
test -s /etc/ssl/certs/ca-certificates.crt
test -x /usr/sbin/sshd
test -x /bin/bash
rm -f /etc/ssh/ssh_host_* /root/.ssh/*
# PRoot's QEMU extension owns a synthetic /etc/ld.so.preload during emulation;
# it is outside the staged rootfs and is not included in the archive.
rm -rf /var/cache/apk/* /tmp/* /var/tmp/* /var/log/*
printf 'NIMOTE_ALPINE_ROOTFS_BUILD_OK\n'
