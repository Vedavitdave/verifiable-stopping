"""Cross-arm comparison: latest (control) vs memory vs escalate, over one or more seeds,
plus the original 155-problem Reflexion run (results/reflexion_full) as a reference point.

Reads:
  results/escalation/seed<N>/<arm>/<problem_id>/trajectory.jsonl   for arm in latest/memory/escalate
  results/escalation/<arm>/<problem_id>/trajectory.jsonl           (legacy flat layout, treated as seed 0)
  results/reflexion_full/<problem_id>/trajectory.jsonl             (reference; older schema -- no
                                                                     per-record hash fields, so its
                                                                     cycle rate falls back to hashing
                                                                     the candidate .v files on disk)

Per (seed, arm) it reports solve rate, solved-at-trial distribution, CYCLE RATE under BOTH
definitions -- exact (byte-identical candidate) and normalised (candidate_hash_norm: also
comment/whitespace-insensitive; exact hashing UNDERCOUNTS cycling) -- and tokens-per-solved.

Across seeds it reports, per arm, mean +/- sample sd (and min/max, n) of solve rate, both cycle
rates and tokens-per-solved; and POOLED paired McNemar for every arm pair -- pairing each arm's
per-problem solved/not-solved outcome, pooling the discordant pairs over all (seed, problem)
cells -- alongside the seed-0-only McNemar, so it is visible whether adding seeds changes the
significance verdict. (Caveat: pooled (seed, problem) cells reuse the same problems across seeds,
so the pooled p-value is an approximation -- more seeds still add real discordant pairs and power,
but treat a borderline pooled p with care.)

Run:
  cd ~/Documents/URECA/verifiable-stopping/verilog_eval_demo
  python3 compare_arms.py
  python3 compare_arms.py --escalation-root ../results/escalation --reflexion-full ../results/reflexion_full
"""
import argparse
import hashlib
import json
import math
import pathlib
import re
from typing import Optional

from run_escalation_loop import normalize_code

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DEFAULT_ESCALATION_ROOT = REPO_ROOT / "results" / "escalation"
DEFAULT_REFLEXION_FULL = REPO_ROOT / "results" / "reflexion_full"

ARMS = ("latest", "memory", "escalate")
PAIRS = (("escalate", "latest"), ("escalate", "memory"), ("memory", "latest"))
ALPHA = 0.05


# --------------------------------------------------------------------------- loading

def discover_seed_dirs(root: pathlib.Path) -> dict[int, pathlib.Path]:
    """{seed_number: directory}. Prefers root/seed<N>/; falls back to the legacy flat layout
    (root/<arm>/...) as an implicit seed 0."""
    seeds: dict[int, pathlib.Path] = {}
    for d in sorted(root.glob("seed*")):
        m = re.fullmatch(r"seed(\d+)", d.name)
        if d.is_dir() and m:
            seeds[int(m.group(1))] = d
    if not seeds and any((root / a).is_dir() for a in ARMS):
        seeds[0] = root
    return seeds


def load_completed(arm_dir: pathlib.Path) -> list[tuple[str, list[dict]]]:
    """arm_dir/<problem_id>/trajectory.jsonl -> [(problem_id, records), ...], for trajectories
    whose last record has a termination_reason set (i.e. actually finished)."""
    completed = []
    for tf in sorted(arm_dir.glob("*/trajectory.jsonl")):
        lines = [json.loads(l) for l in tf.read_text().splitlines() if l.strip()]
        if lines and lines[-1].get("termination_reason") is not None:
            completed.append((tf.parent.name, lines))
    return completed


# --------------------------------------------------------------------------- per-source stats

def _hashes_of_file(path: pathlib.Path) -> Optional[tuple[str, str]]:
    """(exact_hash, normalised_hash) for a candidate .v file, or None if unreadable."""
    try:
        content = path.read_text()
    except OSError:
        return None
    return (
        hashlib.sha256(content.strip().encode()).hexdigest(),
        hashlib.sha256(normalize_code(content).encode()).hexdigest(),
    )


def _has_dup(values: list[str]) -> bool:
    return len(values) != len(set(values))


