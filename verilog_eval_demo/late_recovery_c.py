"""Late-recovery wave C: schedule checks, prior-result inventory, the combined C1 report and the C2 diversity gate.

  schedule-check            every C1 (task, seed) is scheduled exactly once, matches the sub-batch configs, and no
                            C1/C2 seed repeats a seed already recorded for that task (schedule + results scan)
  inventory --out F         sha256 of every file under results/ (new wave-C roots excluded); written once
  report --root R --inventory-before F
                            combined C1 report over both sub-batches: first VERIFIED success per run (Icarus pass AND
                            formal-gate accept on the same candidate), runs/tasks/families reaching attempt 9 and
                            succeeding at attempts 9-20, schedule completeness, prior results unchanged
  wave-report --c1-root R1 --c2-root R2 --out D
                            the single wave-level count and frozen decision over C1 + C2
  gate --root R             C2 diversity gate over candidate prefixes shared with earlier runs (actual candidate
                            content, normalised; file bytes must match the recorded exact hash)
No model call, no fitting, nothing overwritten. See docs/late_recovery_wave_c.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import pilot_batch as PB                                   # noqa: E402

ROOT = PB.ROOT
SCHEDULE_PATH = HERE / "task_specs" / "late_recovery_c_schedule.json"
RESULTS = ROOT / "results"
WAVE_C_PREFIXES = ("results/ace/late_recovery_c1/", "results/ace/late_recovery_c2/")
LATE = (9, 20)


class WaveCError(RuntimeError):
    pass


def sha256_file(p) -> str:
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def load_schedule(path=SCHEDULE_PATH) -> dict:
    s = json.loads(pathlib.Path(path).read_text())
    if s.get("schema") != "late_recovery_c_schedule/v1":
        raise WaveCError(f"{path}: not a wave-C schedule")
    return s


def stage_pairs(sched: dict, stage: str = "c1") -> list:
    """[(sub_batch, task, seed)] for a stage, from the REGISTERED batch configs (c1) or the schedule (c2)."""
    subs = sched["stages"][stage]["sub_batches"]
    out = []
    for sub, seed in sorted(subs.items()):
        if sub in PB.BATCHES:                               # registered sub-batch: the config is authoritative
            cfg = PB.BATCHES[sub]
            if cfg.seeds != (seed,):
                raise WaveCError(f"{sub}: config seeds {cfg.seeds} != schedule ({seed},)")
            tasks = cfg.tasks
        elif stage == "c1":
            raise WaveCError(f"{sub}: C1 sub-batch is not registered")
        else:
            tasks = tuple(t for t, v in sorted(sched["tasks"].items()) if v["c2_seed"] == seed)
        out += [(sub, t, seed) for t in tasks]
    return out


def recorded_seeds(results_root=RESULTS / "ace", tasks=None, include_wave_c=False) -> dict:
    """{task: sorted base seeds} found in recorded trajectories (preflight scratch excluded; wave-C roots excluded
    unless include_wave_c, which the C2 check uses so that C1's recorded seeds are seen)."""
    found = {}
    root = pathlib.Path(results_root)
    for p in sorted(root.rglob("trajectory.jsonl")):
        rel = str(p.relative_to(root.parent.parent)) if root.parent.parent in p.parents else str(p)
        t = p.parent.name
        if (tasks and t not in tasks) or "/preflight/" in str(p) or (rel.startswith(WAVE_C_PREFIXES) and not include_wave_c):
            continue
        for line in p.read_text().splitlines():
            r = json.loads(line) if line.strip() else {}
            if r.get("record_type") == "iteration":
                found.setdefault(t, set()).add(r.get("base_seed"))
                break
    return {t: sorted(s) for t, s in found.items()}


def check_schedule(sched=None, found=None, stage="c1") -> dict:
    """stage c1: no wave-C seed may be recorded yet. stage c2: C1's seeds may be recorded (C1 ran); C2's may not."""
    if stage not in ("c1", "c2"):
        raise WaveCError(f"unknown stage {stage!r}")
    sched = sched or load_schedule()
    tasks = sched["tasks"]
    c1, c2 = stage_pairs(sched, "c1"), stage_pairs(sched, "c2")
    problems = []
    for st, pairs in (("c1", c1), ("c2", c2)):
        keys = [(t, s) for _, t, s in pairs]
        if len(keys) != len(set(keys)):
            problems.append(f"{st}: a (task, seed) is scheduled twice")
        if sorted(t for t, _ in keys) != sorted(tasks):
            problems.append(f"{st}: tasks differ from the schedule or a task appears twice")
        for t, s in keys:
            want = tasks[t]["c1_seed" if st == "c1" else "c2_seed"]
            if s != want:
                problems.append(f"{st}: {t} seed {s} != scheduled {want}")
            if s in tasks[t]["prior_seeds"]:
                problems.append(f"{st}: {t} seed {s} repeats a prior seed")
    for t, v in tasks.items():
        if v["c1_seed"] != max(v["prior_seeds"]) + 1 or v["c2_seed"] != v["c1_seed"] + 1:
            problems.append(f"{t}: seeds are not the first/second new seeds after {v['prior_seeds']}")
    base = PB.BATCHES["collection_b7"]
    check_subs = list(sched["stages"]["c1"]["sub_batches"])
    if stage == "c2":
        missing = [s for s in sched["stages"]["c2"]["sub_batches"] if s not in PB.BATCHES]
        if missing:
            problems.append(f"c2 sub-batches not registered: {missing}")
        check_subs += [s for s in sched["stages"]["c2"]["sub_batches"] if s in PB.BATCHES]
        c1_dir = {PB.BATCHES[s].package_dir for s in sched["stages"]["c1"]["sub_batches"]}
        for s in sched["stages"]["c2"]["sub_batches"]:
            if s in PB.BATCHES and {PB.BATCHES[s].package_dir} != c1_dir:
                problems.append(f"{s}: package directory differs from C1")
    for sub in check_subs:
        cfg = PB.BATCHES[sub]
        for attr in ("policy", "package_version", "gate_contract", "language_contract", "checker"):
            if getattr(cfg, attr) != getattr(base, attr):
                problems.append(f"{sub}: {attr} differs from collection_b7")
    found = found if found is not None else recorded_seeds(tasks=set(tasks), include_wave_c=(stage == "c2"))
    for t, seeds in found.items():
        allowed = set(tasks[t]["prior_seeds"]) | ({tasks[t]["c1_seed"]} if stage == "c2" else set())
        extra = set(seeds) - allowed
        if extra:
            problems.append(f"{t}: recorded seeds {sorted(extra)} are not in the schedule's prior seeds")
        pending = {tasks[t]["c2_seed"]} | ({tasks[t]["c1_seed"]} if stage == "c1" else set())
        clash = pending & set(seeds)
        if clash:
            problems.append(f"{t}: wave-C seed(s) {sorted(clash)} already recorded")
    if problems:
        raise WaveCError("; ".join(problems))
    return {"stage_checked": stage, "c1_runs": len(c1), "c2_runs": len(c2),
            "c1": [{"sub_batch": b, "task": t, "seed": s} for b, t, s in c1],
            "c2": [{"sub_batch": b, "task": t, "seed": s} for b, t, s in c2],
            "recorded_seeds_seen": found}


# ------------------------------------------------------------------ prior results inventory

def results_inventory(results=RESULTS) -> dict:
    results = pathlib.Path(results)
    out = {}
    for p in sorted(results.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = str(p.relative_to(results.parent))
        if rel.startswith(WAVE_C_PREFIXES):
            continue
        out[rel] = sha256_file(p)
    return out


# ------------------------------------------------------------------ per-run outcome

def first_verified_success(recs: list):
    """Attempt of the first candidate with an Icarus pass AND a formal-gate accept (the training success rule)."""
    for r in recs:
        if r.get("pass") and (r.get("formal_gate") or {}).get("decision") == "accept":
            return r["iteration"]
    return None


def run_record(traj: pathlib.Path, task: str, seed: int, family: str) -> dict:
    from ace import trajectory as TRAJ
    recs = TRAJ.iterations(traj)
    o = PB.run_outcome(traj)
    fvs = first_verified_success(recs)
    if o["status"] == "solved" and fvs != o["solved_at"]:
        raise WaveCError(f"{traj}: solved_at {o['solved_at']} != first verified success {fvs}")
    if o["status"] != "solved" and fvs is not None:
        raise WaveCError(f"{traj}: verified success at {fvs} but status {o['status']}")
    if any(r.get("base_seed") != seed for r in recs):
        raise WaveCError(f"{traj}: base seed differs from {seed}")
    win = next((r for r in recs if r["iteration"] == fvs), None)
    return {"task": task, "family": family, "seed": seed, "status": o["status"], "candidates": o["candidates"],
            "first_verified_success_at": fvs,
            "reached_attempt_9": o["candidates"] >= LATE[0],
            "late_success": fvs is not None and LATE[0] <= fvs <= LATE[1],
            "success_action": (win or {}).get("coordinator_action"),
            "success_temperature": (win or {}).get("generation_temperature"),
            "tokens": o["tokens"], "model_wall_s": o["model_wall_s"], "icarus_s": o["icarus_s"],
            "formal_s": o["formal_s"], "truncated_calls": o["truncated_calls"],
            "language_rejections": o["language_rejections"], "halt_reason": o["halt_reason"]}


def _levels(runs: list, key) -> dict:
    sel = [r for r in runs if key(r)]
    return {"runs": len(sel), "tasks": sorted({r["task"] for r in sel}), "families": sorted({r["family"] for r in sel})}


def stage_report(stage_root, *, stage="c1", sched=None, inventory_before=None, results=RESULTS) -> dict:
    """Combined report over a stage's sub-batches (each already has its own pilot_batch report)."""
    sched = sched or load_schedule()
    stage_root = pathlib.Path(stage_root)
    pairs = stage_pairs(sched, stage)
    runs, problems, sub_ok = [], [], {}
    for sub, task, seed in pairs:
        rep_path = stage_root / sub / "report" / "report.json"
        if not rep_path.is_file():
            problems.append(f"{sub}: no pilot_batch report")
            sub_ok[sub] = False
            continue
        sub_ok.setdefault(sub, json.loads(rep_path.read_text()).get("pipeline_ok"))
        traj = stage_root / sub / f"seed_{seed}" / task / "trajectory.jsonl"
        if not traj.is_file():
            problems.append(f"missing run {sub}/seed_{seed}/{task}")
            continue
        runs.append(run_record(traj, task, seed, sched["tasks"][task]["family"]))
    # every recorded run directory must be a scheduled one (nothing extra, nothing twice)
    want = {(sub, f"seed_{s}", t) for sub, t, s in pairs}
    have = {(p.parents[2].name, p.parents[1].name, p.parent.name)
            for p in stage_root.glob("*/seed_*/*/trajectory.jsonl")}
    if have - want:
        problems.append(f"unscheduled runs recorded: {sorted(have - want)}")
    inv = None
    if inventory_before is not None:
        after = results_inventory(results)
        before = json.loads(pathlib.Path(inventory_before).read_text())
        changed = sorted(k for k in before if after.get(k) != before[k])
        added = sorted(set(after) - set(before))
        inv = {"files_before": len(before), "changed_or_missing": changed, "added_outside_wave_c": added,
               "unchanged": not changed and not added}
        if not inv["unchanged"]:
            problems.append("prior results changed")
    reached = [r for r in runs if r["reached_attempt_9"]]
    late = [r for r in runs if r["late_success"]]
    totals = {"runs_scheduled": len(pairs), "runs_recorded": len(runs),
              "status": {s: sum(r["status"] == s for r in runs) for s in ("solved", "cap", "action_exhausted", "unresolved", "interrupted", "other")},
              "first_success_by_attempt": {str(a): sum(r["first_verified_success_at"] == a for r in runs) for a in range(1, 21)},
              "tokens": sum(r["tokens"] for r in runs), "model_wall_s": round(sum(r["model_wall_s"] for r in runs), 1),
              "truncated_calls": sum(r["truncated_calls"] for r in runs)}
    rep = {"schema": "late_recovery_c_report/v1", "stage": stage, "stage_root": str(stage_root),
           "late_window": list(LATE), "success_rule": "first candidate with Icarus PASS and formal-gate accept",
           "runs": runs, "totals": totals,
           "reached_attempt_9": _levels(runs, lambda r: r["reached_attempt_9"]),
           "late_successes": _levels(runs, lambda r: r["late_success"]),
           "early_successes": _levels(runs, lambda r: r["first_verified_success_at"] is not None and r["first_verified_success_at"] < LATE[0]),
           "sub_batch_pipeline_ok": sub_ok, "prior_results": inv, "problems": problems}
    rep["late_success_count_denominator_runs_reaching_9"] = f"{len(late)}/{len(reached)}"
    rep["ok"] = not problems and all(sub_ok.values()) and totals["status"]["interrupted"] == 0
    rep["interpretation_rule"] = (
        "Interim stage count. The expansion decision is made once for the wave (C1+C2 if C2 runs): verified late "
        "successes from >=2 distinct tasks with a clean audit -> propose a larger collection; late successes from "
        "exactly 1 task -> audit, at most one replication wave; 0 -> record the exact denominator of runs that "
        "reached attempt 9 (with tasks and families) and end this repeat campaign.")
    return rep


def write_report(rep: dict, out_dir) -> None:
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=False)
    PB._write_new(out_dir / "report.json", PB._dump(rep))
    L = [f"# Wave C {rep['stage'].upper()} report", "", f"ok: **{rep['ok']}**  problems: {rep['problems'] or 'none'}", "",
         "| Task | Family | Seed | Status | Candidates | First verified success | Reached 9 | Late (9-20) | Tokens |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rep["runs"], key=lambda r: (r["family"], r["task"])):
        L.append(f"| {r['task']} | {r['family']} | {r['seed']} | {r['status']} | {r['candidates']} | "
                 f"{r['first_verified_success_at'] or '-'} | {r['reached_attempt_9']} | {r['late_success']} | {r['tokens']:,} |")
    for k in ("reached_attempt_9", "late_successes", "early_successes"):
        v = rep[k]
        L.append(f"\n**{k}:** {v['runs']} runs; tasks {v['tasks'] or '-'}; families {v['families'] or '-'}")
    L += ["", f"Late successes / runs reaching attempt 9: **{rep['late_success_count_denominator_runs_reaching_9']}**",
          f"Prior results: {rep['prior_results']}", "", rep["interpretation_rule"], ""]
    PB._write_new(out_dir / "report.md", "\n".join(L))


# ------------------------------------------------------------------ C2 diversity gate

def _norm_candidates(traj: pathlib.Path) -> list:
    """Normalised candidate content per attempt, read from the candidate files; bytes must match the recorded hash."""
    from ace import trajectory as TRAJ
    from run_escalation_loop import candidate_hash, normalize_code
    out = []
    for r in TRAJ.iterations(traj):
        p = next((b / r["candidate_path"] for b in (traj.parent.parent, traj.parent)
                  if r.get("candidate_path") and (b / r["candidate_path"]).is_file()), None)
        if p is None:
            raise WaveCError(f"{traj}: candidate file for attempt {r['iteration']} missing")
        code = p.read_text()
        if candidate_hash(code) != r.get("candidate_hash"):
            raise WaveCError(f"{p}: content differs from the recorded hash")
        out.append(normalize_code(code))
    return out


def divergence_gate(stage_root, *, sched=None, prior_root=RESULTS / "ace", operational_ok=True) -> dict:
    sched = sched or load_schedule()
    g = sched["c2_divergence_gate"]
    stage_root, prior_root = pathlib.Path(stage_root), pathlib.Path(prior_root)
    tasks = {}
    for sub, task, seed in stage_pairs(sched, "c1"):
        new = _norm_candidates(stage_root / sub / f"seed_{seed}" / task / "trajectory.jsonl")
        comps = {}
        for ps, rel in sched["tasks"][task]["prior_runs"].items():
            old = _norm_candidates(prior_root / rel / task / "trajectory.jsonl")
            n = min(len(new), len(old))
            diff = [i + 1 for i in range(n) if new[i] != old[i]]
            comps[ps] = {"shared_attempts": n, "differing_shared_attempts": diff,
                         "identical_shared_prefix": not diff}
        comparable = all(c["shared_attempts"] >= g["min_shared_attempts"] for c in comps.values())
        tasks[task] = {"seed": seed, "c1_attempts": len(new), "vs_prior_seed": comps, "comparable": comparable,
                       "diverges": comparable and all(c["differing_shared_attempts"] for c in comps.values())}
    comp = [t for t, v in tasks.items() if v["comparable"]]
    div = [t for t in comp if tasks[t]["diverges"]]
    if len(comp) < g["min_comparable_tasks"]:
        verdict = "not_evaluable_review_required"
    else:
        verdict = "pass" if operational_ok and 2 * len(div) >= len(comp) else "fail"
    return {"rule": g["rule"], "tasks": tasks, "comparable_tasks": len(comp), "diverging_tasks": len(div),
            "operational_ok": operational_ok, "verdict": verdict,
            "note": "Divergence is about whether the new seed explored different candidates; it never uses outcomes."}


# ------------------------------------------------------------------ combined C1 + C2 (the wave)

DECISIONS = {"expand": "verified late successes from >=2 distinct tasks with a clean audit: propose a larger collection for review",
             "replicate": "late successes from exactly 1 task: audit, then at most one replication wave",
             "end": "0 late successes: record the exact denominator that reached attempt 9 and end this repeat campaign",
             "no_decision": "a stage report is not clean: fix and audit first; no decision"}


def wave_report(c1_root, c2_root, *, sched=None, c2_inventory_before=None, results=RESULTS) -> dict:
    """The single wave-level count and decision over C1 + C2 (frozen rule; outcomes enter only here)."""
    sched = sched or load_schedule()
    r1 = stage_report(c1_root, stage="c1", sched=sched)
    r2 = stage_report(c2_root, stage="c2", sched=sched, inventory_before=c2_inventory_before, results=results)
    runs = [dict(r, stage="c1") for r in r1["runs"]] + [dict(r, stage="c2") for r in r2["runs"]]
    problems = [f"c1: {p}" for p in r1["problems"]] + [f"c2: {p}" for p in r2["problems"]]
    keys = [(r["task"], r["seed"]) for r in runs]
    if len(keys) != len(set(keys)):
        problems.append("a (task, seed) appears in both stages")
    want = {(t, v["c1_seed"]) for t, v in sched["tasks"].items()} | {(t, v["c2_seed"]) for t, v in sched["tasks"].items()}
    if set(keys) != want:
        problems.append(f"wave runs differ from the schedule: missing {sorted(want - set(keys))}, extra {sorted(set(keys) - want)}")
    by_task = {}
    for r in runs:
        by_task.setdefault(r["task"], {"family": r["family"]})[r["stage"]] = {
            "seed": r["seed"], "status": r["status"], "first_verified_success_at": r["first_verified_success_at"],
            "reached_attempt_9": r["reached_attempt_9"], "late_success": r["late_success"]}
    late_tasks = sorted(t for t, v in by_task.items() if any(v.get(s, {}).get("late_success") for s in ("c1", "c2")))
    ok = r1["ok"] and r2["ok"] and not problems
    decision = ("no_decision" if not ok else "expand" if len(late_tasks) >= 2 else "replicate" if late_tasks else "end")
    reached = [r for r in runs if r["reached_attempt_9"]]
    return {"schema": "late_recovery_c_wave/v1", "ok": ok, "problems": problems,
            "runs": len(runs), "runs_reaching_attempt_9": len(reached),
            "tasks_reaching_attempt_9": sorted({r["task"] for r in reached}),
            "families_reaching_attempt_9": sorted({r["family"] for r in reached}),
            "late_success_runs": sum(r["late_success"] for r in runs),
            "late_success_count_denominator_runs_reaching_9": f"{sum(r['late_success'] for r in runs)}/{len(reached)}",
            "late_success_tasks": late_tasks,
            "late_success_families": sorted({by_task[t]["family"] for t in late_tasks}),
            "tasks_late_in_both_stages": sorted(t for t, v in by_task.items() if all(v.get(s, {}).get("late_success") for s in ("c1", "c2"))),
            "censored_runs": sorted(f"{r['task']}/seed_{r['seed']}" for r in runs if r["status"] == "unresolved"),
            "by_task": by_task, "decision": decision, "decision_rule": DECISIONS[decision],
            "stage_reports_ok": {"c1": r1["ok"], "c2": r2["ok"]}, "c2_prior_results": r2["prior_results"],
            "note": "Descriptive counts for selected hard tasks; no population rate. Each (task, seed) once."}


# ------------------------------------------------------------------ CLI

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("schedule-check"); p.add_argument("--stage", default="c1", choices=("c1", "c2"))
    p = sub.add_parser("inventory"); p.add_argument("--out", type=pathlib.Path, required=True)
    p = sub.add_parser("report"); p.add_argument("--root", type=pathlib.Path, required=True)
    p.add_argument("--inventory-before", type=pathlib.Path, required=True); p.add_argument("--stage", default="c1", choices=("c1", "c2"))
    p = sub.add_parser("wave-report"); p.add_argument("--c1-root", type=pathlib.Path, required=True)
    p.add_argument("--c2-root", type=pathlib.Path, required=True); p.add_argument("--out", type=pathlib.Path, required=True)
    p = sub.add_parser("gate"); p.add_argument("--root", type=pathlib.Path, required=True)
    p.add_argument("--report", type=pathlib.Path, required=True)
    p.add_argument("--prior-root", type=pathlib.Path, required=True,
                   help="results/ace of the FULL local repository holding every earlier run of these tasks")
    a = ap.parse_args(argv)
    if a.cmd == "schedule-check":
        print(json.dumps(check_schedule(stage=a.stage), indent=1)); return 0
    if a.cmd == "inventory":
        inv = results_inventory()
        PB._write_new(a.out, PB._dump(inv)); print(f"{len(inv)} prior result files -> {a.out}"); return 0
    if a.cmd == "report":
        rep = stage_report(a.root, stage=a.stage, inventory_before=a.inventory_before)
        write_report(rep, a.root / f"{a.stage}_report")
        print((a.root / f"{a.stage}_report" / "report.md").read_text()); return 0 if rep["ok"] else 1
    if a.cmd == "wave-report":
        rep = wave_report(a.c1_root, a.c2_root)
        a.out.mkdir(parents=True, exist_ok=False)
        PB._write_new(a.out / "wave_report.json", PB._dump(rep))
        print(json.dumps({k: rep[k] for k in ("ok", "problems", "late_success_count_denominator_runs_reaching_9",
                                                "late_success_tasks", "late_success_families", "decision", "decision_rule")}, indent=1))
        return 0 if rep["ok"] else 1
    if a.cmd == "gate":
        rep = json.loads(a.report.read_text())
        out = divergence_gate(a.root, prior_root=a.prior_root, operational_ok=bool(rep.get("ok")))
        PB._write_new(a.root / "c2_gate.json", PB._dump(out)); print(json.dumps({k: out[k] for k in ("comparable_tasks", "diverging_tasks", "verdict")}))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
