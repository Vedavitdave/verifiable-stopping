"""Batch driver: run the Reflexion loop over the full VerilogEval problem set.

Reuses run_reflexion_loop.run_problem() unchanged -- no loop logic is duplicated here, and
run_reflexion_loop.py's own behaviour (and the three published step-type baselines) are
untouched. This module only adds the sweep: problem selection, one output directory per
problem, resumability, per-problem crash isolation, and a cross-problem summary.

Layout: results/reflexion_full/<problem_id>/trajectory.jsonl (+ candidates/trial_NNN.v),
one directory per problem -- same per-record schema as a single run_reflexion_loop.py run.

Resumability: a problem is skipped iff its trajectory.jsonl already exists and is non-empty.
This is a simple existence check, not a correctness check -- a trajectory left behind by a
run that crashed mid-problem (so its last record has no termination_reason) is still treated
as "done" and will NOT be retried automatically; delete that problem's directory by hand to
force a rerun. A problem that raised an exception before writing anything has no
trajectory.jsonl at all, so it IS retried on the next invocation.

Run:
  cd ~/Documents/URECA/verifiable-stopping/verilog_eval_demo
  python3 run_reflexion_all.py --problems all --max-trials 5 --out-dir ../results/reflexion_full
  python3 run_reflexion_all.py --problems "Prob0[1-3]*"   # subset via glob on problem_id
"""
import argparse
import fnmatch
import hashlib
import json
import pathlib
import re
import time
import traceback
from typing import Optional

from run_reflexion_loop import MAX_TRIALS, MODEL, PROB_DIR, SEED, TEMPERATURE, run_problem

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DEFAULT_OUT_DIR = REPO_ROOT / "results" / "reflexion_full"


def discover_problems(pattern: str) -> list[str]:
    names = sorted(f.name[: -len("_prompt.txt")] for f in PROB_DIR.glob("*_prompt.txt"))
    if pattern == "all":
        return names
    return sorted(n for n in names if fnmatch.fnmatch(n, pattern))


def is_done(trajectory_path: pathlib.Path) -> bool:
    return trajectory_path.exists() and trajectory_path.stat().st_size > 0


