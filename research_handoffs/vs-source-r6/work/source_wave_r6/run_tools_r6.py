"""Mac only (needs Icarus + Yosys): real-tool source screen for the six SINGLE-FILE r6 tasks, written next to this file
as r6_tools_checker_v3.json. Uses the existing source_audit.tools unchanged; only SPEC_DIR points at a temporary copy
of the r6 registry with the four support_files/v1 tasks removed (that check compiles the top file alone, which fails by
design when the top needs a package or include; their check is the package validation, which compiles the assembled
reference). Refuses to overwrite an existing result."""
import json, pathlib, shutil, sys, tempfile
from unittest import mock
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "verilog_eval_demo"))
sys.path.insert(0, str(ROOT))
import source_audit as SA
out = HERE / "r6_tools_checker_v3.json"
if out.exists():
    raise SystemExit(f"{out} exists; not overwritten")
reg = json.loads((HERE / "r6_candidates.json").read_text())
multi = {c["id"] for c in reg["candidates"] if c.get("support_files")}
tmp = pathlib.Path(tempfile.mkdtemp())
reg["candidates"] = [c for c in reg["candidates"] if c["id"] not in multi]
(tmp / "r6_candidates.json").write_text(json.dumps(reg, indent=1))
shutil.copy(HERE / "r6_pinned.json", tmp / "r6_pinned.json")
off = json.loads((HERE / "r6_offline.json").read_text())
off["rows"] = [r for r in off["rows"] if r["id"] not in multi]
(tmp / "r6_offline.json").write_text(json.dumps(off, indent=1))
with mock.patch.object(SA, "SPEC_DIR", tmp):
    res = SA.tools("r6", checker="formal_equivalence/v3")
shutil.copy(tmp / "r6_tools_checker_v3.json", out)
print("single-file tasks screened:", sorted(set(c["id"] for c in reg["candidates"])), "skipped (multi-file):", sorted(multi))
print(res.get("summary", res) if isinstance(res, dict) else res)
