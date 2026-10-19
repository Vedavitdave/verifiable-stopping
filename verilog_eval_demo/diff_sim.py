"""Reference-versus-candidate differential simulation under Icarus Verilog.

WHAT THIS IS
------------
A checker that is independent of the formal verifier (formal_equivalence.py):
it uses no Yosys, imports nothing from formal_equivalence, and generates its own
testbench. Reference and candidate are compiled side by side, driven with the
same input vectors and their outputs compared sample by sample with `!==`
(4-state inequality, so an X/Z difference counts as a mismatch).

    from diff_sim import Interface, Port, run_diffsim, random_vectors
    iface = Interface("gray2bin", (Port("gray", "input", 4), Port("bin", "output", 4)))
    r = run_diffsim(ref_v, cand_v, iface, random_vectors(iface, 64, seed=1), workdir)
    r["verdict"]   # SIM_PASS | SIM_FAIL | CANDIDATE_COMPILE_ERROR | SIM_UNKNOWN

WHAT A VERDICT MEANS
--------------------
SIM_PASS                 no output differed on the vectors applied. Evidence about
                         those vectors only; NOT a proof of equivalence (unless the
                         vectors are exhaustive over a combinational design, and
                         then only for 2-valued inputs).
SIM_FAIL                 at least one sampled output differed.
CANDIDATE_COMPILE_ERROR  the candidate did not compile against the harness.
SIM_UNKNOWN              the check could not be completed; `reason` says why.
                         Never a pass and never a fail.

HOW ONE CHECK RUNS
------------------
  1. Copy both sources into `workdir`, renaming the top module of each copy
     (`<top>__ref`, `<top>__cand`) so both can be elaborated together.
  2. Harness self-check: reference against itself. It must compile cleanly and
     report 0 mismatches and no X/Z outputs; otherwise the harness or the
     declared interface is not trusted and the result is SIM_UNKNOWN.
  3. Reference against candidate on the same vector file.

SCOPE (first audit): combinational designs only. The interface is DECLARED by
the caller (port names, directions, widths) and checked against both designs by
the compile: missing ports fail compilation, and iverilog's port-width warnings
are treated as an interface mismatch. Sequential designs need clock/reset
handling that does not exist yet; they are refused as `unsupported_design`.
Parameters are left at their shipped defaults.

Output lines also follow VerilogEval's `Hint:` / `Mismatches:` grammar so a
later feature layer could parse them; nothing here depends on that.
"""
from __future__ import annotations

import hashlib
import pathlib
import random
import re
import shutil
import subprocess
import time
from dataclasses import dataclass

SIM_PASS = "SIM_PASS"
SIM_FAIL = "SIM_FAIL"
SIM_COMPILE_ERROR = "CANDIDATE_COMPILE_ERROR"
SIM_UNKNOWN = "SIM_UNKNOWN"
VERDICTS = (SIM_PASS, SIM_FAIL, SIM_COMPILE_ERROR, SIM_UNKNOWN)

UNKNOWN_REASONS = frozenset({
    "tool_missing",                 # iverilog / vvp not found
    "unsupported_design",           # sequential, or no inputs/outputs
    "rename_failed",                # top module not found exactly once
    "harness_compile_error",        # reference-vs-reference did not compile
    "interface_mismatch",           # declared interface does not fit the reference
    "candidate_interface_mismatch", # declared interface does not fit the candidate
    "harness_selfcheck_failed",     # reference-vs-reference reported a mismatch
    "x_or_z_reference_output",      # reference output was X/Z: comparison not meaningful
    "compile_timeout", "sim_timeout",
    "sim_error",                    # vvp exited non-zero
    "malformed_output",             # expected result lines missing or inconsistent
    "too_many_vectors",
})

SAMPLE_PERIOD = 5                     # time units per vector, as in VerilogEval's grammar
MAX_EXHAUSTIVE_INPUT_BITS = 20
MAX_VECTORS = 1 << MAX_EXHAUSTIVE_INPUT_BITS
DEFAULT_COMPILE_TIMEOUT_S = 60
DEFAULT_SIM_TIMEOUT_S = 120

