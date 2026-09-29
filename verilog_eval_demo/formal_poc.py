"""Formal-equivalence checker proof of concept: three controls per module, Yosys only.

WHAT THIS IS AND IS NOT
-----------------------
It validates a Yosys miter + built-in SAT equivalence checker on two small,
combinational OpenCores modules (mux4to1, gray2bin) before that checker is trusted
to judge anything else. Each module gets:

  positive_identical  reference vs a byte-identical renamed copy     -> expect EQUIVALENT
  positive_semantic   reference vs a hand-written structural rewrite -> expect EQUIVALENT
  negative            reference vs a one-edit hand-made fixture      -> expect COUNTEREXAMPLE

The expected answer of every control is established independently of Yosys
before the formal run: byte identity for the copy, an exhaustive iverilog
comparison over every input for the rewrite, a hand-derived distinguishing
witness in iverilog for the negative. Every counterexample is replayed through
Icarus Verilog on both designs, and the replay must reproduce the exact gold/gate
output values Yosys reported. The reference files are reference RTL for checker
validation, NOT proven-correct specs. The fixtures are checker tests only: not
LLM-generated bugs, not training data. Plan and gate:
docs/formal_equivalence_preflight.md.

Copied/altered third-party RTL and logs go under the gitignored external_sources/;
only the JSONL records are written under results/.

    python3 verilog_eval_demo/formal_poc.py --runs 2
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
PILOT = ROOT / "external_sources" / "opencores_pilot"
WORK = ROOT / "external_sources" / "formal_poc"          # gitignored
RECORDS = ROOT / "results" / "formal_poc" / "records.jsonl"

SCHEMA = "formal_poc/v2"
SOLVER_TIMEOUT_S = 60
WALL_TIMEOUT_S = 120
EXHAUSTIVE_MAX_INPUT_BITS = 20      # 2**20 simulated vectors; mux4to1 needs 2**19

CONTROLS = {"positive_identical": "EQUIVALENT",
            "positive_semantic": "EQUIVALENT",
            "negative": "COUNTEREXAMPLE"}

# Shipped defaults only -- no chparam on either side. `semantic.source` is a
# complete hand-written module with the reference's interface and parameter but a
# different implementation; it is proven equal to the reference by exhaustive
# iverilog simulation BEFORE the formal run. `negative.edits` are exact-string
# replacements, each required to match exactly once; `witness` is a hand-derived
# input on which reference and fixture must differ, also checked in iverilog
# before the formal run -- so each control's expected answer is measured, not assumed.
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

# Any of these after `proc` means state (flip-flop, latch, memory): out of scope
# for a single combinational SAT query.
STATEFUL_CELL_MARKERS = ("ff", "latch", "$sr", "$mem", "$fsm")

MARK_EQ = "SAT proof finished - no model found: SUCCESS!"
MARK_CEX = "SAT proof finished - model found: FAIL!"
MARK_TIMEOUT = "Interrupted SAT solver: TIMEOUT!"


class Unresolved(Exception):
    """A check that ends in UNKNOWN/TIMEOUT; `reason` is one of the fixed codes."""

    def __init__(self, reason: str, detail: str):
        super().__init__(detail)
        self.reason, self.detail = reason, detail


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel(path: pathlib.Path) -> str:
    """Repo-relative when inside the repo, absolute otherwise."""
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path.resolve())


def yosys_version() -> str:
    return subprocess.run(["yosys", "-V"], capture_output=True, text=True,
                          check=True).stdout.strip()


def iverilog_version() -> str:
    out = subprocess.run(["iverilog", "-V"], capture_output=True, text=True).stdout
    return out.splitlines()[0].strip()


# ---------------------------------------------------------------- fixtures

def build_fixtures(name: str, spec: dict) -> dict:
    """Identical = byte-identical renamed copy; semantic = hand-written rewrite;
    negative = reference + listed edits."""
    ref = spec["reference"]
    out = WORK / "fixtures" / f"{spec['oc_id']}_{name}"
    out.mkdir(parents=True, exist_ok=True)

    positive = out / f"positive_identical_copy_{ref.name}"
    shutil.copyfile(ref, positive)
    if sha256(positive) != sha256(ref):
        raise RuntimeError(f"{positive} is not byte-identical to {ref}")

    semantic = out / f"positive_semantic_rewrite_{ref.name}"
    semantic.write_text(spec["semantic"]["source"])
    if sha256(semantic) == sha256(ref):
        raise RuntimeError(f"{name}: semantic rewrite is byte-identical to reference")

    text = ref.read_text()
    for old, new in spec["negative"]["edits"]:
        if text.count(old) != 1:
            raise RuntimeError(f"{name}: edit anchor {old!r} matched {text.count(old)} times")
        text = text.replace(old, new)
    negative = out / f"negative_fixture_{ref.name}"
    negative.write_text(text)
    if sha256(negative) == sha256(ref):
        raise RuntimeError(f"{name}: negative fixture is identical to reference")
    return {"positive_identical": positive, "positive_semantic": semantic, "negative": negative}


# ---------------------------------------------------------------- tool calls

def run_tool(cmd: list[str], deadline: float, log: pathlib.Path) -> subprocess.CompletedProcess:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise Unresolved("wall_timeout", f"{WALL_TIMEOUT_S}s check budget exhausted before {cmd[0]}")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=remaining)
    except subprocess.TimeoutExpired:
        raise Unresolved("wall_timeout", f"{cmd[0]} exceeded the {WALL_TIMEOUT_S}s check budget")
    log.write_text(f"$ {' '.join(cmd)}\n--- exit {proc.returncode}\n--- stdout\n{proc.stdout}"
                   f"\n--- stderr\n{proc.stderr}")
    return proc


def elaborate(src: pathlib.Path, top: str, outdir: pathlib.Path, tag: str,
              deadline: float) -> tuple[dict, str]:
    """Elaborate one side at shipped defaults; return its module JSON and the script."""
    js = outdir / f"{tag}_elab.json"
    script = (f"read_verilog -sv {src}\nhierarchy -check -top {top}\nproc\nflatten\n"
              f"opt_clean\nwrite_json {js}\n")
    ys = outdir / f"{tag}_elab.ys"
    ys.write_text(script)
    proc = run_tool(["yosys", "-s", str(ys)], deadline, outdir / f"{tag}_elab.log")
    if proc.returncode != 0:
        raise Unresolved("tool_error", f"elaboration of {tag} failed: {proc.stderr.strip()[-400:]}")
    return json.loads(js.read_text())["modules"][top], script


def interface(mod: dict) -> dict:
    return {p: {"direction": v["direction"], "width": len(v["bits"]),
                "offset": v.get("offset", 0), "upto": v.get("upto", 0),
                "signed": v.get("signed", 0)}
            for p, v in sorted(mod["ports"].items())}


def params(mod: dict) -> dict:
    return {k: int(v, 2) for k, v in mod.get("parameter_default_values", {}).items()}


def cell_types(mod: dict) -> list[str]:
    return sorted({c["type"] for c in mod["cells"].values()})


def stateful_cells(mod: dict) -> list[str]:
    return sorted({c["type"] for c in mod["cells"].values()
                   if any(m in c["type"] for m in STATEFUL_CELL_MARKERS)})


def parse_sat_table(stdout: str) -> dict:
    """Signal table printed by `sat -show-inputs -show-outputs`: name -> MSB-first bits."""
    values, in_table = {}, False
    for line in stdout.splitlines():
        if re.match(r"\s*Signal Name\s+Dec\s+Hex\s+Bin", line):
            in_table = True
            continue
        if in_table:
            if re.match(r"\s*-+\s", line):
                continue
            m = re.match(r"\s*\\(\S+)\s+\S+\s+\S+\s+([01xz]+)\s*$", line)
            if not m:
                if values:
                    break
                continue
            values[m.group(1)] = m.group(2)
    return values


# ---------------------------------------------------------------- iverilog replay

def simulate(src: pathlib.Path, top: str, iface: dict, inputs: dict,
             outdir: pathlib.Path, tag: str, deadline: float) -> dict:
    """Drive `inputs` into one design under iverilog; return output name -> bits."""
    decl, conn, show = [], [], []
    for p, v in iface.items():
        rng = f"[{v['width'] - 1}:0] " if v["width"] > 1 else ""
        kind = "reg" if v["direction"] == "input" else "wire"
        decl.append(f"  {kind} {rng}{p};")
        conn.append(f".{p}({p})")
        if v["direction"] == "output":
            show.append(f'    $display("OUT {p}=%b", {p});')
    drive = [f"    {p} = {iface[p]['width']}'b{bits};" for p, bits in inputs.items()]
    tb = outdir / f"{tag}_tb.v"
    tb.write_text("module tb;\n" + "\n".join(decl) + f"\n  {top} dut({', '.join(conn)});\n"
                  "  initial begin\n" + "\n".join(drive) + "\n    #1;\n" + "\n".join(show)
                  + "\n    $finish;\n  end\nendmodule\n")
    sim = outdir / f"{tag}.vvp"
    proc = run_tool(["iverilog", "-g2012", "-o", str(sim), str(tb), str(src)], deadline,
                    outdir / f"{tag}_iverilog.log")
    if proc.returncode != 0:
        raise Unresolved("tool_error", f"iverilog compile of {tag} failed: {proc.stderr.strip()[-400:]}")
    proc = run_tool(["vvp", "-n", str(sim)], deadline, outdir / f"{tag}_vvp.log")
    outs = dict(re.findall(r"^OUT (\S+)=([01xz]+)$", proc.stdout, re.M))
    if proc.returncode != 0 or len(outs) != len(show):
        raise Unresolved("tool_error", f"vvp run of {tag} failed or printed no outputs")
    return outs


def exhaustive_outputs(src: pathlib.Path, top: str, iface: dict, outdir: pathlib.Path,
                       tag: str, deadline: float) -> dict:
    """Drive every 2-valued input vector into one design under iverilog; return the
    vector count and a SHA-256 over the ordered output lines (comparable across designs)."""
    ins = [p for p, v in iface.items() if v["direction"] == "input"]
    outs = [p for p, v in iface.items() if v["direction"] == "output"]
    n_bits = sum(iface[p]["width"] for p in ins)
    if n_bits > EXHAUSTIVE_MAX_INPUT_BITS:
        raise Unresolved("fixture_error", f"{n_bits} input bits exceeds the exhaustive "
                         f"pre-check limit of {EXHAUSTIVE_MAX_INPUT_BITS}")
    decl = []
    for p in ins + outs:
        w = iface[p]["width"]
        kind = "reg" if p in ins else "wire"
        decl.append(f"  {kind} {f'[{w - 1}:0] ' if w > 1 else ''}{p};")
    conn = ", ".join(f".{p}({p})" for p in ins + outs)
    tb = outdir / f"{tag}_tb.v"
    tb.write_text(
        "module tb;\n" + "\n".join(decl) + "\n  integer n;\n"
        f"  {top} dut({conn});\n"
        "  initial begin\n"
        f"    for (n = 0; n < (1 << {n_bits}); n = n + 1) begin\n"
        f"      {{{', '.join(ins)}}} = n[{n_bits - 1}:0];\n"
        f'      #1 $display("V %b", {{{", ".join(outs)}}});\n'
        "    end\n    $finish;\n  end\nendmodule\n")
    sim = outdir / f"{tag}.vvp"
    proc = run_tool(["iverilog", "-g2012", "-o", str(sim), str(tb), str(src)], deadline,
                    outdir / f"{tag}_iverilog.log")
    if proc.returncode != 0:
        raise Unresolved("tool_error", f"iverilog compile of {tag} failed: {proc.stderr.strip()[-400:]}")
    remaining = deadline - time.monotonic()
    try:
        proc = subprocess.run(["vvp", "-n", str(sim)], capture_output=True, text=True,
                              timeout=max(remaining, 0.001))
    except subprocess.TimeoutExpired:
        raise Unresolved("wall_timeout", f"exhaustive simulation of {tag} exceeded the check budget")
    lines = [l for l in proc.stdout.splitlines() if l.startswith("V ")]
    # Full vector dump is large; keep only a summary log.
    (outdir / f"{tag}_vvp.log").write_text(f"exit {proc.returncode}, {len(lines)} vectors\n"
                                           f"stderr:\n{proc.stderr}")
    if proc.returncode != 0 or len(lines) != 1 << n_bits:
        raise Unresolved("tool_error", f"exhaustive simulation of {tag} printed {len(lines)} "
                         f"of {1 << n_bits} vectors")
    return {"input_bits": n_bits, "vectors": len(lines),
            "outputs_sha256": hashlib.sha256("\n".join(lines).encode()).hexdigest()}


# ---------------------------------------------------------------- one check

def run_check(name: str, spec: dict, control: str, candidate: pathlib.Path,
              run: int, ys_ver: str, iv_ver: str) -> dict:
    ref, top = spec["reference"], spec["top"]
    expected = CONTROLS[control]
    check_id = f"{spec['oc_id']}_{name}__{control}__run{run}"
    outdir = WORK / "runs" / f"run{run}" / check_id
    if outdir.exists():
        shutil.rmtree(outdir)
    outdir.mkdir(parents=True)

    kind, description = {
        "positive_identical": ("byte_identical_copy", "none (byte-identical renamed copy)"),
        "positive_semantic": ("semantic_rewrite", spec["semantic"]["description"]),
        "negative": ("one_edit_bug", spec["negative"]["description"]),
    }[control]
    rec = {
        "schema": SCHEMA, "check_id": check_id, "run": run,
        "module": name, "oc_id": spec["oc_id"], "top": top,
        "control": control, "expected": expected,
        "reference": {"path": rel(ref), "sha256": sha256(ref)},
        "candidate": {"path": rel(candidate), "sha256": sha256(candidate),
                      "kind": kind, "description": description},
        "params_expected": spec["params"],
        "tool": {"yosys": ys_ver, "iverilog": iv_ver, "flow": "miter -equiv + sat -prove-asserts"},
        "timeout_s": {"solver": SOLVER_TIMEOUT_S, "wall": WALL_TIMEOUT_S},
        "commands": [], "result": None, "reason": None, "error": None,
        "interface_match": None, "output_bits_compared": None, "cell_types": None,
        "counterexample": None, "replay": None,
        "witness_precheck": None, "exhaustive_precheck": None,
        "log_dir": rel(outdir),
    }
    start = time.monotonic()
    deadline = start + WALL_TIMEOUT_S
    try:
        same_bytes = rec["reference"]["sha256"] == rec["candidate"]["sha256"]
        if control == "positive_identical" and not same_bytes:
            raise Unresolved("fixture_error", "identical-copy fixture is not byte-identical")
        if control != "positive_identical" and same_bytes:
            raise Unresolved("fixture_error", f"{control} fixture is byte-identical to the reference")

        # 1. Elaborate both sides; interface, parameters and scope must pass
        #    before any proof is attempted.
        gold_mod, gold_ys = elaborate(ref, top, outdir, "reference", deadline)
        gate_mod, gate_ys = elaborate(candidate, top, outdir, "candidate", deadline)
        rec["commands"] += [{"cmd": "yosys -s reference_elab.ys", "script": gold_ys},
                            {"cmd": "yosys -s candidate_elab.ys", "script": gate_ys}]
        gold_if, gate_if = interface(gold_mod), interface(gate_mod)
        rec["interface"] = gold_if
        rec["interface_match"] = gold_if == gate_if
        if not rec["interface_match"]:
            raise Unresolved("interface_mismatch", f"reference {gold_if} != candidate {gate_if}")
        rec["params_elaborated"] = {"reference": params(gold_mod), "candidate": params(gate_mod)}
        if not (params(gold_mod) == params(gate_mod) == spec["params"]):
            raise Unresolved("parameter_mismatch", f"params {rec['params_elaborated']} "
                             f"!= shipped {spec['params']}")
        rec["cell_types"] = {"reference": cell_types(gold_mod), "candidate": cell_types(gate_mod)}
        state = stateful_cells(gold_mod) + stateful_cells(gate_mod)
        if state:
            raise Unresolved("scope_violation", f"stateful cells after proc: {state}")

        # 2a. Semantic control only: the rewrite must match the reference on
        #     every input vector in simulation, independently of Yosys.
        if control == "positive_semantic":
            ex_ref = exhaustive_outputs(ref, top, gold_if, outdir, "exhaustive_reference", deadline)
            ex_cand = exhaustive_outputs(candidate, top, gold_if, outdir, "exhaustive_candidate", deadline)
            rec["exhaustive_precheck"] = {"reference": ex_ref, "candidate": ex_cand,
                                          "passed": ex_ref == ex_cand}
            if not rec["exhaustive_precheck"]["passed"]:
                raise Unresolved("fixture_error", "semantic rewrite differs from the reference in "
                                 "exhaustive simulation; it is not a positive control")

        # 2b. Negative control only: the hand-derived witness must already
        #     distinguish the two designs in simulation.
        if control == "negative":
            w, want = spec["negative"]["witness"], spec["negative"]["witness_expect"]
            got = {"reference": simulate(ref, top, gold_if, w, outdir, "witness_reference", deadline),
                   "candidate": simulate(candidate, top, gold_if, w, outdir, "witness_candidate", deadline)}
            rec["witness_precheck"] = {"inputs": w, "expected": want, "observed": got,
                                       "passed": got == want and got["reference"] != got["candidate"]}
            if not rec["witness_precheck"]["passed"]:
                raise Unresolved("fixture_error", f"witness pre-check failed: {got} vs {want}")

        # 3. Miter + SAT. Every output bit of gold is compared with gate.
        miter_json = outdir / "miter.json"
        script = (
            f"read_verilog -sv {ref}\nhierarchy -check -top {top}\nproc\nflatten\nopt_clean\n"
            f"rename {top} gold\ndesign -stash gold\n"
            f"read_verilog -sv {candidate}\nhierarchy -check -top {top}\nproc\nflatten\nopt_clean\n"
            f"rename {top} gate\ndesign -stash gate\n"
            "design -copy-from gold -as gold gold\ndesign -copy-from gate -as gate gate\n"
            "miter -equiv -flatten -make_outputs -make_assert gold gate miter\n"
            f"hierarchy -top miter\nwrite_json {miter_json}\n"
            f"sat -prove-asserts -show-inputs -show-outputs -timeout {SOLVER_TIMEOUT_S} miter\n")
        ys = outdir / "formal.ys"
        ys.write_text(script)
        rec["commands"].append({"cmd": "yosys -s formal.ys", "script": script})
        proc = run_tool(["yosys", "-s", str(ys)], deadline, outdir / "formal.log")
        if proc.returncode != 0:
            raise Unresolved("tool_error", f"yosys formal run exit {proc.returncode}: "
                             f"{proc.stderr.strip()[-400:]}")

        # Vacuity guard: the miter must carry every output bit of both designs.
        miter = json.loads(miter_json.read_text())["modules"]["miter"]["ports"]
        gold_bits = sum(len(v["bits"]) for p, v in miter.items() if p.startswith("gold_"))
        gate_bits = sum(len(v["bits"]) for p, v in miter.items() if p.startswith("gate_"))
        rec["output_bits_compared"] = gold_bits
        if not (gold_bits == gate_bits == spec["output_bits"]
                == sum(v["width"] for v in gold_if.values() if v["direction"] == "output")):
            raise Unresolved("vacuity_guard", f"miter compares {gold_bits}/{gate_bits} bits, "
                             f"expected {spec['output_bits']}")

        marks = [m for m in (MARK_EQ, MARK_CEX, MARK_TIMEOUT) if m in proc.stdout]
        if len(marks) != 1:
            raise Unresolved("tool_error", f"expected exactly one SAT verdict line, found {marks}")
        if marks[0] == MARK_TIMEOUT:
            raise Unresolved("solver_timeout", f"SAT exceeded {SOLVER_TIMEOUT_S}s")
        if marks[0] == MARK_EQ:
            rec["result"] = "EQUIVALENT"
        else:
            table = parse_sat_table(proc.stdout)
            inputs = {k[3:]: v for k, v in table.items() if k.startswith("in_")}
            if set(inputs) != {p for p, v in gold_if.items() if v["direction"] == "input"} \
                    or any(set(v) - {"0", "1"} for v in inputs.values()):
                raise Unresolved("tool_error", f"could not parse a complete 2-valued "
                                 f"counterexample: {table}")
            rec["result"] = "COUNTEREXAMPLE"
            rec["counterexample"] = {
                "inputs": inputs,
                "yosys_gold_outputs": {k[5:]: v for k, v in table.items() if k.startswith("gold_")},
                "yosys_gate_outputs": {k[5:]: v for k, v in table.items() if k.startswith("gate_")},
            }
            # 4. Replay: iverilog must reproduce Yosys's gold and gate output
            #    values exactly, and they must differ.
            got_ref = simulate(ref, top, gold_if, inputs, outdir, "replay_reference", deadline)
            got_cand = simulate(candidate, top, gold_if, inputs, outdir, "replay_candidate", deadline)
            cx = rec["counterexample"]
            rec["replay"] = {
                "simulator": iv_ver,
                "reference_outputs": got_ref, "candidate_outputs": got_cand,
                "outputs_differ": got_ref != got_cand,
                "matches_yosys": got_ref == cx["yosys_gold_outputs"]
                                 and got_cand == cx["yosys_gate_outputs"],
            }
            rec["replay"]["confirmed"] = rec["replay"]["outputs_differ"] and rec["replay"]["matches_yosys"]
    except Unresolved as u:
        rec["result"], rec["reason"], rec["error"] = "UNKNOWN/TIMEOUT", u.reason, u.detail

    rec["elapsed_s"] = round(time.monotonic() - start, 3)
    rec["control_passed"] = (rec["result"] == expected
                             and (control != "negative" or bool(rec["replay"] and rec["replay"]["confirmed"])))
    rec["timestamp"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=int, default=2, help="1 run + N-1 repeats (default 2)")
    args = ap.parse_args()

    ys_ver, iv_ver = yosys_version(), iverilog_version()
    fixtures = {name: build_fixtures(name, spec) for name, spec in MODULES.items()}
    RECORDS.parent.mkdir(parents=True, exist_ok=True)

    records = []
    for run in range(1, args.runs + 1):
        for name, spec in MODULES.items():
            for control in CONTROLS:
                rec = run_check(name, spec, control, fixtures[name][control], run, ys_ver, iv_ver)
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
            and not any(r["result"] == "UNKNOWN/TIMEOUT" for r in records)
            and verdicts_consistent and len(by_run) >= 2)
    print(f"\n{len(records)}/{expected_n} records -> {rel(RECORDS)}")
    print(f"yosys: {ys_ver}")
    print(f"repeat-consistent verdicts: {verdicts_consistent}")
    print(f"GATE: {'PASSED' if gate else 'NOT PASSED'}")
    return 0 if gate else 1


if __name__ == "__main__":
    raise SystemExit(main())
