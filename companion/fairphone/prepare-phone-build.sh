#!/bin/sh
# Workstation-only toolchain extraction. Requires adb, apt-get, dpkg-deb, tar.
set -eu
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
toolchain=${COMPANION_TOOLCHAIN:-/tmp/companion-toolchain/root}
qt_root=${PIP_QT_TOOLCHAIN:-/tmp/pip-qt-toolchain}
if [ ! -x "$toolchain/usr/bin/aarch64-linux-gnu-g++-13" ]; then
    sh "$source_dir/../bootstrap-toolchain.sh"
fi
mkdir -p "$qt_root/packages" "$qt_root/host" "$qt_root/phone-libs"
(
    cd "$qt_root/packages"
    apt-get download qtbase5-dev qtbase5-dev-tools qtdeclarative5-dev \
        libqt5sensors5-dev qtmultimedia5-dev libgl-dev libglx-dev libglvnd-dev libgles-dev
)
for package in "$qt_root"/packages/*.deb; do
    dpkg-deb -x "$package" "$qt_root/host"
done
adb shell -T 'tar -chf /tmp/pip-phone-build-qt-libs.tar /usr/lib/aarch64-linux-gnu/libQt5Core.so.5 /usr/lib/aarch64-linux-gnu/libQt5Gui.so.5 /usr/lib/aarch64-linux-gnu/libQt5Quick.so.5 /usr/lib/aarch64-linux-gnu/libQt5Qml.so.5 /usr/lib/aarch64-linux-gnu/libQt5QmlModels.so.5 /usr/lib/aarch64-linux-gnu/libQt5Network.so.5 /usr/lib/aarch64-linux-gnu/libQt5Sensors.so.5 /usr/lib/aarch64-linux-gnu/libQt5Multimedia.so.5 /usr/lib/aarch64-linux-gnu/libQt5DBus.so.5'
adb pull /tmp/pip-phone-build-qt-libs.tar "$qt_root/phone-libs/runtime.tar"
adb shell -T 'rm /tmp/pip-phone-build-qt-libs.tar'
tar -xf "$qt_root/phone-libs/runtime.tar" -C "$qt_root/phone-libs"
echo "Local phone toolchain prepared under $qt_root"