# Icarus port-width warnings. Both wordings are supported:
#   "warning: Port 7 (z) of mux4to1__ref expects 4 bits, got 3."
#   "warning: Port 3 (y) of module candidate expects 2 bit(s), given 1."   (Icarus 13, observed)
# Any line with "expects N bit/bits/bit(s), got/given M" counts, even if the rest differs.
PORT_WIDTH_WARNING = re.compile(r"expects (\d+) bit(?:s|\(s\))?,? (?:got|given) (\d+)")
PORT_WIDTH_DETAIL = re.compile(r"Port \d+ \(([^)]*)\) of (?:module )?(\S+) expects")


class SimUnknown(Exception):
    def __init__(self, reason: str, detail: str):
        if reason not in UNKNOWN_REASONS:
            raise ValueError(f"unknown reason code {reason!r}")
        super().__init__(detail)
        self.reason, self.detail = reason, detail


class CandidateCompileError(Exception):
    pass


@dataclass(frozen=True)
class Port:
    name: str
    direction: str          # "input" | "output"
    width: int

    def __post_init__(self):
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", self.name):
            raise ValueError(f"bad port name {self.name!r}")
        if self.direction not in ("input", "output"):
            raise ValueError(f"port {self.name}: direction must be input or output")
        if not isinstance(self.width, int) or self.width < 1:
            raise ValueError(f"port {self.name}: width must be a positive int")


@dataclass(frozen=True)
class Interface:
    top: str
    ports: tuple
    combinational: bool = True

    @property
    def inputs(self) -> list:
        return [p for p in self.ports if p.direction == "input"]

    @property
    def outputs(self) -> list:
        return [p for p in self.ports if p.direction == "output"]

    @property
    def input_bits(self) -> int:
        return sum(p.width for p in self.inputs)

    def to_dict(self) -> dict:
        return {"top": self.top, "combinational": self.combinational,
                "ports": [{"name": p.name, "direction": p.direction, "width": p.width}
                          for p in self.ports]}


# ---------------------------------------------------------------- stimulus

def random_vectors(iface: Interface, n: int, seed: int) -> list:
    """`n` input vectors, uniform over all input bits, drawn with replacement from a
    seeded Python RNG (independent of the simulator's RNG). Each vector is the
    MSB-first concatenation of the inputs in declared order."""
    if n < 1 or n > MAX_VECTORS:
        raise ValueError(f"vector count {n} outside 1..{MAX_VECTORS}")
    rng = random.Random(f"diffsim:{seed}")
    w = iface.input_bits
    return [format(rng.getrandbits(w), f"0{w}b") for _ in range(n)]


def exhaustive_vectors(iface: Interface) -> list:
    w = iface.input_bits
    if w > MAX_EXHAUSTIVE_INPUT_BITS:
        raise ValueError(f"{w} input bits exceeds the exhaustive limit {MAX_EXHAUSTIVE_INPUT_BITS}")
    return [format(i, f"0{w}b") for i in range(1 << w)]


def directed_vector(iface: Interface, values: dict) -> str:
    """One vector from {input name: MSB-first bit string} (e.g. a Yosys counterexample)."""
    names = {p.name for p in iface.inputs}
    if set(values) != names:
        raise ValueError(f"directed vector names {sorted(values)} != inputs {sorted(names)}")
    out = []
    for p in iface.inputs:
        bits = values[p.name]
        if len(bits) != p.width or set(bits) - {"0", "1"}:
            raise ValueError(f"input {p.name}: {bits!r} is not {p.width} 2-valued bits")
        out.append(bits)
    return "".join(out)


def vectors_sha256(vectors: list) -> str:
    return hashlib.sha256("\n".join(vectors).encode()).hexdigest()


# ---------------------------------------------------------------- sources and testbench

def code_mask(text: str) -> list:
    """True for every character that is Verilog code, False inside // and /* */ comments and
    "..." strings (with backslash escapes)."""
    mask, i, n = [True] * len(text), 0, len(text)
    while i < n:
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
        elif text[i] == '"':
            j = i + 1
            while j < n and text[j] != '"':
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
        else:
            i += 1
            continue
        for k in range(i, j):
            mask[k] = False
        i = j
    return mask


