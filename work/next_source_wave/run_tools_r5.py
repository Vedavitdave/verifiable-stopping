"""Mac only (needs Icarus + Yosys): real-tool source screen for the r5 registry, written next to this file as
r5_tools_checker_v3.json. Uses the existing source_audit.tools unchanged; only SPEC_DIR points here."""
import pathlib, sys
from unittest import mock
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "verilog_eval_demo"))
sys.path.insert(0, str(ROOT))
import source_audit as SA
with mock.patch.object(SA, "SPEC_DIR", HERE):
    res = SA.tools("r5", checker="formal_equivalence/v3")
print(res.get("summary", res) if isinstance(res, dict) else res)
