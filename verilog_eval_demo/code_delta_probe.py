"""Probe: is there a usable progress signal in the CANDIDATE CODE?

MOTIVATION
----------
docs/feature_extraction.md established that the verifier output barely moves across
trials: the diverging signal set is identical in 98% of runs, the divergence sample
index is static in 60% and uninformative when it moves. So a *process* value model
built on verifier text has little to work with beyond "have I seen this candidate
before" -- which is the stop-on-repeat hash that already saves 53% of compute at
zero solved cost.

This probe asks whether the variance lives in the CODE instead, and specifically
whether a CONTINUOUS novelty signal generalises and beats the BINARY hash.

    hash     : stop when normalize(c_t) has been seen exactly before
    novelty  : nov_t = min over all prior candidates of normalised edit distance
               -> nov_t == 0 is exactly the hash; nov_t < tau is a NEAR-repeat

If near-repeats are as doomed as exact repeats, thresholding novelty stops earlier
than the hash for the same solved count -- and that is a signal a learned model can
actually use. If not, the hash is genuinely hard to beat and the honest move is to
say so.

No GPU. Reads candidates already on disk.
"""
from __future__ import annotations

import argparse
import collections
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_escalation_loop import normalize_code  # noqa: E402

_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z_0-9]*|\d+|[^\sA-Za-z_0-9]")


def tokens(code: str) -> list[str]:
    return _TOKEN_RE.findall(normalize_code(code))


def distance(a: list[str], b: list[str]) -> float:
    """1 - difflib similarity ratio over token sequences. 0.0 = identical after
    normalisation (i.e. exactly what the hash calls a repeat); 1.0 = nothing shared."""
    if not a and not b:
        return 0.0
    return 1.0 - difflib.SequenceMatcher(a=a, b=b, autojunk=False).ratio()


