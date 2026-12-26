#!/bin/bash
# Runs a command in a small Ubuntu 22.04, so what it builds starts on any Linux with glibc 2.35 or newer:
#
#   sumorun/scripts/linux_root.sh sumorun/scripts/build_posix.sh linux-x64 [step ...]
#
# SUMOSERVE_LINUX_TOOLS holds that Ubuntu and the compilers. They are fetched once, about 2 GB, and checked: NVIDIA's compilers (the
# versions the Windows engines are built with), cmake, ninja and uv. Needs curl, uv and python3; no administrator rights.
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
    exec chroot "$root" /usr/bin/env -i HOME=/root LC_ALL=C.UTF-8 JOBS="${JOBS:-}" CUDA13=/tools/cuda13 CUDA12=/tools/cuda12 UV_CACHE_DIR=/tools/uv-cache \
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
