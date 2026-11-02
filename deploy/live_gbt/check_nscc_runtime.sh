#!/bin/bash
# Read-only dependency check; no model server, job, package installation or file writes.
set -euo pipefail
ssh dave0015@aspire2antu.nscc.sg 'bash -l -s' <<'REMOTE'
set -euo pipefail
module load miniforge3/25.3.1
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate vlsi
python3 - <<'PY'
import importlib.metadata as m,json,sys
want={'scikit-learn':'1.9.1','numpy':'2.5.4','scipy':'1.18.1','joblib':'1.6.0'}
got={}
for name in want:
 try:got[name]=m.version(name)
 except m.PackageNotFoundError:got[name]=None
print(json.dumps({'python':sys.version,'executable':sys.executable,'expected':want,'installed':got,'matches':got==want},indent=2))
PY
REMOTE