def _call_tokens(call: Optional[dict]) -> int:
    if not call:
        return 0
    return (call.get("input_tokens") or 0) + (call.get("output_tokens") or 0)


def _record_tokens(r: dict) -> int:
    return (
        _call_tokens(r.get("generation_call"))
        + _call_tokens(r.get("reflection_call"))
        + _call_tokens(r.get("reasoning_call"))
    )


def _problem_cycle_flags(records: list[dict], repo_root: pathlib.Path) -> tuple[bool, bool]:
    """(had_exact_cycle, had_normalised_cycle) for one problem's records. New schema uses the
    per-record candidate_hash / candidate_hash_norm; older schema re-hashes candidate .v files."""
    has_norm = records and all(r.get("candidate_hash_norm") is not None for r in records)
    has_exact = records and all(r.get("candidate_hash") is not None for r in records)
    if has_norm and has_exact:
        return (_has_dup([r["candidate_hash"] for r in records]),
                _has_dup([r["candidate_hash_norm"] for r in records]))
    disk = [h for h in (_hashes_of_file(repo_root / r["candidate_path"]) for r in records) if h]
    exact = _has_dup([r["candidate_hash"] for r in records]) if has_exact else _has_dup([h[0] for h in disk])
    return exact, _has_dup([h[1] for h in disk])


def summarize(label: str, completed: list[tuple[str, list[dict]]], repo_root: pathlib.Path) -> dict:
    n = len(completed)
    solved = [(pid, recs) for pid, recs in completed if any(r["pass"] for r in recs)]
    solve_rate = len(solved) / n if n else 0.0

    dist: dict[int, int] = {}
    for pid, recs in solved:
        t = next(r["trial_number"] for r in recs if r["pass"])
        dist[t] = dist.get(t, 0) + 1

    multi_trial = [(pid, recs) for pid, recs in completed if len(recs) > 1]
    flags = [_problem_cycle_flags(recs, repo_root) for _, recs in multi_trial]
    cycled_exact = sum(1 for e, _ in flags if e)
    cycled_norm = sum(1 for _, nrm in flags if nrm)
    m = len(multi_trial)

    total_tokens = sum(_record_tokens(r) for _, recs in completed for r in recs)
    tokens_per_solved = (total_tokens / len(solved)) if solved else None

    return {
        "label": label, "n": n, "n_solved": len(solved), "solve_rate": solve_rate,
        "solved_at_trial": dist, "n_multi_trial": m,
        "n_cycled_exact": cycled_exact, "n_cycled_norm": cycled_norm,
        "cycle_rate_exact": (cycled_exact / m) if m else 0.0,
        "cycle_rate_norm": (cycled_norm / m) if m else 0.0,
        "total_tokens": total_tokens, "tokens_per_solved": tokens_per_solved,
    }


def print_summary(s: dict) -> None:
    print("\n" + "=" * 78)
    print(f"{s['label']}  ({s['n']} completed problems)")
    print("=" * 78)
    if s["n"] == 0:
        print("no completed trajectories.")
        return
    print(f"solve rate: {s['n_solved']}/{s['n']} = {s['solve_rate']:.1%}")
    if s["solved_at_trial"]:
        max_t = max(s["solved_at_trial"])
        dist_str = "  ".join(f"trial {t}: {s['solved_at_trial'].get(t, 0)}" for t in range(1, max_t + 1))
        print(f"solved-at-trial: {dist_str}")
    print(f"cycle rate, exact  (byte-identical candidate):     {s['n_cycled_exact']}/{s['n_multi_trial']} "
          f"multi-trial = {s['cycle_rate_exact']:.1%}")
    print(f"cycle rate, normalised (also comment/whitespace):  {s['n_cycled_norm']}/{s['n_multi_trial']} "
          f"multi-trial = {s['cycle_rate_norm']:.1%}  (exact undercounts by "
          f"{s['n_cycled_norm'] - s['n_cycled_exact']})")
    print(f"total tokens: {s['total_tokens']:,}")
    if s["tokens_per_solved"] is not None:
        print(f"tokens per solved problem: {s['tokens_per_solved']:,.0f}")
    else:
        print("tokens per solved problem: n/a (nothing solved)")


# --------------------------------------------------------------------------- multi-seed stats

