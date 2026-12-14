#!/bin/bash
# Run on the Mac: bash work/neural_mlp_history_2026_12_07/run_all.sh
cd "$(dirname "$0")/../.." || exit 1
PY=.venv-gbt/bin/python
L=work/neural_mlp_history_2026_12_07/run.log
{ echo "start $(date -u)"; $PY -c "import platform,sklearn;print(platform.platform(),sklearn.__version__)";
  $PY work/neural_mlp_history_2026_12_07/experiment.py && echo EXPERIMENT_OK &&
  $PY work/neural_mlp_history_2026_12_07/replay_dev.py && echo REPLAY_OK &&
  $PY work/neural_mlp_history_2026_12_07/verify_reload.py && echo VERIFY_OK; echo "end $(date -u) rc=$?"; } > "$L" 2>&1
echo DONE; tail -3 "$L"
