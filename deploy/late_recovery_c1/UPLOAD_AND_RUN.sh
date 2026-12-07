#!/bin/bash
# Run from the Mac ONLY when the user decides to launch. Copies the transfer folder to NSCC and runs RUN_NSCC.sh.
set -euo pipefail
cd "$(dirname "$0")"
shasum -a 256 -c SHA256SUMS
ssh dave0015@aspire2antu.nscc.sg 'mkdir "$HOME/late-recovery-c1-transfer"'
scp ureca-late-recovery-c1.bundle prepare_collection_checkout.sh late_recovery_c1_s1_inputs.tar late_recovery_c1_s3_inputs.tar \
 RUN_NSCC.sh SHA256SUMS dave0015@aspire2antu.nscc.sg:~/late-recovery-c1-transfer/
ssh -t dave0015@aspire2antu.nscc.sg 'bash -l "$HOME/late-recovery-c1-transfer/RUN_NSCC.sh"'
