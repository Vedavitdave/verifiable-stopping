#!/bin/bash
# Run from the Mac to upload and submit the reviewed four-task smoke test.
set -euo pipefail
cd "$(dirname "$0")"
shasum -a 256 -c SHA256SUMS
ssh dave0015@aspire2antu.nscc.sg 'mkdir "$HOME/gbt-smoke-transfer"'
scp ureca-gbt-smoke.bundle prepare_collection_checkout.sh RUN_NSCC.sh SHA256SUMS \
  dave0015@aspire2antu.nscc.sg:~/gbt-smoke-transfer/
ssh -t dave0015@aspire2antu.nscc.sg 'bash -l "$HOME/gbt-smoke-transfer/RUN_NSCC.sh"'
