"""Cross-arm comparison: latest (control) vs memory vs escalate, plus the original
155-problem Reflexion run (results/reflexion_full) as a reference point.

Reads:
  results/escalation/latest/<problem_id>/trajectory.jsonl
  results/escalation/memory/<problem_id>/trajectory.jsonl
  results/escalation/escalate/<problem_id>/trajectory.jsonl
  results/reflexion_full/<problem_id>/trajectory.jsonl   (reference; older schema -- no
                                                            per-record arm/rung/candidate_hash
                                                            fields, so its cycle rate falls
                                                            back to hashing the candidate .v
                                                            files on disk, same approach as
                                                            run_reflexion_all.py's analyze())

For each source, reports: solve rate, solved-at-trial distribution, CYCLE RATE under BOTH
definitions -- exact (byte-identical candidate, whitespace-trimmed) and normalised
(candidate_hash_norm: also comment- and whitespace-insensitive, so a cosmetic reformat of a
previously-tried answer still counts as the repeat it is) -- total tokens (every input+output
token across generation/reflection/reasoning calls, all from real Ollama counts, never
estimated), and tokens-per-solved-problem -- solve rate at equal cost, the real comparison.
Exact hashing UNDERCOUNTS cycling; both are shown so the gap is visible, not hidden.

Run:
  cd ~/Documents/URECA/verifiable-stopping/verilog_eval_demo
  python3 compare_arms.py
  python3 compare_arms.py --escalation-root ../results/escalation --reflexion-full ../results/reflexion_full
"""
import argparse
import hashlib
import json
import pathlib
from typing import Optional

from run_escalation_loop import normalize_code

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DEFAULT_ESCALATION_ROOT = REPO_ROOT / "results" / "escalation"
DEFAULT_REFLEXION_FULL = REPO_ROOT / "results" / "reflexion_full"

ARMS = ("latest", "memory", "escalate")


def _hashes_of_file(path: pathlib.Path) -> Optional[tuple[str, str]]:
    """(exact_hash, normalised_hash) for a candidate .v file, or None if unreadable.
    exact = whitespace-trimmed; normalised = comment/whitespace-insensitive (normalize_code,
    the same canonicalisation run_escalation_loop uses for cycle detection)."""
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


def load_completed(root: pathlib.Path) -> list[tuple[str, list[dict]]]:
    """root/<problem_id>/trajectory.jsonl -> [(problem_id, records), ...], for trajectories
    whose last record has a termination_reason set (i.e. actually finished, not left behind
    by a run that crashed mid-problem)."""
    completed = []
    for tf in sorted(root.glob("*/trajectory.jsonl")):
        lines = [json.loads(l) for l in tf.read_text().splitlines() if l.strip()]
        if lines and lines[-1].get("termination_reason") is not None:
            completed.append((tf.parent.name, lines))
    return completed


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
    """(had_exact_cycle, had_normalised_cycle) for one problem's records.

    New schema carries per-record candidate_hash (exact) and candidate_hash_norm; a run
    predating candidate_hash_norm, or the older results/reflexion_full schema (no per-record
    hashes at all), falls back to re-hashing the candidate .v files on disk -- exact AND
    normalised -- the same approach as run_reflexion_all.py's analyze()."""
    has_norm = records and all(r.get("candidate_hash_norm") is not None for r in records)
    has_exact = records and all(r.get("candidate_hash") is not None for r in records)
    if has_norm and has_exact:
        return (_has_dup([r["candidate_hash"] for r in records]),
                _has_dup([r["candidate_hash_norm"] for r in records]))
    # older schema (results/reflexion_full: no per-record hashes; or a pre-candidate_hash_norm
    # escalate run) -- re-hash the candidate .v files on disk, exact AND normalised, the same
    # approach as run_reflexion_all.py's analyze()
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
    cycle_rate_exact = (cycled_exact / m) if m else 0.0
    cycle_rate_norm = (cycled_norm / m) if m else 0.0

    total_tokens = sum(_record_tokens(r) for _, recs in completed for r in recs)
    tokens_per_solved = (total_tokens / len(solved)) if solved else None

    return {
        "label": label, "n": n, "n_solved": len(solved), "solve_rate": solve_rate,
        "solved_at_trial": dist, "n_multi_trial": m,
        "n_cycled_exact": cycled_exact, "n_cycled_norm": cycled_norm,
        "cycle_rate_exact": cycle_rate_exact, "cycle_rate_norm": cycle_rate_norm,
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


def parse_args():
    p = argparse.ArgumentParser(description="Compare the latest/memory/escalate arms (plus the reflexion_full reference).")
    p.add_argument("--escalation-root", default=str(DEFAULT_ESCALATION_ROOT))
    p.add_argument("--reflexion-full", default=str(DEFAULT_REFLEXION_FULL))
    return p.parse_args()


def main():
    args = parse_args()
    escalation_root = pathlib.Path(args.escalation_root)
    reflexion_full = pathlib.Path(args.reflexion_full)

    summaries = []

    if reflexion_full.exists():
        completed = load_completed(reflexion_full)
        summaries.append(summarize(
            "reflexion_full (ref: 155-problem arm-A run)", completed, REPO_ROOT,
        ))
    else:
        print(f"(skipping reflexion_full reference -- {reflexion_full} not found)")

    for arm in ARMS:
        arm_dir = escalation_root / arm
        if not arm_dir.exists():
            print(f"(skipping arm {arm!r} -- {arm_dir} not found; run `run_escalation_loop.py --arm {arm}` first)")
            continue
        completed = load_completed(arm_dir)
        summaries.append(summarize(f"arm: {arm}", completed, REPO_ROOT))

    for s in summaries:
        print_summary(s)

    if len(summaries) > 1:
        print("\n" + "=" * 78)
        print("SIDE-BY-SIDE  (the real comparison: solve rate at equal cost)")
        print("=" * 78)
        print(f"{'source':52} {'solve rate':>11} {'cycle (exact)':>14} {'cycle (norm)':>13} {'tok/solved':>12}")
        for s in summaries:
            tps = f"{s['tokens_per_solved']:,.0f}" if s["tokens_per_solved"] is not None else "n/a"
            print(f"{s['label']:52} {s['solve_rate']:>10.1%} {s['cycle_rate_exact']:>13.1%} "
                  f"{s['cycle_rate_norm']:>12.1%} {tps:>12}")
        print()


if __name__ == "__main__":
    main()
