#!/bin/sh
set -eu
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
toolchain=${COMPANION_TOOLCHAIN:-/tmp/companion-toolchain/root}
qt_root=${PIP_QT_TOOLCHAIN:-/tmp/pip-qt-toolchain}
qt_include="$qt_root/host/usr/include/x86_64-linux-gnu/qt5"
qt_lib="$qt_root/phone-libs/usr/lib/aarch64-linux-gnu"
mkdir -p "$source_dir/../build"
"$qt_root/host/usr/lib/qt5/bin/moc" -I"$qt_include" -I"$qt_include/QtCore" "$source_dir/motor-lab/motor-lab.cpp" -o "$source_dir/../build/motor-lab.moc"
LD_LIBRARY_PATH="$toolchain/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
 "$toolchain/usr/bin/aarch64-linux-gnu-g++-13" --sysroot="$toolchain" -std=c++17 -O2 -fPIC -Wall -Wextra -Werror \
 -I"$source_dir/../build" -I"$qt_root/host/usr/include" -I"$qt_include" -I"$qt_include/QtCore" -I"$qt_include/QtGui" -I"$qt_include/QtQml" -I"$qt_include/QtQuick" \
 "$source_dir/motor-lab/motor-lab.cpp" -L"$qt_lib" -Wl,--allow-shlib-undefined \
 -l:libQt5Quick.so.5 -l:libQt5Gui.so.5 -l:libQt5Qml.so.5 -l:libQt5QmlModels.so.5 -l:libQt5Network.so.5 -l:libQt5Core.so.5 \
 -o "$source_dir/../build/pip-motor-lab"
