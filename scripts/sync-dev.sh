#!/usr/bin/env bash
# Developer helper. build/WebKit-dev is a worktree holding:
#   camkit-pw      WebKit pin + 000-playwright-bootstrap (tag)
#   camkit-compat  + 050-playwright-client-compat (tag, a commit)
#   index          + 100-camkit-persona (staged, not committed)
# Regenerates patches/050 and patches/100 from it and copies changed files into
# build/WebKit for an incremental rebuild.
source "$(dirname "$0")/common.sh"
DEV="$WORK/WebKit-dev"
cd "$DEV"
git add -A
git diff camkit-pw camkit-compat > "$ROOT/patches/050-playwright-client-compat.patch"
git diff --cached camkit-compat > "$ROOT/patches/100-camkit-persona.patch"
for f in $(git diff --cached --name-only camkit-pw); do
  if ! cmp -s "$f" "$SRC/$f"; then mkdir -p "$(dirname "$SRC/$f")"; cp "$f" "$SRC/$f"; log "synced $f"; fi
done
