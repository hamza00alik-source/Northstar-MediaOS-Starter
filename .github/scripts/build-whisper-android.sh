#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$ROOT/.build/whisper"
SRC="$WORK/whisper.cpp"
OUT="$ROOT/android/app/src/main/jniLibs/arm64-v8a"
NDK="${ANDROID_NDK_HOME:-${ANDROID_NDK_ROOT:-}}"
if [[ -z "$NDK" ]]; then echo "Android NDK path not found" >&2; exit 2; fi
mkdir -p "$WORK" "$OUT"
if [[ ! -d "$SRC/.git" ]]; then
  git clone --depth 1 --branch v1.7.6 https://github.com/ggml-org/whisper.cpp.git "$SRC"
fi
cmake -S "$ROOT/android/app/src/main/cpp" -B "$WORK/build" \
  -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-26 -DANDROID_STL=c++_shared \
  -DCMAKE_BUILD_TYPE=Release -DWHISPER_SOURCE_DIR="$SRC"
cmake --build "$WORK/build" --target northstar_whisper --parallel "$(nproc)"
cp "$WORK/build/libnorthstar_whisper.so" "$OUT/"
cp "$NDK/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/aarch64-linux-android/libc++_shared.so" "$OUT/" || true
test -s "$OUT/libnorthstar_whisper.so"
echo "Built Northstar Whisper CPU runtime: $(stat -c%s "$OUT/libnorthstar_whisper.so") bytes"
