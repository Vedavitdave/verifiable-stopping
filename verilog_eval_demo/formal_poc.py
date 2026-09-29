"""Formal-equivalence checker proof of concept: three controls per module.

WHAT THIS IS AND IS NOT
-----------------------
A thin runner over the reusable verifier in formal_equivalence.py (Yosys miter +
built-in SAT, Icarus replay; D-48). It validates that verifier on two small,
combinational OpenCores modules (mux4to1, gray2bin) before it is trusted to judge
anything else. Each module gets:

  positive_identical  reference vs a byte-identical renamed copy     -> expect EQUIVALENT
  positive_semantic   reference vs a hand-written structural rewrite -> expect EQUIVALENT
  negative            reference vs a one-edit hand-made fixture      -> expect COUNTEREXAMPLE

The expected answer of every control is established independently of Yosys
before the verifier runs: byte identity for the copy, an exhaustive iverilog
comparison over every input for the rewrite, a hand-derived distinguishing
witness in iverilog for the negative. The verifier itself replays every
counterexample through Icarus Verilog and only returns COUNTEREXAMPLE when the
replay reproduces the exact gold/gate output values Yosys reported. The reference
files are reference RTL for checker validation, NOT proven-correct specs. The
fixtures are checker tests only: not LLM-generated bugs, not training data. Plan
and gate: docs/formal_equivalence_preflight.md.

Copied/altered third-party RTL and logs go under the gitignored external_sources/;
only the JSONL records are written under results/.

    python3 verilog_eval_demo/formal_poc.py --runs 2
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import sys
import time
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import formal_equivalence as FE                            # noqa: E402

ROOT = HERE.parent
PILOT = ROOT / "external_sources" / "opencores_pilot"
WORK = ROOT / "external_sources" / "formal_poc"          # gitignored
RECORDS = ROOT / "results" / "formal_poc" / "records.jsonl"

SCHEMA = "formal_poc/v2"
SOLVER_TIMEOUT_S = FE.DEFAULT_SOLVER_TIMEOUT_S
WALL_TIMEOUT_S = FE.DEFAULT_WALL_TIMEOUT_S

CONTROLS = {"positive_identical": FE.EQUIVALENT,
            "positive_semantic": FE.EQUIVALENT,
            "negative": FE.COUNTEREXAMPLE}

# Shipped defaults only -- no overrides, and the verifier is told to require them
# (expected_parameters). `semantic.source` is a complete hand-written module with
# the reference's interface and parameter but a different implementation; it is
# proven equal to the reference by exhaustive iverilog simulation BEFORE the
# verifier runs. `negative.edits` are exact-string replacements, each required to
# match exactly once; `witness` is a hand-derived input on which reference and
# fixture must differ, also checked in iverilog before the verifier runs -- so
# each control's expected answer is measured, not assumed.
MODULES = {
    "mux4to1": {
        "oc_id": "OC-26",
        "reference": PILOT / "OC-26_mux4to1" / "mux4to1.v",
        "top": "mux4to1",
        "params": {"WID": 4},
        "output_bits": 4,
        "semantic": {
            "description": ("always/case with non-blocking assignments replaced by continuous "
                            "assignments: two s[0]-selected 2:1 muxes (lo = i0/i1, hi = i2/i3), "
                            "an s[1]-selected 2:1 mux between them, and the enable applied as a "
                            "bitwise AND mask {WID{e}} instead of an if/else zeroing branch"),
            "source": """\
// Semantic-rewrite positive control for OC-26 mux4to1 -- checker fixture only.
module mux4to1(e, s, i0, i1, i2, i3, z);
parameter WID=4;
input e;
input [1:0] s;
input [WID:1] i0, i1, i2, i3;
output [WID:1] z;

wire [WID:1] lo = s[0] ? i1 : i0;
wire [WID:1] hi = s[0] ? i3 : i2;
assign z = {WID{e}} & (s[1] ? hi : lo);
endmodule
""",
        },
        "negative": {
            "description": "s=01 and s=10 paths swapped (i1 <-> i2)",
            "edits": [("2'b01:\tz <= i1;", "2'b01:\tz <= i2;"),
                      ("2'b10:\tz <= i2;", "2'b10:\tz <= i1;")],
            "witness": {"e": "1", "s": "01", "i0": "0000", "i1": "0001",
                        "i2": "0010", "i3": "0000"},
            "witness_expect": {"reference": {"z": "0001"}, "candidate": {"z": "0010"}},
        },
    },
    "gray2bin": {
        "oc_id": "OC-22",
        "reference": PILOT / "OC-22_gray2bin" / "gray2bin.v",
        "top": "gray2bin",
        "params": {"lpm_size": 4},
        "output_bits": 4,
        "semantic": {
            "description": ("per-bit reduction XOR of the shifted input (bin[i] = ^(gray>>i), "
                            "procedural for-loop) replaced by the MSB-first recurrence "
                            "bin[MSB] = gray[MSB], bin[k] = bin[k+1] ^ gray[k], built as a "
                            "generate chain of 2-input XORs on continuous assignments"),
            "source": """\
