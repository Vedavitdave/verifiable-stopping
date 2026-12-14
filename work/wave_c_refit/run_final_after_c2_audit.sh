#!/bin/bash
# Run ONLY after C2 results are copied back AND audited clean (work/late_recovery_c2_review/audit.json: verified true, no issues).
# Returns the Python exit status (9 Dec correction: the earlier version returned tail's status).
cd "$(dirname "$0")/../.." || exit 1
.venv-gbt/bin/python work/wave_c_refit/experiment.py \
  --c1 results/ace/late_recovery_c1/late-recovery-c1-r1 \
  --c2 results/ace/late_recovery_c2/late-recovery-c2-r1 \
  --c2-audit work/late_recovery_c2_review/audit.json \
  --out results/neural/wave-c-refit-r1 > work/wave_c_refit/final_run.log 2>&1
rc=$?
tail -40 work/wave_c_refit/final_run.log
echo "exit $rc"
exit $rc
