#!/bin/bash
# Build the wave-C stage C1 NSCC transfer folder from the REVIEWED late-recovery-c1-launch commit (run on the Mac).
#   bash make_transfer.sh <repo> <new-output-folder>
# Read-only on <repo>; refuses an existing output folder; every checksum failure stops the script.
set -euo pipefail
REPO="${1:?repository}"; OUT="${2:?new output folder}"
BASE=49caac0ce9e8e630dffeac38a46dce09765360f2
BRANCH=late-recovery-c1-launch
HERE="$(cd "$(dirname "$0")" && pwd)"
fail() { echo "REFUSED: $*" >&2; exit 2; }
sum() { if command -v sha256sum >/dev/null; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }
[ ! -e "$OUT" ] || fail "output exists: $OUT"
EXPECTED="$(git -C "$REPO" rev-parse --verify "refs/heads/$BRANCH")"
git -C "$REPO" merge-base --is-ancestor "$BASE" "$EXPECTED" || fail "$BRANCH does not descend from $BASE"
[ "$(git -C "$REPO" rev-list --count "$BASE..$EXPECTED")" = 1 ] || fail "$BRANCH must be exactly one commit on $BASE"
bad="$(git -C "$REPO" diff --name-only "$BASE" "$EXPECTED" | grep -E '^(results|external_sources)/' || true)"
[ -z "$bad" ] || fail "launch commit carries results/external_sources: $bad"
mkdir -p "$OUT"
for SUB in late_recovery_c1_s1 late_recovery_c1_s3; do
  LOCK="$(git -C "$REPO" show "$EXPECTED:verilog_eval_demo/task_specs/$SUB.lock.json")"
  TAR_REL="$(printf '%s' "$LOCK" | python3 -c 'import json,sys;print(json.load(sys.stdin)["bundle"]["path"])')"
  TAR_SHA="$(printf '%s' "$LOCK" | python3 -c 'import json,sys;print(json.load(sys.stdin)["bundle"]["sha256"])')"
  [ -f "$REPO/$TAR_REL" ] || fail "inputs tar missing: $REPO/$TAR_REL"
  have="$(sum "$REPO/$TAR_REL")"
  [ "${have%% *}" = "$TAR_SHA" ] || fail "inputs tar differs from the $SUB lock"
  cp "$REPO/$TAR_REL" "$OUT/${SUB}_inputs.tar"
done
git -C "$REPO" bundle create "$OUT/ureca-late-recovery-c1.bundle" "$BRANCH" "^$BASE"
git -C "$REPO" show "$EXPECTED:nscc/prepare_collection_checkout.sh" > "$OUT/prepare_collection_checkout.sh"
sed "s/@EXPECTED@/$EXPECTED/" "$HERE/RUN_NSCC.sh.template" > "$OUT/RUN_NSCC.sh"
grep -q "^EXPECTED=$EXPECTED$" "$OUT/RUN_NSCC.sh" || fail "template substitution failed"
cp "$HERE/UPLOAD_AND_RUN.sh" "$OUT/UPLOAD_AND_RUN.sh"
printf 'Wave C stage C1: ten previously capped tasks, first new seed each (seed 1 x6, seed 3 x4): %s\nFresh remote checkout verifiable-stopping-late-recovery-c1 from verifiable-stopping-late-recovery-b at %s; BATCH_ID late-recovery-c1-r1.\nNSCC revalidates all ten packages before generation. Run bash UPLOAD_AND_RUN.sh from the Mac only when launching.\n' "$EXPECTED" "$BASE" > "$OUT/README.txt"
( cd "$OUT" && sum RUN_NSCC.sh late_recovery_c1_s1_inputs.tar late_recovery_c1_s3_inputs.tar prepare_collection_checkout.sh ureca-late-recovery-c1.bundle > SHA256SUMS && sum -c SHA256SUMS )
echo "Transfer ready: $OUT (launch commit $EXPECTED)"
