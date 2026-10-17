"""Objective readiness check for the FIRST exploratory GBT fit (D-95). Computes, never fits.

Reads a stopping_dataset (v5) build and reports, for two state scopes:

  all_states        every decision state (language rejects, compile failures and checked
                    candidates) -- the decisions a whole-loop stopping rule actually faces;
  after_evaluated   only states that follow a candidate Icarus and Yosys actually checked --
                    a narrower model of functional-repair continuations.

Restricting fitting to after_evaluated states changes WHICH decisions the model covers: it says
nothing about whether to continue after a language reject or a compile failure, so a whole-loop
policy built on it needs a separate rule for those states. Whole-loop evaluation therefore keeps
every state type; the scope is a fitting choice, reported, never silently applied.

Criteria (all must hold; thresholds are constants below, fixed before any fit):
  R1 one collection contract (no pooled gate contracts)
  R2 >= MIN_PROJECTS projects with labelled states, from >= MIN_SOURCES sources
  R3 both outcomes across projects: >= MIN_PROJECTS_PER_LABEL projects and >= MIN_RUNS_PER_LABEL
     runs with a positive state, and the same for negative states (runs, not rows)
  R4 project-separated testing: every leave-one-project-out training split has both labels,
     and >= MIN_TEST_PROJECTS_BOTH held-out projects contain both labels
  R5 repeated states handled: duplicate groups identified; fitting weight divides each group's
     weight among its rows (dedupe_weight) and the report shows the effective state count
  R6 no project dominates: no project carries more than MAX_PROJECT_SHARE of the total weight
  R7 censoring reported (censored states are never labelled)
"""
from __future__ import annotations

import json
import pathlib
import sys

MIN_PROJECTS = 6
MIN_SOURCES = 2
MIN_PROJECTS_PER_LABEL = 4
MIN_RUNS_PER_LABEL = 10
MIN_TEST_PROJECTS_BOTH = 3
MAX_PROJECT_SHARE = 0.34
SCOPES = ("all_states", "after_evaluated")


def scoped(rows: list, scope: str) -> list:
    rows = [r for r in rows if r["label"] is not None]
    if scope == "after_evaluated":
        rows = [r for r in rows if (r.get("diagnostics") or {}).get("phase") == "after_evaluated"]
    return rows


def dedupe_weights(rows: list) -> dict:
    """Weight per row after splitting each duplicate group's weight among its members."""
    groups = {}
    for r in rows:
        g = (r.get("diagnostics") or {}).get("duplicate_group")
        if g:
            groups.setdefault(g, []).append(r)
    w = {}
    for r in rows:
        g = (r.get("diagnostics") or {}).get("duplicate_group")
        w[(r["run_id"], r["state_index"])] = r["weight"] / (len(groups[g]) if g else 1)
    return w


def check_scope(data: dict, scope: str) -> dict:
    rows = scoped(data["rows"], scope)
    projects = sorted({r["project_id"] for r in rows})
    sources = sorted({r["source"] for r in rows})
    by_label = {lab: [r for r in rows if r["label"] == lab] for lab in (0, 1)}
    proj_label = {lab: sorted({r["project_id"] for r in by_label[lab]}) for lab in (0, 1)}
    run_label = {lab: sorted({r["run_id"] for r in by_label[lab]}) for lab in (0, 1)}
    folds_ok, test_both = [], []
    for p in projects:
        train = {r["label"] for r in rows if r["project_id"] != p}
        folds_ok.append(train == {0, 1})
        if {r["label"] for r in rows if r["project_id"] == p} == {0, 1}:
            test_both.append(p)
    w = dedupe_weights(rows)
    total = sum(w.values()) or 1.0
    share = {p: round(sum(v for (rid, _), v in w.items()
                          if next(r for r in rows if r["run_id"] == rid)["project_id"] == p) / total, 3)
             for p in projects}
    dup_rows = sum(1 for r in rows if (r.get("diagnostics") or {}).get("duplicate_group"))
    checks = {
        "R1_one_contract": len(data.get("gate_contracts") or []) == 1 and not data.get("contract_pooling"),
        "R2_projects_sources": len(projects) >= MIN_PROJECTS and len(sources) >= MIN_SOURCES,
        "R3_both_outcomes": all(len(proj_label[l]) >= MIN_PROJECTS_PER_LABEL and len(run_label[l]) >= MIN_RUNS_PER_LABEL
                                for l in (0, 1)),
        "R4_project_separated": bool(projects) and all(folds_ok) and len(test_both) >= MIN_TEST_PROJECTS_BOTH,
        "R5_repeats_handled": all("diagnostics" in r for r in rows),
        "R6_no_dominant_project": bool(share) and max(share.values()) <= MAX_PROJECT_SHARE,
        "R7_censoring_reported": "censored_states" in data,
    }
    return {"scope": scope, "ready": all(checks.values()), "checks": checks,
            "counts": {"labelled_states": len(rows), "positive": len(by_label[1]), "negative": len(by_label[0]),
                       "projects": projects, "sources": sources,
                       "projects_with_positive": proj_label[1], "projects_with_negative": proj_label[0],
                       "runs_with_positive": len(run_label[1]), "runs_with_negative": len(run_label[0]),
                       "held_out_projects_with_both_labels": test_both,
                       "folds_with_both_labels_in_training": f"{sum(folds_ok)}/{len(folds_ok)}",
                       "rows_in_duplicate_groups": dup_rows,
                       "effective_states_after_dedupe": round(sum(1 / len([x for x in rows if (x.get('diagnostics') or {}).get('duplicate_group') == (r.get('diagnostics') or {}).get('duplicate_group')])
                                                                  if (r.get('diagnostics') or {}).get('duplicate_group') else 1 for r in rows), 1),
                       "weight_share_by_project": share, "censored_states": data.get("censored_states")},
            "thresholds": {"projects": MIN_PROJECTS, "sources": MIN_SOURCES, "projects_per_label": MIN_PROJECTS_PER_LABEL,
                           "runs_per_label": MIN_RUNS_PER_LABEL, "held_out_projects_with_both": MIN_TEST_PROJECTS_BOTH,
                           "max_project_weight_share": MAX_PROJECT_SHARE}}


def readiness(data: dict) -> dict:
    if not str(data.get("schema", "")).startswith("stopping_dataset/v5"):
        raise ValueError("readiness needs a stopping_dataset/v5 build (diagnostics and contract fields)")
    return {"schema": "fit_readiness/v1", "scopes": {s: check_scope(data, s) for s in SCOPES},
            "note": "all_states covers every decision the loop faces; after_evaluated covers functional-repair "
                    "continuations only. Whole-loop evaluation keeps every state type."}


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("dataset", type=pathlib.Path)
    a = ap.parse_args(argv)
    r = readiness(json.loads(a.dataset.read_text()))
    print(json.dumps({s: {"ready": v["ready"], "checks": v["checks"]} for s, v in r["scopes"].items()}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
