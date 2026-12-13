#!/usr/bin/env bash
# Run experiment conditions from a FROZEN SNAPSHOT of the code (D-34a), so that editing the
# working tree can never reach a running experiment. Results go to the main results/ directory.
#
#   runs/launch.sh pilot        # PREREGISTRATION 8: C0 and C1, seed 99 / mix 99, 60 iterations
#   runs/launch.sh main [N]     # PREREGISTRATION 9 run order, N iterations (default 200)
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
MODE="${1:?usage: launch.sh pilot|main [iterations]}"
SNAP="${RVSM_SNAPSHOTS:-$(dirname "$REPO")/rvsm-testbed-snapshots}/$MODE-$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$SNAP"
rsync -a --exclude results --exclude .devlib --exclude .env --exclude '__pycache__' "$REPO/" "$SNAP/"
chmod -R a-w "$SNAP"
echo "snapshot: $SNAP (commit $(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo uncommitted))"
set -a; . "$REPO/.env"; set +a
export PYTHONPATH="$SNAP" RVSM_RESULTS="$REPO/results" RVSM_BRIDGE_URL="${RVSM_BRIDGE_URL:-http://127.0.0.1:8002}"
cd "$SNAP"
run() { python3 -m testbed.runner.loop run --condition "$1" --seed "$2" --mix "$3" --iterations "$4" \
          --backend docker --model-backend bridge --tag "$5"; }
if [ "$MODE" = pilot ]; then
  for c in C0 C1; do run "$c" 99 99 60 pilot-; done
else
  N="${2:-200}"
  for s in 1 2 3; do run C0 "$s" "$s" "$N" ""; run C1 "$s" "$s" "$N" ""; done
  for c in C2 C3 C5 C4; do for s in 1 2 3; do run "$c" "$s" "$s" "$N" ""; done; done
fi
