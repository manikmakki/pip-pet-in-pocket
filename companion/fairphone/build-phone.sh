#!/bin/sh
# Build locally against the phone's Qt runtime. Nothing is built on the phone.
set -eu
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
toolchain=${COMPANION_TOOLCHAIN:-/tmp/companion-toolchain/root}
qt_root=${PIP_QT_TOOLCHAIN:-/tmp/pip-qt-toolchain}
qt_include="$qt_root/host/usr/include/x86_64-linux-gnu/qt5"
qt_lib="$qt_root/phone-libs/usr/lib/aarch64-linux-gnu"
mkdir -p "$source_dir/../build"
"$qt_root/host/usr/lib/qt5/bin/moc" -I"$qt_include" -I"$qt_include/QtCore" -I"$qt_include/QtDBus" -I"$qt_include/QtMultimedia" "$source_dir/camera-bridge.hpp" -o "$source_dir/../build/moc-camera.cpp"
"$qt_root/host/usr/lib/qt5/bin/moc" -I"$qt_include" -I"$qt_include/QtCore" "$source_dir/feedback-bridge.hpp" -o "$source_dir/../build/moc-feedback.cpp"
LD_LIBRARY_PATH="$toolchain/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
    "$toolchain/usr/bin/aarch64-linux-gnu-g++-13" --sysroot="$toolchain" \
    -std=c++17 -O3 -fPIC -Wall -Wextra -Werror \
    -I"$source_dir/../native" -I"$qt_root/host/usr/include" -I"$qt_include" \
    -I"$qt_include/QtCore" -I"$qt_include/QtGui" -I"$qt_include/QtQuick" \
    -I"$qt_include/QtDBus" -I"$qt_include/QtMultimedia" -I"$qt_include/QtQml" -I"$qt_include/QtNetwork" -I"$qt_include/QtSensors" \
    "$source_dir/phone-face.cpp" "$source_dir/../build/moc-camera.cpp" "$source_dir/../build/moc-feedback.cpp" "$source_dir/../native/face.cpp" -pthread \
    -L"$qt_lib" -Wl,--allow-shlib-undefined \
    -l:libQt5DBus.so.5 -l:libQt5Multimedia.so.5 -l:libQt5Quick.so.5 -l:libQt5Gui.so.5 -l:libQt5Qml.so.5 \
    -l:libQt5QmlModels.so.5 -l:libQt5Network.so.5 -l:libQt5Sensors.so.5 -l:libQt5Core.so.5 \
    -o "$source_dir/../build/phone-face"
LD_LIBRARY_PATH="$toolchain/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
    "$toolchain/usr/bin/aarch64-linux-gnu-g++-13" --sysroot="$toolchain" \
    -std=c++17 -O2 -Wall -Wextra -Werror "$source_dir/process-guard.cpp" \
    -o "$source_dir/../build/pip-guard"
