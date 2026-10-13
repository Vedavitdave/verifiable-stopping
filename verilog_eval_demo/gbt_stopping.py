"""Gradient-boosted-tree comparison for continuation-success prediction. Exploratory; nothing fitted yet.

Input: the dataset written by stopping_dataset.py (decision states from external-RTL
ACE runs; label = eventual simulation-tested success within the remaining budget;
censored states kept apart). Arms are compared on IDENTICAL labelled rows, holding
out one source project at a time:

  main comparison, all labelled rows
    history              history, code change and budget      (stopping_dataset.HISTORY)
    history_sim          + simulation measurements             (+ SIMULATION)
  exploratory formal comparison, only rows whose task is flagged
  `formal_available_at_evaluation` (the design class could also be checked formally
  at evaluation time); all three arms refitted on that same subset
    history, history_sim, history_sim_formal                   (+ FORMAL)

The training label is always `label`, defined by the dataset's `success_definition`
(formal-gated pilot: Icarus PASS and Yosys EQUIVALENT). Diagnostic columns
(`diagnostic_icarus_pass_later`, `label_formal_audit`) are never used for fitting.

Before any fit, `variance_audit` reports which features actually vary across the
labelled failed states; a feature that never varies cannot help and is reported
as such rather than silently kept.

scikit-learn is imported only inside `evaluate` and is NOT installed on the project
machines today; installing it is a separate decision. Nothing here selects a
stopping threshold, and a good Brier score is not evidence of useful stopping.
Plan and contract: docs/gbt_stopping_scaffold.md.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import stopping_dataset as SD                            # noqa: E402

ARMS = {"history": SD.HISTORY,
        "history_sim": SD.HISTORY + SD.SIMULATION,
        "history_sim_formal": SD.HISTORY + SD.SIMULATION + SD.FORMAL}
MAIN_ARMS = ("history", "history_sim")
FORMAL_SUBSET_ARMS = ("history", "history_sim", "history_sim_formal")

# Fixed, small, not tuned on held-out projects.
PARAMS = {"n_estimators": 100, "learning_rate": 0.05, "max_depth": 2,
          "min_samples_leaf": 10, "random_state": 0}
MIN_PROJECTS = 3


def labelled(dataset: dict, formal_subset: bool = False) -> list:
    rows = [r for r in dataset["rows"] if r["label"] is not None
            and (not formal_subset or r.get("formal_available_at_evaluation") is True)]
    for r in rows:
        for k, v in r["features"].items():
            if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool)
                                  or not math.isfinite(v)):
                raise ValueError(f"{r['run_id']} state {r['state_index']}: {k}={v!r} is not numeric")
    return rows


def variance_audit(dataset: dict, formal_subset: bool = False) -> dict:
    """Per feature, over labelled states: how many are defined and how many distinct
    values occur. `varies` is False when at most one distinct defined value exists."""
    rows = labelled(dataset, formal_subset)
    out = {}
    for name in SD.ALL_FEATURES:
        vals = [r["features"][name] for r in rows if r["features"][name] is not None]
        out[name] = {"defined": len(vals), "of": len(rows), "distinct": len(set(vals)),
                     "varies": len(set(vals)) > 1,
                     "group": ("history" if name in SD.HISTORY else
                               "simulation" if name in SD.SIMULATION else "formal")}
    return out


def evaluate(dataset: dict) -> dict:
    """Main comparison on all labelled rows; exploratory formal comparison on the
    formal-available subset (reported as insufficient if it spans < MIN_PROJECTS)."""
    out = {"main": _compare(labelled(dataset), MAIN_ARMS),
           "variance_audit": variance_audit(dataset),
           "parameters": PARAMS,
           "warning": "Exploratory predictor scoring only. No threshold selected; "
                      "no claim about stopping usefulness."}
    sub = labelled(dataset, formal_subset=True)
    if len({r["project_id"] for r in sub}) >= MIN_PROJECTS:
        out["formal_subset"] = _compare(sub, FORMAL_SUBSET_ARMS)
        out["formal_subset_variance_audit"] = variance_audit(dataset, formal_subset=True)
    else:
        out["formal_subset"] = {"skipped": f"fewer than {MIN_PROJECTS} projects with "
                                           "formal_available_at_evaluation"}
    return out


def _compare(rows: list, arms: tuple) -> dict:
    """Leave one project out; the given arms on the same rows; task-weighted Brier
    against a constant predictor fitted on the training projects only."""
    from sklearn.ensemble import GradientBoostingClassifier   # separate install decision
    from sklearn.impute import SimpleImputer

    projects = sorted({r["project_id"] for r in rows})
    if len(projects) < MIN_PROJECTS:
        raise ValueError(f"need at least {MIN_PROJECTS} projects (a mechanical minimum, "
                         "not evidence of enough data)")
    folds, predictions = [], []
    for project in projects:
        train = [r for r in rows if r["project_id"] != project]
        test = [r for r in rows if r["project_id"] == project]
        if {r["label"] for r in train} != {0, 1}:
            raise ValueError(f"training fold without both outcomes when holding out {project}")
        wsum = sum(r["weight"] for r in train)
        rate = sum(r["weight"] * r["label"] for r in train) / wsum

        def brier(ps):
            return (sum(r["weight"] * (p - r["label"]) ** 2 for r, p in zip(test, ps))
                    / sum(r["weight"] for r in test))
        for arm in arms:
            names = ARMS[arm]
            def matrix(rs):
                return [[math.nan if r["features"][n] is None else float(r["features"][n])
                         for n in names] for r in rs]
            imp = SimpleImputer(strategy="constant", fill_value=0, add_indicator=True,
                                keep_empty_features=True)
            xtr, xte = imp.fit_transform(matrix(train)), imp.transform(matrix(test))
            model = GradientBoostingClassifier(**PARAMS)
            model.fit(xtr, [r["label"] for r in train], sample_weight=[r["weight"] for r in train])
            ps = model.predict_proba(xte)[:, list(model.classes_).index(1)]
            folds.append({"held_out_project": project, "arm": arm, "brier": brier(ps),
                          "constant_brier": brier([rate] * len(test)), "states": len(test),
                          "tasks": len({r["task_id"] for r in test})})
            predictions += [{"run_id": r["run_id"], "state_index": r["state_index"],
                             "project_id": project, "arm": arm, "label": r["label"],
                             "probability": float(p)} for r, p in zip(test, ps)]
    return {"arms": list(arms), "folds": folds, "predictions": predictions}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=["audit", "evaluate"])
    ap.add_argument("dataset", type=pathlib.Path)
    ap.add_argument("output", type=pathlib.Path)
    a = ap.parse_args(argv)
    data = json.loads(a.dataset.read_text())
    result = variance_audit(data) if a.mode == "audit" else evaluate(data)
    with a.output.open("x") as fh:                     # never overwrite a result
        json.dump(result, fh, indent=2, allow_nan=False)
        fh.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
