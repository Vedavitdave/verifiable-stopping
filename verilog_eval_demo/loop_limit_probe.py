"""Loop-limitation probe (D-100). Diagnostic only: no gate, contract, label or record changes.

collection-b1-r1 cvw_prioritythermometer candidate #15 passed Icarus on all 256 inputs but Yosys
stopped elaborating it ("2nd expression of procedural for-loop is not constant"), so the run was
censored (success_gate_unresolved). This probe checks hand-made VARIANTS of that candidate under
the same checker (formal_equivalence/v3, package v5) to separate the causes:

  V0  the recorded candidate, unchanged                    -> expect tool_error (not constant)
  V1  2nd loop: constant bound 8 with an `if (i < pos)` guard
  V2  V1 + `lowest_1_bit_pos = 0;` before the 1st loop     (no unassigned path, so no latch)
  V3  V2 with the 1st loop scanning 7 downto 0 instead of the `i = 8` exit idiom

Variants are derived by exact text replacement of the fixture copy of #15 (each replacement must
apply exactly once); the recorded candidate in the batch is never read for writing. Results go to
a NEW directory (refused if it exists). Run on the Mac (needs Icarus + Yosys):

    python3 verilog_eval_demo/loop_limit_probe.py \
        --out results/ace/collection_b1/diagnostics/collection-b1-r1/loop_probe
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

ROOT = HERE.parent
FIXTURE = HERE / "tests" / "fixtures" / "collection_b1" / "b1_seed0_pritherm_iter015.v"
FIXTURE_SHA = "8820cb5a4228d20873d86817732c3d493c7a6f8e4911fdaf6ff6d40d19c8bf6c"
PKG = ROOT / "external_sources" / "task_packages" / "v5_collection_r1"
TASK = "cvw_prioritythermometer"

V1_OLD = """            for (i = 0; i < lowest_1_bit_pos; i = i + 1) begin
                y[i] = 1;
            end"""
V1_NEW = """            for (i = 0; i < 8; i = i + 1) begin
                if (i < lowest_1_bit_pos) y[i] = 1;
            end"""
V2_OLD = """        // Find the position of the lowest 1 bit
"""
V2_NEW = """        lowest_1_bit_pos = 0;
        // Find the position of the lowest 1 bit
"""
V3_OLD = """        for (i = 0; i < 8; i = i + 1) begin
            if (a[i] == 1) begin
                lowest_1_bit_pos = i;
                i = 8;  // Exit the loop
            end
        end"""
V3_NEW = """        for (i = 7; i >= 0; i = i - 1) begin
            if (a[i] == 1) begin
                lowest_1_bit_pos = i;
            end
        end"""


def _sub(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"replacement does not apply exactly once: {old[:40]!r}")
    return text.replace(old, new)


def variants() -> dict:
    src = FIXTURE.read_text()
    if hashlib.sha256(src.encode()).hexdigest() != FIXTURE_SHA:
        raise ValueError("fixture differs from the recorded candidate #15")
    v1 = _sub(src, V1_OLD, V1_NEW)
    v2 = _sub(v1, V2_OLD, V2_NEW)
    v3 = _sub(v2, V3_OLD, V3_NEW)
    return {"V0": src, "V1": v1, "V2": v2, "V3": v3}


def run(out: pathlib.Path) -> dict:
    import formal_equivalence as FE
    import formal_gate as FG
    from verilog_pipeline import compile_and_simulate
    out = pathlib.Path(out)
    if out.exists():
        raise SystemExit(f"{out} exists; probes are immutable")
    out.mkdir(parents=True)
    spec = FG.TaskGateSpec.load(PKG / f"{TASK}_gate.json", PKG / f"{TASK}_ref.sv")
    res = {"schema": "loop_limit_probe/v1", "fixture_sha256": FIXTURE_SHA, "checker": spec.checker_version,
           "tools": FE.tool_versions(), "variants": {}}
    for name, code in variants().items():
        d = out / name
        d.mkdir()
        cand = d / "candidate.v"
        cand.write_text(code)
        sim = compile_and_simulate(cand, PKG / f"{TASK}_test.sv", PKG / f"{TASK}_ref.sv", d / "sim.vvp")
        fr = FG.FormalGate(spec).check(cand, d / "formal")
        res["variants"][name] = {
            "sha256": hashlib.sha256(code.encode()).hexdigest(),
            "icarus": {k: sim.get(k) for k in ("compile_ok", "passed", "mismatches", "mismatch_total")},
            "formal": {k: fr.get(k) for k in ("result", "reason")},
            "formal_error": (fr.get("error") or "")[-300:],
            "cells": (fr.get("cell_types") or {}).get("candidate")}
    (out / "probe.json").write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--show", action="store_true", help="print the variants only (no tools)")
    a = ap.parse_args(argv)
    if a.show:
        for k, v in variants().items():
            print(f"===== {k}\n{v}")
        return 0
    r = run(a.out)
    print(json.dumps({k: {"icarus": v["icarus"], "formal": v["formal"]} for k, v in r["variants"].items()}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