def load_run(run_dir: Path) -> list[tuple[int, str]]:
    out = []
    cdir = run_dir / "candidates"
    if not cdir.is_dir():
        return out
    for p in sorted(cdir.glob("trial_*.v")):
        m = re.search(r"trial_(\d+)\.v$", p.name)
        if not m:
            continue
        out.append((int(m.group(1)), p.read_text(errors="replace")))
    out.sort()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results/escalation")
    ap.add_argument("--out", default="results/code_deltas.jsonl")
    args = ap.parse_args()

    root = Path(__file__).resolve().parent.parent
    results_root = root / args.results
    out_path = root / args.out

    # trial-level pass/fail, keyed by (problem, arm, seed, trial)
    passed: dict[tuple, bool] = {}
    for traj in results_root.glob("seed*/*/*/trajectory.jsonl"):
        for line in traj.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("record_type") == "termination":
                continue            # terminal events are not evaluated candidates
            passed[(r["problem_id"], r["arm"], r["seed"], r["trial_number"])] = bool(r["pass"])

    rows = []
    for run_dir in sorted(results_root.glob("seed*/*/*")):
        if not (run_dir / "trajectory.jsonl").exists():
            continue
        seed_s, arm, problem = run_dir.parts[-3], run_dir.parts[-2], run_dir.parts[-1]
        seed = int(seed_s.replace("seed", ""))
        cands = load_run(run_dir)
        if len(cands) < 2:
            continue
        solved_run = any(passed.get((problem, arm, seed, t), False) for t, _ in cands)

        toks = [(t, tokens(c)) for t, c in cands]
        for i in range(1, len(toks)):
            t, cur = toks[i]
            prev_t, prev = toks[i - 1]
            d_prev = distance(prev, cur)
            d_min = min(distance(earlier, cur) for _, earlier in toks[:i])
            rows.append({
                "problem_id": problem, "arm": arm, "seed": seed, "trial_number": t,
                "dist_prev": d_prev,           # how much this edit moved
                "novelty": d_min,              # min distance to ANY prior candidate
                "is_exact_repeat": d_min == 0.0,
                "len_tokens": len(cur),
                "len_delta": len(cur) - len(prev),
                "this_trial_passed": passed.get((problem, arm, seed, t), False),
                "run_solved": solved_run,
                "n_trials_in_run": len(toks),
            })

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    print(f"wrote {len(rows)} code-delta rows -> {out_path}")

    # ---------------------------------------------------------------- analysis
    print("\n" + "=" * 68)
    print("Q1. Does the CODE move, unlike the verifier output?")
    exact = sum(1 for r in rows if r["is_exact_repeat"])
    print(f"  edits total: {len(rows)}")
    print(f"  exact repeats (novelty == 0, what the hash catches): {exact} ({100*exact/len(rows):.0f}%)")
    nz = sorted(r["novelty"] for r in rows if not r["is_exact_repeat"])
    if nz:
        print(f"  non-repeat novelty: p10={nz[len(nz)//10]:.3f} median={nz[len(nz)//2]:.3f} "
              f"p90={nz[9*len(nz)//10]:.3f}")
    print("  -> compare: diverging SIGNAL SET was identical in 98% of runs.")

    print("\n" + "=" * 68)
    print("Q2. Does novelty predict that THIS trial passes?")
    bins = [(0.0, 0.0, "exact repeat"), (1e-9, 0.05, "near-repeat <0.05"),
            (0.05, 0.20, "0.05-0.20"), (0.20, 0.50, "0.20-0.50"), (0.50, 1.01, ">0.50")]
    for lo, hi, label in bins:
        sub = [r for r in rows if (r["novelty"] == 0.0 if hi == 0.0 else lo <= r["novelty"] < hi)]
        if not sub:
            print(f"  {label:20s} n=   0")
            continue
        p = sum(1 for r in sub if r["this_trial_passed"]) / len(sub)
        print(f"  {label:20s} n={len(sub):5d}  this trial passes {100*p:5.1f}%")

    print("\n" + "=" * 68)
    print("Q3. THE BAR. Stop-on-repeat (hash) vs stop-on-near-repeat (novelty < tau).")
    print("     Counterfactual over stored trials: for each run, find the first trial")
    print("     the rule would have stopped BEFORE, and ask what that costs in solves.")
    runs = collections.defaultdict(list)
    for r in rows:
        runs[(r["problem_id"], r["arm"], r["seed"])].append(r)
    for k in runs:
        runs[k].sort(key=lambda r: r["trial_number"])

    total_trials = sum(r["n_trials_in_run"] for r in
                       {(x["problem_id"], x["arm"], x["seed"]): x for x in rows}.values())
    print(f"\n  baseline: {len(runs)} multi-trial runs, {total_trials} trials executed")
    base_solved = sum(1 for k, v in runs.items() if v[0]["run_solved"])
    print(f"            {base_solved} of them solved\n")
    print(f"  {'tau':>6} {'trials run':>11} {'saved':>7} {'solved':>7} {'lost':>5}")
    for tau in [0.0, 0.01, 0.02, 0.05, 0.10, 0.15, 0.20, 0.30]:
        ran = 0
        solved = 0
        for k, v in runs.items():
            stop_at = None
            for r in v:
                if r["novelty"] <= tau:
                    stop_at = r["trial_number"]
                    break
            n_here = v[0]["n_trials_in_run"] if stop_at is None else stop_at
            ran += n_here
            got = any(r["this_trial_passed"] for r in v if r["trial_number"] <= n_here)
            # trial 1 pass is not in `rows` (rows start at trial 2); check separately
            if not got:
                got = passed.get((k[0], k[1], k[2], 1), False)
            solved += int(got)
        print(f"  {tau:6.2f} {ran:11d} {100*(1-ran/total_trials):6.0f}% {solved:7d} "
              f"{base_solved-solved:5d}")
    print("\n  tau=0.00 IS the existing hash rule. Any row below it that saves more")
    print("  trials without losing solves is a strictly better stopping rule.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
