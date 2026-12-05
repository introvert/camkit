#!/usr/bin/env bash
# Build the macOS port (Release) plus the Playwright embedder app, the way
# Playwright's own mac build does: build-webkit with touch/orientation events.
# Output: build/WebKit/WebKitBuild/Release/Playwright.app (+ the frameworks next to it).
source "$(dirname "$0")/common.sh"
cd "$SRC"
[[ -d Tools/Playwright ]] || die "run scripts/01-apply-patches.sh first"
JOBS="${JOBS:-$(sysctl -n hw.ncpu)}"
log "build-webkit --release (-j$JOBS)"
./Tools/Scripts/build-webkit --release --touch-events --orientation-events \
  ${EXTRA_BUILD_ARGS:-} ONLY_ACTIVE_ARCH=YES
APP="$SRC/WebKitBuild/Release/Playwright.app"
[[ -d "$APP" ]] || die "build finished but $APP is missing"
log "done: $APP"