_END = re.compile(r"\bendmodule\b")


def relabel_end(text: str, after: int, old: str, new: str, mask: list | None = None) -> str:
    """D-103: if the first `endmodule` in code after position `after` carries the label `: old`,
    rename the label to `new`. Unlabelled endings, labels in comments or strings, and labels of
    another name are left exactly as they are."""
    mask = code_mask(text) if mask is None else mask
    for m in _END.finditer(text, after):
        if not mask[m.start()]:
            continue
        lab = re.compile(r"(\s*):(\s*)" + re.escape(old) + r"\b").match(text, m.end())
        if lab and all(mask[k] for k in range(m.end(), lab.end())):
            s = lab.end() - len(old)
            return text[:s] + new + text[lab.end():]
        return text
    return text


def rename_top(text: str, top: str, new_name: str) -> str:
    """Rename the declaration `module <top>`; it must occur exactly once. D-103: a SystemVerilog
    end label of that module (`endmodule : <top>`) is renamed with it; text without such a label
    is renamed exactly as before (byte-identical)."""
    pat = re.compile(r"\bmodule(\s+)" + re.escape(top) + r"\b")
    hits = list(pat.finditer(text))
    if len(hits) != 1:
        raise SimUnknown("rename_failed", f"`module {top}` found {len(hits)} times")
    m = hits[0]
    text = relabel_end(text, m.end(), top, new_name)
    return text[:m.start()] + "module" + m.group(1) + new_name + text[m.end():]


def build_testbench(iface: Interface, ref_mod: str, cand_mod: str, n_vectors: int,
                    vec_file: str = "vectors.mem", *, module_name: str = "diffsim_tb",
                    vectors: list | None = None) -> str:
    """A self-contained testbench comparing `ref_mod` and `cand_mod` on `n_vectors`
    vectors read from `vec_file` (one MSB-first binary vector per line).

    `vectors`, if given, are written INTO the testbench instead (no file to read at run
    time, so the testbench works from any working directory); `module_name` names the
    testbench module (the ACE verifier compiles with `-s tb`). Defaults reproduce the
    original output byte for byte."""
    w = iface.input_bits
    if vectors is not None:
        if len(vectors) != n_vectors or any(len(v) != w or set(v) - {"0", "1"} for v in vectors):
            raise ValueError("inline vectors must be n_vectors strings of input_bits 0/1 characters")
    L = [f"module {module_name};",
         f"  reg [{w - 1}:0] vec_mem [0:{n_vectors - 1}];",
         f"  reg [{w - 1}:0] vec;"]
    for p in iface.inputs:
        L.append(f"  reg [{p.width - 1}:0] {p.name};")
    for p in iface.outputs:
        L.append(f"  wire [{p.width - 1}:0] ref_{p.name};")
        L.append(f"  wire [{p.width - 1}:0] cand_{p.name};")

    def conns(prefix):
        return ", ".join(f".{p.name}({p.name})" if p.direction == "input"
                         else f".{p.name}({prefix}_{p.name})" for p in iface.ports)
    L.append(f"  {ref_mod} ref_i ({conns('ref')});")
    L.append(f"  {cand_mod} cand_i ({conns('cand')});")
    L.append("  integer k, mism, xref, xcand;")
    for p in iface.outputs:
        L.append(f"  integer mm_{p.name}, first_{p.name};")
    L.append("  reg bad, refx, candx;")
    L.append("  initial begin")
    if vectors is None:
        L.append(f'    $readmemb("{vec_file}", vec_mem);')
    else:
        L += [f"    vec_mem[{k}] = {w}'b{v};" for k, v in enumerate(vectors)]
    L.append("    mism = 0; xref = 0; xcand = 0;")
    L.append("    #1;  // let every always block reach its event control before the first vector")
    for p in iface.outputs:
        L.append(f"    mm_{p.name} = 0; first_{p.name} = -1;")
    L.append(f"    for (k = 0; k < {n_vectors}; k = k + 1) begin")
    L.append("      vec = vec_mem[k];")
    L.append(f"      {{{', '.join(p.name for p in iface.inputs)}}} = vec;")
    L.append("      #1;")
    L.append("      bad = 1'b0; refx = 1'b0; candx = 1'b0;")
    for p in iface.outputs:
        L.append(f"      if (^ref_{p.name} === 1'bx) refx = 1'b1;")
        L.append(f"      if (^cand_{p.name} === 1'bx) candx = 1'b1;")
        L.append(f"      if (ref_{p.name} !== cand_{p.name}) begin")
        L.append(f"        mm_{p.name} = mm_{p.name} + 1; bad = 1'b1;")
        L.append(f"        if (first_{p.name} < 0) first_{p.name} = k;")
        L.append("      end")
    L.append("      if (bad) mism = mism + 1;")
    L.append("      if (refx) xref = xref + 1;")
    L.append("      if (candx) xcand = xcand + 1;")
    L.append(f"      #{SAMPLE_PERIOD - 1};")
    L.append("    end")
    L.append('    $display("DIFFSIM vectors=%0d mismatched_samples=%0d x_ref_samples=%0d '
             f'x_cand_samples=%0d", {n_vectors}, mism, xref, xcand);')
    for p in iface.outputs:
        L.append(f'    $display("DIFFSIM_OUT {p.name} mismatches=%0d first_index=%0d", '
                 f"mm_{p.name}, first_{p.name});")
        L.append(f"    if (mm_{p.name} == 0) $display(\"Hint: Output '{p.name}' has no mismatches.\");")
        L.append(f"    else $display(\"Hint: Output '{p.name}' has %0d mismatches. First mismatch "
                 f"occurred at time %0d.\", mm_{p.name}, first_{p.name} * {SAMPLE_PERIOD});")
    L.append(f'    $display("Mismatches: %0d in %0d samples", mism, {n_vectors});')
    L.append('    $display("DIFFSIM_DONE");')
    L.append("    $finish;")
    L.append("  end")
    L.append("endmodule")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- output parsing

