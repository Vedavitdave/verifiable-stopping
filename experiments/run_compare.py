"""Compare stopping policies on the synthetic task.

Produces:
  - a printed summary table
  - results/summary.csv
  - results/cost_vs_accuracy.png  (the cost-vs-accuracy comparison)

This is the P0 deliverable: it shows the evaluation skeleton and already
demonstrates the project's core claim in miniature — that a value-based rule
lands closer to the optimal stop than a confidence-based one that is fooled by
trajectory length.
"""
from __future__ import annotations
import os
import sys
import csv

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.harness import evaluate
from src.policies import (
    FixedBudget, ConfidenceThreshold, TrajectoryStability, OracleValue, ExplicitValueStub,
)

GAMMA = 0.98
N = 600
RESULTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "results")
os.makedirs(RESULTS, exist_ok=True)


def main():
    # rivals named in the research question
    policies = []
    policies += [FixedBudget(k) for k in (2, 4, 6, 8, 10)]
    policies += [ConfidenceThreshold(tau) for tau in (0.55, 0.75, 0.90, 0.97)]
    policies += [TrajectoryStability(window=2)]
    policies += [ExplicitValueStub(gamma=GAMMA)]     # <-- the project's contribution (stub)
    policies += [OracleValue(gamma=GAMMA)]           # <-- upper bound

    results = [evaluate(p, n_episodes=N, gamma=GAMMA, seed=0) for p in policies]

    # ---- table ----
    header = f"{'policy':<22}{'success':>9}{'avg_steps':>11}{'discounted':>12}{'opt_gap':>9}"
    print(header)
    print("-" * len(header))
    for r in results:
        print(f"{r['policy']:<22}{r['success_rate']:>9.3f}{r['avg_steps']:>11.2f}"
              f"{r['discounted']:>12.3f}{r['opt_gap']:>9.2f}")

    # ---- csv ----
    with open(os.path.join(RESULTS, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["policy", "success_rate", "avg_steps",
                                          "discounted", "opt_gap", "n"])
        w.writeheader()
        for r in results:
            w.writerow(r)

    # ---- plot: cost (avg steps) vs accuracy (success rate) ----
    def group(pred):
        return [r for r in results if pred(r["policy"])]

    fig, ax = plt.subplots(figsize=(7.2, 4.8))

    fixed = group(lambda n: n.startswith("fixed"))
    conf = group(lambda n: n.startswith("confidence"))
    ax.plot([r["avg_steps"] for r in fixed], [r["success_rate"] for r in fixed],
            "-o", color="#888780", label="fixed budget (length)")
    ax.plot([r["avg_steps"] for r in conf], [r["success_rate"] for r in conf],
            "-o", color="#2a78d6", label="confidence-based")

    for r in group(lambda n: n.startswith("stable")):
        ax.scatter(r["avg_steps"], r["success_rate"], color="#eda100", s=90,
                   zorder=5, label="trajectory stability")
    for r in group(lambda n: n.startswith("explicit-value")):
        ax.scatter(r["avg_steps"], r["success_rate"], color="#1baf7a", s=130,
                   marker="*", zorder=6, label="explicit-value (stub)")
    for r in group(lambda n: n.startswith("oracle")):
        ax.scatter(r["avg_steps"], r["success_rate"], color="#d85a30", s=110,
                   marker="D", zorder=6, label="oracle-value (upper bound)")

    ax.set_xlabel("cost  (avg steps to stop)")
    ax.set_ylabel("accuracy  (success rate)")
    ax.set_title("Stopping policies: cost vs accuracy")
    ax.grid(True, color="#e1e0d9")
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    out = os.path.join(RESULTS, "cost_vs_accuracy.png")
    fig.savefig(out, dpi=130)
    print(f"\nsaved {out}")
    print(f"saved {os.path.join(RESULTS, 'summary.csv')}")


if __name__ == "__main__":
    main()
