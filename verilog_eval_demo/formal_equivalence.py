"""Reusable combinational formal-equivalence verifier: Yosys miter + SAT, Icarus replay.

One implementation, called by every consumer (the formal PoC runner today, the
mutation pipeline later) so the judging logic is never copied. Tool choice and
version: D-48. Validated by the three-control gate in formal_poc.py
(docs/formal_equivalence_preflight.md).

    from formal_equivalence import check_equivalence, EQUIVALENT
    r = check_equivalence(ref_v, cand_v, "mux4to1", None, out_dir)
    r.result          # "EQUIVALENT" | "COUNTEREXAMPLE" | "UNKNOWN/TIMEOUT"
    r.is_equivalent   # True only for a completed EQUIVALENT proof

PIPELINE (fail-closed at every step; any failure -> UNKNOWN/TIMEOUT + reason)
------------------------------------------------------------------------------
  1. elaborate each side alone      read_verilog; chparam -set (overrides, both
                                    sides); hierarchy -check; proc; flatten
  2. scope guards                   interface identical (name, direction, width,
                                    offset, upto, signed); parameters identical,
                                    equal to every override, and to
                                    expected_parameters if given; no stateful cell
                                    (ff/latch/sr/mem/fsm); at least one output bit
  3. proof                          miter -equiv -make_outputs -make_assert, then
                                    sat -prove-asserts -timeout N (built-in SAT)
  4. vacuity guard                  the miter carries every output bit, both sides
  5. verdict                        exactly one SAT verdict line, and exit code 0
  6. counterexample replay          iverilog drives the counterexample into both
                                    designs and must reproduce Yosys's exact gold
                                    and gate outputs, which must differ. If it does
                                    not, the verdict is UNKNOWN/TIMEOUT
                                    (replay_mismatch), never COUNTEREXAMPLE.

CHECKER VERSIONS
  formal_equivalence/v1   the pipeline above; the default, byte-identical to before D-94.
  formal_equivalence/v2   opt-in (check_equivalence(..., checker=CHECKER_V2, replay_timeout_s=N)):
                          v1 plus
    2a. structural check  each side is read, `proc`essed and run through Yosys `check`
                          (after proc, and again after flatten). A reported multiple /
                          conflicting driver or logic loop ends the check as
                          UNKNOWN/TIMEOUT with reason `unsupported_structure`, BEFORE the
                          proof: Yosys and Icarus can give such a netlist different meanings
                          (pilot-a2-r1: Yosys tied an output to 0 while Icarus simulated X),
                          so no proof on it is trusted. This is unsupported structure, not a
                          proven functional error. The check reports what Yosys `check`
                          reports; it is not claimed to find every such structure.
    6a. replay budget     each counterexample replay (compile + run) gets its own deadline,
                          min(overall deadline, now + replay_timeout_s); running out of it
                          ends the check as UNKNOWN/TIMEOUT with reason `replay_timeout`
                          (running out of the overall budget stays `wall_timeout`).

  formal_equivalence/v3   opt-in (checker=CHECKER_V3; D-97): v2 with every Yosys elaboration run as
                          `proc -norom` instead of `proc`. Plain `proc` includes proc_rom, which turns a
                          fully defined constant `case` table of >= 8 entries into a ROM
                          ($meminit/$memrd_v2); the scope guard (correctly, for real memories) treats
                          $mem* cells as state, so such a purely combinational table was refused as
                          a scope_violation. With -norom the table stays a decision tree (muxes).
                          Everything else is unchanged: flip-flops, latches, real memories (arrays
                          that are written, or initialised) and unsupported structure are still
                          refused, and replay still confirms every counterexample.

SCOPE: combinational modules, 2-valued semantics (no X/Z), all inputs free and
unconstrained, every output bit compared, a single SAT query. Sequential designs
are rejected (scope_violation), not approximated.

A result of UNKNOWN/TIMEOUT is never equivalent and never a counterexample:
consumers must keep it as its own outcome (learned_stopping_evaluation_protocol.md
§1.4) and must not fold it into pass or fail.
"""
from __future__ import annotations

