#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="${RUNNER_TEMP:-/tmp}/northstar-wan-runtime"
SOURCE="$WORK/stable-diffusion.cpp"
BUILD="$WORK/build-android"
PIN="e31a86ce9110b11a98bd5990c329093244c2d1e3"

sudo apt-get update
sudo apt-get install -y ninja-build glslc

# ggml's Vulkan backend requires a SPIRV-Headers CMake target. Create a
# small imported-target package that points at the official Khronos headers.
git clone --depth 1 https://github.com/KhronosGroup/SPIRV-Headers.git "$WORK/SPIRV-Headers"
git clone --depth 1 https://github.com/KhronosGroup/Vulkan-Headers.git "$WORK/Vulkan-Headers"
mkdir -p "$WORK/spirv-headers-cmake"
cat > "$WORK/spirv-headers-cmake/SPIRV-HeadersConfig.cmake" <<EOF
if(NOT TARGET SPIRV-Headers::SPIRV-Headers)
  add_library(SPIRV-Headers::SPIRV-Headers INTERFACE IMPORTED)
  set_target_properties(SPIRV-Headers::SPIRV-Headers PROPERTIES
    INTERFACE_INCLUDE_DIRECTORIES "$WORK/SPIRV-Headers/include")
endif()
EOF

git clone --recursive https://github.com/leejet/stable-diffusion.cpp.git "$SOURCE"
git -C "$SOURCE" checkout "$PIN"
git -C "$SOURCE" submodule update --init --recursive

# Northstar's small Android compatibility patch:
# - enable K-quant embedding rows used by the Q4_K_M UMT5 encoder;
# - release parameter-backend tensors after graph execution;
# - permit graph-cut memory budgeting on CPU modules as well as Vulkan.
python - "$SOURCE/src/core/ggml_extend.hpp" <<'PY'
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
source = path.read_text()
replacements = [
    (
        "plan.segments.size() > 1 &&\n               !sd_backend_is_cpu(runtime_backend) &&\n               !is_multi_device();",
        "plan.segments.size() > 1 &&\n               !is_multi_device();",
    ),
    (
        "return max_graph_vram_bytes > 0 &&\n               !sd_backend_is_cpu(runtime_backend) &&\n               !is_multi_device();",
        "return max_graph_vram_bytes > 0 &&\n               !is_multi_device();",
    ),
    (
        "runner->free_compute_backend_param_tensors(*tensors);",
        "runner->free_compute_backend_param_tensors(*tensors);\n                    runner->free_params_backend_param_tensors(*tensors);",
    ),
    (
        "std::set<ggml_type> allow_types = {GGML_TYPE_F16, GGML_TYPE_Q8_0, GGML_TYPE_Q5_1, GGML_TYPE_Q5_0, GGML_TYPE_Q4_1, GGML_TYPE_Q4_0};",
        "std::set<ggml_type> allow_types = {GGML_TYPE_F16, GGML_TYPE_Q8_0, GGML_TYPE_Q5_1, GGML_TYPE_Q5_0, GGML_TYPE_Q4_1, GGML_TYPE_Q4_0, GGML_TYPE_Q2_K, GGML_TYPE_Q3_K, GGML_TYPE_Q4_K, GGML_TYPE_Q5_K, GGML_TYPE_Q6_K};",
    ),
]
for old, new in replacements:
    if source.count(old) != 1:
        raise SystemExit(f"Expected exactly one patch target, found {source.count(old)}: {old[:100]}")
    source = source.replace(old, new, 1)
path.write_text(source)
PY

NDK_ROOT="${ANDROID_NDK_HOME:-$ANDROID_HOME/ndk/27.2.12479018}"
TOOLCHAIN="$NDK_ROOT/build/cmake/android.toolchain.cmake"
SYSROOT="$NDK_ROOT/toolchains/llvm/prebuilt/linux-x86_64/sysroot"
# Vulkan 1.1 entry points used by stable-diffusion.cpp are exposed by the API 29 NDK stub.
# Link against that stub explicitly; API 24 omits vkGetPhysicalDeviceFeatures2.
VULKAN_LIB="$SYSROOT/usr/lib/aarch64-linux-android/29/libvulkan.so"
if [[ ! -f "$VULKAN_LIB" ]]; then
  echo "Android NDK Vulkan API 29 stub not found: $VULKAN_LIB" >&2
  exit 2
fi
test -f "$TOOLCHAIN"
test -f "$VULKAN_LIB"
test -x "$(command -v glslc)"

cmake -S "$SOURCE" -B "$BUILD" -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE="$TOOLCHAIN" \
  -DANDROID_ABI=arm64-v8a \
  -DANDROID_PLATFORM=android-29 \
  -DANDROID_STL=c++_static \
  -DCMAKE_BUILD_TYPE=Release \
  -DSPIRV-Headers_DIR="$WORK/spirv-headers-cmake" \
  -DSD_VULKAN=ON \
  -DSD_BUILD_EXAMPLES=ON \
  -DSD_BUILD_SHARED_LIBS=OFF \
  -DSD_WEBP=ON \
  -DSD_WEBM=ON \
  -DGGML_OPENMP=OFF \
  -DVulkan_INCLUDE_DIR="$WORK/Vulkan-Headers/include" \
  -DCMAKE_CXX_FLAGS="-I$WORK/SPIRV-Headers/include" \
  -DVulkan_LIBRARY="$VULKAN_LIB" \
  -DVulkan_GLSLC_EXECUTABLE="$(command -v glslc)"

cmake --build "$BUILD" --target sd-cli --parallel 2

BIN="$BUILD/bin/sd-cli"
test -s "$BIN"
mkdir -p "$ROOT/android/app/src/main/jniLibs/arm64-v8a"
install -m 0755 "$BIN" "$ROOT/android/app/src/main/jniLibs/arm64-v8a/libquartz-wan.so"

echo "Built pinned stable-diffusion.cpp Wan-capable Android ARM64 Vulkan CLI:"
file "$ROOT/android/app/src/main/jniLibs/arm64-v8a/libquartz-wan.so"
sha256sum "$ROOT/android/app/src/main/jniLibs/arm64-v8a/libquartz-wan.so"
