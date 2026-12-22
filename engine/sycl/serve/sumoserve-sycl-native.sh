#!/usr/bin/env bash
# sumoserve-sycl-native.sh: the SYCL engine as the `exe` for serve/server.py, run on the host's own oneAPI (no Docker).
# Made for integrated Arc GPUs (Arc 140T / 140V / B390) and host-native oneAPI installs.
#   SUMOSERVE_SYCL_BIN    the engine binary, relative to the repo or absolute (default: build-sycl/sumoserve)
#   ONEAPI_ROOT        the oneAPI install         (default: /opt/intel/oneapi)
set -eo pipefail
here=$(cd "$(dirname "$0")/../../.." && pwd)             # the SumoServe repo root (engine/sycl/serve -> repo)
source "${ONEAPI_ROOT:-/opt/intel/oneapi}/setvars.sh" >/dev/null 2>&1 || true
set -u
export ONEAPI_DEVICE_SELECTOR=${ONEAPI_DEVICE_SELECTOR:-level_zero:0}
export SYCL_CACHE_PERSISTENT=${SYCL_CACHE_PERSISTENT:-0}
export UR_L0_ENABLE_RELAXED_ALLOCATION_LIMITS=1
for kv in SUMOSERVE_VERIFY_DEVICE_PLAN=1 SUMOSERVE_VERIFY_NO_HOST=1 SUMOSERVE_STAGER_THREADS=12 SUMOSERVE_NO_MULTI_GR=1; do
    k=${kv%%=*}
    [ -n "${!k+x}" ] || export "$kv"
    case "${!k}" in 0|"") unset "$k" ;; esac
done
echo 1000 > /proc/self/oom_score_adj 2>/dev/null || true
if [ -n "${SUMOSERVE_SYCL_BIN:-}" ]; then
    bin=$SUMOSERVE_SYCL_BIN
elif [ -x "$here/build-sycl/sumoserve" ]; then
    bin=build-sycl/sumoserve
elif [ -x "$here/engine/build-sycl/sumoserve" ]; then
    bin=engine/build-sycl/sumoserve
else
    bin=build-sycl/sumoserve
fi
case "$bin" in /*) ;; *) bin=$here/$bin ;; esac
exec "$bin" "$@"