def parse_output(stdout: str, iface: Interface, n_vectors: int) -> dict:
    """Structured counts from the testbench output. Raises SimUnknown('malformed_output')."""
    if "DIFFSIM_DONE" not in stdout:
        raise SimUnknown("malformed_output", "testbench did not finish (no DIFFSIM_DONE)")
    m = re.search(r"^DIFFSIM vectors=(\d+) mismatched_samples=(\d+) x_ref_samples=(\d+) "
                  r"x_cand_samples=(\d+)$", stdout, re.M)
    if not m:
        raise SimUnknown("malformed_output", "summary line missing")
    vecs, mism, xref, xcand = map(int, m.groups())
    if vecs != n_vectors:
        raise SimUnknown("malformed_output", f"testbench ran {vecs} vectors, expected {n_vectors}")
    per = {}
    for p in iface.outputs:
        mo = re.search(rf"^DIFFSIM_OUT {re.escape(p.name)} mismatches=(\d+) first_index=(-?\d+)$",
                       stdout, re.M)
        if not mo:
            raise SimUnknown("malformed_output", f"no result line for output {p.name}")
        mm, first = int(mo.group(1)), int(mo.group(2))
        if (mm == 0) != (first < 0) or mm > n_vectors:
            raise SimUnknown("malformed_output", f"inconsistent counts for {p.name}: {mm}, {first}")
        per[p.name] = {"mismatches": mm, "first_index": None if first < 0 else first}
    if mism > n_vectors or (mism == 0) != all(v["mismatches"] == 0 for v in per.values()):
        raise SimUnknown("malformed_output", "sample and per-output counts disagree")
    return {"vectors": vecs, "mismatched_samples": mism, "x_ref_samples": xref,
            "x_cand_samples": xcand, "per_output": per}


