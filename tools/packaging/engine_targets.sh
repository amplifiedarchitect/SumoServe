# tools/packaging/engine_targets.sh - the engine targets a configured build tree has (sourced, POSIX sh).
#
#   targets=$(engine_targets <cmake> <build dir>)
#   "$cmake" --build "$build" --target $targets ...
#
# Prints "sumoserve sumoserve_kq" when the tree has the sumoserve_kq target (libsumoserve_kq.so, the K-quant prompt kernels of a build with
# llama.cpp's MMQ, -DSUMOSERVE_MMQ=ON) and "sumoserve" when it has not (SUMOSERVE_MMQ=OFF, the default). The build tree is asked
# (a dry run of sumoserve_kq), not the configure line: whether sumoserve_kq exists also depends on SUMOSERVE_MMQ_KQUANTS and on defaults
# the line need not name. Any other failure of the dry run stops the build instead of leaving the library out.
engine_targets() {
  if _et_probe=$("$1" --build "$2" --target sumoserve_kq -- -n 2>&1); then
    echo "sumoserve sumoserve_kq"
    return 0
  fi
  case "$_et_probe" in
    *"unknown target 'sumoserve_kq'"*|*"No rule to make target"*sumoserve_kq*) echo "sumoserve" ;;
    *) printf '%s\n' "$_et_probe" >&2
       echo "engine_targets.sh: cannot tell whether the build tree $2 has the sumoserve_kq target" >&2
       return 1 ;;
  esac
}
