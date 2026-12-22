#!/bin/bash
# mac_dmgcheck.sh: read-only mount check of an UNSIGNED (or signed) SumoServe dmg on a Mac.
#
#   usage: bash mac_dmgcheck.sh <dmg> <app version> <control/engine version> [<release source tree>]
#   env:   SOURCES_CHECKS   "file:text file:text ...": data files inside the app's Control that must name the text
#                           (default: the Hy4 and Inkling source files must point at the sumoserve-engine Hugging Face repositories)
#          GATE             check_harness_bundle.py of the release tree (default <tree>/tools/packaging/check_harness_bundle.py)
#
# Mounts the dmg read-only, checks Info.plist (the app version), the bundled Metal engine (package_engine.py --verify, binary_deps.py, the minimum macOS, --version),
# the staged Control (VERSION), its source files, and that the Harness inside is the pinned one. Prints DMGCHECK-OK or stops at the first failure.
# Run it from (or give) the release source tree of the commit the dmg was built from. Nothing is written except a temporary mount point.
set -eo pipefail
DMG=${1:?usage: mac_dmgcheck.sh <dmg> <app version> <control version> [source tree]}
AV=${2:?app version}; CV=${3:?control/engine version}
S=${4:-$PWD}
GATE=${GATE:-$S/tools/packaging/check_harness_bundle.py}
SOURCES_CHECKS=${SOURCES_CHECKS:-"hy4-sources.json:UNSET/Hy4-Flash-SumoServe inkling-sources.json:UNSET/Inkling-2-Mini-SumoServe"}
M=$(mktemp -d "${TMPDIR:-/tmp}/sumoserve-dmgcheck.XXXXXX")
hdiutil attach -nobrowse -readonly -mountpoint "$M" "$DMG" >/dev/null || exit 1
trap 'hdiutil detach "$M" >/dev/null 2>&1; rmdir "$M" 2>/dev/null' EXIT
ls -la "$M"
A=$M/SumoServe.app; R=$A/Contents/Resources
echo "--- Info.plist"
for k in CFBundleShortVersionString CFBundleVersion CFBundleIdentifier CFBundleName LSMinimumSystemVersion; do
  echo "$k = $(/usr/libexec/PlistBuddy -c "Print :$k" "$A/Contents/Info.plist")"
done
[ "$(/usr/libexec/PlistBuddy -c "Print :CFBundleShortVersionString" "$A/Contents/Info.plist")" = "$AV" ] || { echo "ABORT: Info.plist version != $AV"; exit 2; }
echo "--- engine-bundle"
ls "$R/engine-bundle"
E=$R/engine-bundle/$CV-macos-arm64-metal
ls "$E"
( cd "$S" && python3 tools/packaging/package_engine.py --verify "$E" && python3 tools/packaging/binary_deps.py "$E" && python3 tools/packaging/binary_deps.py --mac-min-os "$A" )
"$E/sumoserve" --version
"$E/sumoserve" --geometry
"$E/sumoserve-vision" --version
echo "--- control"
cat "$R/control/VERSION" "$R/control/COMMIT"
[ "$(cat "$R/control/VERSION")" = "$CV" ] || { echo "ABORT: control VERSION != $CV"; exit 2; }
"$R/control/python/bin/python3.12" "$R/control/sumoserve.py" --version 2>&1 | head -2
echo "--- source files in SumoServe.app"
for pair in $SOURCES_CHECKS; do
  fn=${pair%%:*}; pat=${pair#*:}
  fp="$R/control/data/$fn"
  [ -f "$fp" ] || { echo "ABORT: missing $fp in SumoServe.app"; exit 2; }
  grep -q "$pat" "$fp" || { echo "ABORT: $fn missing $pat"; cat "$fp"; exit 2; }
  echo "SumoServe.app $fn OK ($pat)"
done
echo "--- harness"
head -12 "$R/harness/BUNDLE.json"
# the Harness inside the mounted app must be the pinned one
python3 "$GATE" --platform darwin "$R" || { echo "ABORT: the DMG does not carry the pinned Harness"; exit 2; }
echo "DMGCHECK-OK"
