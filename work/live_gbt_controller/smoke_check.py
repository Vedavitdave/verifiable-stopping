"""Offline check of a LIVE --termination gbt run (no model or checker calls).

    python3 work/live_gbt_controller/smoke_check.py LIVE_RUN_DIR [--reference REF_RUN_DIR] [--out report.json]

For every problem of the live run it requires:
  1. config.json pins the gbt controller (model sha256, cutoff 0.2, hard cap 20, default checker);
  2. one 'decision' row per failed evaluated candidate the run continued from or stopped at,
     no row for a passing candidate, and no 'error' rows;
  3. the logged inputs and probability are reproduced EXACTLY by the reviewed replay adapter
     from the live trajectory prefix (live/offline agreement on the same trajectory);
  4. the run ended for an allowed reason, and a gbt stop happened exactly at the first score < cutoff.
With --reference (a fixed-20 full-budget run, same seed and tasks) it also reports, without
failing, where the live candidates first differ from the reference (LLM/inference variation, D-38),
and the replayed cut of the reference at the same cutoff.
"""
from pathlib import Path
import argparse, json, statistics, sys
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / "verilog_eval_demo"))
from ace import gbt_live as GL          # noqa: E402
import stopping_eval as SE              # noqa: E402

ALLOWED = ("verifier_pass", "gbt_score_below_cutoff", "hard_safety_cap", "top_action_exhausted")