import functools
import hashlib
import json
import pathlib
import re
import subprocess
import time
from dataclasses import asdict, dataclass, field
from typing import NamedTuple

EQUIVALENT = "EQUIVALENT"
COUNTEREXAMPLE = "COUNTEREXAMPLE"
UNKNOWN = "UNKNOWN/TIMEOUT"
RESULTS = (EQUIVALENT, COUNTEREXAMPLE, UNKNOWN)

# Every reason an UNKNOWN/TIMEOUT can carry. `fixture_error` is raised by callers'
# own pre-checks (e.g. formal_poc.py), never by check_equivalence itself.
REASON_CODES = frozenset({
    "solver_timeout", "wall_timeout", "tool_error", "interface_mismatch",
    "parameter_mismatch", "scope_violation", "vacuity_guard", "replay_mismatch",
    "fixture_error",
    "replay_timeout", "unsupported_structure",          # formal_equivalence/v2 only
})

CHECKER_V1 = "formal_equivalence/v1"
CHECKER_V2 = "formal_equivalence/v2"
CHECKER_V3 = "formal_equivalence/v3"        # D-97: v2 + `proc -norom`
CHECKER_VERSIONS = (CHECKER_V1, CHECKER_V2, CHECKER_V3)
STRUCTURAL_CHECKERS = (CHECKER_V2, CHECKER_V3)


def proc_command(checker: str) -> str:
    """The Yosys proc invocation a checker version uses (v1/v2: plain `proc`, unchanged)."""
    return "proc -norom" if checker == CHECKER_V3 else "proc"
DEFAULT_REPLAY_TIMEOUT_S = 10.0         # v2; the Mac replay probe (D-94) timed out at 10 s
STRUCTURE_PLACEMENTS = ("after_proc", "after_flatten")
# Yosys `check` warning texts (matched case-insensitively) -> finding kind.
STRUCTURE_PATTERNS = (
    ("multiple_drivers", re.compile(r"multiple conflicting drivers|drivers conflicting|conflicting driver", re.I)),
    ("logic_loop", re.compile(r"logic loop", re.I)),
    ("undriven", re.compile(r"used but has no driver|has no driver", re.I)),
)
DECISIVE_STRUCTURE = ("multiple_drivers", "logic_loop")

DEFAULT_SOLVER_TIMEOUT_S = 60
DEFAULT_WALL_TIMEOUT_S = 120
EXHAUSTIVE_MAX_INPUT_BITS = 20
FLOW = "miter -equiv + sat -prove-asserts"

# Any of these after `proc` means state (flip-flop, latch, memory): out of scope
# for a single combinational SAT query.
STATEFUL_CELL_MARKERS = ("ff", "latch", "$sr", "$mem", "$fsm")

MARK_EQ = "SAT proof finished - no model found: SUCCESS!"
MARK_CEX = "SAT proof finished - model found: FAIL!"
MARK_TIMEOUT = "Interrupted SAT solver: TIMEOUT!"


class Unresolved(Exception):
    """Ends a check as UNKNOWN/TIMEOUT; `reason` must be one of REASON_CODES."""

    def __init__(self, reason: str, detail: str):
        if reason not in REASON_CODES:
            raise ValueError(f"unknown reason code {reason!r}")
        super().__init__(detail)
        self.reason, self.detail = reason, detail


@dataclass
class EquivalenceResult:
    """Everything one check established. `to_dict()` is JSON-serialisable."""
    result: str
    reason: str | None
    error: str | None
    top: str
    reference: dict
    candidate: dict
    parameter_overrides: dict
    expected_parameters: dict | None
    tool: dict
    timeout_s: dict
    output_dir: str
    commands: list = field(default_factory=list)
    interface: dict | None = None
    candidate_interface: dict | None = None
    interface_match: bool | None = None
    params_elaborated: dict | None = None
    cell_types: dict | None = None
    output_bits_compared: int | None = None
    counterexample: dict | None = None
    replay: dict | None = None
    elapsed_s: float = 0.0
    checker: str | None = None           # formal_equivalence/v2 only (absent from v1 dicts)
    structure: dict | None = None        # formal_equivalence/v2 only

    @property
    def is_equivalent(self) -> bool:
        """True only for a completed proof; UNKNOWN/TIMEOUT is never equivalent."""
        return self.result == EQUIVALENT

    @property
    def is_confirmed_counterexample(self) -> bool:
        return (self.result == COUNTEREXAMPLE and self.replay is not None
                and self.replay.get("confirmed") is True)

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("checker", "structure"):      # v1 results keep exactly their old keys
            if d[k] is None:
                del d[k]
        return d


