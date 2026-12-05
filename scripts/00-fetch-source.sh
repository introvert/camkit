#!/usr/bin/env bash
# Fetch WebKit at $WEBKIT_REVISION into build/WebKit: one commit, no history,
# without LayoutTests/JSTests/PerformanceTests/Websites (they are most of the repo).
source "$(dirname "$0")/common.sh"
mkdir -p "$WORK"
if [[ ! -d "$SRC/.git" ]]; then
  git init -q "$SRC"
  git -C "$SRC" remote add origin "$WEBKIT_REMOTE"
  git -C "$SRC" config core.sparseCheckout true
  git -C "$SRC" config core.sparseCheckoutCone false
  git -C "$SRC" config extensions.partialClone origin
  git -C "$SRC" config remote.origin.promisor true
  git -C "$SRC" config remote.origin.partialclonefilter blob:none
fi
cat > "$SRC/.git/info/sparse-checkout" <<'S'
/*
!/LayoutTests/
!/JSTests/
!/PerformanceTests/
!/Websites/
S
log "fetching WebKit $WEBKIT_REVISION (depth 1)"
git -C "$SRC" fetch --depth 1 --filter=blob:none origin "$WEBKIT_REVISION"
git -C "$SRC" -c advice.detachedHead=false checkout -f FETCH_HEAD
git -C "$SRC" tag -f camkit-base FETCH_HEAD
log "checked out $(git -C "$SRC" rev-parse --short HEAD) in $SRC"
