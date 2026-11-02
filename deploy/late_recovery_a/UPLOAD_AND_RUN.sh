#!/bin/bash
# Run from the Mac ONLY when the user decides to launch. Copies the transfer folder to NSCC and runs RUN_NSCC.sh.
set -euo pipefail
cd "$(dirname "$0")"
shasum -a 256 -c SHA256SUMS
ssh dave0015@aspire2antu.nscc.sg 'mkdir "$HOME/late-recovery-a-transfer"'
scp ureca-late-recovery-a.bundle prepare_collection_checkout.sh late_recovery_a_inputs.tar RUN_NSCC.sh SHA256SUMS \
 dave0015@aspire2antu.nscc.sg:~/late-recovery-a-transfer/
ssh -t dave0015@aspire2antu.nscc.sg 'bash -l "$HOME/late-recovery-a-transfer/RUN_NSCC.sh"'