class Elaboration(NamedTuple):
    module: dict            # the top module from Yosys write_json
    script: str
    interface: dict
    parameters: dict
    cell_types: list


# ---------------------------------------------------------------- small helpers

def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


@functools.lru_cache(maxsize=None)
def _version(cmd: tuple) -> str:
    proc = subprocess.run(list(cmd), capture_output=True, text=True)
    lines = (proc.stdout or proc.stderr).strip().splitlines()
    if not lines:
        raise OSError(f"`{' '.join(cmd)}` printed nothing")
    return lines[0].strip()


def tool_versions() -> dict:
    """Verbatim first line of `yosys -V` and `iverilog -V`. Raises OSError if missing."""
    return {"yosys": _version(("yosys", "-V")), "iverilog": _version(("iverilog", "-V"))}


def interface(mod: dict) -> dict:
    return {p: {"direction": v["direction"], "width": len(v["bits"]),
                "offset": v.get("offset", 0), "upto": v.get("upto", 0),
                "signed": v.get("signed", 0)}
            for p, v in sorted(mod["ports"].items())}


def parameters(mod: dict) -> dict:
    """Elaborated parameter values; Yosys prints integers as binary strings."""
    out = {}
    for k, v in mod.get("parameter_default_values", {}).items():
        out[k] = int(v, 2) if isinstance(v, str) and v and set(v) <= {"0", "1"} else v
    return out


def cell_types(mod: dict) -> list[str]:
    return sorted({c["type"] for c in mod["cells"].values()})


def stateful_cells(mod: dict) -> list[str]:
    return [t for t in cell_types(mod) if any(m in t for m in STATEFUL_CELL_MARKERS)]


def output_bits(iface: dict) -> int:
    return sum(v["width"] for v in iface.values() if v["direction"] == "output")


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


def classify_sat_log(stdout: str) -> str:
    """EQUIVALENT or COUNTEREXAMPLE from exactly one verdict line; otherwise Unresolved."""
    marks = [m for m in (MARK_EQ, MARK_CEX, MARK_TIMEOUT) if m in stdout]
    if len(marks) != 1:
        raise Unresolved("tool_error", f"expected exactly one SAT verdict line, found {marks}")
    if marks[0] == MARK_TIMEOUT:
        raise Unresolved("solver_timeout", "SAT solver timed out")
    return EQUIVALENT if marks[0] == MARK_EQ else COUNTEREXAMPLE


# ---------------------------------------------------------------- tool calls

