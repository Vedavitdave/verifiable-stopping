"""Read-only review of a finished pilot batch (written for pilot-a2-r1, D-93).

It never writes inside the batch directory, never calls a model and never runs Icarus or Yosys.
It reads the trajectories, the recorded checker artifacts, the adapter dataset and the pinned
task packages, and reports:

  - inventory:   every file in the batch and its logs re-hashed against the recorded inventory;
  - outcomes:    each candidate classified as language_reject / compile_failure / evaluated;
  - language:    constructs, recurrence after the notice, and what followed each rejection;
  - repair:      functional-repair evidence (evaluated candidates only), kept apart from
                 compatibility learning (getting past the language restriction);
  - formal_cost: checker time per candidate, and for each UNKNOWN which step the recorded
                 artifacts show was cut off (diagnostic only; verdicts stay as recorded);
  - structure:   a token-level report of continuous assignments (multiple drivers, outputs that
                 read themselves) and what Yosys elaborated the candidate to;
  - labels:      label/censoring audit, independent task/project/run counts, weights, duplicate
                 states, and states where an Icarus-only diagnostic
                 differs from the label (a counterfactual, not label errors);
  - coverage:    how much of each task's input space the pinned vectors exercise.

    python3 verilog_eval_demo/pilot_review.py results/ace/pilot_batch_a2 pilot-a2-r1
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import pathlib
import re
import sys

try:
    from verilog_eval_demo import language_contract as LC
except ImportError:                                     # run as a script from the repo root
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    from verilog_eval_demo import language_contract as LC

REPO = pathlib.Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- inventory
def hash_tree(root: pathlib.Path, rel_dirs) -> dict:
    out = {}
    for d in rel_dirs:
        for p in sorted((root / d).rglob("*")):
            if p.is_file():
                out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def verify_inventory(root: pathlib.Path, inventory: pathlib.Path, rel_dirs) -> dict:
    recorded = {}
    for line in inventory.read_text().splitlines():
        h, path = line.split(None, 1)
        recorded[path.strip()] = h
    now = hash_tree(root, rel_dirs)
    changed = sorted(p for p in recorded if p in now and now[p] != recorded[p])
    missing = sorted(p for p in recorded if p not in now)
    added = sorted(p for p in now if p not in recorded)
    return {"recorded": len(recorded), "now": len(now), "changed": changed, "missing": missing,
            "added": added, "ok": not (changed or missing or added)}


# ---------------------------------------------------------------- trajectories
def load_runs(batch: pathlib.Path) -> dict:
    runs = {}
    for tj in sorted(batch.glob("seed_*/*/trajectory.jsonl")):
        run = str(tj.parent.relative_to(batch))
        recs = [json.loads(l) for l in tj.read_text().splitlines() if l.strip()]
        runs[run] = {"dir": tj.parent,
                     "iterations": [r for r in recs if r.get("record_type") == "iteration"],
                     "terminal": next((r for r in recs if r.get("record_type") == "termination"), None)}
    return runs


def classify(rec: dict) -> dict:
    fg = rec.get("formal_gate") or {}
    dec = fg.get("decision")
    lang = fg.get("language")
    f = fg.get("formal") or {}
    if dec == "language_reject":
        kind = "language_reject"
    elif not rec.get("compile_ok"):
        kind = "compile_failure"
    else:
        kind = "evaluated"
    return {"iteration": rec["iteration"], "hash": rec.get("candidate_hash"), "kind": kind,
            "decision": dec, "action": rec.get("coordinator_action"),
            "constructs": sorted({v["construct"] for v in lang["violations"]}) if lang else [],
            "violations": len(lang["violations"]) if lang else 0,
            "sim_pass": fg.get("sim_pass") if fg else rec.get("sim_pass"),
            "icarus": (fg.get("icarus_metric") or {}).get("tier_name") if fg else None,
            "formal": f.get("result"), "formal_reason": f.get("reason"),
            "formal_error": f.get("error"), "formal_s": f.get("elapsed_s"),
            "replay_confirmed": f.get("replay_confirmed"),
            "candidate_path": rec.get("candidate_path")}


def outcomes(runs: dict) -> dict:
    return {run: [classify(r) for r in v["iterations"]] for run, v in runs.items()}


# ---------------------------------------------------------------- language rejections
def language_analysis(seq: dict) -> dict:
    rejects = [(run, c) for run, cs in seq.items() for c in cs if c["kind"] == "language_reject"]
    constructs = collections.Counter(k for _, c in rejects for k in c["constructs"])
    after = collections.Counter()
    repeat_construct = 0
    for cs in seq.values():
        for a, b in zip(cs, cs[1:]):
            if a["kind"] != "language_reject":
                continue
            after[b["kind"]] += 1
            if b["kind"] == "language_reject" and set(a["constructs"]) & set(b["constructs"]):
                repeat_construct += 1
    hash_runs = collections.defaultdict(set)
    for run, c in rejects:
        hash_runs[c["hash"]].add(run)
    per_run = {}
    for run, cs in seq.items():
        n = sum(c["kind"] == "language_reject" for c in cs)
        if not n:
            continue
        first_eval = next((c["iteration"] for c in cs if c["kind"] == "evaluated"), None)
        per_run[run] = {
            "candidates": len(cs), "language_rejects": n,
            "compile_failures": sum(c["kind"] == "compile_failure" for c in cs),
            "evaluated": sum(c["kind"] == "evaluated" for c in cs),
            "first_evaluated_iteration": first_eval,
            "language_rejects_after_first_evaluated":
                sum(1 for c in cs if first_eval and c["iteration"] > first_eval and c["kind"] == "language_reject"),
            "budget_share_language": round(n / len(cs), 3),
            "sequence": [("L:" + "+".join(c["constructs"])) if c["kind"] == "language_reject"
                         else ("C" if c["kind"] == "compile_failure" else f"E:{c['decision']}") for c in cs]}
    return {"records": len(rejects), "distinct_candidates": len(hash_runs),
            "shared_across_runs": {h[:12]: sorted(r) for h, r in hash_runs.items() if len(r) > 1},
            "candidates_containing": dict(constructs.most_common()),
            "violations": sum(c["violations"] for _, c in rejects),
            "next_after_reject": dict(after), "next_reject_repeats_a_construct": repeat_construct,
            "per_run": per_run}


def repair_analysis(seq: dict) -> dict:
    out = {}
    for run, cs in seq.items():
        ev = [c for c in cs if c["kind"] == "evaluated"]
        solved = bool(ev) and ev[-1]["decision"] == "accept"
        failing_before = sum(1 for c in ev if c["decision"] != "accept")
        out[run] = {"evaluated": len(ev), "failing_evaluated": failing_before,
                    "first_evaluated_accepted": bool(ev) and ev[0]["decision"] == "accept",
                    "repaired_after_functional_failure": solved and failing_before > 0,
                    "evaluated_decisions": [c["decision"] for c in ev]}
    tot = lambda k: sum(v[k] for v in out.values())
    return {"per_run": out,
            "evaluated_candidates": tot("evaluated"),
            "failing_evaluated_candidates": tot("failing_evaluated"),
            "runs_repaired_after_functional_failure": sum(v["repaired_after_functional_failure"] for v in out.values()),
            "runs_solved_on_first_evaluated_candidate": sum(v["first_evaluated_accepted"] for v in out.values())}


# ---------------------------------------------------------------- checker cost and UNKNOWN artifacts
_YOSYS_TIME = re.compile(r"Logfile hash: \w+, time: ([0-9.]+)s")


def _local(path_str: str, batch: pathlib.Path, run: str) -> pathlib.Path | None:
    if not path_str:
        return None
    name = pathlib.Path(path_str).name
    p = batch / run / "candidates" / name
    return p if p.exists() else None


def unknown_artifacts(batch: pathlib.Path, run: str, c: dict) -> dict:
    cand = _local(c["candidate_path"], batch, run)
    if cand is None:
        return {"available": False}
    chk = cand.parent / (cand.stem + "_formal") / "check"
    logs = {p.name for p in chk.glob("*.log")} if chk.exists() else set()
    steps = ["reference_elab.log", "candidate_elab.log", "formal.log", "replay_reference_iverilog.log",
             "replay_reference_vvp.log", "replay_candidate_iverilog.log", "replay_candidate_vvp.log"]
    completed = [s for s in steps if s in logs]
    cut_off = next((s for s in steps if s not in logs), None)
    yosys_sat_s = None
    if (chk / "formal.log").exists():
        m = _YOSYS_TIME.findall((chk / "formal.log").read_text(errors="replace"))
        yosys_sat_s = float(m[-1]) if m else None
    return {"available": True, "completed_steps": completed,
            "first_missing_step": cut_off, "yosys_formal_script_s": yosys_sat_s}


def elaboration_summary(chk: pathlib.Path, tag: str = "candidate") -> dict | None:
    p = chk / f"{tag}_elab.json"
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    out = {}
    for name, m in d.get("modules", {}).items():
        consts = {port: all(isinstance(b, str) for b in x["bits"]) for port, x in m["ports"].items()
                  if x.get("direction") == "output"}
        out[name] = {"cells": len(m.get("cells", {})), "constant_outputs": sorted(k for k, v in consts.items() if v)}
    return out


def formal_cost(batch: pathlib.Path, seq: dict) -> dict:
    per, unknown = [], []
    for run, cs in seq.items():
        for c in cs:
            if c["formal_s"] is None:
                continue
            per.append(c["formal_s"])
            if c["formal"] and c["formal"].startswith("UNKNOWN"):
                cand = _local(c["candidate_path"], batch, run)
                chk = cand.parent / (cand.stem + "_formal") / "check" if cand else None
                unknown.append({"run": run, "iteration": c["iteration"], "reason": c["formal_reason"],
                                "error": c["formal_error"], "elapsed_s": c["formal_s"],
                                "icarus": c["icarus"], "decision": c["decision"],
                                "artifacts": unknown_artifacts(batch, run, c),
                                "elaboration": elaboration_summary(chk) if chk else None,
                                "structure": structure(cand.read_text()) if cand else None})
    per.sort()
    return {"formal_checks": len(per), "total_s": round(sum(per), 3),
            "median_s": per[len(per) // 2] if per else None, "max_s": per[-1] if per else None,
            "unknown": unknown,
            "unknown_s": round(sum(u["elapsed_s"] or 0 for u in unknown), 3)}


# ---------------------------------------------------------------- structural report (continuous assigns only)
def structure(src: str) -> dict:
    """Token-level report of `assign` statements: which nets are driven whole or by bit, which
    are driven more than once, and which right-hand sides read their own target. Diagnostic only;
    it does not see always blocks or module instances."""
    toks = LC.tokens(src)
    drivers = collections.defaultdict(list)
    self_ref = set()
    k = 0
    while k < len(toks):
        if toks[k].kind == "identifier" and toks[k].text == "assign" and k + 1 < len(toks):
            j = k + 1
            target = toks[j].text
            sel = None
            if j + 1 < len(toks) and toks[j + 1].text == "[":
                e = j + 1
                while e < len(toks) and toks[e].text != "]":
                    e += 1
                sel = "".join(t.text for t in toks[j + 2:e])
                j = e
            # find '=' then the ';'
            while j < len(toks) and toks[j].text != "=":
                j += 1
            e = j
            while e < len(toks) and toks[e].text != ";":
                e += 1
            rhs = {t.text for t in toks[j + 1:e] if t.kind == "identifier"}
            drivers[target].append(sel or "*")
            if target in rhs:
                self_ref.add(target)
            k = e
        k += 1
    multi = {n: s for n, s in drivers.items()
             if len(s) > 1 and ("*" in s or len(set(s)) < len(s))}
    return {"assigned_nets": {n: len(s) for n, s in drivers.items()},
            "multiply_driven": sorted(multi), "self_referential": sorted(self_ref)}


# ---------------------------------------------------------------- labels
def label_audit(adapter: dict) -> dict:
    rows = adapter["rows"]
    by_run = collections.defaultdict(list)
    for r in rows:
        by_run[r["run_id"]].append(r)
    label_counts = collections.Counter(r["label"] for r in rows)
    neg_runs = sorted({r["run_id"] for r in rows if r["label"] == 0})
    pos_runs = sorted({r["run_id"] for r in rows if r["label"] == 1})
    flips = [(r["run_id"], r["state_index"]) for r in rows
             if r.get("diagnostic_icarus_pass_later") is not None and r["label"] != r["diagnostic_icarus_pass_later"]]
    fv = collections.defaultdict(list)
    for r in rows:
        fv[json.dumps(r["features"], sort_keys=True)].append(r)
    dups = [[(r["run_id"], r["state_index"], r["label"]) for r in v] for v in fv.values() if len(v) > 1]
    conflicting = [d for d in dups if len({x[2] for x in d}) > 1]
    weight_by = lambda key: {k: round(sum(r["weight"] for r in rows if r[key] == k), 4)
                             for k in sorted({r[key] for r in rows})}
    feat_null = collections.Counter()
    for r in rows:
        for f, v in r["features"].items():
            feat_null[f] += v is None
    all_runs = [x["run_id"] for x in adapter.get("runs", [])]
    return {"rows": len(rows), "labels": dict(label_counts),
            "censored": sum(r["label"] is None for r in rows),
            "censor_reasons": dict(collections.Counter(r["censor_reason"] for r in rows if r["censor_reason"])),
            "independent": {
                "sources": sorted({r["source"] for r in rows}),
                "projects": sorted({r["project_id"] for r in rows}),
                "tasks": sorted({r["task_id"] for r in rows}),
                "runs_in_batch": len(all_runs),
                "runs_with_rows": len(by_run),
                "runs_without_rows": sorted(set(all_runs) - set(by_run)),
                "runs_with_negative_rows": neg_runs, "runs_with_positive_rows": pos_runs,
                "tasks_with_negative_rows": sorted({r["task_id"] for r in rows if r["label"] == 0})},
            "rows_per_run": {k: len(v) for k, v in by_run.items()},
            "weight_by_task": weight_by("task_id"), "weight_by_run": weight_by("run_id"),
            "distinct_feature_vectors": len(fv), "duplicate_state_groups": dups,
            "duplicate_groups_with_conflicting_labels": len(conflicting),
            "icarus_only_diagnostic_differs_from_label": flips,
            "feature_null_counts": {f: n for f, n in feat_null.items() if n}}


# ---------------------------------------------------------------- vector coverage
_VEC = re.compile(r"vec_mem\[\d+\] = (\d+)'b([01]+);")


def vectors(test_sv: pathlib.Path) -> tuple[int, list]:
    vs = [(int(w), int(b, 2)) for w, b in _VEC.findall(test_sv.read_text())]
    return (vs[0][0] if vs else 0), [v for _, v in vs]


def bitscan_model(x: int) -> int:
    """Diagnostic re-implementation of oc02_bitscan (one-hot of the highest set bit; 0 for 0).
    Checked below against every gold output Yosys recorded in the batch."""
    return 0 if x == 0 else 1 << (x.bit_length() - 1)


def coverage(pkg_dir: pathlib.Path) -> dict:
    out = {}
    for t in sorted(pkg_dir.glob("*_test.sv")):
        task = t.name[:-len("_test.sv")]
        width, vs = vectors(t)
        info = {"input_bits": width, "vectors": len(vs), "distinct": len(set(vs)),
                "input_space": 2 ** width, "fraction_of_space": round(len(set(vs)) / 2 ** width, 6),
                "exhaustive": len(set(vs)) == 2 ** width}
        if task == "oc02_bitscan":
            hot = collections.Counter(bitscan_model(v).bit_length() - 1 for v in vs)
            info["output_bit_set_count"] = {str(k): hot.get(k, 0) for k in range(-1, width)}
            info["output_bits_never_set"] = [k for k in range(width) if hot.get(k, 0) == 0]
            info["zero_input_sampled"] = 0 in vs
        out[task] = info
    return out


def cex_model_check(runs: dict) -> dict:
    checked, bad = 0, []
    for run, v in runs.items():
        if "bitscan" not in run:
            continue
        for r in v["iterations"]:
            cex = (((r.get("formal_gate") or {}).get("formal") or {}).get("counterexample")) or {}
            if cex.get("inputs") and cex.get("yosys_gold_outputs"):
                x = int(cex["inputs"]["in"], 2)
                g = int(cex["yosys_gold_outputs"]["out"], 2)
                checked += 1
                if bitscan_model(x) != g:
                    bad.append((run, r["iteration"]))
    return {"checked": checked, "mismatches": bad}


# ---------------------------------------------------------------- main
def review(results_root: pathlib.Path, batch_id: str) -> dict:
    batch = results_root / batch_id
    inv = results_root / "diagnostics" / batch_id / "batch_inventory.sha256"
    rel = [batch_id, f"_logs/{batch_id}"]
    before = verify_inventory(results_root, inv, rel) if inv.exists() else {"ok": None, "note": "no inventory"}
    runs = load_runs(batch)
    seq = outcomes(runs)
    adapter = json.loads((batch / "report" / "adapter_dataset.json").read_text())
    kinds = collections.Counter(c["kind"] for cs in seq.values() for c in cs)
    out = {
        "schema": "pilot_review/v1", "batch": batch_id,
        "inventory_before": before,
        "candidates": dict(kinds), "runs": len(runs),
        "terminal": {run: (v["terminal"] or {}).get("termination_reason") for run, v in runs.items()},
        "language": language_analysis(seq),
        "repair": repair_analysis(seq),
        "formal_cost": formal_cost(batch, seq),
        "labels": label_audit(adapter),
        "coverage": coverage(REPO / "external_sources" / "task_packages" / "v3"),
        "bitscan_model_vs_recorded_gold": cex_model_check(runs),
        "structure_of_formal_rejects": {
            f"{run}#{c['iteration']}": structure(_local(c["candidate_path"], batch, run).read_text())
            for run, cs in seq.items() for c in cs
            if c["decision"] == "formal_reject" and _local(c["candidate_path"], batch, run)},
    }
    out["inventory_after"] = verify_inventory(results_root, inv, rel) if inv.exists() else before
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("results_root", type=pathlib.Path, help="e.g. results/ace/pilot_batch_a2")
    ap.add_argument("batch_id", help="e.g. pilot-a2-r1")
    ap.add_argument("--out", type=pathlib.Path, default=None)
    a = ap.parse_args(argv)
    r = review(a.results_root, a.batch_id)
    out = a.out or (a.results_root / "diagnostics" / a.batch_id / "review.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=1, sort_keys=True) + "\n")
    ok = r["inventory_before"].get("ok") is not False and r["inventory_after"].get("ok") is not False
    print(f"wrote {out}; inventory unchanged: {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
