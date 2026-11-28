#!/bin/sh
# Ubuntu Noble workstation: extract cross packages in /tmp, never install on the phone.
set -eu
toolchain_base=${COMPANION_TOOLCHAIN_BASE:-/tmp/companion-toolchain}
mkdir -p "$toolchain_base/packages" "$toolchain_base/root"
cd "$toolchain_base/packages"
apt-get download g++-13-aarch64-linux-gnu gcc-13-aarch64-linux-gnu \
    cpp-13-aarch64-linux-gnu binutils-aarch64-linux-gnu gcc-13-aarch64-linux-gnu-base \
    gcc-13-cross-base libgcc-13-dev-arm64-cross libstdc++-13-dev-arm64-cross \
    libstdc++6-arm64-cross libgcc-s1-arm64-cross libc6-dev-arm64-cross \
    libc6-arm64-cross linux-libc-dev-arm64-cross
for package in ./*.deb; do dpkg-deb -x "$package" "$toolchain_base/root"; done