def port_width_warnings(stderr: str) -> list:
    out = []
    for line in stderr.splitlines():
        m = PORT_WIDTH_WARNING.search(line)
        if m:
            d = PORT_WIDTH_DETAIL.search(line)
            out.append({"port": d.group(1) if d else None, "module": d.group(2) if d else None,
                        "expects": int(m.group(1)), "got": int(m.group(2)), "line": line.strip()})
    return out


# ---------------------------------------------------------------- tool calls

def _tool_version() -> str:
    proc = subprocess.run(["iverilog", "-V"], capture_output=True, text=True)
    lines = (proc.stdout or proc.stderr).strip().splitlines()
    return lines[0].strip() if lines else "unknown"


def _compile(srcs: list, tb: pathlib.Path, out: pathlib.Path, cwd: pathlib.Path,
             timeout_s: float) -> subprocess.CompletedProcess:
    cmd = ["iverilog", "-g2012", "-Wall", "-s", "diffsim_tb", "-o", str(out), str(tb)] + [str(s) for s in srcs]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, cwd=cwd)
    except subprocess.TimeoutExpired:
        raise SimUnknown("compile_timeout", f"iverilog exceeded {timeout_s}s")
    (cwd / f"{out.stem}_iverilog.log").write_text(
        f"$ {' '.join(cmd)}\n--- exit {proc.returncode}\n--- stdout\n{proc.stdout}\n--- stderr\n{proc.stderr}")
    return proc


def _run(vvp: pathlib.Path, cwd: pathlib.Path, timeout_s: float) -> subprocess.CompletedProcess:
    try:
        proc = subprocess.run(["vvp", "-n", str(vvp)], capture_output=True, text=True,
                              timeout=timeout_s, cwd=cwd)
    except subprocess.TimeoutExpired:
        raise SimUnknown("sim_timeout", f"vvp exceeded {timeout_s}s")
    (cwd / f"{vvp.stem}_vvp.log").write_text(
        f"--- exit {proc.returncode}\n--- stdout\n{proc.stdout}\n--- stderr\n{proc.stderr}")
    if proc.returncode != 0:
        raise SimUnknown("sim_error", f"vvp exit {proc.returncode}: {proc.stderr.strip()[-300:]}")
    return proc


def _pair(ref_src: pathlib.Path, cand_src: pathlib.Path, iface: Interface, tag: str,
          n: int, workdir: pathlib.Path, timeouts: dict, candidate_side: bool) -> tuple:
    """Compile and run one reference-vs-`cand_src` pair. Returns (parsed, compile_s, run_s)."""
    ref_name, cand_name = f"{iface.top}__ref", f"{iface.top}__cand"
    rc = workdir / f"{tag}_ref.v"
    cc = workdir / f"{tag}_cand.v"
    rc.write_text(rename_top(ref_src.read_text(), iface.top, ref_name))
    cc.write_text(rename_top(cand_src.read_text(), iface.top, cand_name))
    tb = workdir / f"{tag}_tb.v"
    tb.write_text(build_testbench(iface, ref_name, cand_name, n))
    t0 = time.monotonic()
    proc = _compile([rc, cc], tb, workdir / f"{tag}.vvp", workdir, timeouts["compile"])
    compile_s = time.monotonic() - t0
    warns = port_width_warnings(proc.stderr)
    if proc.returncode != 0 or warns:
        detail = f"exit {proc.returncode}; width warnings {warns}; {proc.stderr.strip()[-300:]}"
        if not candidate_side:
            raise SimUnknown("interface_mismatch" if warns else "harness_compile_error", detail)
        if warns or re.search(r"not a port|port .* not found|Unable to bind|port.*mismatch",
                              proc.stderr, re.I):
            raise SimUnknown("candidate_interface_mismatch", detail)
        raise CandidateCompileError(detail)
    t1 = time.monotonic()
    out = _run(workdir / f"{tag}.vvp", workdir, timeouts["sim"])
    run_s = time.monotonic() - t1
    return parse_output(out.stdout, iface, n), compile_s, run_s