def run_tool(cmd: list[str], deadline: float, log: pathlib.Path,
             timeout_reason: str = "wall_timeout") -> subprocess.CompletedProcess:
    """Run one tool inside the caller's wall-clock deadline; the full transcript goes to `log`.
    `timeout_reason` other than the default (v2 replay budget) also writes a log on timeout."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise Unresolved(timeout_reason, f"wall-clock budget exhausted before {cmd[0]}")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=remaining)
    except subprocess.TimeoutExpired as e:
        if timeout_reason != "wall_timeout":
            out = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            log.write_text(f"$ {' '.join(cmd)}\n--- TIMEOUT after {remaining:.3f} s ({timeout_reason})"
                           f"\n--- stdout (partial)\n{out[-2000:]}\n")
        if timeout_reason == "replay_timeout":
            raise Unresolved(timeout_reason, f"{cmd[0]} exceeded the replay budget")
        raise Unresolved(timeout_reason, f"{cmd[0]} exceeded the wall-clock budget")
    except OSError as e:
        raise Unresolved("tool_error", f"could not run {cmd[0]}: {e}")
    log.write_text(f"$ {' '.join(cmd)}\n--- exit {proc.returncode}\n--- stdout\n{proc.stdout}"
                   f"\n--- stderr\n{proc.stderr}")
    return proc


def _chparam_lines(top: str, overrides: dict) -> str:
    return "".join(f"chparam -set {k} {v} {top}\n" for k, v in sorted(overrides.items()))


def elaborate(src: pathlib.Path, top: str, overrides: dict | None, outdir: pathlib.Path,
              tag: str, deadline: float, proc_cmd: str = "proc") -> Elaboration:
    """Elaborate one design alone (overrides applied) and describe it."""
    overrides = overrides or {}
    js = outdir / f"{tag}_elab.json"
    script = (f"read_verilog -sv {src}\n{_chparam_lines(top, overrides)}"
              f"hierarchy -check -top {top}\n{proc_cmd}\nflatten\nopt_clean\nwrite_json {js}\n")
    ys = outdir / f"{tag}_elab.ys"
    ys.write_text(script)
    proc = run_tool(["yosys", "-s", str(ys)], deadline, outdir / f"{tag}_elab.log")
    if proc.returncode != 0:
        raise Unresolved("tool_error", f"elaboration of {tag} failed: {proc.stderr.strip()[-400:]}")
    mod = json.loads(js.read_text())["modules"][top]
    return Elaboration(mod, script, interface(mod), parameters(mod), cell_types(mod))


def _tb_declarations(iface: dict, top: str, overrides: dict | None) -> tuple[list, str]:
    decl = []
    for p, v in iface.items():
        rng = f"[{v['width'] - 1}:0] " if v["width"] > 1 else ""
        decl.append(f"  {'reg' if v['direction'] == 'input' else 'wire'} {rng}{p};")
    params = ""
    if overrides:
        params = " #(" + ", ".join(f".{k}({v})" for k, v in sorted(overrides.items())) + ")"
    inst = f"  {top}{params} dut({', '.join(f'.{p}({p})' for p in iface)});"
    return decl, inst


def simulate(src: pathlib.Path, top: str, iface: dict, inputs: dict, outdir: pathlib.Path,
             tag: str, deadline: float, overrides: dict | None = None,
             timeout_reason: str = "wall_timeout") -> dict:
    """Drive one input vector into one design under iverilog; return output name -> bits."""
    decl, inst = _tb_declarations(iface, top, overrides)
    show = [f'    $display("OUT {p}=%b", {p});' for p, v in iface.items()
            if v["direction"] == "output"]
    drive = [f"    {p} = {iface[p]['width']}'b{bits};" for p, bits in inputs.items()]
    tb = outdir / f"{tag}_tb.v"
    tb.write_text("module tb;\n" + "\n".join(decl) + f"\n{inst}\n  initial begin\n"
                  + "\n".join(drive) + "\n    #1;\n" + "\n".join(show)
                  + "\n    $finish;\n  end\nendmodule\n")
    sim = outdir / f"{tag}.vvp"
    proc = run_tool(["iverilog", "-g2012", "-o", str(sim), str(tb), str(src)], deadline,
                    outdir / f"{tag}_iverilog.log", timeout_reason)
    if proc.returncode != 0:
        raise Unresolved("tool_error", f"iverilog compile of {tag} failed: {proc.stderr.strip()[-400:]}")
    proc = run_tool(["vvp", "-n", str(sim)], deadline, outdir / f"{tag}_vvp.log", timeout_reason)
    outs = dict(re.findall(r"^OUT (\S+)=([01xz]+)$", proc.stdout, re.M))
    if proc.returncode != 0 or len(outs) != len(show):
        raise Unresolved("tool_error", f"vvp run of {tag} failed or printed no outputs")
    return outs


def exhaustive_output_digest(src: pathlib.Path, top: str, iface: dict, outdir: pathlib.Path,
                             tag: str, deadline: float, overrides: dict | None = None,
                             max_input_bits: int = EXHAUSTIVE_MAX_INPUT_BITS) -> dict:
    """Drive every 2-valued input vector into one design under iverilog; return the
    vector count and a SHA-256 over the ordered output lines (comparable across designs)."""
    ins = [p for p, v in iface.items() if v["direction"] == "input"]
    outs = [p for p, v in iface.items() if v["direction"] == "output"]
    n_bits = sum(iface[p]["width"] for p in ins)
    if n_bits > max_input_bits:
        raise Unresolved("fixture_error", f"{n_bits} input bits exceeds the exhaustive "
                         f"limit of {max_input_bits}")
    decl, inst = _tb_declarations(iface, top, overrides)
    tb = outdir / f"{tag}_tb.v"
    tb.write_text(
        "module tb;\n" + "\n".join(decl) + f"\n  integer n;\n{inst}\n"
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
        raise Unresolved("wall_timeout", f"exhaustive simulation of {tag} exceeded the budget")
    lines = [l for l in proc.stdout.splitlines() if l.startswith("V ")]
    # Full vector dump is large; keep only a summary log.
    (outdir / f"{tag}_vvp.log").write_text(f"exit {proc.returncode}, {len(lines)} vectors\n"
                                           f"stderr:\n{proc.stderr}")
    if proc.returncode != 0 or len(lines) != 1 << n_bits:
        raise Unresolved("tool_error", f"exhaustive simulation of {tag} printed {len(lines)} "
                         f"of {1 << n_bits} vectors")
    return {"input_bits": n_bits, "vectors": len(lines),
            "outputs_sha256": hashlib.sha256("\n".join(lines).encode()).hexdigest()}


def parse_structure_log(stdout: str) -> dict:
    """Findings of Yosys `check`, per placement, from a log whose sections are introduced by
    `STRUCTURE_PLACEMENT <name>` lines (written by the script's `log` commands)."""
    out = {p: dict({k: [] for k, _ in STRUCTURE_PATTERNS}, other_warnings=[], problems_reported=None,
                   reached=False)
           for p in STRUCTURE_PLACEMENTS}
    cur = None
    for line in stdout.splitlines():
        m = re.match(r"\s*STRUCTURE_PLACEMENT (\S+)\s*$", line)
        if m:
            cur = m.group(1) if m.group(1) in out else None
            if cur:
                out[cur]["reached"] = True
            continue
        if cur is None:
            continue
        m = re.search(r"Found and reported (\d+) problems?", line)
        if m:
            out[cur]["problems_reported"] = int(m.group(1))
            continue
        if "Warning:" not in line:
            continue
        text = line.split("Warning:", 1)[1].strip()
        for kind, pat in STRUCTURE_PATTERNS:
            if pat.search(text):
                out[cur][kind].append(text[:300])
                break
        else:
            out[cur]["other_warnings"].append(text[:300])
    return out


def structural_check(src: pathlib.Path, top: str, overrides: dict | None, outdir: pathlib.Path,
                     tag: str, deadline: float, proc_cmd: str = "proc") -> dict:
    """formal_equivalence/v2 and v3: Yosys `check` after proc (v3: `proc -norom`) and again
    after flatten (before any optimisation, which can silently remove conflicting drivers). Returns the parsed findings;
    `decisive` lists the kinds that make a proof on this netlist untrusted."""
    script = (f"read_verilog -sv {src}\n{_chparam_lines(top, overrides or {})}"
              f"hierarchy -check -top {top}\n{proc_cmd}\n"
              "log STRUCTURE_PLACEMENT after_proc\ncheck\n"
              "flatten\nlog STRUCTURE_PLACEMENT after_flatten\ncheck\n")
    ys = outdir / f"{tag}_structure.ys"
    ys.write_text(script)
    proc = run_tool(["yosys", "-s", str(ys)], deadline, outdir / f"{tag}_structure.log")
    if proc.returncode != 0:
        raise Unresolved("tool_error", f"structural check of {tag} failed: {proc.stderr.strip()[-400:]}")
    found = parse_structure_log(proc.stdout)
    if not all(found[p]["reached"] for p in STRUCTURE_PLACEMENTS):
        raise Unresolved("tool_error", f"structural check of {tag}: the script did not reach every `check`")
    decisive = sorted({k for p in STRUCTURE_PLACEMENTS for k in DECISIVE_STRUCTURE if found[p][k]})
    return {"placements": found, "decisive": decisive, "script": script}


# ---------------------------------------------------------------- the verifier

def _validate_overrides(overrides: dict | None) -> dict:
    overrides = dict(overrides or {})
    for k, v in overrides.items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", str(k)) or isinstance(v, bool) \
                or not isinstance(v, int):
            raise ValueError(f"parameter override {k!r}={v!r}: need identifier -> int")
    return overrides


def check_equivalence(reference_path, candidate_path, top_module: str,
                      parameter_overrides: dict | None, output_dir,
                      solver_timeout_s: int = DEFAULT_SOLVER_TIMEOUT_S,
                      wall_timeout_s: float = DEFAULT_WALL_TIMEOUT_S, *,
                      expected_parameters: dict | None = None,
                      checker: str = CHECKER_V1,
                      replay_timeout_s: float | None = None) -> EquivalenceResult:
    """Prove `candidate` equivalent to `reference` (both combinational, top `top_module`).

    parameter_overrides  applied identically to both sides (Yosys chparam, and the
                         replay testbench); None/{} means shipped defaults.
    output_dir           must not exist or be empty; scripts, logs and JSON go here.
    expected_parameters  if given, the elaborated parameters of BOTH sides must equal
                         it exactly (e.g. to pin shipped defaults); else parameter_mismatch.
    wall_timeout_s       covers elaboration, proof and replay together.
    checker              CHECKER_V1 (default, unchanged), CHECKER_V2 (structural check and
                         a separate replay budget) or CHECKER_V3 (v2 with `proc -norom`; see
                         the module docstring).
    replay_timeout_s     CHECKER_V2/V3 only: the budget of each replay, inside wall_timeout_s.

    Never raises for a verification outcome: tool failures, timeouts and scope
    violations come back as UNKNOWN/TIMEOUT with a reason. Raises ValueError only
    for caller mistakes (bad overrides, non-empty output_dir).
    """
    overrides = _validate_overrides(parameter_overrides)
    if checker not in CHECKER_VERSIONS:
        raise ValueError(f"unknown checker {checker!r}")
    v2 = checker in STRUCTURAL_CHECKERS          # v2 and v3: structural check + replay budget
    pc = proc_command(checker)
    # v1/v2 call elaborate/structural_check exactly as before D-97; only v3 passes proc_cmd.
    pkw = {} if pc == "proc" else {"proc_cmd": pc}
    if v2:
        replay_timeout_s = DEFAULT_REPLAY_TIMEOUT_S if replay_timeout_s is None else replay_timeout_s
        if not 0 < replay_timeout_s <= wall_timeout_s:
            raise ValueError(f"replay_timeout_s must be in (0, wall_timeout_s]: {replay_timeout_s}")
    elif replay_timeout_s is not None:
        raise ValueError("replay_timeout_s needs checker formal_equivalence/v2 or v3")
    ref, cand = pathlib.Path(reference_path).resolve(), pathlib.Path(candidate_path).resolve()
    outdir = pathlib.Path(output_dir).resolve()
    if outdir.exists() and any(outdir.iterdir()):
        raise ValueError(f"output_dir {outdir} is not empty; stale artifacts could be misread")
    outdir.mkdir(parents=True, exist_ok=True)

    start = time.monotonic()
    deadline = start + wall_timeout_s
    r = EquivalenceResult(
        result=UNKNOWN, reason=None, error=None, top=top_module,
        reference={"path": str(ref), "sha256": None},
        candidate={"path": str(cand), "sha256": None},
        parameter_overrides=overrides, expected_parameters=expected_parameters,
        tool={"yosys": None, "iverilog": None, "flow": FLOW},
        timeout_s={"solver": solver_timeout_s, "wall": wall_timeout_s},
        output_dir=str(outdir))
    if v2:
        r.checker = checker
        r.timeout_s["replay"] = replay_timeout_s
    try:
        try:
            r.tool.update(tool_versions())
            r.reference["sha256"], r.candidate["sha256"] = sha256(ref), sha256(cand)
        except OSError as e:
            raise Unresolved("tool_error", f"{type(e).__name__}: {e}")

        # 1-2. Elaborate each side alone; every scope guard passes before any proof.
        gold = elaborate(ref, top_module, overrides, outdir, "reference", deadline, **pkw)
        gate = elaborate(cand, top_module, overrides, outdir, "candidate", deadline, **pkw)
        r.commands += [{"cmd": "yosys -s reference_elab.ys", "script": gold.script},
                       {"cmd": "yosys -s candidate_elab.ys", "script": gate.script}]
        r.interface, r.candidate_interface = gold.interface, gate.interface
        r.interface_match = gold.interface == gate.interface
        if not r.interface_match:
            raise Unresolved("interface_mismatch",
                             f"reference {gold.interface} != candidate {gate.interface}")
        r.params_elaborated = {"reference": gold.parameters, "candidate": gate.parameters}
        if gold.parameters != gate.parameters:
            raise Unresolved("parameter_mismatch", f"params differ: {r.params_elaborated}")
        wrong = {k: gold.parameters.get(k) for k, v in overrides.items() if gold.parameters.get(k) != v}
        if wrong:
            raise Unresolved("parameter_mismatch", f"overrides {overrides} not applied: {wrong}")
        if expected_parameters is not None and gold.parameters != expected_parameters:
            raise Unresolved("parameter_mismatch", f"params {gold.parameters} != expected "
                             f"{expected_parameters}")
        r.cell_types = {"reference": gold.cell_types, "candidate": gate.cell_types}
        state = stateful_cells(gold.module) + stateful_cells(gate.module)
        if state:
            raise Unresolved("scope_violation", f"stateful cells after proc: {state}")
        n_out = output_bits(gold.interface)
        if n_out == 0:
            raise Unresolved("vacuity_guard", "module has no output bits to compare")

        # 2a (v2). Structural check of both sides before any proof is trusted.
        if v2:
            sref = structural_check(ref, top_module, overrides, outdir, "reference", deadline, **pkw)
            scand = structural_check(cand, top_module, overrides, outdir, "candidate", deadline, **pkw)
            r.structure = {"reference": {k: v for k, v in sref.items() if k != "script"},
                           "candidate": {k: v for k, v in scand.items() if k != "script"}}
            r.commands += [{"cmd": "yosys -s reference_structure.ys", "script": sref["script"]},
                           {"cmd": "yosys -s candidate_structure.ys", "script": scand["script"]}]
            bad = {side: s["decisive"] for side, s in (("reference", sref), ("candidate", scand)) if s["decisive"]}
            if bad:
                raise Unresolved("unsupported_structure", f"Yosys check reported {bad}; a proof on "
                                 "this netlist is not trusted (unsupported structure, not a "
                                 "proven functional error)")

        # 3. Miter + SAT. Every output bit of gold is compared with gate.
        chp = _chparam_lines(top_module, overrides)
        miter_json = outdir / "miter.json"
        script = (
            f"read_verilog -sv {ref}\n{chp}hierarchy -check -top {top_module}\n{pc}\nflatten\n"
            f"opt_clean\nrename {top_module} gold\ndesign -stash gold\n"
            f"read_verilog -sv {cand}\n{chp}hierarchy -check -top {top_module}\n{pc}\nflatten\n"
            f"opt_clean\nrename {top_module} gate\ndesign -stash gate\n"
            "design -copy-from gold -as gold gold\ndesign -copy-from gate -as gate gate\n"
            "miter -equiv -flatten -make_outputs -make_assert gold gate miter\n"
            f"hierarchy -top miter\nwrite_json {miter_json}\n"
            f"sat -prove-asserts -show-inputs -show-outputs -timeout {solver_timeout_s} miter\n")
        ys = outdir / "formal.ys"
        ys.write_text(script)
        r.commands.append({"cmd": "yosys -s formal.ys", "script": script})
        proc = run_tool(["yosys", "-s", str(ys)], deadline, outdir / "formal.log")
        if proc.returncode != 0:
            raise Unresolved("tool_error", f"yosys formal run exit {proc.returncode}: "
                             f"{proc.stderr.strip()[-400:]}")

        # 4. Vacuity guard: the miter must carry every output bit of both designs.
        ports = json.loads(miter_json.read_text())["modules"]["miter"]["ports"]
        gold_bits = sum(len(v["bits"]) for p, v in ports.items() if p.startswith("gold_"))
        gate_bits = sum(len(v["bits"]) for p, v in ports.items() if p.startswith("gate_"))
        r.output_bits_compared = gold_bits
        if not gold_bits == gate_bits == n_out:
            raise Unresolved("vacuity_guard", f"miter compares {gold_bits}/{gate_bits} bits, "
                             f"interface has {n_out}")

        # 5. Verdict.
        verdict = classify_sat_log(proc.stdout)
        if verdict == EQUIVALENT:
            r.result = EQUIVALENT
        else:
            table = parse_sat_table(proc.stdout)
            inputs = {k[3:]: v for k, v in table.items() if k.startswith("in_")}
            want = {p for p, v in gold.interface.items() if v["direction"] == "input"}
            if set(inputs) != want or any(set(v) - {"0", "1"} for v in inputs.values()):
                raise Unresolved("tool_error", f"could not parse a complete 2-valued "
                                 f"counterexample: {table}")
            r.counterexample = {
                "inputs": inputs,
                "yosys_gold_outputs": {k[5:]: v for k, v in table.items() if k.startswith("gold_")},
                "yosys_gate_outputs": {k[5:]: v for k, v in table.items() if k.startswith("gate_")},
            }
            # 6. Replay: iverilog must reproduce Yosys's exact gold and gate
            #    outputs, and they must differ -- else this is not a counterexample.
            if v2:
                rd = min(deadline, time.monotonic() + replay_timeout_s)
                why = "replay_timeout" if rd < deadline else "wall_timeout"
                got_ref = simulate(ref, top_module, gold.interface, inputs, outdir,
                                   "replay_reference", rd, overrides, why)
                rd = min(deadline, time.monotonic() + replay_timeout_s)
                why = "replay_timeout" if rd < deadline else "wall_timeout"
                got_cand = simulate(cand, top_module, gold.interface, inputs, outdir,
                                    "replay_candidate", rd, overrides, why)
            else:
                got_ref = simulate(ref, top_module, gold.interface, inputs, outdir,
                                   "replay_reference", deadline, overrides)
                got_cand = simulate(cand, top_module, gold.interface, inputs, outdir,
                                    "replay_candidate", deadline, overrides)
            cx = r.counterexample
            r.replay = {"simulator": r.tool["iverilog"],
                        "reference_outputs": got_ref, "candidate_outputs": got_cand,
                        "outputs_differ": got_ref != got_cand,
                        "matches_yosys": (got_ref == cx["yosys_gold_outputs"]
                                          and got_cand == cx["yosys_gate_outputs"])}
            r.replay["confirmed"] = r.replay["outputs_differ"] and r.replay["matches_yosys"]
            if not r.replay["confirmed"]:
                raise Unresolved("replay_mismatch", f"iverilog did not reproduce the Yosys "
                                 f"counterexample: {r.replay}")
            r.result = COUNTEREXAMPLE
    except Unresolved as u:
        r.result, r.reason, r.error = UNKNOWN, u.reason, u.detail
    except (OSError, KeyError, ValueError) as e:     # malformed tool output, fail closed
        r.result, r.reason, r.error = UNKNOWN, "tool_error", f"{type(e).__name__}: {e}"
    r.elapsed_s = round(time.monotonic() - start, 3)
    return r
