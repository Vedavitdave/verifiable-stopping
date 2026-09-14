#!/usr/bin/env python3
"""Baseline reliability audit (D-34): how much do identical runs differ?

Compares runs of the SAME frozen condition -- threshold-2 calibration and its
repeats -- and reports where they agree and where they do not. It changes
nothing and decides nothing; it only measures.

The load-bearing question is the FIRST candidate of each problem. Iteration 1 is
`initial_generation`: the coordinator has made no policy decision yet and every
run derives the same seed for it, so a difference there cannot be caused by the
stopping policy. It can only come from the inference stack.

Usage:
    python3 verilog_eval_demo/analyze_repeatability.py RUN_ROOT [RUN_ROOT ...]
    python3 verilog_eval_demo/analyze_repeatability.py \\
        results/ace/calibration/calibration_20260912T171136_seed0/reset_after_2 \\
        results/ace/repeatability/<TAG>/rep_1 \\
        results/ace/repeatability/<TAG>/rep_2

Each RUN_ROOT is a directory containing `run/<problem>/trajectory.jsonl`
(the `--out-root` given to run_ace_loop.py), or that `run/` directory itself.
"""
from __future__ import annotations

import argparse
import itertools
import json
import pathlib
import statistics
import sys
from typing import Any

# The condition every compared run must share. A mismatch here means the runs are
# not repeats of one another and nothing downstream is interpretable.
PINNED_CONFIG_KEYS = (
    "model", "seed", "temperature", "hard_cap",
    "seed_scheme_version", "trajectory_schema_version",
)


def _run_dir(root: pathlib.Path) -> pathlib.Path:
    return root if root.name == "run" else root / "run"


def load_run(root: pathlib.Path) -> dict[str, Any]:
    """Read one run into per-problem records plus its resolved config."""
    rd = _run_dir(root)
    if not rd.is_dir():
        raise SystemExit(f"not a run directory: {rd}")

    cfg_path = rd / "config.json"
    cfg = json.loads(cfg_path.read_text()) if cfg_path.exists() else {}

    problems: dict[str, dict[str, Any]] = {}
    for traj in sorted(rd.glob("*/trajectory.jsonl")):
        pid = traj.parent.name
        iters, term = [], None
        for line in traj.read_text().splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("record_type") == "iteration":
                iters.append(rec)
            elif rec.get("record_type") == "termination":
                term = rec

        tokens = 0
        for rec in iters:
            for call in (rec.get("generation_calls") or []):
                tokens += (call.get("input_tokens") or 0) + (call.get("output_tokens") or 0)
            refl = rec.get("reflection_call")
            if refl:
                tokens += (refl.get("input_tokens") or 0) + (refl.get("output_tokens") or 0)

        problems[pid] = {
            "solved": bool(term and term.get("solved")),
            "reason": (term or {}).get("termination_reason", "no_termination_record"),
            "candidates": len(iters),
            "tokens": tokens,
            "hashes": [r.get("candidate_hash_norm") for r in iters],
            "first_hash": iters[0].get("candidate_hash_norm") if iters else None,
            "first_seed": iters[0].get("generation_seed") if iters else None,
            "first_action": iters[0].get("coordinator_action") if iters else None,
        }
    if not problems:
        raise SystemExit(f"no trajectories under {rd}")
    return {"label": root.name, "path": str(root), "config": cfg, "problems": problems}


def pinned(cfg: dict[str, Any]) -> dict[str, Any]:
    out = {k: cfg.get(k) for k in PINNED_CONFIG_KEYS}
    out["reset_after_no_improvement"] = (cfg.get("action_policy") or {}).get(
        "reset_after_no_improvement")
    out["termination"] = cfg.get("termination")
    out["n_problems"] = len(cfg.get("problems") or [])
    return out


def first_divergence(a: list, b: list) -> int | None:
    """1-based iteration where two candidate-hash sequences first differ."""
    for i, (x, y) in enumerate(zip(a, b), start=1):
        if x != y:
            return i
    return None if len(a) == len(b) else min(len(a), len(b)) + 1


