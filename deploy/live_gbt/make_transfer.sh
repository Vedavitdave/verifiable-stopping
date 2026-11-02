#!/bin/bash
# Read-only on the reviewed repo; refuses an existing transfer folder.
set -euo pipefail
REPO="${1:?repository}"; OUT="${2:?new output folder}"
BASE=49caac0ce9e8e630dffeac38a46dce09765360f2
BRANCH=live-gbt-controller-review-2026-11-02
HERE="$(cd "$(dirname "$0")" && pwd)"
fail() { echo "REFUSED: $*" >&2; exit 2; }
sum() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
[ ! -e "$OUT" ] || fail "output exists: $OUT"
EXPECTED="$(git -C "$REPO" rev-parse --verify "refs/heads/$BRANCH")"
[ "$(git -C "$REPO" rev-parse HEAD)" = "$EXPECTED" ] || fail "checkout is not at the branch tip"
[ -z "$(git -C "$REPO" status --porcelain --untracked-files=no)" ] || fail "tracked checkout is dirty"
git -C "$REPO" merge-base --is-ancestor "$BASE" "$EXPECTED" || fail "branch is not based on stage B"
# The trusted model must be tracked at the exact candidate hash, not copied after checkout.
python3 - "$REPO" "$EXPECTED" <<'PY'
import json,subprocess,hashlib,sys
from pathlib import Path
r=Path(sys.argv[1]);commit=sys.argv[2]
c=json.loads(subprocess.check_output(['git','show',commit+':work/retention_target_95_2026_11_02/candidate.json'],cwd=r))
body=subprocess.check_output(['git','show',commit+':'+c['model']],cwd=r)
assert hashlib.sha256(body).hexdigest()==c['model_sha256']
assert (r/c['model']).read_bytes()==body
PY
mkdir -p "$OUT"
git -C "$REPO" bundle create "$OUT/ureca-gbt-smoke.bundle" "$BRANCH" "^$BASE"
git -C "$REPO" show "$EXPECTED:nscc/prepare_collection_checkout.sh" > "$OUT/prepare_collection_checkout.sh"
sed "s/@EXPECTED@/$EXPECTED/" "$HERE/RUN_NSCC.sh.template" > "$OUT/RUN_NSCC.sh"
grep -q "^export EXPECTED_COMMIT=$EXPECTED$" "$OUT/RUN_NSCC.sh" || fail "template substitution failed"
cp "$HERE/UPLOAD_AND_RUN.sh" "$OUT/UPLOAD_AND_RUN.sh"
printf 'Four-task live GBT smoke test; commit %s. Full-budget reference then live history-only controller, cutoff 0.2, seed 0. Exposed development tasks; no cutoff tuning or performance claim. New remote checkout verifiable-stopping-gbt-smoke. No package installation in this transfer.\n' "$EXPECTED" > "$OUT/README.txt"
(cd "$OUT" && sum RUN_NSCC.sh prepare_collection_checkout.sh ureca-gbt-smoke.bundle > SHA256SUMS && sum -c SHA256SUMS)
echo "Transfer ready: $OUT ($EXPECTED)"
