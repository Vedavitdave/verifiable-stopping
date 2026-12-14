#!/bin/bash
# OPTIONAL code check on ALREADY-KNOWN data only (late-recovery stage-B runs as a stand-in wave). Reads no Wave C data;
# its numbers are not results. Returns the Python exit status. Refuses if the output folder already exists.
cd "$(dirname "$0")/../.." || exit 1
.venv-gbt/bin/python work/wave_c_refit/experiment.py --mechanics --out work/wave_c_refit/mechanics_check > work/wave_c_refit/mechanics_check.log 2>&1
rc=$?
tail -25 work/wave_c_refit/mechanics_check.log
echo "exit $rc"
exit $rc
