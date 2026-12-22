#!/bin/bash
# Build the q4_lite engine (target sumoserve, CUDA sm_86) of the f-0226-q4-kv checkout: kv_build.sh <srcdir> <builddir> [jobs]
set -eu
SRC=$1; B=$2; J=${3:-24}
export PATH=/usr/local/cuda-13.1/bin:$PATH
cd "$SRC"
date
cmake -G Ninja -S engine -B "$B" -DCMAKE_BUILD_TYPE=Release -DSUMOSERVE_ENABLE_CUDA=ON -DSUMOSERVE_BUILD_TESTS=OFF \
  -DSUMOSERVE_NATIVE_EXPERTS=ON -DSUMOSERVE_PORTABLE=ON -DSUMOSERVE_Q6K_EXPERTS=ON \
  "-DCMAKE_CUDA_ARCHITECTURES=86-real;86-virtual" -DSUMOSERVE_GEOMETRY=q4_lite
cmake --build "$B" --target sumoserve -j "$J"
date
ls -la "$B/sumoserve"
"$B/sumoserve" --geometry | head -3
sha256sum "$B/sumoserve"
