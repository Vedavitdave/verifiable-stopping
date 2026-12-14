#!/bin/bash
# LSTM sequence experiment, Mac .venv-gbt. Run from ~/Documents/URECA/verifiable-stopping.
# 1) rebuild the pooled inputs and confirm they equal the frozen file; 2) fit + replay; 3) reload check.
set -u
cd "$(dirname "$0")/../.." || exit 1
PY=.venv-gbt/bin/python
W=work/lstm_sequence_2026_12_10
OUT=results/neural/lstm-sequence-2026-12-10-r1
LOG=$W/run_all.log
{
  echo "start $(date)"
  $PY $W/prepare.py --out /tmp/lstm_pooled_inputs_check.json || exit 11
  cmp /tmp/lstm_pooled_inputs_check.json $W/inputs/pooled_inputs.json || { echo "INPUTS_DIFFER"; exit 12; }
  echo "INPUTS_OK"
  $PY $W/experiment.py --out $OUT || exit 13
  $PY $W/verify_reload.py --out $OUT || exit 14
  echo "end $(date)"
} > $LOG 2>&1
rc=$?
tail -45 $LOG
echo "exit $rc"
exit $rc
