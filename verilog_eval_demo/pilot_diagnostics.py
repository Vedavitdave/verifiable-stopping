"""Read-only cause analysis of a finished pilot batch's formal-gate UNKNOWN results.

Writes ONLY to results/ace/pilot_batch_a/diagnostics/<batch_id>/ (never into the batch directory).
Nothing it writes is read by the dataset adapter: labels, censoring and trajectories stay exactly
as the run recorded them. Every file in the batch is hashed before and after, and the two
inventories must match.

For every candidate whose formal result is UNKNOWN it records the Yosys error line (machine paths
stripped), the Icarus verdict on the pinned test, the gate decision, and a cause. The cause is
`candidate_frontend_unsupported:<construct>` ONLY when a construct is positively identified
(a keyword token found by a comment/string-aware scan AND named by the Yosys error); otherwise it
is `unexplained_tool_error`.

    python3 verilog_eval_demo/pilot_diagnostics.py results/ace/pilot_batch_a/pilot-a-r1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys

UNKNOWN = "UNKNOWN/TIMEOUT"
# Yosys error text -> construct, only for constructs the Mac probe showed Yosys rejects.
KNOWN_FRONTEND_ERRORS = (
    (re.compile(r"Can't resolve task name `\\break'"), "break", "keyword"),
    (re.compile(r"Can't resolve task name `\\continue'"), "continue", "keyword"),
    (re.compile(r"Failed to evaluate system function `\\\$clog2' with non-constant value"), "$clog2", "system_function"),
)


def code_tokens(src: str) -> list:
    """(kind, text, line) for identifiers, escaped identifiers and $-names; comments and string
    literals removed; an escaped identifier (\\break) is never a keyword."""
    out, i, line, n = [], 0, 1, len(src)
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1; i += 1
        elif src.startswith("//", i):
            while i < n and src[i] != "\n":
                i += 1
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            line += src.count("\n", i, j); i = j
        elif c == '"':
            i += 1
            while i < n and src[i] != '"':
                if src[i] == "\\":
                    i += 1
                elif src[i] == "\n":
                    line += 1
                i += 1
            i += 1
        elif c == "\\":
            j = i + 1
            while j < n and not src[j].isspace():
                j += 1
            out.append(("escaped_identifier", src[i:j], line)); i = j
        elif c == "$" or c.isalpha() or c == "_":
            j = i + 1
            while j < n and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            out.append(("system_name" if c == "$" else "identifier", src[i:j], line)); i = j
        else:
            i += 1
    return out


def find_construct(src: str, construct: str, kind: str) -> list:
    want = "system_name" if kind == "system_function" else "identifier"
    return [ln for k, t, ln in code_tokens(src) if k == want and t == construct]


def inventory(batch: pathlib.Path) -> dict:
    root = batch.parent
    files = sorted(p for p in root.rglob("*") if p.is_file() and "diagnostics" not in p.relative_to(root).parts)
    lines = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(root)}\n" for p in files)
    return {"files": len(files), "sha256": hashlib.sha256(lines.encode()).hexdigest(), "listing": lines}


def _strip_paths(msg: str) -> str:
    return re.sub(r"\S*/(candidates/iter_\d+\.v)", r"\1", msg or "")


def analyse(batch: pathlib.Path) -> dict:
    rows = []
    for traj in sorted(batch.glob("seed_*/*/trajectory.jsonl")):
        recs = [json.loads(l) for l in traj.read_text().splitlines() if l.strip()]
        term = recs[-1] if recs and recs[-1].get("record_type") == "termination" else {}
        for r in recs:
            if r.get("record_type") != "iteration":
                continue
            fg = r.get("formal_gate") or {}
            f = fg.get("formal") or {}
            if f.get("result") != UNKNOWN:
                continue
            cand = traj.parent / "candidates" / pathlib.Path(r["candidate_path"]).name
            src = cand.read_text()
            err = _strip_paths(f.get("error"))
            err_line = next((l.strip() for l in err.splitlines() if "ERROR" in l), err.strip()[-200:])
            cause, construct, lines = "unexplained_tool_error", None, []
            for pat, name, kind in KNOWN_FRONTEND_ERRORS:
                if pat.search(err):
                    lines = find_construct(src, name, kind)
                    if lines:
                        cause, construct = f"candidate_frontend_unsupported:{name}", name
                    break
            rows.append({
                "run": f"{traj.parent.parent.name}/{traj.parent.name}", "iteration": r["iteration"],
                "candidate_file": str(cand.relative_to(batch)),
                "candidate_sha256": hashlib.sha256(cand.read_bytes()).hexdigest(),
                "recorded_candidate_hash": r.get("candidate_hash"),
                "icarus_pinned_test_pass": r.get("sim_pass"),
                "gate_decision": fg.get("decision"), "formal_reason": f.get("reason"),
                "yosys_error_line": err_line, "cause": cause, "construct": construct,
                "construct_lines": lines,
                "run_termination": term.get("termination_reason"),
                "label_effect": ("unchanged: the run stays censored as success_gate_unresolved"
                                 if fg.get("decision") == "halt_unresolved" else
                                 "unchanged: an Icarus-failing candidate, recorded as continue_fail"),
            })
    return {"schema": "pilot_diagnostics/v1", "batch": batch.name,
            "note": "Diagnostic only. Not read by the dataset adapter; no record or label is changed.",
            "unknown_formal_results": rows,
            "counts": {c: sum(r["cause"] == c for r in rows) for c in sorted({r["cause"] for r in rows})}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("batch", type=pathlib.Path)
    a = ap.parse_args(argv)
    batch = a.batch.resolve()
    out = batch.parent / "diagnostics" / batch.name
    before = inventory(batch)
    rep = analyse(batch)
    after = inventory(batch)
    if before["sha256"] != after["sha256"]:
        raise SystemExit("the batch changed while it was being read")
    rep["batch_inventory"] = {"files": before["files"], "sha256": before["sha256"],
                              "covers": "every file under results/ace/pilot_batch_a except diagnostics/"}
    out.mkdir(parents=True, exist_ok=False)
    (out / "unresolved_causes.json").open("x").write(json.dumps(rep, indent=2, sort_keys=True) + "\n")
    (out / "batch_inventory.sha256").open("x").write(before["listing"])
    print(json.dumps(rep["counts"]), "->", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
