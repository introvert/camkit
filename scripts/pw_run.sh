#!/usr/bin/env bash
# Playwright-style launcher for camkit (use as executablePath / executable_path).
# Works from the repo (build/WebKit/WebKitBuild/Release) and from a packaged
# directory made by scripts/03-package.sh, where it sits next to Playwright.app.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd -P)"
if [[ -d "$HERE/Playwright.app" ]]; then
  DIR="$HERE"
else
  DIR="$HERE/../build/WebKit/WebKitBuild/Release"
fi
[[ -d "$DIR/Playwright.app" ]] || { echo "camkit: no Playwright.app in $DIR" >&2; exit 1; }
DYLD_FRAMEWORK_PATH="$DIR" DYLD_LIBRARY_PATH="$DIR" exec "$DIR/Playwright.app/Contents/MacOS/Playwright" "$@"
