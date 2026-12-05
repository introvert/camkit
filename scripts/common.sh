# Sourced by the other scripts.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
WORK="${WORK:-$ROOT/build}"
SRC="$WORK/WebKit"
while IFS='=' read -r k v; do
  [[ -z "$k" || "$k" == \#* ]] && continue
  export "$k=$v"
done < "$ROOT/UPSTREAM"
log() { printf '\033[1;34m[camkit]\033[0m %s\n' "$*" >&2; }
die() { printf '\033[1;31m[camkit]\033[0m %s\n' "$*" >&2; exit 1; }
