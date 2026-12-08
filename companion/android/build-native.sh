#!/bin/sh
set -eu
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
build_dir=${1:-"$source_dir/app/build"}
sdk=${ANDROID_SDK_ROOT:-${ANDROID_HOME:-"$HOME/Android/Sdk"}}
ndk="$sdk/ndk/28.2.13676358"
cmake -S "$source_dir/app/src/main/cpp" -B "$build_dir/native-cmake" -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-26 -DANDROID_STL=c++_shared \
    -DPIP_OPENCV_DIR="$build_dir/opencv" \
    -DPIP_SPEECH_DIR="$build_dir/speech" \
    -DPIP_TTS_DIR="$build_dir/tts" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_LIBRARY_OUTPUT_DIRECTORY="$build_dir/native-libs/arm64-v8a"
cmake --build "$build_dir/native-cmake" --target pip_face pip_recognizer pip_amy pip_espeak
cp "$build_dir/opencv/lib/libopencv_java4.so" "$build_dir/native-libs/arm64-v8a/"
cp "$build_dir/opencv/lib/libc++_shared.so" "$build_dir/native-libs/arm64-v8a/"
cp "$build_dir/speech/lib/libvosk.so" "$build_dir/native-libs/arm64-v8a/"
cp "$build_dir/tts/lib/libonnxruntime.so" "$build_dir/native-libs/arm64-v8a/"
