#!/bin/bash
# NSCC language probe (D-89): run language_probe.py with the SAME Icarus/Yosys environment as
# nscc/run_pilot_batch_a.pbs, from a separate probe folder (never the pilot checkout).
# No model, no GPU, no network, no git. Seconds of CPU on the login node.
#
#   cd ~/language-probe-r1 && bash nscc/run_language_probe.sh nscc_r1
#
# Writes results/language_contract/probe_<tag>.json (refuses to overwrite) and
# results/language_contract/probe_<tag>.log (the full console output and environment).
set -euo pipefail
TAG="${1:?usage: run_language_probe.sh <tag, e.g. nscc_r1>}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
case "$ROOT" in
  *verifiable-stopping-pilot-a*|*/verifiable-stopping) echo "refusing: run from a separate probe folder, not $ROOT" >&2; exit 2 ;;
esac
OUT="results/language_contract/probe_${TAG}.json"
LOG="results/language_contract/probe_${TAG}.log"
[ ! -e "$OUT" ] && [ ! -e "$LOG" ] || { echo "refusing: $OUT or $LOG exists" >&2; exit 2; }
mkdir -p results/language_contract
exec > >(tee "$LOG") 2>&1

echo "=== language probe $TAG: $(date -Iseconds) on $(hostname) in $ROOT ==="
sha256sum -c SHA256SUMS                       # every shipped file, byte for byte

# --- the job's tool environment (nscc/run_pilot_batch_a.pbs, section 1) ---
module load miniforge3/25.3.1
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate vlsi
YOSYS_BIN_DIR="$HOME/.conda/envs/ureca-yosys-069/bin"
[ -x "$YOSYS_BIN_DIR/yosys" ] || { echo "Yosys tool environment missing: $YOSYS_BIN_DIR" >&2; exit 2; }
export PATH="$PATH:$YOSYS_BIN_DIR"
[ "$(command -v yosys)" = "$YOSYS_BIN_DIR/yosys" ] || { echo "another yosys shadows the D-58 env: $(command -v yosys)" >&2; exit 2; }

echo "conda env: ${CONDA_DEFAULT_ENV:-?}"
for t in python3 iverilog vvp yosys; do echo "$t: $(command -v $t)"; done
python3 --version
IV="$(iverilog -V 2>&1)" || true; echo "${IV%%$'\n'*}"
yosys -V

echo "=== probe ==="
python3 verilog_eval_demo/language_probe.py --out "$OUT"
echo "=== done: $(date -Iseconds) ==="
sha256sum "$OUT"