def run_diffsim(reference_path, candidate_path, iface: Interface, vectors: list, workdir,
                *, mode: str = "random", seed: int | None = None,
                compile_timeout_s: float = DEFAULT_COMPILE_TIMEOUT_S,
                sim_timeout_s: float = DEFAULT_SIM_TIMEOUT_S) -> dict:
    """One differential check. Never raises for a checking outcome; returns a dict.

    `workdir` must not exist or be empty. Raises ValueError only for caller mistakes.
    """
    ref, cand = pathlib.Path(reference_path).resolve(), pathlib.Path(candidate_path).resolve()
    workdir = pathlib.Path(workdir).resolve()
    if workdir.exists() and any(workdir.iterdir()):
        raise ValueError(f"workdir {workdir} is not empty")
    if not vectors or len(vectors) > MAX_VECTORS:
        raise ValueError("need 1..MAX_VECTORS vectors")
    if any(len(v) != iface.input_bits or set(v) - {"0", "1"} for v in vectors):
        raise ValueError("every vector must be input_bits 2-valued bits")
    workdir.mkdir(parents=True, exist_ok=True)
    n = len(vectors)
    rec = {"checker": "diffsim/icarus", "mode": mode, "seed": seed, "vectors": n,
           "distinct_vectors": len(set(vectors)), "vectors_sha256": vectors_sha256(vectors),
           "input_bits": iface.input_bits, "verdict": SIM_UNKNOWN, "reason": None, "error": None,
           "mismatched_samples": None, "per_output": None, "x_ref_samples": None,
           "x_cand_samples": None, "selfcheck": None, "tool": {"iverilog": None},
           "timing_s": {"selfcheck": None, "compile": None, "run": None, "total": None},
           "workdir": str(workdir)}
    start = time.monotonic()
    try:
        if not shutil.which("iverilog") or not shutil.which("vvp"):
            raise SimUnknown("tool_missing", "iverilog and/or vvp not on PATH")
        if not iface.combinational:
            raise SimUnknown("unsupported_design", "sequential designs are out of scope for this checker")
        if not iface.inputs or not iface.outputs:
            raise SimUnknown("unsupported_design", "need at least one input and one output")
        rec["tool"]["iverilog"] = _tool_version()
        (workdir / "vectors.mem").write_text("\n".join(vectors) + "\n")
        timeouts = {"compile": compile_timeout_s, "sim": sim_timeout_s}

        t = time.monotonic()
        sc, _, _ = _pair(ref, ref, iface, "selfcheck", n, workdir, timeouts, candidate_side=False)
        rec["timing_s"]["selfcheck"] = round(time.monotonic() - t, 4)
        rec["selfcheck"] = {"mismatched_samples": sc["mismatched_samples"],
                            "x_ref_samples": sc["x_ref_samples"]}
        if sc["x_ref_samples"]:
            raise SimUnknown("x_or_z_reference_output",
                             f"reference produced X/Z on {sc['x_ref_samples']} samples")
        if sc["mismatched_samples"]:
            raise SimUnknown("harness_selfcheck_failed", "reference vs itself reported mismatches")

        got, comp_s, run_s = _pair(ref, cand, iface, "check", n, workdir, timeouts, candidate_side=True)
        rec["timing_s"]["compile"], rec["timing_s"]["run"] = round(comp_s, 4), round(run_s, 4)
        rec.update({k: got[k] for k in ("mismatched_samples", "per_output",
                                         "x_ref_samples", "x_cand_samples")})
        if got["x_ref_samples"]:
            raise SimUnknown("x_or_z_reference_output",
                             f"reference produced X/Z on {got['x_ref_samples']} samples")
        rec["verdict"] = SIM_FAIL if got["mismatched_samples"] else SIM_PASS
    except SimUnknown as u:
        rec["verdict"], rec["reason"], rec["error"] = SIM_UNKNOWN, u.reason, u.detail
    except CandidateCompileError as e:
        rec["verdict"], rec["reason"], rec["error"] = SIM_COMPILE_ERROR, "candidate_compile_error", str(e)
    except OSError as e:
        rec["verdict"], rec["reason"], rec["error"] = SIM_UNKNOWN, "tool_missing", f"{type(e).__name__}: {e}"
    rec["timing_s"]["total"] = round(time.monotonic() - start, 4)
    return rec
