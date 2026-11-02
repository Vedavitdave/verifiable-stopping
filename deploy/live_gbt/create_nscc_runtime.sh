#!/bin/bash
# Explicit user-invoked installation into a NEW isolated NSCC runtime, never vlsi.
set -euo pipefail
[ "${1:-}" = --install ] || { echo "Use --install to create the isolated Python 3.13 environment and download the pinned GBT packages. No job or model download." >&2; exit 2; }
ssh dave0015@aspire2antu.nscc.sg 'bash -l -s' <<'REMOTE'
set -euo pipefail
module load miniforge3/25.3.1
source "$(conda info --base)/etc/profile.d/conda.sh"
runtime="$HOME/.conda/envs/ureca-gbt-smoke-20261102"
[ ! -e "$runtime" ] || { echo "REFUSED: runtime path already exists; inspect it before any retry: $runtime" >&2; exit 2; }
conda create --yes --prefix "$runtime" --override-channels -c conda-forge python=3.13 pip
cat > "$runtime/requirements-runtime.txt" <<'REQ'
scikit-learn==1.9.1
numpy==2.5.4
scipy==1.18.1
joblib==1.6.0
narwhals==2.27.1
threadpoolctl==3.7.0
cloudpickle==3.1.2
REQ
"$runtime/bin/python" -m pip --isolated install --only-binary=:all: --index-url https://pypi.org/simple --report "$runtime/install_report.json" -r "$runtime/requirements-runtime.txt"
"$runtime/bin/python" -m pip check
"$runtime/bin/python" -m pip freeze > "$runtime/requirements.freeze.txt"
"$runtime/bin/python" - <<'PYTHON'
import importlib.metadata as m,importlib,json,sys
from pathlib import Path
want={'scikit-learn': '1.9.1', 'numpy': '2.5.4', 'scipy': '1.18.1', 'joblib': '1.6.0', 'narwhals': '2.27.1', 'threadpoolctl': '3.7.0', 'cloudpickle': '3.1.2'}
actual={n:m.version(n) for n in want}
assert actual==want,(actual,want)
assert sys.version_info[:2]==(3,13),sys.version
for name in ('sklearn','numpy','scipy','joblib','narwhals','threadpoolctl','cloudpickle'):importlib.import_module(name)
result={'python':sys.version,'executable':sys.executable,'packages':actual,'matches':True,'vlsi_modified':False,'job_submitted':False,'model_downloaded':False}
(Path(sys.prefix)/'runtime_check.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
PYTHON
REMOTE
