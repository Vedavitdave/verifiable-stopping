"""Bounded local probe of formal-gate replay timeouts (D-93). Diagnostic only; no model calls.

pilot-a2-r1 seed_1/oc02_bitscan candidates 7 and 8 were recorded as UNKNOWN/TIMEOUT
(`wall_timeout`, "vvp exceeded the wall-clock budget"). The recorded artifacts show Yosys found
its counterexample in 0.01 s and the replay of the REFERENCE finished; the replay of the CANDIDATE
never wrote its vvp log. Sampled simulation of the same candidates finished (512 vectors, every
candidate output X).

This probe re-runs ONLY the candidate replay, under a short per-variant timeout, with different
initialisation of the inputs, to find out whether vvp fails to settle and under which conditions:

  as_recorded         the recorded replay testbench (inputs set at time 0, sampled at #1)
  settle_x_first      inputs left X for #1, then the counterexample (as the sampled testbench does)
  settle_zero_first   inputs 0 for #1, then the counterexample
  pinned_vectors      the pinned task testbench (the sampled simulation) as a control

It copies everything it needs into --out (never into the batch directory) and records, per
variant: finished or timed out, wall seconds, and the printed outputs. A timeout here is evidence
about the simulator's behaviour on this candidate, not a verdict on the candidate.

    python3 verilog_eval_demo/replay_timeout_probe.py \\
        results/ace/pilot_batch_a2/pilot-a2-r1/seed_1/oc02_bitscan/candidates/iter_007.v \\
        --test external_sources/task_packages/v3/oc02_bitscan_test.sv \\
        --ref external_sources/task_packages/v3/oc02_bitscan_ref.sv \\
        --out /tmp/replay_probe/iter_007 --timeout 10
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys
import time

_ASSIGN = re.compile(r"^\s*(\w+)\s*=\s*([0-9]+'[bB][01xXzZ]+)\s*;\s*$")


def split_recorded_tb(tb: str) -> tuple[list, list, list]:
    """(header lines before the stimulus, [(name, value)] stimulus, trailer lines from the
    first #1 on) of a recorded replay testbench. Raises ValueError if the shape is unexpected."""
    lines = tb.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == "initial begin")
    except StopIteration:
        raise ValueError("no 'initial begin' in the recorded testbench")
    stim, k = [], start + 1
    while k < len(lines) and _ASSIGN.match(lines[k]):
        m = _ASSIGN.match(lines[k])
        stim.append((m.group(1), m.group(2)))
        k += 1
    if not stim or k >= len(lines) or lines[k].strip() != "#1;":
        raise ValueError("unexpected stimulus block in the recorded testbench")
    return lines[:start + 1], stim, lines[k:]


def variant_tb(tb: str, variant: str) -> str:
    head, stim, tail = split_recorded_tb(tb)
    apply = [f"    {n} = {v};" for n, v in stim]
    if variant == "as_recorded":
        body = apply
    elif variant == "settle_x_first":
        body = ["    #1;"] + apply
    elif variant == "settle_zero_first":
        body = [f"    {n} = 0;" for n, _ in stim] + ["    #1;"] + apply
    else:
        raise ValueError(variant)
    return "\n".join(head + body + tail) + "\n"


def run(cmd, cwd, timeout):
    t = time.monotonic()
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return {"finished": True, "exit": p.returncode, "s": round(time.monotonic() - t, 3),
                "stdout": p.stdout[-2000:], "stderr": p.stderr[-2000:]}
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
        return {"finished": False, "exit": None, "s": round(time.monotonic() - t, 3),
                "stdout": out[-2000:], "stderr": ""}


def probe(candidate: pathlib.Path, test: pathlib.Path, ref: pathlib.Path, out: pathlib.Path,
          timeout: float) -> dict:
    for tool in ("iverilog", "vvp"):
        if shutil.which(tool) is None:
            raise SystemExit(f"{tool} not found; activate the environment with Icarus first")
    # Every tool call below runs with cwd = a variant directory, so every path handed to a tool
    # must be absolute (D-94: relative --test/--ref/--out paths used to break compilation).
    candidate, test, ref, out = (pathlib.Path(x).resolve() for x in (candidate, test, ref, out))
    rec_tb = candidate.parent / (candidate.stem + "_formal") / "check" / "replay_candidate_tb.v"
    if not rec_tb.exists():
        raise SystemExit(f"no recorded replay testbench at {rec_tb}")
    out.mkdir(parents=True, exist_ok=True)
    cand = out / "candidate.v"
    cand.write_bytes(candidate.read_bytes())
    results = {"candidate": str(candidate), "timeout_s": timeout,
               "iverilog": subprocess.run(["iverilog", "-V"], capture_output=True, text=True).stdout.splitlines()[:1]}
    tb_src = rec_tb.read_text()
    for v in ("as_recorded", "settle_x_first", "settle_zero_first"):
        d = out / v
        d.mkdir(exist_ok=True)
        (d / "tb.v").write_text(variant_tb(tb_src, v))
        comp = run(["iverilog", "-g2012", "-o", "sim.vvp", "tb.v", str(cand)], d, timeout)
        results[v] = {"compile": comp, "vvp": run(["vvp", "-n", "sim.vvp"], d, timeout) if comp["exit"] == 0 else None}
    d = out / "pinned_vectors"
    d.mkdir(exist_ok=True)
    comp = run(["iverilog", "-g2012", "-o", "sim.vvp", str(test), str(ref), str(cand)], d, timeout)
    results["pinned_vectors"] = {"compile": comp, "vvp": run(["vvp", "-n", "sim.vvp"], d, timeout) if comp["exit"] == 0 else None}
    (out / "probe.json").write_text(json.dumps(results, indent=1) + "\n")
    return results


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("candidate", type=pathlib.Path)
    ap.add_argument("--test", type=pathlib.Path, required=True)
    ap.add_argument("--ref", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--timeout", type=float, default=10.0)
    a = ap.parse_args(argv)
    if "results/ace/" in str(a.out.resolve()) and "/diagnostics/" not in str(a.out.resolve()):
        raise SystemExit("--out must not be inside a batch directory")
    r = probe(a.candidate, a.test, a.ref, a.out, a.timeout)
    for v in ("as_recorded", "settle_x_first", "settle_zero_first", "pinned_vectors"):
        s = r[v]["vvp"]
        state = "compile failed" if s is None else ("finished" if s["finished"] else "TIMED OUT")
        line = "" if s is None else " | ".join(l for l in s["stdout"].splitlines() if l.startswith(("OUT", "DIFFSIM vectors")))
        print(f"{v:18s} {state:12s} {'' if s is None else s['s']:>8} s  {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
