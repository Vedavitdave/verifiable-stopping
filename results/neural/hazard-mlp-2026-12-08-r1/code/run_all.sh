#!/bin/bash
# On the Mac: bash ~/Documents/URECA/verifiable-stopping/work/neural_hazard_2026_12_08/run_all.sh
cd "$(dirname "$0")/../.." || exit 1
PY=.venv-gbt/bin/python; W=work/neural_hazard_2026_12_08; L=$W/run.log
{ echo "start $(date -u)"; $PY -c "import platform,sklearn;print(platform.platform(),sklearn.__version__)";
  $PY $W/next_labels.py > /dev/null && echo LABELS_OK &&
  $PY $W/experiment.py && echo EXPERIMENT_OK && $PY $W/replay_dev.py && echo REPLAY_OK && $PY $W/verify_reload.py && echo VERIFY_OK; echo "end $(date -u) rc=$?"; } > "$L" 2>&1
echo DONE; tail -4 "$L"
