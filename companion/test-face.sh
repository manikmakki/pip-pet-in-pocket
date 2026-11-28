#!/bin/sh
set -eu
source_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$source_dir/build"
python3 "$source_dir/compile-clip.py" "$source_dir/clips/hello.json" "$source_dir/clips/hello.faceclip"
g++ -std=c++17 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer \
    -Wall -Wextra -Werror "$source_dir/native/face_test.cpp" "$source_dir/native/face.cpp" \
    -o "$source_dir/build/face-test"
# LeakSanitizer cannot run under the execution environment's ptrace supervisor.
# AddressSanitizer and UndefinedBehaviorSanitizer remain enabled.
ASAN_OPTIONS=detect_leaks=0 "$source_dir/build/face-test" "$source_dir/clips/hello.faceclip"

g++ -std=c++17 -O2 -Wall -Wextra -Werror \
    "$source_dir/native/test-phone-style.cpp" "$source_dir/native/face.cpp" \
    -o "$source_dir/build/phone-style-test"
"$source_dir/build/phone-style-test"
