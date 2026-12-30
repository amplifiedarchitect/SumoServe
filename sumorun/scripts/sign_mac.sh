#!/bin/bash
# Signs build/mac-<cpu>/dist/SumoServe.app (build_posix.sh) and makes the disk image people download, checked by Apple:
#
#   sumorun/scripts/sign_mac.sh arm64|x64 [step ...]      steps: app image notarize (default: all three)
#
# MACOS_KEYCHAIN_PATH: the keychain with our Developer ID and, as "notarytool-profile", the App Store Connect key. It is unlocked and in
# the user's keychain list. Writes build/mac-<cpu>/SumoServe-<version>-<cpu>.dmg.
set -euo pipefail
cd "$(dirname "$0")/../.."
cpu=${1:-} && shift || true
[[ $cpu == arm64 || $cpu == x64 ]] || { echo "usage: $0 arm64|x64 [app image notarize]" >&2; exit 2; }
app=$PWD/build/mac-$cpu/dist/SumoServe.app
image=$PWD/build/mac-$cpu/SumoServe-$(plutil -extract CFBundleShortVersionString raw "$app/Contents/Info.plist")-$cpu.dmg

sign() {
  codesign --force --timestamp --options runtime --sign "Developer ID Application: EFFICIENCY SOLUTIONS LLC (8QZN5SCN59)" "$@"
}

app() {   # every program and library first, then the app around them
  # on Intel, Python's callbacks for the system's libraries are made in memory; the browser is asked to show the page's tab
  local python=(--entitlements sumorun/scripts/python.entitlements)
  find "$app/Contents/Resources" -type f \( -perm +111 -o -name "*.so" -o -name "*.dylib" \) -print0 |
    xargs -0 file --no-pad --mime-type | sed -n 's/: application\/x-mach-binary$//p' |
    while IFS= read -r program; do sign "$program"; done
  sign "${python[@]}" "$app/Contents/Resources/runtime/bin/sumoserve-server"
  sign "${python[@]}" "$app"
  codesign --verify --deep --strict "$app"
}

image() {
  local folder
  folder=$(mktemp -d)
  ditto "$app" "$folder/SumoServe.app"
  ln -s /Applications "$folder/Applications"
  hdiutil create -quiet -ov -volname SumoServe -fs HFS+ -format ULFO -srcfolder "$folder" "$image"
  rm -rf "$folder"
  sign "$image"
  cp "$app/../manifest.json" "$image.json"
}

notarize() {
  xcrun notarytool submit "$image" --keychain "${MACOS_KEYCHAIN_PATH:?}" --keychain-profile notarytool-profile --wait --timeout 2h
  xcrun stapler staple "$image"
  spctl --assess --type open --context context:primary-signature "$image"
}

(( $# )) || set -- app image notarize
for step in "$@"; do
  echo "== $cpu $step"
  "$step"
done
