#!/usr/bin/env bash
# Launch the built browser: scripts/run.sh [--fingerprint=seed ...] [url]
source "$(dirname "$0")/common.sh"
R="$SRC/WebKitBuild/Release"
DYLD_FRAMEWORK_PATH="$R" DYLD_LIBRARY_PATH="$R" exec "$R/Playwright.app/Contents/MacOS/Playwright" "$@"
