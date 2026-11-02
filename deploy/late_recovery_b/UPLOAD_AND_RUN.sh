#!/bin/bash
# Run from the Mac ONLY when the user decides to launch. Copies the transfer folder to NSCC and runs RUN_NSCC.sh.
set -euo pipefail
cd "$(dirname "$0")"
shasum -a 256 -c SHA256SUMS
ssh dave0015@aspire2antu.nscc.sg 'mkdir "$HOME/late-recovery-b-transfer"'
scp ureca-late-recovery-b.bundle prepare_collection_checkout.sh late_recovery_b_inputs.tar RUN_NSCC.sh SHA256SUMS \
 dave0015@aspire2antu.nscc.sg:~/late-recovery-b-transfer/
ssh -t dave0015@aspire2antu.nscc.sg 'bash -l "$HOME/late-recovery-b-transfer/RUN_NSCC.sh"'
