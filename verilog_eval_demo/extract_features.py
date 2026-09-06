"""Structured feature extraction from stored verifier output.

WHY THIS EXISTS
---------------
Every VerilogEval testbench already prints per-output-signal diagnostics that the
repair pipeline never parsed -- it forwarded the raw text to the LLM and threw the
structure away:

    Hint: Output 'q' has 73 mismatches. First mismatch occurred at time 40.
    Hint: Your reset should be asynchronous, but doesn't appear to be.
    Hint: Total mismatched samples is 73 out of 427 samples

This is the earliest-divergence-time + diverging-signal-set artifact that
Veri-Sure/VeriPilot build dedicated waveform pipelines to compute. It is free,
already on disk, and it is the intended input to the learned value model.

CONTRACT
--------
One feature row per trial record. STATELESS: a row is a function of that trial's
own verifier output and nothing else. Cross-trial features (signal-set stability,
divergence-time drift) are DERIVED DOWNSTREAM from these rows -- keeping them out
of here makes it structurally impossible to leak a later trial into an earlier row.

Every feature is computable at decision time: the verifier has already run when
the controller chooses retry / escalate / stop, so nothing here is an oracle.

USAGE
-----
    python3 extract_features.py --results results/escalation --out results/features.jsonl
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Optional

SCHEMA_VERSION = 4

# ---------------------------------------------------------------------------
# Hint grammar. Derived from an exhaustive survey of all 6,313 stored records:
# 26 distinct templates. Anything matching none of these is counted as
# `hint_unparsed` rather than silently dropped -- see parse_sim_output().
# ---------------------------------------------------------------------------

RE_SIG_MISMATCH = re.compile(
    r"Hint:\s*Output '([^']+)' has (\d+) mismatches\. First mismatch occurred at time (\d+)\."
)
RE_SIG_CLEAN = re.compile(r"Hint:\s*Output '([^']+)' has no mismatches\.")
RE_TOTAL = re.compile(r"Hint:\s*Total mismatched samples is (\d+) out of (\d+) samples")
RE_SIM_END = re.compile(r"Simulation finished at (\d+) ps")
RE_FINAL = re.compile(r"Mismatches: (\d+) in (\d+) samples")
RE_NEXT_STATE_BAD = re.compile(r"Hint:\s*next_state\[(\d+)\] is incorrect\.")
RE_NEXT_STATE_OK = re.compile(r"Hint:\s*next_state\[(\d+)\] is\s+correct\.")
RE_CYCLE_MISMATCH = re.compile(r"First mismatch occurred at cycle (\d+)")
RE_COUNT_CYCLES = re.compile(
    r"Hint:\s*The (first|second) test case should count for (\d+) cycles\. Your circuit counted (\d+)"
)

# Semantic diagnoses: the testbench naming the bug class outright. These are the
# highest-value hints -- a 7B that ignores "your reset is not asynchronous" is
# failing for a reason a rung ladder can act on.
SEMANTIC_FLAGS = {
    "reset_should_be_sync": "Your reset should be synchronous, but doesn't appear to be.",
    "reset_should_be_async": "Your reset should be asynchronous, but doesn't appear to be.",
    "reset_not_working": "Your reset doesn't seem to be working.",
    "fsm_timing_diagram": "Your FSM didn't pass the sample timing diagram",
    "clock_reset_time": "Clock seems to reset to",
}

# Compile-side. iverilog emits "<path>:<line>: <severity>: <message>".
RE_COMPILE_DIAG = re.compile(r"^(?P<path>[^\s:]+):(?P<line>\d+):\s*(?P<sev>error|warning|syntax error)?", re.I)
RE_COMPILE_ERROR_WORD = re.compile(r"\berror\b", re.I)


def _blank() -> dict[str, Any]:
    """All feature keys, defaulted. Every row has every key -- a missing key and a
    null value must never be confusable."""
    f: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "stage": None,              # compile_error | sim_ran | sim_timeout
        "has_hints": False,
        "hint_lines_total": 0,
        "hint_unparsed": 0,
        # -- localization: which outputs are wrong
        "n_outputs_reported": 0,
        "n_outputs_wrong": 0,
        "n_outputs_clean": 0,
        "frac_outputs_wrong": None,
        "wrong_signals": [],        # sorted; the key for downstream stability
        "clean_signals": [],
        "per_signal_mismatches": {},
        "per_signal_first_time": {},
        # -- timing: when it diverges
        "first_div_time_raw": None,     # min over wrong signals, in ps
        "last_div_time_raw": None,      # max over wrong signals
        "div_time_spread_raw": None,
        "tb_end_time": None,            # per-problem CONSTANT (verified)
        "first_div_frac": None,         # first_div_time_raw / tb_end_time  <-- normalized
        "last_div_frac": None,
        "first_div_cycle": None,        # cycle-indexed variant, where the tb uses cycles
        # Sample-indexed timing. The testbench sampling period is a near-universal
        # 5 ps (tb_end_time / sample_total == 5.0 in 4,533 of 4,581 sim rows), so
        # dividing raw ps by the implied period yields "how many samples the design
        # got RIGHT before diverging" -- a count with a meaningful zero that is
        # comparable across problems in a way raw ps is not.
        "sample_period_ps": None,
        "first_div_sample_idx": None,
        "last_div_sample_idx": None,
        # -- coverage: how wrong
        "mismatch_total": None,
        "sample_total": None,
        "mismatch_frac": None,
        "max_signal_mismatches": None,
        # -- semantic diagnoses
        "sem_reset_should_be_sync": False,
        "sem_reset_should_be_async": False,
        "sem_reset_not_working": False,
        "sem_fsm_timing_diagram": False,
        "sem_clock_reset_time": False,
        "sem_any": False,
        "sem_count": 0,
        # -- FSM next-state decomposition
        "next_state_bits_wrong": None,
        "next_state_bits_total": None,
        "next_state_frac_wrong": None,
        # -- X-propagation: output is x, i.e. uninitialised / undriven, not merely wrong
        "has_x_output": False,
        # -- compile-side (populated only when stage == compile_error)
        "compile_diag_count": 0,
        "compile_error_count": 0,
        "compile_first_line": None,
        "compile_distinct_lines": 0,
    }
    return f


def parse_compile_output(text: Optional[str]) -> dict[str, Any]:
    """Compile failures carry no Hint lines at all. Without this block, 27% of
    records (1,732 / 6,313) would be all-null and nullness itself would become a
    proxy for 'compile error' -- a feature the model would learn for the wrong
    reason."""
    out: dict[str, Any] = {}
    if not text:
        return out
    lines = [l for l in text.splitlines() if l.strip()]
    diags = []
    for l in lines:
        m = RE_COMPILE_DIAG.match(l.strip())
        if m:
            diags.append((int(m.group("line")), bool(RE_COMPILE_ERROR_WORD.search(l))))
    out["compile_diag_count"] = len(diags)
    out["compile_error_count"] = sum(1 for _, is_err in diags if is_err)
    if diags:
        nums = [n for n, _ in diags]
        out["compile_first_line"] = min(nums)
        out["compile_distinct_lines"] = len(set(nums))
    return out


def parse_sim_output(text: Optional[str]) -> dict[str, Any]:
    """Parse the Hint block. Returns partial features; caller merges into _blank()."""
    out: dict[str, Any] = {}
    if not text:
        return out

    hint_lines = [l for l in text.splitlines() if l.strip().startswith("Hint:")]
    out["hint_lines_total"] = len(hint_lines)
    out["has_hints"] = len(hint_lines) > 0

    # -- per-signal localization -------------------------------------------------
    per_mis: dict[str, int] = {}
    per_time: dict[str, int] = {}
    for sig, cnt, t in RE_SIG_MISMATCH.findall(text):
        per_mis[sig] = int(cnt)
        per_time[sig] = int(t)
    clean = sorted(set(RE_SIG_CLEAN.findall(text)))

    wrong = sorted(per_mis)
    out["per_signal_mismatches"] = {k: per_mis[k] for k in wrong}
    out["per_signal_first_time"] = {k: per_time[k] for k in wrong}
    out["wrong_signals"] = wrong
    out["clean_signals"] = clean
    out["n_outputs_wrong"] = len(wrong)
    out["n_outputs_clean"] = len(clean)
    reported = len(set(wrong) | set(clean))
    out["n_outputs_reported"] = reported
    if reported:
        out["frac_outputs_wrong"] = len(wrong) / reported
    if per_mis:
        out["max_signal_mismatches"] = max(per_mis.values())

    # -- divergence timing -------------------------------------------------------
    if per_time:
        lo, hi = min(per_time.values()), max(per_time.values())
        out["first_div_time_raw"] = lo
        out["last_div_time_raw"] = hi
        out["div_time_spread_raw"] = hi - lo

    m = RE_SIM_END.search(text)
    if m:
        end = int(m.group(1))
        out["tb_end_time"] = end
        # Normalization. Testbench length is a per-problem constant spanning
        # 97 ps .. 1,000,000 ps, so RAW time conflates "this bug fires early"
        # with "this problem has a short testbench". Both are emitted; the
        # normalized one is the defensible cross-problem feature.
        if end > 0 and per_time:
            out["first_div_frac"] = min(per_time.values()) / end
            out["last_div_frac"] = max(per_time.values()) / end

    # Sample-indexed timing needs the coverage block, so it is finished below
    # once mismatch_total/sample_total are parsed.

    cyc = RE_CYCLE_MISMATCH.findall(text)
    if cyc:
        out["first_div_cycle"] = min(int(c) for c in cyc)

    # -- coverage ----------------------------------------------------------------
    m = RE_TOTAL.search(text)
    if not m:
        m = RE_FINAL.search(text)
    if m:
        mis, tot = int(m.group(1)), int(m.group(2))
        out["mismatch_total"] = mis
        out["sample_total"] = tot
        if tot > 0:
            out["mismatch_frac"] = mis / tot

    # -- sample-indexed timing (needs tb_end_time AND sample_total) -------------
    end = out.get("tb_end_time")
    tot = out.get("sample_total")
    if end and tot:
        period = end / tot
        out["sample_period_ps"] = period
        if period > 0 and per_time:
            out["first_div_sample_idx"] = min(per_time.values()) / period
            out["last_div_sample_idx"] = max(per_time.values()) / period

    # -- semantic diagnoses ------------------------------------------------------
    sem_hits = 0
    for key, needle in SEMANTIC_FLAGS.items():
        hit = needle in text
        out[f"sem_{key}"] = hit
        sem_hits += int(hit)
    out["sem_any"] = sem_hits > 0
    out["sem_count"] = sem_hits

    # -- FSM next-state decomposition -------------------------------------------
    bad = set(int(i) for i in RE_NEXT_STATE_BAD.findall(text))
    ok = set(int(i) for i in RE_NEXT_STATE_OK.findall(text))
    if bad or ok:
        total = len(bad | ok)
        out["next_state_bits_wrong"] = len(bad)
        out["next_state_bits_total"] = total
        out["next_state_frac_wrong"] = len(bad) / total if total else None

    # -- X propagation -----------------------------------------------------------
    # 'xxxx' in a waveform row means the output is undriven/uninitialised, which is
    # a categorically different bug from "driven to the wrong value".
    out["has_x_output"] = bool(re.search(r"\bx{4,}\b", text))

    # -- accounting: every Hint line must be explained by some rule above --------
    unparsed = 0
    for l in hint_lines:
        s = l.strip()
        if s == "Hint:" or s == "Hint":
            continue
        known = (
            RE_SIG_MISMATCH.search(s) or RE_SIG_CLEAN.search(s) or RE_TOTAL.search(s)
            or RE_NEXT_STATE_BAD.search(s) or RE_NEXT_STATE_OK.search(s)
            or RE_CYCLE_MISMATCH.search(s) or RE_COUNT_CYCLES.search(s)
            or any(n in s for n in SEMANTIC_FLAGS.values())
            or re.search(r"q\[\s*\d+:\s*\d+\]", s)          # waveform table row
            or "Your game state" in s                        # waveform table header
            or "test case is a" in s                         # conwaylife case header
        )
        if not known:
            unparsed += 1
    out["hint_unparsed"] = unparsed
    return out


def extract(record: dict[str, Any]) -> dict[str, Any]:
    """One trial record -> one feature row."""
    f = _blank()

    if not record.get("compile_ok"):
        f["stage"] = "compile_error"
        f.update(parse_compile_output(record.get("compile_output")))
        return f

    if record.get("sim_timed_out"):
        f["stage"] = "sim_timeout"
    else:
        f["stage"] = "sim_ran"
    f.update(parse_sim_output(record.get("sim_output")))
    return f


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

# Identity + label columns carried through so the feature file is self-contained.
CARRY = [
    "problem_id", "arm", "seed", "trial_number", "rung", "pass",
    "mismatches", "mismatch_total", "candidate_hash", "candidate_hash_norm",
    "cycle_detected", "escalation_trigger", "termination_reason",
    "compile_ok", "sim_ran", "sim_timed_out",
]


def iter_records(results_root: Path):
    for traj in sorted(results_root.glob("seed*/*/*/trajectory.jsonl")):
        # results/escalation/seed<N>/<arm>/<problem>/trajectory.jsonl
        with traj.open() as fh:
            lines = fh.readlines()
        for lineno, line in enumerate(lines, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                # Skip ACE terminal events: they carry no candidate and would be
                # extracted as a bogus compile_error row (compile_ok absent -> falsy).
                # Legacy records have no record_type and are always iterations.
                if rec.get("record_type") == "termination":
                    continue
                yield traj, lineno, rec
            except json.JSONDecodeError as e:
                print(f"  !! bad json {traj}:{lineno}: {e}", file=sys.stderr)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results/escalation", type=Path)
    ap.add_argument("--out", default="results/features.jsonl", type=Path)
    args = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    results_root = args.results if args.results.is_absolute() else root / args.results
    out_path = args.out if args.out.is_absolute() else root / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)

    n = 0
    n_unparsed_rows = 0
    n_unparsed_lines = 0
    stages: dict[str, int] = {}

    with out_path.open("w") as fh:
        for traj, lineno, rec in iter_records(results_root):
            feats = extract(rec)
            row = {k: rec.get(k) for k in CARRY}
            # `mismatch_total` exists in both namespaces; keep the parsed one distinct.
            row["record_mismatch_total"] = row.pop("mismatch_total", None)
            row["source_file"] = str(traj.relative_to(results_root))
            row["source_line"] = lineno
            row.update(feats)
            fh.write(json.dumps(row) + "\n")
            n += 1
            stages[feats["stage"]] = stages.get(feats["stage"], 0) + 1
            if feats["hint_unparsed"]:
                n_unparsed_rows += 1
                n_unparsed_lines += feats["hint_unparsed"]

    print(f"wrote {n} feature rows -> {out_path}")
    print(f"stages: {stages}")
    print(f"rows with unexplained Hint lines: {n_unparsed_rows} ({n_unparsed_lines} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
