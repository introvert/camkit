#!/usr/bin/env bash
# Package the built browser into a self-contained directory and zip:
#   dist/camkit-webkit-mac-<arch>/{Playwright.app, *.framework, *.dylib, pw_run.sh}
# The directory can live anywhere; pw_run.sh points DYLD_FRAMEWORK_PATH at itself.
# Use dist/.../pw_run.sh as Playwright's executablePath.
source "$(dirname "$0")/common.sh"
R="$SRC/WebKitBuild/Release"
[[ -d "$R/Playwright.app" ]] || die "build first: $R/Playwright.app missing"
ARCH="$(uname -m)"
NAME="camkit-webkit-mac-$ARCH"
OUT="$ROOT/dist/$NAME"
rm -rf "$OUT" && mkdir -p "$OUT"

# Runtime pieces only: no tests, test frameworks, static libraries or dSYMs.
for fw in JavaScriptCore WebCore WebKit WebKitLegacy WebGPU WebInspectorUI _WebKit_SwiftUI; do
  if [[ -d "$R/$fw.framework" ]]; then ditto "$R/$fw.framework" "$OUT/$fw.framework"; fi
done
for lib in libANGLE-shared.dylib libwebrtc.dylib libWebKitSwift.dylib; do
  if [[ -f "$R/$lib" ]]; then ditto "$R/$lib" "$OUT/$lib"; fi
done
for extra in "$R"/*.xpc "$R/ANGLEMetalLib.metallib"; do
  if [[ -e "$extra" ]]; then ditto "$extra" "$OUT/$(basename "$extra")"; fi
done
ditto "$R/Playwright.app" "$OUT/Playwright.app"
cp "$ROOT/scripts/pw_run.sh" "$OUT/pw_run.sh"
cp "$ROOT/LICENSE" "$OUT/LICENSE"; cp "$ROOT/LICENSE.webkit" "$OUT/LICENSE.webkit"; cp "$ROOT/LICENSE.playwright" "$OUT/LICENSE.playwright"
git -C "$ROOT" rev-parse --short HEAD > "$OUT/CAMKIT_REVISION" 2>/dev/null || echo unknown > "$OUT/CAMKIT_REVISION"

(cd "$ROOT/dist" && rm -f "$NAME.zip" && ditto -c -k --keepParent "$NAME" "$NAME.zip")
log "packaged $OUT ($(du -sh "$OUT" | cut -f1)), zip $(du -sh "$ROOT/dist/$NAME.zip" | cut -f1)"
