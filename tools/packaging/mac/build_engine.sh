#!/bin/bash
# Build the Qwen engine package for Apple Silicon (backend metal): `sumoserve` + `sumoserve-vision` + the Metal sources the engine compiles at start-up.
# This is the repository's version of the release scripts' Mac stage (phaseA-tests/rel213/scripts/mac_rel213.sh, rel212/scripts/mac_rel212.sh), so a release
# builds the Mac Qwen package from the tag itself.
#
#   bash tools/packaging/mac/build_engine.sh --version 0.1.59 [--work DIR] [--build-id ID] [--jobs N] [--stages "engine vision pkg"]
#
# Run it in the source tree (a git checkout, or a `git archive` with BUILD_ID beside the sources) on the Mac, under the machine's lock. Stages (default all):
#   engine   cmake + ninja: the `sumoserve` target of engine/metal/            vision   tools/packaging/build_vision_mac.sh: sumoserve-vision (Metal GPU reader, CPU fallback)
#   pkg      stage the files, package_engine.py, --verify, binary_deps.py, `sumoserve --version`
# It does NOT sign: the package made here is unsigned (tools/packaging/mac/sign-and-notarize.sh --engine signs the folder form; see tools/packaging/ENGINE-COMPONENT.md).
#
# SHAPE=q4_lite (as build_cuda_linux.sh / build_sycl_*): the engine of a model shape, its own component (sumoserve-q4-lite, the Mac Qwen4-35B-A3B package):
#   -DSUMOSERVE_GEOMETRY=<SHAPE>, `sumoserve --geometry` must name it, package_engine.py --shape <SHAPE>, "geometry" in BUILD.json; the shape's Metal kernels also
#   read engine-msl/ggml_grids.h, and the old header name ggml-common.h is not staged (no engine of a shape release reads it).  Without SHAPE: the
#   sumoserve-engine package (Flash-Next geometry), exactly as before.
#
# The engine links no ggml and the reader is SumoServe's own: nothing is downloaded. Needs Xcode Command Line Tools, cmake + ninja (a pip venv is enough) and Apple's
# metal-cpp (METAL_CPP_DIR, default ~/sumoserve-mac/metal-cpp).
#
# Layout of the package (the engine finds these beside its executable, engine/metal/src/resource_path.h):
#   sumoserve, sumoserve-vision, BUILD.json
#   metal/kernels/*.metal           metal/engine-msl/*.metal          metal/data/{expert-profile.bin,draft_vocab.bin}
#   metal/sumoserve-quant-common.h     the quant header's TEXT (the runtime reads it: it cannot follow an #include). It is the generated file
#                                   engine/include/sumoserve/quant/sumoserve-quant-common.h, NOT engine/third_party/ggml/ggml-common.h, which is only a one-line forwarder.
#   metal/ggml-common.h             the same text under the old name, kept for two releases (an engine of an earlier release reads this name)
set -eo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
VERSION=""
WORK="$ROOT/pkg-mac-work"
BUILD_ID=""
JOBS=2
STAGES="engine vision pkg"
while [ $# -gt 0 ]; do
  case "$1" in
    --version) VERSION="$2"; shift 2;;
    --work) WORK="$2"; shift 2;;
    --build-id) BUILD_ID="$2"; shift 2;;
    --jobs) JOBS="$2"; shift 2;;
    --stages) STAGES="$2"; shift 2;;
    *) echo "usage: $0 --version V [--work DIR] [--build-id ID] [--jobs N] [--stages \"engine vision pkg\"]"; exit 2;;
  esac
done
[ -n "$VERSION" ] || { echo "--version is required (the engine version of the release, e.g. 0.1.59)"; exit 2; }
SHAPE=${SHAPE:-}
if [ -n "$SHAPE" ]; then
  [[ "$SHAPE" =~ ^[a-z][a-z0-9_]*$ ]] || { echo "SHAPE=$SHAPE is not a geometry name (lower case, digits and _, like q4_lite)"; exit 2; }
fi
has() { case " $STAGES " in *" $1 "*) return 0;; esac; return 1; }
CMAKE=${CMAKE:-$(command -v cmake || echo "$HOME/sumoserve-mac/tools/bin/cmake")}
NINJA=${NINJA:-$(command -v ninja || echo "$HOME/sumoserve-mac/tools/bin/ninja")}
METAL_CPP_DIR=${METAL_CPP_DIR:-$HOME/sumoserve-mac/metal-cpp}
if [ -z "$BUILD_ID" ]; then   # the commit the binary is built from: the tree's own git, else a BUILD_ID file beside the sources
  BUILD_ID=$(git -C "$ROOT" rev-parse --short=9 HEAD 2>/dev/null || head -1 "$ROOT/BUILD_ID" 2>/dev/null || echo unknown)
fi
[ "$BUILD_ID" != unknown ] || { echo "no build id: build from a git checkout, put the commit in BUILD_ID, or pass --build-id"; exit 2; }
BUILD="$WORK/metal-build"
STAGE="$WORK/stage-metal"
OUT="$WORK/pkg-mac"
PKG="$OUT/$VERSION-macos-arm64-metal"
mkdir -p "$WORK"
cd "$ROOT"
if [ -n "$SHAPE" ]; then
  [ -f "engine/include/sumoserve/core/geometries/$SHAPE.hpp" ] || { echo "no header engine/include/sumoserve/core/geometries/$SHAPE.hpp"; exit 2; }
  GEOM_CMAKE="-DSUMOSERVE_GEOMETRY=$SHAPE"
  COMPONENT="sumoserve-${SHAPE//_/-}"
else
  GEOM_CMAKE=""
  COMPONENT="sumoserve-engine"