def run_all(problem_ids: list[str], max_trials: int, temperature: float, seed: int, out_dir: pathlib.Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    run_count = 0
    solved_count = 0
    skipped = 0
    errored = 0

    for i, pid in enumerate(problem_ids, 1):
        prob_dir = out_dir / pid
        candidates_dir = prob_dir / "candidates"
        trajectory_path = prob_dir / "trajectory.jsonl"

        if is_done(trajectory_path):
            skipped += 1
            print(f"[{i}/{len(problem_ids)}] {pid:32} SKIP (trajectory already exists)")
            continue

        candidates_dir.mkdir(parents=True, exist_ok=True)
        base_prompt = (PROB_DIR / f"{pid}_prompt.txt").read_text()
        test_path = PROB_DIR / f"{pid}_test.sv"
        ref_path = PROB_DIR / f"{pid}_ref.sv"

        t0 = time.time()
        try:
            records = run_problem(
                problem_id=pid, run_id=pid, seed=seed,
                max_trials=max_trials, temperature=temperature,
                base_prompt=base_prompt, test_path=test_path, ref_path=ref_path,
                candidates_dir=candidates_dir, trajectory_path=trajectory_path,
            )
        except Exception as exc:  # noqa: BLE001 -- one bad problem must never kill the sweep
            errored += 1
            print(f"[{i}/{len(problem_ids)}] {pid:32} ERROR: {exc!r}")
            traceback.print_exc()
            continue

        elapsed = time.time() - t0
        run_count += 1
        passed = any(r["pass"] for r in records)
        solved_count += passed
        bar = "".join("P" if r["pass"] else "." for r in records)
        running_rate = solved_count / run_count
        print(f"[{i}/{len(problem_ids)}] {pid:32} [{bar:5}] {records[-1]['termination_reason']:22} "
              f"{elapsed:6.1f}s   running solve-rate: {solved_count}/{run_count} = {running_rate:.1%}")

    print(f"\nthis invocation: {run_count} run, {skipped} skipped (resumed), {errored} errored "
          f"out of {len(problem_ids)} selected")


# ---------------------------------------------------------------------------------------
# Cross-problem analysis, computed from whatever trajectory.jsonl files exist under out_dir
# (this invocation's fresh runs plus anything left from earlier invocations) -- entirely a
# read of already-logged fields (candidate_path, compile_output, reflection); no changes to
# run_reflexion_loop.py's record schema were needed for any of this.
# ---------------------------------------------------------------------------------------

_COMPILE_LINE_RE = re.compile(r":(\d+):\s*(?:error|syntax error)", re.IGNORECASE)
_REFLECTION_LINE_RE = re.compile(r"\bline\s*[#:]?\s*(\d+)\b", re.IGNORECASE)


def _sha256_of_file(path: pathlib.Path) -> Optional[str]:
    try:
        content = path.read_text()
    except OSError:
        return None
    return hashlib.sha256(content.strip().encode()).hexdigest()


def _compiler_error_line(compile_output: Optional[str]) -> Optional[int]:
    if not compile_output:
        return None
    m = _COMPILE_LINE_RE.search(compile_output)
    return int(m.group(1)) if m else None


def _reflection_cited_line(reflection: Optional[dict]) -> Optional[int]:
    if not reflection:
        return None
    text = " ".join(str(reflection.get(k) or "") for k in ("observed_problem", "root_cause", "recommended_change"))
    m = _REFLECTION_LINE_RE.search(text)
    return int(m.group(1)) if m else None


def analyze(out_dir: pathlib.Path) -> None:
    trajectory_files = sorted(out_dir.glob("*/trajectory.jsonl"))
    completed = []
    for tf in trajectory_files:
        lines = [json.loads(l) for l in tf.read_text().splitlines() if l.strip()]
        if lines and lines[-1].get("termination_reason") is not None:
            completed.append((tf.parent.name, lines))

    print("\n" + "=" * 78)
    print(f"REFLEXION FULL-SWEEP SUMMARY  ({len(completed)} completed problems under {out_dir})")
    print("=" * 78)
    if not completed:
        print("no completed trajectories to analyze yet.")
        return

    n = len(completed)
    solved = [(pid, recs) for pid, recs in completed if any(r["pass"] for r in recs)]
    print(f"solve rate: {len(solved)}/{n} = {len(solved) / n:.1%}")

    dist: dict[int, int] = {}
    for pid, recs in solved:
        t = next(r["trial_number"] for r in recs if r["pass"])
        dist[t] = dist.get(t, 0) + 1
    print("\nsolved-at-trial distribution:")
    for t in range(1, max([*dist.keys(), 0]) + 1):
        print(f"  trial {t}: {dist.get(t, 0)}")
    print(f"  unsolved (exhausted trials): {n - len(solved)}")

    # limit-cycle detection: a repeated candidate hash within one problem's trials
    multi_trial = [(pid, recs) for pid, recs in completed if len(recs) > 1]
    cycled = 0
    for pid, recs in multi_trial:
        hashes = [h for h in (_sha256_of_file(REPO_ROOT / r["candidate_path"]) for r in recs) if h]
        if len(hashes) != len(set(hashes)):
            cycled += 1
    cycle_rate = (cycled / len(multi_trial)) if multi_trial else 0.0
    print(f"\nlimit-cycle rate (repeated candidate hash within a run): "
          f"{cycled}/{len(multi_trial)} multi-trial problems = {cycle_rate:.1%}")

    # reflection-cited line number vs. compiler-error line number
    compile_error_records = [r for _, recs in completed for r in recs if not r["compile_ok"]]
    with_compiler_line = [(r, _compiler_error_line(r["compile_output"])) for r in compile_error_records]
    with_compiler_line = [(r, cl) for r, cl in with_compiler_line if cl is not None]
    both_cited = [(r, cl, _reflection_cited_line(r.get("reflection"))) for r, cl in with_compiler_line]
    both_cited = [(r, cl, rl) for r, cl, rl in both_cited if rl is not None]
    matches = sum(1 for _, cl, rl in both_cited if cl == rl)
    print("\nreflection-cited line vs. compiler-error line:")
    print(f"  compile-error trials with a parseable compiler line number: {len(with_compiler_line)}")
    print(f"  ...of those, the reflection also cited a line number: {len(both_cited)}")
    if both_cited:
        print(f"  ...of those, the line numbers matched: {matches}/{len(both_cited)} = {matches / len(both_cited):.1%}")
    else:
        print("  (no comparable cases -- the reflect prompt doesn't explicitly ask for a line number, "
              "so the model rarely volunteers one)")
    print()


def parse_args():
    p = argparse.ArgumentParser(description="Batch-run the Reflexion loop over the full VerilogEval problem set.")
    p.add_argument("--problems", default="all", help='"all", or a glob matched against problem_id (e.g. "Prob0[1-3]*")')
    p.add_argument("--max-trials", type=int, default=MAX_TRIALS)
    p.add_argument("--temperature", type=float, default=TEMPERATURE)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    return p.parse_args()


def main():
    args = parse_args()
    out_dir = pathlib.Path(args.out_dir)
    problem_ids = discover_problems(args.problems)
    if not problem_ids:
        raise SystemExit(f"no problems matched --problems {args.problems!r}")

    print(f"Reflexion full sweep: {len(problem_ids)} problem(s) matching {args.problems!r} | "
          f"up to {args.max_trials} trials/problem @ temp {args.temperature} seed {args.seed} | {MODEL}\n")

    run_all(problem_ids, args.max_trials, args.temperature, args.seed, out_dir)
    analyze(out_dir)


if __name__ == "__main__":
    main()
