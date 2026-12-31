#!/bin/bash
# Builds the app from its parts, into build/<target>/dist:
#
#   sumorun/scripts/build_posix.sh mac-arm64|mac-x64|linux-x64 [step ...]
#
# steps: runtime launcher engine stage, and intel and pack on Linux (default: all; an x64 Mac has no engine of its own). JOBS (2) compilers run at once.
#   Mac    needs Xcode's command line tools, uv, cmake and ninja on PATH, and Apple's metal-cpp headers in METAL_CPP_DIR.
#          sign_mac.sh signs the app and makes the disk image.
#   Linux  runs inside linux_root.sh, which brings all it needs. pack makes the .deb.
set -euo pipefail
cd "$(dirname "$0")/../.."
target=${1:-} && shift || true
case $target in
  mac-arm64) arch=arm64 python=aarch64-apple-darwin release=macos-aarch64-none ;;
  mac-x64) arch=x86_64 python=x86_64-apple-darwin release=macos-x86_64-none ;;
  linux-x64) arch=x86_64 python=x86_64-manylinux_2_34 release=linux-x86_64-gnu ;;
  *) echo "usage: $0 mac-arm64|mac-x64|linux-x64 [runtime launcher engine intel stage pack]" >&2; exit 2 ;;
esac
system=${target%-*} out=$PWD/build/$target version=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' sumorun/app/sumorun/__init__.py)
export MACOSX_DEPLOYMENT_TARGET=15.0

runtime() {
  local full=cpython-3.12.13-$release
  uv python install --quiet "$full"
  rm -rf "$out/runtime"
  mkdir -p "$out"
  cp -R "$(uv python dir)/$full" "$out/runtime"
  uv pip install --quiet --no-deps --target "$out/runtime/lib/python3.12/site-packages" --python-version 3.12 --python-platform "$python" \
    --only-binary :all: -r sumorun/scripts/requirements.txt
  [[ $system == linux ]] || install_name_tool -id @rpath/libpython3.12.dylib "$out/runtime/lib/libpython3.12.dylib"
}

launcher() {
  local options=(-arch "$arch" "$out/runtime/lib/libpython3.12.dylib" -Wl,-rpath,@executable_path/../Resources/runtime/lib)
  [[ $system == mac ]] || options=(-L "$out/runtime/lib" -lpython3.12 '-Wl,-rpath,$ORIGIN/runtime/lib')
  mkdir -p "$out/launcher"
  cc -Os -Wall -Wextra -I "$out/runtime/include/python3.12" sumorun/launcher/launcher_posix.c "${options[@]}" -o "$out/launcher/SumoServe"
}

compile() {   # <source folder> <build folder> <targets> <cmake options...>
  local source=$1 build=$2 targets=$3; shift 3
  cmake -S "$source" -B "$build" -G Ninja -DCMAKE_BUILD_TYPE=Release "$@"
  ninja -C "$build" -j "${JOBS:-2}" $targets
}

engine() {
  rm -rf "$out/engine"
  mkdir -p "$out/engine"
  "engine_$system"
}