fi
. "$ROOT/tools/packaging/symbols_build.sh"   # sym_cmake, symbols_keep (owner decision 2026-11-25: a dSYM per binary, kept outside the package)
export SUMOSERVE_COMMIT=${SUMOSERVE_COMMIT:-$BUILD_ID}
export CMAKE_BUILD_PARALLEL_LEVEL=$JOBS

if has engine; then
  echo "== metal engine build (sumoserve)"
  rm -rf "$BUILD"
  # shellcheck disable=SC2086
  nice -n 19 "$CMAKE" -S engine/metal -B "$BUILD" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_MAKE_PROGRAM="$NINJA" -DMETAL_CPP_DIR="$METAL_CPP_DIR" \
      -DSUMOSERVE_BUILD_ID="$BUILD_ID" -DSUMOSERVE_METAL_VERSION="$VERSION-metal" $GEOM_CMAKE $sym_cmake > "$WORK/metal-cfg.log" 2>&1 || { tail -30 "$WORK/metal-cfg.log"; exit 1; }
  nice -n 19 "$NINJA" -j"$JOBS" -C "$BUILD" sumoserve > "$WORK/metal-build.log" 2>&1 || { tail -30 "$WORK/metal-build.log"; exit 1; }
  tail -3 "$WORK/metal-build.log"
fi

if has vision; then
  echo "== sumoserve-vision (Metal GPU reader + CPU fallback)"
  rm -rf "$WORK/vision-out"
  # shellcheck disable=SC2086
  nice -n 19 bash tools/packaging/build_vision_mac.sh --out "$WORK/vision-out" --build "$WORK/vision-build" --jobs "$JOBS"
fi

if has pkg; then
  echo "== metal engine package (sumoserve + sumoserve-vision)"
  QUANT=engine/include/sumoserve/quant/sumoserve-quant-common.h
  [ -f "$QUANT" ] && grep -q "^#ifndef GGML_COMMON_DECL$" "$QUANT" || { echo "$QUANT is missing or is not the header text"; exit 1; }
  rm -rf "$STAGE"; mkdir -p "$STAGE/metal/kernels" "$STAGE/metal/engine-msl" "$STAGE/metal/data"
  cp "$BUILD/sumoserve" "$STAGE/"
  if [ -n "$SHAPE" ]; then
    named=$("$BUILD/sumoserve" --geometry 2>/dev/null | head -1)
    [ "$named" = "$SHAPE" ] || { echo "the engine says --geometry '$named', not '$SHAPE'"; exit 1; }
    echo "the engine is built for $SHAPE (sumoserve --geometry)"
  fi
  symbols_keep macho "$ROOT" "$COMPONENT-$VERSION-macos-arm64-metal" "$STAGE/sumoserve"   # dsymutil reads the object files of $BUILD; then strip -S
  cp "$WORK/vision-out/sumoserve-vision" "$STAGE/"                 # BEFORE package_engine.py: it takes sumoserve-vision from --src
  cp engine/metal/kernels/*.metal "$STAGE/metal/kernels/"
  cp engine/metal/src/engine/msl/*.metal "$STAGE/metal/engine-msl/"
  cp "$QUANT" "$STAGE/metal/sumoserve-quant-common.h"
  if [ -n "$SHAPE" ]; then
    cp engine/metal/src/engine/msl/ggml_grids.h "$STAGE/metal/engine-msl/"   # the shape's kernels read the IQ grids beside them
    HEADERS="sumoserve-quant-common.h"
    GEOM_JSON=', "geometry": "'"$SHAPE"'"'
    SHAPE_ARGS=(--shape "$SHAPE")
  else
    cp "$QUANT" "$STAGE/metal/ggml-common.h"                      # the old name, same text, for two releases
    HEADERS="sumoserve-quant-common.h ggml-common.h"
    GEOM_JSON=""
    SHAPE_ARGS=()
  fi
  cp terminal/data/expert-profile.bin terminal/data/draft_vocab.bin "$STAGE/metal/data/"
  echo '{"version": "'"$VERSION"'", "source": "tools/packaging/mac/build_engine.sh '"$BUILD_ID"'", "backend": "metal", "kernels": "compiled at start from engine/metal/ beside the binary", "portable": true, "vision": "metal"'"$GEOM_JSON"'}' > "$STAGE/BUILD.json"
  rm -rf "$OUT"; mkdir -p "$OUT"
  python3 tools/packaging/package_engine.py --src "$STAGE" --backend metal --version "$VERSION" --out "$OUT" --arch apple-gpu --build-id "$BUILD_ID+metal" --platform macos-arm64 --tree "${SHAPE_ARGS[@]}"
  python3 tools/packaging/package_engine.py --verify "$PKG"
  python3 tools/packaging/binary_deps.py "$PKG"
  python3 tools/packaging/binary_deps.py --mac-min-os "$PKG"            # #4634: sumoserve and sumoserve-vision start on the app's minimum macOS
  test -f "$PKG/sumoserve-vision" || { echo "sumoserve-vision is not in the Mac engine package"; exit 1; }
  # the quant header must be the text in the package, under both names (a forwarder there would leave the Metal kernels without their block layouts)
  for n in $HEADERS; do
    cmp "$PKG/metal/$n" "$QUANT" || { echo "metal/$n in the package is not the header text"; exit 1; }
  done
  said=$("$PKG/sumoserve" --version | head -1)
  echo "$said"
  case "$said" in "sumoserve $VERSION-metal"*) ;; *) echo "sumoserve --version said '$said', not 'sumoserve $VERSION-metal'"; exit 1 ;; esac
  echo "== done: $PKG (unsigned)"
fi
