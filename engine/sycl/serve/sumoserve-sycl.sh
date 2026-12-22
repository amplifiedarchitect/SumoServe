#!/usr/bin/env bash
# sumoserve-sycl.sh: the SYCL-built engine as a drop-in `exe` for serve/server.py (--engine sumoserve). The port's binary
# needs the oneAPI runtime of the dev image, so this runs it there with stdin/stdout attached (the serve protocol is
# lines on those pipes) and stderr going to the server's log. Paths in the config's args are the container's:
# the data root is mounted at /work.
#   SUMOSERVE_SYCL_ROOT    host directory mounted at /work        (default: the folder holding the checkout, which
#                       also holds SumoServe-data by default, so the engine sees the models too)
#   SUMOSERVE_SYCL_IMAGE   the runtime image                      (default: sumoserve-sycl-dev)
#   SUMOSERVE_SYCL_BIN     the engine binary, relative to the checkout (default: build-sycl-aot/sumoserve, where
#                       sycl/tools/build.sh puts it)
#   SUMOSERVE_SYCL_NAME    the container's name                   (default: sumoserve-sycl-serve)
#   SUMOSERVE_SYCL_SHM     1 (default): the host's /dev/shm is the container's /dev/shm. Pictures: the server (on the host) writes the
#                       image embeddings of a request into /dev/shm and names that file on the engine's GENI line, so the engine in
#                       the container must see the same file. 0: the container keeps a private /dev/shm.
#   SUMOSERVE_SYCL_RUNNER  docker (default), podman, native or distrobox:<name> (#3248)
# Passed into the container: every variable of this script's environment that starts with SUMOSERVE_ (the config's
# "env" block arrives that way: the server puts it in the engine's environment), ONEAPI_ (level_zero:* for a
# two-card split, #423), UR_, IGC_, SYCL_ or ZES_. The port's own defaults (below) are overridden the same way,
# e.g. "env": {"SUMOSERVE_VERIFY_NO_HOST": "0"} in the config.
set -euo pipefail
engine=$(cd "$(dirname "$0")/../.." && pwd)               # the checkout's engine/ (sycl/ lives under it)
repo=$(dirname "$engine")                                 # the SumoServe checkout
root=${SUMOSERVE_SYCL_ROOT:-$(dirname "$repo")}              # its parent: the checkout plus SumoServe-data by default
case "$repo" in
    "${root%/}"/*) repo_in=/work/${repo#"${root%/}"/} ;;
    "${root%/}")   repo_in=/work ;;
    *)             repo_in=/work/$(basename "$repo") ;;
esac
name=${SUMOSERVE_SYCL_NAME:-sumoserve-sycl-serve}
args=""
for a in "$@"; do args+=" $(printf '%q' "$a")"; done
# the port's run-time switches: the device-built verify plan, and no host handshakes in it. NO_HOST is for a card on
# the xe driver (the host<->GPU flag stores are not visible there); an i915 card (Arc A-series) runs without it
# (docs/INTEL.md)
# SUMOSERVE_CACHE_DIR: the engine's measurements that outlive a run (the int8 prompt experts' crossover, measured at
# the first prompt of each format: ~1.4 s of a B70's first 2K prompt) - under the mounted data root, not in the
# throwaway container's home
declare -A setting=([SUMOSERVE_VERIFY_DEVICE_PLAN]=1 [SUMOSERVE_VERIFY_NO_HOST]=1 [SUMOSERVE_STAGER_THREADS]=12
                    [SUMOSERVE_CACHE_DIR]=/work/.sumoserve-cache)
while IFS= read -r k; do
    case "$k" in
        # Only this launcher's own six settings stay out; engine SUMOSERVE_SYCL_* switches (SUMOSERVE_SYCL_MIRROR_ADAPT,
        # SUMOSERVE_SYCL_TLA_ATTN, SUMOSERVE_SYCL_IQ2_XXS_I8, ...) pass through into the container (#7234).
        SUMOSERVE_SYCL_ROOT|SUMOSERVE_SYCL_IMAGE|SUMOSERVE_SYCL_BIN|SUMOSERVE_SYCL_NAME|SUMOSERVE_SYCL_SHM|SUMOSERVE_SYCL_RUNNER) ;;
        SUMOSERVE_*|ONEAPI_*|UR_*|IGC_*|SYCL_*|ZES_*|NEOReadDebugKeys|OverrideDefaultFP64Settings) setting[$k]=${!k} ;;
    esac
done < <(compgen -e)
envs=()
for k in "${!setting[@]}"; do
    # an empty value means "not set", so it is not passed on. A value of 0 is a real value
    # (e.g. SUMOSERVE_PREFILL_MMQ=0 selects the FP16 prompt path) and is passed through verbatim.
    case "${setting[$k]}" in "") ;; *) envs+=(-e "$k=${setting[$k]}") ;; esac
done
shm=()
if [ "${SUMOSERVE_SYCL_SHM:-1}" != 0 ] && [ -d /dev/shm ]; then shm=(-v /dev/shm:/dev/shm); fi
run_cmd="cd $repo_in && exec ${SUMOSERVE_SYCL_BIN:-build-sycl-aot/sumoserve}$args"
runner=${SUMOSERVE_SYCL_RUNNER:-docker}
case "$runner" in
native|distrobox:?*)
    exports="export ONEAPI_DEVICE_SELECTOR=$(printf '%q' "${ONEAPI_DEVICE_SELECTOR:-level_zero:0}")"
    for e in "${envs[@]}"; do [ "$e" = -e ] || exports+=" $(printf '%q' "$e")"; done
    script="set +u; . /opt/intel/oneapi/setvars.sh >/dev/null 2>&1; $exports; $run_cmd"
    if [ "$runner" = native ]; then exec bash -c "$script"; fi
    exec distrobox enter "${runner#distrobox:}" -- bash -c "$script" ;;
docker) ctr=(docker); extra=() ;;
podman) ctr=(podman); extra=(--security-opt label=disable) ;;
*) echo "sumoserve-sycl.sh: SUMOSERVE_SYCL_RUNNER is docker, podman, native or distrobox:<name>" >&2; exit 2 ;;
esac
"${ctr[@]}" rm -f "$name" >/dev/null 2>&1 || true        # a container left behind by a killed server
exec "${ctr[@]}" run --rm -i --name "$name" --device /dev/dri --oom-score-adj 1000 --stop-timeout 30 --no-healthcheck \
    --ulimit memlock=-1 "${extra[@]}" \
    -v "$root:/work" \
    "${shm[@]}" \
    "${envs[@]}" \
    "${SUMOSERVE_SYCL_IMAGE:-sumoserve-sycl-dev}" \
    "$run_cmd"