engine_mac() {
  local id metal=$out/engine/metal
  id=$(git rev-parse --short=9 HEAD)
  local mac=(-DCMAKE_SYSTEM_NAME=Darwin -DCMAKE_SYSTEM_PROCESSOR="$arch" -DCMAKE_OSX_ARCHITECTURES="$arch")
  local common=("${mac[@]}" -DMETAL_CPP_DIR="${METAL_CPP_DIR:?}" -DSUMOSERVE_BUILD_ID="$id" -DSUMOSERVE_METAL_VERSION="$version-metal")
  compile engine/metal "$out/qwen4" sumoserve "${common[@]}" -DSUMOSERVE_GEOMETRY=q4_lite
  compile engine/metal "$out/flash-next" sumoserve "${common[@]}"
  compile terminal/tools/vision "$out/vision" sumoserve-vision "${mac[@]}" -DSUMOSERVE_VISION_METAL=ON
  mkdir -p "$metal"/{kernels,engine-msl,data}
  cp "$out/qwen4/sumoserve" "$out/engine/sumoserve-engine"
  cp "$out/flash-next/sumoserve" "$out/engine/sumoserve-engine-fn"
  cp "$out/vision/bin/sumoserve-vision" "$out/engine/"
  # the engine compiles its kernels at its first start, from these files beside it (engine/metal/src/resource_path.h)
  cp engine/metal/kernels/*.metal "$metal/kernels/"
  cp engine/metal/src/engine/msl/*.metal engine/metal/src/engine/msl/ggml_grids.h "$metal/engine-msl/"
  cp terminal/data/{expert-profile,draft_vocab}.bin "$metal/data/"
  cp engine/include/sumoserve/quant/sumoserve-quant-common.h "$metal/"
  strip -S "$out"/engine/sumoserve-*
}

engine_linux() {   # as engine_build.bat
  local libs="-static-libstdc++ -static-libgcc" cuda
  local common=(-DSUMOSERVE_ENABLE_CUDA=ON -DSUMOSERVE_NATIVE_EXPERTS=ON -DSUMOSERVE_BUILD_TESTS=OFF -DSUMOSERVE_PORTABLE=ON
    -DOpenMP_gomp_LIBRARY="$(c++ -print-file-name=libgomp.a)")
  toolkit() {   # <CUDA folder> <cards>
    cuda=(-DCMAKE_CUDA_COMPILER="$1/bin/nvcc" -DCUDAToolkit_ROOT="$1" "-DCMAKE_CUDA_ARCHITECTURES=$2"
      -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON '-DCMAKE_INSTALL_RPATH=$ORIGIN' "-DCMAKE_EXE_LINKER_FLAGS=$libs")
  }
  toolkit "${CUDA13:?}" "75-real;86-real;89-real;120"
  compile engine "$out/qwen4" sumoserve "${cuda[@]}" "${common[@]}" -DSUMOSERVE_GEOMETRY=q4_lite
  compile engine "$out/flash-next" "sumoserve sumoserve-inkling" "${cuda[@]}" "${common[@]}"
  toolkit "$CUDA13" "75-real;86-real;89-real;120a"
  compile engine/src/nemochonk "$out/nemochonk" ncx "${cuda[@]}" -DNCX_FLEET_RPATH=OFF
  compile engine/src/glimmer "$out/glimmer" sumoserve-glimmer "${cuda[@]}"
  compile terminal/tools/vision "$out/vision" sumoserve-vision "-DCMAKE_EXE_LINKER_FLAGS=$libs"
  cp "$out/qwen4/sumoserve" "$out/engine/sumoserve-engine"
  cp "$out/flash-next/sumoserve" "$out/engine/sumoserve-engine-fn"
  cp "$out/flash-next/src/inkling2/sumoserve-inkling" "$out/engine/sumoserve-engine-inkling"
  cp "$out/nemochonk/ncx" "$out/engine/sumoserve-engine-nemochonk"
  cp "$out/glimmer/sumoserve-glimmer" "$out/engine/sumoserve-engine-glimmer"
  cp "$out/vision/bin/sumoserve-vision" "$out/engine/"
  cp "$CUDA13"/lib/lib{cublas,cublasLt,cudart}.so.13 "$out/engine/"

  # the GTX 10 series and Volta: CUDA 13 no longer builds for them
  toolkit "${CUDA12:?}" "61-real;70"
  compile engine "$out/qwen4-cuda12" sumoserve "${cuda[@]}" "${common[@]}" -DSUMOSERVE_GEOMETRY=q4_lite -DSUMOSERVE_EXPERIMENTAL_SM60=ON
  compile engine "$out/flash-next-cuda12" sumoserve-inkling "${cuda[@]}" "${common[@]}" -DSUMOSERVE_EXPERIMENTAL_SM60=ON
  rm -rf "$out/engine-cuda12"
  mkdir "$out/engine-cuda12"
  cp "$out/qwen4-cuda12/sumoserve" "$out/engine-cuda12/sumoserve-engine"
  cp "$out/flash-next-cuda12/src/inkling2/sumoserve-inkling" "$out/engine-cuda12/sumoserve-engine-inkling"
  cp "$CUDA12"/lib/lib{cublas,cublasLt,cudart}.so.12 "$out/engine-cuda12/"
  strip "$out"/engine{,-cuda12}/sumoserve-*
}

intel() {   # Qwen4 on Intel Arc B-series cards, as engine_build.bat's intel
  local one=${ONEAPI:?} to=$out/engine-intel lib name from
  local older=$one/ocloc/usr/lib/x86_64-linux-gnu       # libraries made for Ubuntu 22.04: they go first
  local -a todo
  export PATH=$one/bin:$one/bin/compiler:$one/ocloc/bin:$PATH LD_LIBRARY_PATH=$one/lib:$older
  export CMPLR_ROOT=$one
  compile engine-intel/sycl "$out/qwen4-intel" sumoserve -DCMAKE_C_COMPILER=icx -DCMAKE_CXX_COMPILER=icpx -DCMAKE_PREFIX_PATH="$one" \
    -DSUMOSERVE_SYCL_PARITY=OFF -DSUMOSERVE_SYCL_NO_ONEMKL=ON -DSUMOSERVE_SYCL_AOT=bmg-g31,bmg-g21 -DSUMOSERVE_GEOMETRY=q4_lite \
    -DSUMOSERVE_WINDOW_MAX_T=128
  rm -rf "$to"
  mkdir -p "$to"
  cp "$out/qwen4-intel/sumoserve" "$to/sumoserve-engine"
  strip "$to/sumoserve-engine"
  # its libraries: what it and they name, and the adapters and the loader Intel's runtime opens by name; the driver stays the PC's
  todo=("$to/sumoserve-engine")
  for lib in "$one"/lib/libur_adapter_level_zero{,_v2}.so.0 "$older"/libze_loader.so.1; do
    cp -L "$lib" "$to/"
    todo+=("$to/${lib##*/}")
  done
  while (( ${#todo[@]} )); do
    lib=${todo[0]} todo=("${todo[@]:1}")
    for name in $(readelf -d "$lib" | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p'); do
      [[ ! -e $to/$name && ! $name =~ ^lib(stdc\+\+|gcc_s|c|m)\.so ]] || continue
      from=$older/$name
      [[ -e $from ]] || from=$one/lib/$name
      [[ -e $from ]] || continue                       # Ubuntu's own
      cp -L "$from" "$to/"
      todo+=("$to/$name")
    done
  done
  for lib in "$to"/*; do
    chmod 755 "$lib"
    patchelf --set-rpath '$ORIGIN' "$lib"
  done
}

stage() {
  local tools=$out/tools
  [[ -x $tools/bin/python ]] || { uv venv --quiet --python 3.12 "$tools" && uv pip install --quiet --python "$tools/bin/python" pillow; }
  "$tools/bin/python" sumorun/assets/make_icons.py sumorun/assets/logo-source.png sumorun/assets/build
  "$tools/bin/python" sumorun/scripts/stage_posix.py --system "$system" --build "$out"
}

pack() {
  local package=$out/SumoServe-$version-amd64.deb root=$out/package from=sumorun/installer/linux
  rm -rf "$root"
  mkdir -p "$root"/{DEBIAN,opt,usr/bin}
  cp -al "$out/dist/SumoServe" "$root/opt/sumoserve"
  install -D -m 644 -t "$root/opt/sumoserve/apt" $from/sumo.sources $from/sumo-archive-keyring.gpg
  ln -s /opt/sumoserve/SumoServe "$root/usr/bin/sumoserve"
  install -D -m 644 -t "$root/usr/share/applications" $from/sumoserve.desktop
  install -D -m 644 -t "$root/usr/lib/systemd/user" $from/sumoserve.service
  install -D -m 644 sumorun/assets/build/sumorun-mark.png "$root/usr/share/icons/hicolor/256x256/apps/sumoserve.png"
  install -D -m 644 LICENSE.md "$root/usr/share/doc/sumoserve/copyright"
  install -m 755 -t "$root/DEBIAN" $from/prerm $from/postinst $from/postrm
  chmod -R u+rwX,go+rX,go-w "$root/opt"
  sed "s/@VERSION@/$version/; s/@SIZE@/$(du -sk --apparent-size "$root/opt" | cut -f1)/" $from/control.in > "$root/DEBIAN/control"
  taskset -c "0-$((${JOBS:-2} - 1))" dpkg-deb --root-owner-group -Zxz -z6 --build "$root" "$package"
  cp "$out/dist/manifest.json" "$package.json"
  rm -rf "$root"
}

(( $# )) || { set -- runtime launcher engine stage; [[ $system == mac ]] || set -- runtime launcher engine intel stage pack; }
for step in "$@"; do
  echo "== $target $step"
  "$step"
done