def check(live: Path, ref: Path = None, expected_tasks=None) -> dict:
    cfg = json.loads((live / "config.json").read_text())
    term = cfg.get("termination") or {}
    problems = {}
    ok = (term.get("policy") == "gbt" and term.get("model_sha256") == GL.PINNED["model_sha256"]
          and term.get("cutoff") == GL.PINNED["cutoff"] and cfg.get("hard_cap") == GL.PINNED["hard_cap"]
          and not cfg.get("success_gate"))
    issues = [] if ok else ["config.json does not pin the gbt controller as expected"]
    if expected_tasks is None:
        manifest = json.loads((R / "work/live_gbt_controller/smoke_tasks.json").read_text())
        expected_tasks = [p["problem_id"] for p in manifest["problems"]]
    if not expected_tasks or len(expected_tasks) != len(set(expected_tasks)):
        raise ValueError("expected task list must be nonempty and unique")
    expected = set(expected_tasks)
    found = {p.parent.name for p in live.glob("*/trajectory.jsonl")}
    if found != expected:
        issues.append(f"task trajectories differ: missing={sorted(expected-found)}, unexpected={sorted(found-expected)}")
    if set(cfg.get("problems") or []) != expected:
        issues.append("config task list differs from the declared smoke tasks")
    if ref is not None:
        reference_found = {p.parent.name for p in ref.glob("*/trajectory.jsonl")}
        if reference_found != expected:
            issues.append(f"reference task trajectories differ: missing={sorted(expected-reference_found)}, unexpected={sorted(reference_found-expected)}")
    A = GL._load_adapter(R)
    pred = A.TextPredictor("history", (R / GL.PINNED["model"]).parent)
    runtimes = []
    for traj in sorted(live.glob("*/trajectory.jsonl")):
        pid = traj.parent.name; p_issues = []
        recs = A.B.TR.iterations(traj); term_rec = A.B.TR.terminal(traj) or {}
        reason = str(term_rec.get("termination_reason"))
        log = traj.parent / GL.DECISION_LOG
        rows = [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
        decision_rows = [r for r in rows if r.get("kind") == "decision"]
        dec = {r["iteration"]: r for r in decision_rows}
        if len(dec) != len(decision_rows):
            p_issues.append("duplicate decision rows")
        if not recs:
            p_issues.append("empty trajectory")
        if [r["iteration"] for r in recs] != list(range(1, len(recs)+1)):
            p_issues.append("non-contiguous trajectory")
        if set(dec) - {r["iteration"] for r in recs}:
            p_issues.append("decisions outside recorded attempts")
        if any(r.get("kind") not in ("decision", "reconsult_same_state", "error") for r in rows):
            p_issues.append("unknown decision-log row kind")
        if any(r["kind"] == "error" for r in rows):
            p_issues.append("controller error rows present")
        codes = []; first_stop = None
        for i, r in enumerate(recs):
            codes.append(A.B.code_for(traj, r))
            it = r["iteration"]
            if r.get("pass"):
                if it in dec: p_issues.append(f"passing candidate {it} was scored")
                continue
            last_capped = it == recs[-1]["iteration"] and reason.startswith(("hard_safety_cap", "top_action_exhausted"))
            if it not in dec:
                if not last_capped: p_issues.append(f"no decision logged for failed candidate {it}")
                continue
            f = A.features(recs[:i + 1], GL.PINNED["hard_cap"], codes)
            pr = pred.predict(f)
            if f != dec[it]["features"] or pr != dec[it]["probability"]:
                p_issues.append(f"candidate {it}: live inputs/score differ from offline recomputation")
            if dec[it].get("stop") != (pr < GL.PINNED["cutoff"]) or dec[it].get("cutoff") != GL.PINNED["cutoff"]:
                p_issues.append(f"candidate {it}: logged stop/cutoff is inconsistent")
            if dec[it].get("model_sha256") != GL.PINNED["model_sha256"]:
                p_issues.append(f"candidate {it}: wrong model hash")
            if pr < GL.PINNED["cutoff"] and first_stop is None:
                first_stop = it
            runtimes.append(dec[it]["runtime_s"]["total"])
        if not reason.startswith(ALLOWED): p_issues.append(f"unexpected termination {reason}")
        if recs and reason.startswith("gbt_score_below_cutoff") and first_stop != recs[-1]["iteration"]:
            p_issues.append("gbt stop is not at the first score below the cutoff")
        if recs and first_stop is not None and first_stop != recs[-1]["iteration"]:
            p_issues.append("a score fell below the cutoff but the run continued")
        item = {"candidates": len(recs), "termination": reason,
                "tokens": SE.load_problem(traj).total_tokens, "decisions": len(dec),
                "reconsults": sum(r["kind"] == "reconsult_same_state" for r in rows), "issues": p_issues}
        if ref is not None and (ref / pid / "trajectory.jsonl").exists():
            rr = A.B.TR.iterations(ref / pid / "trajectory.jsonl")
            reference_end = A.B.TR.terminal(ref / pid / "trajectory.jsonl") or {}
            if not rr or not str(reference_end.get("termination_reason")).startswith(("verifier_pass", "hard_safety_cap", "top_action_exhausted")):
                p_issues.append("reference trajectory is incomplete or failed")
            diverge = next((a["iteration"] for a, b in zip(recs, rr)
                            if a.get("candidate_hash_norm") != b.get("candidate_hash_norm")), None)
            item["reference"] = {"candidates": len(rr), "first_candidate_divergence": diverge,
                                 "termination": str((A.B.TR.terminal(ref / pid / "trajectory.jsonl") or {}).get("termination_reason")),
                                 "tokens": SE.load_problem(ref / pid / "trajectory.jsonl").total_tokens}
        problems[pid] = item; issues += [f"{pid}: {x}" for x in p_issues]
    return {"live_run": str(live), "reference_run": str(ref) if ref else None, "passed": not issues,
            "issues": issues, "problems": problems,
            "controller_runtime_s": ({"median": statistics.median(runtimes), "max": max(runtimes), "n": len(runtimes)}
                                     if runtimes else None),
            "scope": "harness/controller check on development tasks with prior VerilogEval exposure; not performance evidence"}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("live", type=Path); ap.add_argument("--reference", type=Path)
    ap.add_argument("--out", type=Path); a = ap.parse_args()
    rep = check(a.live, a.reference)
    text = json.dumps(rep, indent=2)
    if a.out: a.out.write_text(text + "\n")
    print(text); return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