def _mean_sd(xs: list[Optional[float]]) -> dict:
    xs = [x for x in xs if x is not None]
    if not xs:
        return {"mean": None, "sd": None, "min": None, "max": None, "n": 0}
    mean = sum(xs) / len(xs)
    sd = (sum((x - mean) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5 if len(xs) > 1 else None
    return {"mean": mean, "sd": sd, "min": min(xs), "max": max(xs), "n": len(xs)}


def _fmt_pct(d: dict) -> str:
    if d["n"] == 0:
        return "n/a"
    sd = f" +/-{d['sd'] * 100:.1f}" if d["sd"] is not None else ""
    return f"{d['mean'] * 100:5.1f}%{sd}  [{d['min'] * 100:.1f}-{d['max'] * 100:.1f}, n={d['n']}]"


def _fmt_num(d: dict) -> str:
    if d["n"] == 0:
        return "n/a"
    sd = f" +/-{d['sd']:,.0f}" if d["sd"] is not None else ""
    return f"{d['mean']:,.0f}{sd}  [{d['min']:,.0f}-{d['max']:,.0f}, n={d['n']}]"


def mcnemar_exact_p(b: int, c: int) -> float:
    """Two-sided exact (binomial) McNemar p-value for discordant counts b and c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n)
    return min(1.0, 2.0 * tail)


def _solved_by_pid(completed: list[tuple[str, list[dict]]]) -> dict[str, bool]:
    return {pid: any(r["pass"] for r in recs) for pid, recs in completed}


def paired_bc(solved_x: dict[str, bool], solved_y: dict[str, bool]) -> tuple[int, int, int]:
    """(b, c, n_paired): b = problems x solved and y did not; c = the reverse; over the
    problems both arms completed."""
    pids = solved_x.keys() & solved_y.keys()
    b = sum(1 for p in pids if solved_x[p] and not solved_y[p])
    c = sum(1 for p in pids if solved_y[p] and not solved_x[p])
    return b, c, len(pids)


def verdict(p: float) -> str:
    return f"significant at {ALPHA}" if p < ALPHA else f"not significant at {ALPHA}"


# --------------------------------------------------------------------------- main

def parse_args():
    p = argparse.ArgumentParser(description="Compare latest/memory/escalate across seeds (+ the reflexion_full reference).")
    p.add_argument("--escalation-root", default=str(DEFAULT_ESCALATION_ROOT))
    p.add_argument("--reflexion-full", default=str(DEFAULT_REFLEXION_FULL))
    return p.parse_args()


def main():
    args = parse_args()
    escalation_root = pathlib.Path(args.escalation_root)
    reflexion_full = pathlib.Path(args.reflexion_full)

    if reflexion_full.exists():
        print_summary(summarize("reflexion_full (ref: 155-problem arm-A run)", load_completed(reflexion_full), REPO_ROOT))
    else:
        print(f"(skipping reflexion_full reference -- {reflexion_full} not found)")

    seed_dirs = discover_seed_dirs(escalation_root)
    if not seed_dirs:
        print(f"\n(no escalation results under {escalation_root} -- run run_escalation_loop.py first)")
        return
    seeds = sorted(seed_dirs)

    # completed[(seed, arm)] -> [(pid, records), ...]
    completed: dict[tuple[int, str], list[tuple[str, list[dict]]]] = {}
    for seed in seeds:
        for arm in ARMS:
            arm_dir = seed_dirs[seed] / arm
            completed[(seed, arm)] = load_completed(arm_dir) if arm_dir.exists() else []

    per_seed_arm: dict[tuple[int, str], dict] = {
        (seed, arm): summarize(f"seed {seed} / {arm}", completed[(seed, arm)], REPO_ROOT)
        for seed in seeds for arm in ARMS
    }

    # ---- per (seed, arm) table
    print("\n" + "=" * 78)
    print(f"PER (SEED, ARM)   -- {len(seeds)} seed(s): {', '.join(map(str, seeds))}")
    print("=" * 78)
    print(f"{'seed':>4} {'arm':<9} {'n':>4} {'solve':>8} {'cyc-exact':>10} {'cyc-norm':>9} {'tok/solved':>12}")
    for seed in seeds:
        for arm in ARMS:
            s = per_seed_arm[(seed, arm)]
            tps = f"{s['tokens_per_solved']:,.0f}" if s["tokens_per_solved"] is not None else "n/a"
            print(f"{seed:>4} {arm:<9} {s['n']:>4} {s['solve_rate']:>7.1%} "
                  f"{s['cycle_rate_exact']:>9.1%} {s['cycle_rate_norm']:>8.1%} {tps:>12}")

    # ---- per-arm aggregate across seeds
    print("\n" + "=" * 78)
    print(f"PER ARM, ACROSS {len(seeds)} SEED(S)   mean +/- sample sd  [min-max, n]")
    print("=" * 78)
    ns = sorted({per_seed_arm[(seed, arm)]["n"] for seed in seeds for arm in ARMS})
    if len(ns) > 1 and (max(ns) - min(ns)) > 5:
        print(f"WARNING: seeds cover different problem counts ({min(ns)}..{max(ns)}) -- the "
              f"cross-seed means below mix sweeps of unequal size and are not meaningful. "
              f"Use per-(seed, arm) rows / McNemar instead until every seed is a full sweep.")
    for arm in ARMS:
        ss = [per_seed_arm[(seed, arm)] for seed in seeds]
        solve = _mean_sd([s["solve_rate"] for s in ss])
        cyc_e = _mean_sd([s["cycle_rate_exact"] for s in ss])
        cyc_n = _mean_sd([s["cycle_rate_norm"] for s in ss])
        tps = _mean_sd([s["tokens_per_solved"] for s in ss])
        print(f"\n{arm}")
        print(f"  solve rate       {_fmt_pct(solve)}")
        print(f"  cycle rate exact {_fmt_pct(cyc_e)}")
        print(f"  cycle rate norm  {_fmt_pct(cyc_n)}")
        print(f"  tokens / solved  {_fmt_num(tps)}")

    # ---- pooled paired McNemar per arm pair, vs seed 0 alone
    print("\n" + "=" * 78)
    print("PAIRED McNEMAR  (solve/not-solve per problem; b = first-arm-only wins, c = second-arm-only)")
    print("=" * 78)
    if len(seeds) == 1:
        print(f"only one seed ({seeds[0]}) present -- 'pooled' == that seed. Add seeds for more power.\n")
    for x, y in PAIRS:
        sx0 = _solved_by_pid(completed.get((seeds[0], x), []))
        sy0 = _solved_by_pid(completed.get((seeds[0], y), []))
        b0, c0, n0 = paired_bc(sx0, sy0)
        p0 = mcnemar_exact_p(b0, c0)

        B = C = N = 0
        per_seed_bits = []
        for seed in seeds:
            b, c, npr = paired_bc(_solved_by_pid(completed.get((seed, x), [])),
                                  _solved_by_pid(completed.get((seed, y), [])))
            B += b; C += c; N += npr
            per_seed_bits.append(f"s{seed}: {b}/{c}")
        pP = mcnemar_exact_p(B, C)

        favoured = x if B > C else (y if C > B else "neither")
        print(f"\n{x} vs {y}   (b = {x}-only solves, c = {y}-only solves)")
        print(f"  seed {seeds[0]} only    : b={b0} c={c0} (discordant {b0 + c0} of {n0})  "
              f"p={p0:.4f}  -> {verdict(p0)}")
        print(f"  pooled ({len(seeds)} seed{'s' if len(seeds) != 1 else ''}) : b={B} c={C} "
              f"(discordant {B + C} of {N})  p={pP:.4f}  -> {verdict(pP)}")
        print(f"  per-seed b/c   : {', '.join(per_seed_bits)}")
        if len(seeds) > 1:
            changed = (p0 < ALPHA) != (pP < ALPHA)
            print(f"  vs seed {seeds[0]} alone: pooling {'CHANGES' if changed else 'does NOT change'} "
                  f"the verdict ({verdict(p0).split(' at')[0].strip()} -> "
                  f"{verdict(pP).split(' at')[0].strip()}); pooled direction favours {favoured}")
    print()


if __name__ == "__main__":
    main()
