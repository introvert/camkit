#!/usr/bin/env bash
# Reset build/WebKit to the pinned revision, install the Playwright embedder
# as Tools/Playwright, then apply patches/series in order.
#   --check   dry-run every patch on a clean tree and list the ones that fail
#   --keep    apply on top of the current tree without resetting it
source "$(dirname "$0")/common.sh"
CHECK=0; KEEP=0
for a in "$@"; do case "$a" in --check) CHECK=1;; --keep) KEEP=1;; *) die "unknown arg $a";; esac; done
[[ -d "$SRC/.git" ]] || die "run scripts/00-fetch-source.sh first"
cd "$SRC"
if [[ $KEEP == 0 ]]; then
  log "resetting to camkit-base"
  git reset -q --hard camkit-base
  git clean -qfdx -e WebKitBuild
fi
rm -rf Tools/Playwright
cp -R "$ROOT/embedder/Playwright" Tools/Playwright
fail=0
while read -r p; do
  [[ -z "$p" || "$p" == \#* ]] && continue
  f="$ROOT/patches/$p"
  if [[ $CHECK == 1 ]]; then
    if git apply --check -p1 "$f" 2>/dev/null; then
      git apply -p1 "$f"; echo "ok    $p"
    else
      echo "FAIL  $p"; git apply --check -p1 "$f" 2>&1 | head -5 | sed 's/^/        /'; fail=1
    fi
  else
    log "applying $p"
    git apply -p1 --whitespace=nowarn "$f" || die "$p does not apply"
  fi
done < "$ROOT/patches/series"
[[ $fail == 0 ]] || die "some patches failed"
log "all patches applied"
