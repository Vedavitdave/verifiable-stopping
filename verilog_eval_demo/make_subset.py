"""Build a stratified ~30-problem subset of the 156 for fast iteration.

Anupam asked for a subset diverse by failure type, difficulty and design type, so
that policy/value-model experiments turn around in minutes instead of hours.

Stratification axes (all derived from data already on disk):

  design_type   from the REFERENCE solution (`*_ref.sv`), never from a model
                candidate -- a wrong candidate must not decide the problem's class.
                  fsm          : has a state register / next_state / case over states
                  sequential   : has always @(posedge ...)
                  combinational: otherwise
  failure_mode  the modal trial-1 outcome across the 12 (arm, seed) runs:
                  compile / functional / solved_t1
  difficulty    solve rate across all 12 runs, banded:
                  hard <=1/12, medium <=6/12, easy >6/12

Selection is proportional to the population within each (design_type, difficulty)
cell, with deterministic tie-breaking by problem_id so the subset is reproducible.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROBLEMS = ROOT / "verilog_eval_demo" / "problems"


def design_type(problem_id: str) -> str:
    ref = PROBLEMS / f"{problem_id}_ref.sv"
    if not ref.exists():
        return "unknown"
    src = ref.read_text(errors="replace")
    src = re.sub(r"/\*.*?\*/|//[^\n]*", " ", src, flags=re.S)
    low = src.lower()
    seq = bool(re.search(r"always\s*@\s*\(\s*(posedge|negedge)", low))
    fsm = bool(re.search(r"\b(next_state|state\s*<=|current_state)\b", low)) or (
        seq and "case" in low and re.search(r"\bstate\b", low))
    if fsm:
        return "fsm"
    return "sequential" if seq else "combinational"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default="results/features.jsonl")
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--out", default="verilog_eval_demo/subset30.json")
    args = ap.parse_args()

    rows = [json.loads(l) for l in (ROOT / args.features).open()]

    runs = collections.defaultdict(list)
    for r in rows:
        runs[(r["problem_id"], r["arm"], r["seed"])].append(r)
    for k in runs:
        runs[k].sort(key=lambda r: r["trial_number"])

    prob = collections.defaultdict(lambda: {"solved": 0, "runs": 0, "t1": collections.Counter()})
    for (pid, arm, seed), tr in runs.items():
        p = prob[pid]
        p["runs"] += 1
        p["solved"] += int(any(r["pass"] for r in tr))
        first = tr[0]
        if first["pass"]:
            p["t1"]["solved_t1"] += 1
        elif first["stage"] == "compile_error":
            p["t1"]["compile"] += 1
        else:
            p["t1"]["functional"] += 1

    meta = {}
    for pid, p in prob.items():
        rate = p["solved"] / p["runs"] if p["runs"] else 0.0
        band = "hard" if p["solved"] <= 1 else ("medium" if p["solved"] <= 6 else "easy")
        meta[pid] = {
            "problem_id": pid,
            "design_type": design_type(pid),
            "difficulty": band,
            "solve_rate": round(rate, 3),
            "solved_runs": p["solved"],
            "total_runs": p["runs"],
            "modal_trial1": p["t1"].most_common(1)[0][0] if p["t1"] else "unknown",
        }

    cells = collections.defaultdict(list)
    for pid, m in meta.items():
        cells[(m["design_type"], m["difficulty"])].append(pid)
    for c in cells:
        cells[c].sort()

    total = len(meta)
    # largest-remainder apportionment, so small cells still get a seat
    quota = {c: args.n * len(v) / total for c, v in cells.items()}
    take = {c: int(q) for c, q in quota.items()}
    for c in cells:
        if take[c] == 0 and len(cells[c]) > 0:
            take[c] = 1
    while sum(take.values()) > args.n:
        c = max((c for c in take if take[c] > 1), key=lambda c: take[c] - quota[c], default=None)
        if c is None:
            break
        take[c] -= 1
    while sum(take.values()) < args.n:
        c = max(cells, key=lambda c: (quota[c] - take[c], -take[c]))
        if take[c] >= len(cells[c]):
            cells_left = [x for x in cells if take[x] < len(cells[x])]
            if not cells_left:
                break
            c = max(cells_left, key=lambda x: quota[x] - take[x])
        take[c] += 1

    chosen = []
    for c, v in sorted(cells.items()):
        # spread within the cell by solve rate so we don't take 5 near-identical problems
        v_sorted = sorted(v, key=lambda p: (meta[p]["solve_rate"], p))
        k = min(take[c], len(v_sorted))
        if k <= 0:
            continue
        step = len(v_sorted) / k
        chosen += [v_sorted[min(int(i * step), len(v_sorted) - 1)] for i in range(k)]
    chosen = sorted(set(chosen))

    out = {
        "n": len(chosen),
        "generated_from": args.features,
        "problems": [meta[p] for p in chosen],
    }
    (ROOT / args.out).write_text(json.dumps(out, indent=2) + "\n")

    def dist(pids, key):
        return dict(collections.Counter(meta[p][key] for p in pids))

    allp = sorted(meta)
    print(f"selected {len(chosen)} of {total} problems -> {args.out}\n")
    for key in ["design_type", "difficulty", "modal_trial1"]:
        full = dist(allp, key)
        sub = dist(chosen, key)
        print(f"  {key}")
        for k in sorted(set(full) | set(sub)):
            fp = 100 * full.get(k, 0) / len(allp)
            sp = 100 * sub.get(k, 0) / len(chosen)
            print(f"    {k:16s} full {full.get(k,0):4d} ({fp:4.1f}%)   subset {sub.get(k,0):3d} ({sp:4.1f}%)")
        print()
    print("  chosen:", ", ".join(chosen))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
