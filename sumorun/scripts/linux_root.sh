#!/bin/bash
# Runs a command in a small Ubuntu 22.04, so what it builds starts on any Linux with glibc 2.35 or newer:
#
#   sumorun/scripts/linux_root.sh sumorun/scripts/build_posix.sh linux-x64 [step ...]
#
# SUMOSERVE_LINUX_TOOLS holds that Ubuntu and the compilers. They are fetched once, about 2 GB, and checked: NVIDIA's compilers (the
# versions the Windows engines are built with), Intel's, cmake, ninja and uv. Needs curl, uv and python3; no administrator rights.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../.." && pwd)
tools=$(realpath -m "${SUMOSERVE_LINUX_TOOLS:?a folder for the build tools}")
root=$tools/ubuntu
ubuntu=https://cdimage.ubuntu.com/ubuntu-base/releases/22.04/release
nvidia=https://developer.download.nvidia.com/compute/cuda/redist

fetch() {   # <address> <sha256> -> the file's path
  local file=$tools/dl/${1##*/}
  mkdir -p "$tools/dl"
  [[ -f $file ]] || { curl -fsSL --retry 3 -o "$file.part" "$1" && mv "$file.part" "$file"; }
  echo "$2  $file" | sha256sum --check --quiet >&2 || { rm -f "$file"; return 1; }
  echo "$file"
}

inside() {
  unshare --map-root-user --mount --pid --fork bash -euc '
    root=$1 repo=$2 tools=$3; shift 3
    mount --rbind /dev "$root/dev"
    mount -t proc proc "$root/proc"
    mkdir -p "$root/repo" "$root/tools"
    mount --bind "$repo" "$root/repo"
    mount --bind "$tools" "$root/tools"
    mount --bind /etc/resolv.conf "$root/etc/resolv.conf"
    exec chroot "$root" /usr/bin/env -i HOME=/root LC_ALL=C.UTF-8 JOBS="${JOBS:-}" CUDA13=/tools/cuda13 CUDA12=/tools/cuda12 ONEAPI=/tools/oneapi UV_CACHE_DIR=/tools/uv-cache \
      UV_PYTHON_INSTALL_DIR=/tools/python PATH=/tools/bin:/usr/sbin:/usr/bin:/sbin:/bin \
      /bin/bash -c '\''cd /repo && exec "$@"'\'' build "$@"
  ' linux_root "$root" "$repo" "$tools" "$@"
}

cuda() {   # <folder> <version>
  local dir=$tools/$1 manifest=$tools/redistrib_$2.json path sum
  [[ ! -d $dir ]] || return 0
  mkdir -p "$tools"
  curl -fsSL -o "$manifest" "$nvidia/redistrib_$2.json"
  rm -rf "$dir.part" && mkdir "$dir.part"
  while read -r path sum; do
    tar -xf "$(fetch "$nvidia/$path" "$sum")" -C "$dir.part" --strip-components=1
  done < <(python3 - "$manifest" <<'PY'
import json, sys
parts = json.load(open(sys.argv[1]))
for name in ("cuda_nvcc", "cuda_crt", "cuda_cudart", "cuda_cccl", "cccl", "libcublas", "libnvvm", "libnvptxcompiler", "libnvjitlink", "libnvfatbin", "cuda_nvml_dev"):
    if name in parts:                            # the two versions divide the same files differently
        file = parts[name]["linux-x86_64"]
        print(file["relative_path"], file["sha256"])
PY
)
  ln -sfn lib "$dir.part/lib64"                  # where nvcc looks
  mv "$dir.part" "$dir"
}

cuda cuda13 13.3.1
cuda cuda12 12.9.1

if [[ ! -d $tools/oneapi ]]; then
  conda=$(fetch https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-0/micromamba-linux-64 443d1d661dae658b6759b11202ab3f914678e4a0fff571d27c0d574182d1b520)
  chmod +x "$conda"
  MAMBA_ROOT_PREFIX=$tools/dl/conda "$conda" create -y -q --no-rc --no-env -p "$tools/oneapi.part" --override-channels \
    -c https://software.repos.intel.com/python/conda -c conda-forge dpcpp_linux-64=2026.2.2 level-zero-devel=1.37.0 patchelf
  # ocloc makes the cards' own code: its Linux build comes with Intel's driver. The loader and hwloc are builds for Ubuntu 22.04
  driver=https://github.com/intel/compute-runtime/releases/download/26.44.40734.8 igc=https://github.com/intel/intel-graphics-compiler/releases/download/v2.43.9
  while read -r address sum; do
    dpkg-deb -x "$(fetch "$address" "$sum")" "$tools/oneapi.part/ocloc"
  done <<END
$driver/intel-ocloc_26.44.40734.8-0_amd64.deb fc73b67627c85682c2f9c47266f30fe20922801a65e62f863923af07fd67617e
$driver/libigdgmm12_22.10.2_amd64.deb 053fceadb84a1d2f9a30a0d1bc9b16424b3f1a90cc49900fcd80aadcf25c8a4d
https://github.com/oneapi-src/level-zero/releases/download/v1.37.0/libze1_1.37.0+u22.04_amd64.deb 697fae371d44ddc18c64aabfcd7487db12170901fd4e6a752dd32c9c95918b30
http://archive.ubuntu.com/ubuntu/pool/universe/h/hwloc/libhwloc15_2.7.0-2_amd64.deb 0d1fb7cbbbec928acb8324583cdf5c056f4c51e0090e84503663e5cabbeb47ea
$igc/intel-igc-core-2_2.43.9+23453_amd64.deb 552916f771d8ec69a04e88f7c5a760f29c9cb2302dbf721ebde2144eae94817f
$igc/intel-igc-opencl-2_2.43.9+23453_amd64.deb aec09bf2e1f30f6bfb79597a42b3f7d9935c5835c5cfbf863f28ceff48fc88d6
END
  # ocloc needs a newer glibc than this Ubuntu's: it runs with Ubuntu 24.04's libraries. Nothing it makes needs them
  ubuntu24=http://archive.ubuntu.com/ubuntu/pool/main
  while read -r address sum; do
    dpkg-deb -x "$(fetch "$address" "$sum")" "$tools/oneapi.part/ocloc/ubuntu24"
  done <<END
$ubuntu24/g/glibc/libc6_2.39-0ubuntu8_amd64.deb af36c7ac770770fe3d3c10e85d6bc538e76e57570ba7db7d397fb9f654783ef3
$ubuntu24/g/gcc-14/libstdc++6_14-20240412-0ubuntu1_amd64.deb 4863e880d6ee538e4734c430c5579c1ac933b88a42c25bc9980d0f148c54b21e
$ubuntu24/g/gcc-14/libgcc-s1_14-20240412-0ubuntu1_amd64.deb a39efdcaa2245f026dc3254ce14fcff255fc430a17064632b6ba7c5da974a912
$ubuntu24/z/zlib/zlib1g_1.3.dfsg-3.1ubuntu2_amd64.deb 0b93d16d7498f092fa3070fbbad28cdbc6b3d640f1a7681b96fc37f20d1219f1
$ubuntu24/libz/libzstd/libzstd1_1.5.5+dfsg2-2build1_amd64.deb 4dcc3ba9606a5837a55248d08162a5b426dd621f75c0eb24d86409e0d0e71d52
END
  mkdir "$tools/oneapi.part/ocloc/bin"
  cat > "$tools/oneapi.part/ocloc/bin/ocloc" <<'END'
#!/bin/bash
at=$(realpath "$(dirname "$0")/..") lib=usr/lib/x86_64-linux-gnu
exec "$at/ubuntu24/$lib/ld-linux-x86-64.so.2" --library-path "$at/ubuntu24/$lib:$at/$lib:$at/usr/local/lib" "$at/usr/bin/ocloc-26.44.1" "$@"
END
  chmod 755 "$tools/oneapi.part/ocloc/bin/ocloc"
  mv "$tools/oneapi.part" "$tools/oneapi"
fi

if [[ ! -x $tools/bin/ninja ]]; then
  uv pip install --quiet --target "$tools/bin.part" --python-version 3.12 --python-platform x86_64-manylinux_2_28 --only-binary :all: \
    cmake==4.5.1 ninja==1.13.2 uv
  mkdir -p "$tools/bin"
  mv "$tools/bin.part" "$tools/wheels"
  ln -s ../wheels/cmake/data/bin/cmake ../wheels/bin/uv ../wheels/bin/ninja "$tools/bin/"
fi

if [[ ! -f $root/usr/bin/g++-12 ]]; then
  sums=$(curl -fsSL "$ubuntu/SHA256SUMS")
  base=$(awk '/base-amd64.tar.gz/ {print $2, $1}' <<< "${sums//\*/}" | sort -V | tail -1)
  chmod -R u+rwX "$root" 2>/dev/null || true
  rm -rf "$root" && mkdir -p "$root"
  tar -xzf "$(fetch "$ubuntu/${base% *}" "${base#* }")" -C "$root" --no-same-owner
  echo 'APT::Sandbox::User "root";' > "$root/etc/apt/apt.conf.d/99one-user"      # one user is mapped in here ...
  printf '[safe]\n\tdirectory = *\n' > "$root/root/.gitconfig"                   # ... so git sees the repo as another's
  inside bash -euc 'export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq && apt-get install -qqy --no-install-recommends g++-12 ca-certificates git python3 xz-utils
    ln -sf g++-12 /usr/bin/g++; ln -sf gcc-12 /usr/bin/gcc; ln -sf g++ /usr/bin/c++; ln -sf gcc /usr/bin/cc'
fi

inside "$@"