def analyse(runs: list[dict[str, Any]], cold: set[str] | None = None) -> int:
    labels = [r["label"] for r in runs]
    pids = sorted(set(itertools.chain.from_iterable(r["problems"] for r in runs)))

    print("=" * 78)
    print("BASELINE RELIABILITY AUDIT -- repeated runs of one frozen condition")
    print("=" * 78)
    for r in runs:
        print(f"  {r['label']:<28s} {r['path']}")
    print(f"\nproblems: {len(pids)}")

    # ---- the runs must actually be the same condition ----------------------
    print("\n--- pinned configuration (must be identical across runs) ---")
    base = pinned(runs[0]["config"])
    mismatched = False
    for key in base:
        vals = [pinned(r["config"]).get(key) for r in runs]
        same = all(v == vals[0] for v in vals)
        mismatched |= not same
        print(f"  {'OK ' if same else '>>>'} {key:<30s} {vals[0] if same else vals}")
    if mismatched:
        print("\n  *** these runs are NOT the same condition; comparison is meaningless ***")
        return 2

    # ---- per-run summary ---------------------------------------------------
    print("\n--- per-run summary ---")
    hdr = f"| {'run':<28s} | solved | candidates | tokens | tokens/solved |"
    print(hdr)
    print("|" + "-" * (len(hdr) - 2) + "|")
    for r in runs:
        p = r["problems"]
        solved = sum(v["solved"] for v in p.values())
        cands = sum(v["candidates"] for v in p.values())
        toks = sum(v["tokens"] for v in p.values())
        per = f"{toks/solved:,.0f}" if solved else "n/a"
        print(f"| {r['label']:<28s} | {solved:>2d}/{len(p):<3d} | {cands:>10d} |"
              f" {toks:>9,d} | {per:>13s} |")

    print("\n--- stop-reason distribution ---")
    for r in runs:
        counts: dict[str, int] = {}
        for v in r["problems"].values():
            counts[v["reason"].split("(")[0]] = counts.get(v["reason"].split("(")[0], 0) + 1
        print(f"  {r['label']:<28s} {dict(sorted(counts.items()))}")

    # ---- the headline: first-candidate agreement ---------------------------
    print("\n--- FIRST-CANDIDATE AGREEMENT (before any policy decision) ---")
    print("  Iteration 1 is initial_generation with an identical derived seed in every")
    print("  run. Any disagreement here is inference-stack variation, not policy.")
    disagree = []
    for pid in pids:
        hs = [r["problems"].get(pid, {}).get("first_hash") for r in runs]
        seeds = [r["problems"].get(pid, {}).get("first_seed") for r in runs]
        if len({h for h in hs}) > 1:
            disagree.append((pid, hs, seeds))
    agree_n = len(pids) - len(disagree)
    print(f"\n  identical first candidate: {agree_n}/{len(pids)} ({agree_n/len(pids):.1%})")
    if disagree:
        print(f"  differing first candidate: {len(disagree)}")
        for pid, hs, seeds in disagree:
            same_seed = len(set(seeds)) == 1
            print(f"    {pid}")
            print(f"      seeds {'identical' if same_seed else 'DIFFER -- investigate'}: {seeds}")
            for lab, h in zip(labels, hs):
                print(f"      {lab:<26s} {str(h)[:16]}")

    # ---- solve-set agreement ----------------------------------------------
    print("\n--- SOLVE-SET AGREEMENT ---")
    sets = {r["label"]: {p for p, v in r["problems"].items() if v["solved"]} for r in runs}
    common = set.intersection(*sets.values())
    union = set.union(*sets.values())
    print(f"  solved in every run: {len(common)}   solved in at least one: {len(union)}")
    unstable = sorted(union - common)
    if unstable:
        print(f"  UNSTABLE (solved in some runs, not others): {len(unstable)}")
        for pid in unstable:
            marks = "".join("Y" if pid in sets[l] else "." for l in labels)
            print(f"    {pid:<34s} {marks}")
    else:
        print("  every run solved exactly the same problems.")

    # ---- where trajectories diverge ---------------------------------------
    print("\n--- TRAJECTORY DIVERGENCE (pairwise, first differing iteration) ---")
    for a, b in itertools.combinations(range(len(runs)), 2):
        ra, rb = runs[a], runs[b]
        ident, divs = 0, []
        for pid in pids:
            ha = ra["problems"].get(pid, {}).get("hashes", [])
            hb = rb["problems"].get(pid, {}).get("hashes", [])
            d = first_divergence(ha, hb)
            if d is None:
                ident += 1
            else:
                divs.append(d)
        at_one = sum(1 for d in divs if d == 1)
        print(f"  {ra['label']} vs {rb['label']}:")
        print(f"    identical throughout: {ident}/{len(pids)}")
        print(f"    diverge at iteration 1 (pre-policy): {at_one}")
        if divs:
            print(f"    divergence iterations: {sorted(set(divs))}")

    # ---- cold-start hypothesis (D-39) --------------------------------------
    cold = cold or set()
    fits = unfits = 0
    if cold and disagree:
        print("\n--- COLD-START HYPOTHESIS (D-39) ---")
        print(f"  runs labelled cold-start: {sorted(cold)}")
        print("  A problem 'fits' if every cold run shares one first-candidate value,")
        print("  every warm run shares another, and the two values differ.")
        for pid, hs, _ in disagree:
            cold_vals = {h for lab, h in zip(labels, hs) if lab in cold}
            warm_vals = {h for lab, h in zip(labels, hs) if lab not in cold}
            ok = len(cold_vals) == 1 and len(warm_vals) == 1 and cold_vals != warm_vals
            fits += ok
            unfits += not ok
            print(f"    {pid:<34s} cold={sorted(str(v)[:8] for v in cold_vals)}"
                  f" warm={sorted(str(v)[:8] for v in warm_vals)}"
                  f"  {'FITS' if ok else 'does NOT fit'}")
        print(f"\n  {fits}/{fits + unfits} differing problems fit a clean cold/warm split.")
    elif cold:
        print("\n--- COLD-START HYPOTHESIS (D-39) ---")
        print(f"  runs labelled cold-start: {sorted(cold)}")
        print("  No first-candidate disagreement at all in this comparison, so the")
        print("  cold/warm split has nothing to explain here.")

    # ---- interpretation ----------------------------------------------------
    print("\n--- INTERPRETATION ---")
    n = len(pids)
    rate = len(disagree) / n
    solved_counts = [sum(v["solved"] for v in r["problems"].values()) for r in runs]
    spread = max(solved_counts) - min(solved_counts)
    print(f"  First-candidate disagreement rate: {rate:.1%} ({len(disagree)}/{n} problems).")
    print(f"  Solve count across runs: {solved_counts}  (spread {spread} problems).")
    print()
    if not disagree:
        print("  No pre-policy disagreement observed in these runs. That is consistent with")
        print("  a deterministic inference path, but it is evidence of low variation over")
        print("  this sample, not proof of bit-level reproducibility. Do not claim the latter.")
    else:
        print("  Identical seeds and identical actions produced different first candidates,")
        print("  so the variation originates in the inference stack (Ollama/GPU numerics or")
        print("  batching), not in the harness, the seed scheme, or the stopping policy.")
        print("  Consequences: paired runs are APPROXIMATELY, not exactly, paired; a solve-")
        print("  count difference of up to the spread above can arise with no policy change")
        print("  at all, so any policy claim must clear that floor before it means anything.")
    print()
    print("  Caveats: single model, single subset, greedy decoding, few repeats. This")
    print("  measures the variation present in THESE runs; it does not bound it.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", type=pathlib.Path,
                    help="run roots (dirs containing run/<problem>/trajectory.jsonl)")
    # comma-separated, NOT nargs: a variadic option before positionals swallows them
    ap.add_argument("--cold", default="", metavar="LABEL[,LABEL...]",
                    help="comma-separated labels (run-root directory names) of runs that "
                         "were the FIRST run after `ollama serve` started. Enables the "
                         "D-39 cold-start report: whether the differing first candidates "
                         "split cleanly by cold vs warm.")
    args = ap.parse_args(argv)
    cold = {c.strip() for c in args.cold.split(",") if c.strip()}
    return analyse([load_run(r) for r in args.runs], cold=cold or None)


if __name__ == "__main__":
    sys.exit(main())