// Semantic-rewrite positive control for OC-22 gray2bin -- checker fixture only.
module gray2bin (bin, gray);
parameter lpm_size = 4;
output [lpm_size-1:0] bin;
input [lpm_size-1:0] gray;

assign bin[lpm_size-1] = gray[lpm_size-1];
genvar k;
generate
    for (k = 0; k < lpm_size-1; k = k + 1) begin : chain
        assign bin[k] = bin[k+1] ^ gray[k];
    end
endgenerate
endmodule
""",
        },
        "negative": {
            "description": "reduction XOR replaced by reduction OR: bin[i] = |(gray>>i)",
            "edits": [("bin[i] = ^(gray>>i);", "bin[i] = |(gray>>i);")],
            "witness": {"gray": "0011"},
            "witness_expect": {"reference": {"bin": "0010"}, "candidate": {"bin": "0011"}},
        },
    },
}


def rel(path) -> str:
    """Repo-relative when inside the repo, absolute otherwise."""
    path = pathlib.Path(path).resolve()
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


# ---------------------------------------------------------------- fixtures

def build_fixtures(name: str, spec: dict) -> dict:
    """Identical = byte-identical renamed copy; semantic = hand-written rewrite;
    negative = reference + listed edits."""
    ref = spec["reference"]
    out = WORK / "fixtures" / f"{spec['oc_id']}_{name}"
    out.mkdir(parents=True, exist_ok=True)

    positive = out / f"positive_identical_copy_{ref.name}"
    shutil.copyfile(ref, positive)
    if FE.sha256(positive) != FE.sha256(ref):
        raise RuntimeError(f"{positive} is not byte-identical to {ref}")

    semantic = out / f"positive_semantic_rewrite_{ref.name}"
    semantic.write_text(spec["semantic"]["source"])
    if FE.sha256(semantic) == FE.sha256(ref):
        raise RuntimeError(f"{name}: semantic rewrite is byte-identical to reference")

    text = ref.read_text()
    for old, new in spec["negative"]["edits"]:
        if text.count(old) != 1:
            raise RuntimeError(f"{name}: edit anchor {old!r} matched {text.count(old)} times")
        text = text.replace(old, new)
    negative = out / f"negative_fixture_{ref.name}"
    negative.write_text(text)
    if FE.sha256(negative) == FE.sha256(ref):
        raise RuntimeError(f"{name}: negative fixture is identical to reference")
    return {"positive_identical": positive, "positive_semantic": semantic, "negative": negative}


# ---------------------------------------------------------------- pre-checks

def precheck(name: str, spec: dict, control: str, candidate: pathlib.Path,
             outdir: pathlib.Path) -> tuple[dict | None, dict | None]:
    """Establish the control's expected answer without Yosys's verdict.

    Returns (witness_precheck, exhaustive_precheck); raises FE.Unresolved
    ("fixture_error") if the fixture is not what the control claims it is.
    Has its own wall-clock budget, separate from the verifier's.
    """
    ref, top = spec["reference"], spec["top"]
    same_bytes = FE.sha256(ref) == FE.sha256(candidate)
    if control == "positive_identical":
        if not same_bytes:
            raise FE.Unresolved("fixture_error", "identical-copy fixture is not byte-identical")
        return None, None
    if same_bytes:
        raise FE.Unresolved("fixture_error", f"{control} fixture is byte-identical to the reference")

    deadline = time.monotonic() + WALL_TIMEOUT_S
    iface = FE.elaborate(ref, top, None, outdir, "precheck_reference", deadline).interface
    if control == "positive_semantic":
        ex_ref = FE.exhaustive_output_digest(ref, top, iface, outdir, "exhaustive_reference", deadline)
        ex_cand = FE.exhaustive_output_digest(candidate, top, iface, outdir, "exhaustive_candidate", deadline)
        ex = {"reference": ex_ref, "candidate": ex_cand, "passed": ex_ref == ex_cand}
        if not ex["passed"]:
            raise FE.Unresolved("fixture_error", "semantic rewrite differs from the reference in "
                                "exhaustive simulation; it is not a positive control")
        return None, ex

    w, want = spec["negative"]["witness"], spec["negative"]["witness_expect"]
    got = {"reference": FE.simulate(ref, top, iface, w, outdir, "witness_reference", deadline),
           "candidate": FE.simulate(candidate, top, iface, w, outdir, "witness_candidate", deadline)}
    wp = {"inputs": w, "expected": want, "observed": got,
          "passed": got == want and got["reference"] != got["candidate"]}
    if not wp["passed"]:
        raise FE.Unresolved("fixture_error", f"witness pre-check failed: {got} vs {want}")
    return wp, None


# ---------------------------------------------------------------- one check

def run_check(name: str, spec: dict, control: str, candidate: pathlib.Path, run: int) -> dict:
    ref, top = spec["reference"], spec["top"]
    expected = CONTROLS[control]
    check_id = f"{spec['oc_id']}_{name}__{control}__run{run}"
    outdir = WORK / "runs" / f"run{run}" / check_id
    if outdir.exists():
        shutil.rmtree(outdir)
    pre_dir = outdir / "precheck"
    pre_dir.mkdir(parents=True)

    kind, description = {
        "positive_identical": ("byte_identical_copy", "none (byte-identical renamed copy)"),
        "positive_semantic": ("semantic_rewrite", spec["semantic"]["description"]),
        "negative": ("one_edit_bug", spec["negative"]["description"]),
    }[control]
    start = time.monotonic()
    witness = exhaustive = None
    try:
        witness, exhaustive = precheck(name, spec, control, candidate, pre_dir)
        v = FE.check_equivalence(ref, candidate, top, None, outdir / "verify",
                                 SOLVER_TIMEOUT_S, WALL_TIMEOUT_S,
                                 expected_parameters=spec["params"])
    except FE.Unresolved as u:        # pre-check failure: the verifier never ran
        v = None
        verdict = {"result": FE.UNKNOWN, "reason": u.reason, "error": u.detail}
    else:
        verdict = {"result": v.result, "reason": v.reason, "error": v.error}

    tool = {"yosys": None, "iverilog": None, "flow": FE.FLOW}
    try:
        tool.update(FE.tool_versions())
    except OSError:
        pass
    rec = {
        "schema": SCHEMA, "check_id": check_id, "run": run,
        "module": name, "oc_id": spec["oc_id"], "top": top,
        "control": control, "expected": expected,
        "reference": {"path": rel(ref), "sha256": FE.sha256(ref)},
        "candidate": {"path": rel(candidate), "sha256": FE.sha256(candidate),
                      "kind": kind, "description": description},
        "params_expected": spec["params"],
        "tool": v.tool if v else tool,
        "timeout_s": {"solver": SOLVER_TIMEOUT_S, "wall": WALL_TIMEOUT_S},
        "commands": v.commands if v else [],
        **verdict,
        "interface_match": v.interface_match if v else None,
        "output_bits_compared": v.output_bits_compared if v else None,
        "cell_types": v.cell_types if v else None,
        "counterexample": v.counterexample if v else None,
        "replay": v.replay if v else None,
        "witness_precheck": witness,
        "exhaustive_precheck": exhaustive,
        "log_dir": rel(outdir),
        "interface": v.interface if v else None,
        "params_elaborated": v.params_elaborated if v else None,
        "elapsed_s": round(time.monotonic() - start, 3),
    }
    # The verifier returns COUNTEREXAMPLE only after a confirmed replay; the
    # replay check here is belt-and-braces.
    rec["control_passed"] = (rec["result"] == expected
                             and (control != "negative"
                                  or bool(v and v.is_confirmed_counterexample)))
    rec["timestamp"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=int, default=2, help="1 run + N-1 repeats (default 2)")
    args = ap.parse_args()

    ys_ver = FE.tool_versions()["yosys"]
    fixtures = {name: build_fixtures(name, spec) for name, spec in MODULES.items()}
    RECORDS.parent.mkdir(parents=True, exist_ok=True)

    records = []
    for run in range(1, args.runs + 1):
        for name, spec in MODULES.items():
            for control in CONTROLS:
                rec = run_check(name, spec, control, fixtures[name][control], run)
                records.append(rec)
                print(f"run{run} {name:9s} {control:18s} expected={rec['expected']:14s} "
                      f"result={rec['result']:15s} passed={rec['control_passed']} "
                      f"{rec['elapsed_s']:.2f}s" + (f" reason={rec['reason']}" if rec["reason"] else ""))
    RECORDS.write_text("".join(json.dumps(r) + "\n" for r in records))

    # Gate: every control passes (negatives replay-confirmed), no unresolved
    # outcome, at least one repeat, and every run gives the same VERDICT per
    # (module, control). Counterexample values are not compared across runs.
    by_run = {}
    for r in records:
        by_run.setdefault(r["run"], {})[(r["module"], r["control"])] = r["result"]
    expected_n = args.runs * len(MODULES) * len(CONTROLS)
    verdicts_consistent = all(v == by_run[1] for v in by_run.values())
    gate = (len(records) == expected_n
            and all(r["control_passed"] for r in records)
            and not any(r["result"] == FE.UNKNOWN for r in records)
            and verdicts_consistent and len(by_run) >= 2)
    print(f"\n{len(records)}/{expected_n} records -> {rel(RECORDS)}")
    print(f"yosys: {ys_ver}")
    print(f"repeat-consistent verdicts: {verdicts_consistent}")
    print(f"GATE: {'PASSED' if gate else 'NOT PASSED'}")
    return 0 if gate else 1


if __name__ == "__main__":
    raise SystemExit(main())
