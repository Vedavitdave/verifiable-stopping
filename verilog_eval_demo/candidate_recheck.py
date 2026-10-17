"""Offline re-check of saved pilot candidates under the D-94 checker (no model calls).

Every candidate recorded by pilot-a-r1 (26) and pilot-a2-r1 (58) is re-evaluated exactly as
the ACE loop would evaluate it under package v4 / formal_gate/v3, and compared with what was
recorded at the time. Nothing in the original batches is written or relabelled: their
inventories are checked before and after, and all output goes to a NEW directory
(default results/ace/recheck/<recheck_id>/, refused if it exists).

Per candidate:
  1. language scan (rtl_language/v1). A violation is a language reject under v4: no tools run.
  2. otherwise, Icarus on the RECORDED package's test (reproduces the recorded simulation
     verdict; a difference is a tool/environment difference, not a package change), and
     Icarus on the v4 test (directed + random vectors);
  3. formal_gate/v3 (checker formal_equivalence/v2: structural check, 10 s replay budget) on
     every compiled candidate, then the gate decision (formal_gate.adjudicate).
Each difference from the record is classified as an EXPECTED change (one of the reasons D-94
was made) or UNEXPECTED (to investigate). Costs are timed per step.

    python3 verilog_eval_demo/candidate_recheck.py --recheck-id recheck-d94-r1
    python3 verilog_eval_demo/candidate_recheck.py --list      # what would be checked, no tools

D-97 adds a second target, package v5 / formal_gate/v4 (checker formal_equivalence/v3, Yosys
`proc -norom`; prompts, references and vectors identical to v4), and --compare-to, which compares
the new results candidate by candidate with an earlier recheck.json (read, never rewritten):

    python3 verilog_eval_demo/candidate_recheck.py --target-package v5 --recheck-id recheck-d97-r1 \
        --compare-to results/ace/recheck/recheck-d94-r1/recheck.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import formal_equivalence as FE                          # noqa: E402
import formal_gate as FG                                 # noqa: E402
import language_contract as LC                           # noqa: E402
import pilot_review as PR                                # noqa: E402

ROOT = HERE.parent
SCHEMA = "candidate_recheck/v1"
TARGET_PACKAGE = "v4"                                    # default target, unchanged (D-94)
TARGETS = {   # target package -> (gate contract, checker) it must carry
    "v4": (FG.GATE_CONTRACT_V3, FE.CHECKER_V2),
    "v5": (FG.GATE_CONTRACT_V4, FE.CHECKER_V3),           # D-97
}
COMPARE_FIELDS = ("decision", "formal", "formal_reason", "formal_class", "replay_confirmed", "language")
BATCHES = (   # (results root, batch id, package version the batch ran)
    ("results/ace/pilot_batch_a", "pilot-a-r1", "v2"),
    ("results/ace/pilot_batch_a2", "pilot-a2-r1", "v3"),
)


class RecheckError(RuntimeError):
    pass


def sha256_file(p) -> str:
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


# ---------------------------------------------------------------- what was recorded

def recorded_candidates(root: pathlib.Path, batch_id: str, package: str) -> list:
    out = []
    batch = root / batch_id
    for tj in sorted(batch.glob("seed_*/*/trajectory.jsonl")):
        seed_dir, pid = tj.parent.parent, tj.parent.name
        for line in tj.read_text().splitlines():
            r = json.loads(line)
            if r.get("record_type") != "iteration":
                continue
            fg = r.get("formal_gate") or {}
            f = fg.get("formal") or {}
            path = seed_dir / r["candidate_path"]
            if not path.is_file():
                path = tj.parent / "candidates" / pathlib.Path(r["candidate_path"]).name
            lang = fg.get("language")
            out.append({
                "batch": batch_id, "package": package, "seed": seed_dir.name, "task": pid,
                "iteration": r["iteration"], "path": str(path), "candidate_hash": r.get("candidate_hash"),
                "recorded": {
                    "gate_contract": fg.get("contract"), "decision": fg.get("decision"),
                    "compile_ok": r.get("compile_ok"), "sim_pass": fg.get("sim_pass"),
                    "mismatches": (fg.get("icarus_metric") or {}).get("mismatches"),
                    "samples": (fg.get("icarus_metric") or {}).get("sample_total"),
                    "formal": f.get("result"), "formal_reason": f.get("reason"),
                    "formal_class": f.get("class"), "formal_s": f.get("elapsed_s"),
                    "language": sorted({v["construct"] for v in lang["violations"]}) if lang else None}})
    return out


# ---------------------------------------------------------------- re-evaluation

def _icarus(cand: pathlib.Path, pkg: pathlib.Path, task: str, work: pathlib.Path) -> dict:
    from verilog_pipeline import compile_and_simulate
    work.mkdir(parents=True, exist_ok=True)
    t = time.monotonic()
    v = compile_and_simulate(cand, pkg / f"{task}_test.sv", pkg / f"{task}_ref.sv", work / "sim.vvp")
    v["wall_s"] = round(time.monotonic() - t, 3)
    return v


def _summ(v: dict) -> dict:
    return {"compile_ok": v.get("compile_ok"), "sim_ran": v.get("sim_ran"),
            "sim_timed_out": v.get("sim_timed_out"), "passed": bool(v.get("passed")),
            "mismatches": v.get("mismatches"), "samples": v.get("mismatch_total"),
            "wall_s": v.get("wall_s")}


def recheck_one(c: dict, pkg_rec: pathlib.Path, pkg_new: pathlib.Path, work: pathlib.Path) -> dict:
    cand = pathlib.Path(c["path"])
    code = cand.read_text()
    new = {"hash_matches_record": sha256_file(cand) == c["candidate_hash"],
           "source_structure": PR.structure(code)}
    viol = LC.scan(code)
    new["language"] = sorted({v.construct for v in viol}) or None
    if viol:
        new.update(decision=FG.LANGUAGE_REJECT, formal=None, formal_class=None)
        return new
    rec_sim = _icarus(cand, pkg_rec, c["task"], work / "icarus_recorded_test")
    v4_sim = _icarus(cand, pkg_new, c["task"], work / "icarus_v4_test")
    new["icarus_recorded_test"], new["icarus_v4_test"] = _summ(rec_sim), _summ(v4_sim)
    if not v4_sim["compile_ok"]:
        new.update(decision=FG.NOT_RUN, formal=None, formal_class=None)
        return new
    spec = FG.TaskGateSpec.load(pkg_new / f"{c['task']}_gate.json", pkg_new / f"{c['task']}_ref.sv")
    gate = FG.FormalGate(spec)
    t = time.monotonic()
    fr = gate.check(cand, work / "formal_v3")
    new["formal_wall_s"] = round(time.monotonic() - t, 3)
    out = FG.adjudicate(v4_sim, fr)
    new.update(decision=out.decision, formal=fr.get("result"), formal_reason=fr.get("reason"),
               formal_class=FG.classify_formal(fr), formal_error=fr.get("error"),
               formal_elapsed_s=fr.get("elapsed_s"),
               counterexample=fr.get("counterexample"),
               replay_confirmed=(fr.get("replay") or {}).get("confirmed"),
               structure=fr.get("structure"), checker=fr.get("checker"))
    return new


def classify_change(c: dict, new: dict) -> str:
    """'unchanged', 'expected:<why>' or 'unexpected:<what>'."""
    rec = c["recorded"]
    if new.get("hash_matches_record") is False:
        return "unexpected:candidate_file_differs_from_record"
    if new["decision"] == FG.LANGUAGE_REJECT:
        if rec["decision"] == FG.LANGUAGE_REJECT:
            return "unchanged" if new["language"] == rec["language"] else "unexpected:language_constructs_differ"
        if rec["gate_contract"] == FG.GATE_CONTRACT_VERSION:
            return "expected:language_contract_not_in_recorded_run"
        return "unexpected:new_language_reject"
    if rec["decision"] == FG.LANGUAGE_REJECT:
        return "unexpected:recorded_language_reject_now_permitted"
    rt = new.get("icarus_recorded_test") or {}
    if rt and (rt.get("compile_ok"), bool(rt.get("passed"))) != (bool(rec["compile_ok"]), bool(rec["sim_pass"])):
        return "unexpected:recorded_icarus_verdict_not_reproduced"
    if rec["decision"] == new["decision"] and rec["formal_class"] == new.get("formal_class"):
        return "unchanged"
    v4 = new.get("icarus_v4_test") or {}
    if rec["decision"] == FG.FORMAL_REJECT and not v4.get("passed") and new["decision"] == FG.CONTINUE_FAIL:
        return "expected:directed_vectors_fail_a_formally_rejected_icarus_pass"
    if rec["formal_reason"] == "wall_timeout" and new.get("formal_reason") == "unsupported_structure":
        return "expected:structural_check_instead_of_replay_timeout"
    if rec["formal_reason"] == "wall_timeout" and new.get("formal_reason") == "replay_timeout":
        return "expected:replay_timeout_bounded"
    if rec["decision"] == new["decision"] and rec["formal_class"] in ("unknown", None) \
            and new.get("formal_class") == FG.F_STRUCTURE:
        return "expected:unknown_now_attributed_to_structure"
    # Added by D-95 after recheck-d94-r1 (A1 seed_0 gray2bin #4/#6): a multiply driven candidate
    # that Icarus FAILS (recorded and now), whose recorded replay-confirmed counterexample is now
    # withheld by the structural rule. Same decision; only the formal class changes.
    if rec["decision"] == new["decision"] == FG.CONTINUE_FAIL and rec["formal_class"] == FG.F_COUNTEREXAMPLE \
            and new.get("formal_class") == FG.F_STRUCTURE and not rec.get("sim_pass") \
            and not (new.get("icarus_v4_test") or {}).get("passed"):
        return "expected:structure_rule_withholds_counterexample_on_icarus_fail"
    return (f"unexpected:{rec['decision']}/{rec['formal_class']} -> "
            f"{new['decision']}/{new.get('formal_class')}")


def reconcile(recheck_dir: pathlib.Path) -> dict:
    """Re-classify a finished recheck with the CURRENT classifier, without touching it: the
    stored recheck.json is read, never rewritten; the result goes to reconciliation.json."""
    recheck_dir = pathlib.Path(recheck_dir)
    src = recheck_dir / "recheck.json"
    before = sha256_file(src)
    res = json.loads(src.read_text())
    rows = []
    for r in res["rows"]:
        now = classify_change(r, r["new"]) if r["new"].get("decision") != "recheck_error" else r["change"]
        if now != r["change"]:
            rows.append({"id": rid(r), "recorded_in_recheck": r["change"], "current_classifier": now})
    counts = {}
    for r in res["rows"]:
        k = next((x["current_classifier"] for x in rows if x["id"] == rid(r)), r["change"])
        counts[k] = counts.get(k, 0) + 1
    out = {"schema": "candidate_recheck_reconciliation/v1", "recheck": res["recheck_id"],
           "recheck_json_sha256": before, "reclassified": rows,
           "by_change_current_classifier": dict(sorted(counts.items())),
           "unexpected_remaining": [k for k in counts if k.startswith("unexpected")]}
    if sha256_file(src) != before:
        raise RecheckError("recheck.json changed during reconciliation")
    (recheck_dir / "reconciliation.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    return out


# ---------------------------------------------------------------- driver

def inventories(root: pathlib.Path = ROOT) -> dict:
    out = {}
    for res, bid, _ in BATCHES:
        r = root / res
        inv = r / "diagnostics" / bid / "batch_inventory.sha256"
        out[bid] = PR.verify_inventory(r, inv, [bid, f"_logs/{bid}"]) if inv.exists() else {"ok": None}
    return out


def _git_head() -> dict:
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                               capture_output=True, text=True).stdout.strip()
        return {"head": head, "tracked_changes": bool(dirty)}
    except OSError:
        return {"head": None, "tracked_changes": None}


def all_candidates(root: pathlib.Path = ROOT) -> list:
    out = []
    for res, bid, pkg in BATCHES:
        out += recorded_candidates(root / res, bid, pkg)
    return out


def _target_check(pkg_new: pathlib.Path, target: str) -> None:
    """Every gate.json of the target package must name the target's checker."""
    if target not in TARGETS:
        raise RecheckError(f"unknown target package {target!r}")
    want = TARGETS[target][1]
    for g in sorted(pkg_new.glob("*_gate.json")):
        got = json.loads(g.read_text()).get("checker_version")
        if got != want:
            raise RecheckError(f"{g.name}: checker_version {got!r}, target {target} needs {want!r}")


def compare(prev: dict, rows: list, prev_sha: str) -> dict:
    """Candidate-by-candidate comparison with an earlier recheck (D-97). A difference is EXPECTED
    only when the earlier result was a scope_violation caused by ROM cells ($mem*) and the new
    checker no longer refuses it; every other difference is UNEXPECTED (to investigate)."""
    old = {rid(r): r for r in prev["rows"]}
    diffs, same, missing = [], 0, []
    for r in rows:
        o = old.get(rid(r))
        if o is None:
            missing.append(rid(r))
            continue
        a = {k: o["new"].get(k) for k in COMPARE_FIELDS}
        b = {k: r["new"].get(k) for k in COMPARE_FIELDS}
        if a == b:
            same += 1
            continue
        rom = a["formal_reason"] == "scope_violation" and "$mem" in str(o["new"].get("formal_error") or "") \
            and b["formal_reason"] != "scope_violation"
        diffs.append({"id": rid(r), "before": a, "after": b,
                      "kind": "expected:rom_table_no_longer_refused_as_state" if rom else "unexpected"})
    return {"schema": "candidate_recheck_comparison/v1", "previous": prev["recheck_id"],
            "previous_recheck_json_sha256": prev_sha, "previous_target": prev.get("target_package"),
            "fields": list(COMPARE_FIELDS), "candidates_compared": len(rows) - len(missing),
            "identical": same, "differences": diffs, "not_in_previous": missing,
            "not_rechecked_now": sorted(set(old) - {rid(r) for r in rows}),
            "unexpected": [d["id"] for d in diffs if d["kind"] == "unexpected"]}


def run(recheck_id: str, out_root: pathlib.Path, root: pathlib.Path = ROOT, recheck_fn=recheck_one,
        tool_versions=FE.tool_versions, target: str = TARGET_PACKAGE,
        compare_to: pathlib.Path | None = None) -> dict:
    out = (out_root / recheck_id).resolve()
    if out.exists():
        raise RecheckError(f"{out} exists; rechecks are immutable (use a new --recheck-id)")
    for res, bid, _ in BATCHES:
        if str(out).startswith(str((root / res / bid).resolve())):
            raise RecheckError("output must not be inside an original batch")
    before = inventories(root)
    if any(v.get("ok") is False for v in before.values()):
        raise RecheckError(f"an original batch differs from its inventory: {before}")
    cands = all_candidates(root)
    pkg_new = root / "external_sources" / "task_packages" / target
    _target_check(pkg_new, target)
    prev = prev_sha = None
    if compare_to is not None:
        compare_to = pathlib.Path(compare_to)
        prev_sha = sha256_file(compare_to)
        prev = json.loads(compare_to.read_text())
    out.mkdir(parents=True)
    t0 = time.monotonic()
    rows = []
    for c in cands:
        pkg_rec = root / "external_sources" / "task_packages" / c["package"]
        work = out / "work" / c["batch"] / c["seed"] / c["task"] / f"iter_{c['iteration']:03d}"
        t = time.monotonic()
        try:
            new = recheck_fn(c, pkg_rec, pkg_new, work)
        except Exception as e:                       # recorded, never hidden
            new = {"decision": "recheck_error", "error": f"{type(e).__name__}: {e}"}
        new["wall_s"] = round(time.monotonic() - t, 3)
        change = classify_change(c, new) if new["decision"] != "recheck_error" else "unexpected:recheck_error"
        rows.append({**c, "new": new, "change": change})
    after = inventories(root)
    result = {"schema": SCHEMA, "recheck_id": recheck_id, "target_package": target,
              "gate_contract": TARGETS[target][0], "checker": TARGETS[target][1],
              "replay_timeout_s": FE.DEFAULT_REPLAY_TIMEOUT_S,
              "code": _git_head(), "tools": _safe(tool_versions),
              "packages": {v: {p.name: sha256_file(p) for p in sorted((root / "external_sources" / "task_packages" / v).glob("*"))
                               if p.is_file()} for v in sorted({c["package"] for c in cands} | {target})},
              "inventory_before": before, "inventory_after": after,
              "candidates": len(rows), "wall_s": round(time.monotonic() - t0, 3),
              "summary": summarise(rows), "coverage": PR.coverage(pkg_new), "rows": rows}
    if prev is not None:
        if sha256_file(compare_to) != prev_sha:
            raise RecheckError(f"{compare_to} changed during the recheck")
        result["comparison"] = compare(prev, rows, prev_sha)
        (out / "comparison.json").write_text(json.dumps(result["comparison"], indent=1, sort_keys=True) + "\n")
    (out / "recheck.json").write_text(json.dumps(result, indent=1, sort_keys=True, default=str) + "\n")
    (out / "recheck.md").write_text(markdown(result))
    return result


def _safe(fn):
    try:
        return fn()
    except Exception as e:
        return {"error": str(e)}


def summarise(rows: list) -> dict:
    count = lambda key: dict(sorted(((k, sum(1 for r in rows if key(r) == k)) for k in {key(r) for r in rows}),
                                    key=lambda kv: str(kv[0])))
    struct = [r for r in rows if (r["new"].get("structure") or {}).get("candidate", {}).get("decisive")
              or (r["new"].get("source_structure") or {}).get("multiply_driven")]
    return {
        "by_change": count(lambda r: r["change"]),
        "by_batch_and_change": count(lambda r: f"{r['batch']}: {r['change']}"),
        "new_decisions": count(lambda r: r["new"].get("decision")),
        "new_formal": count(lambda r: f"{r['new'].get('formal')}/{r['new'].get('formal_reason')}"),
        "unknowns": [{"id": rid(r), "reason": r["new"].get("formal_reason"), "error": r["new"].get("formal_error")}
                     for r in rows if r["new"].get("formal") == FE.UNKNOWN],
        "unexpected": [{"id": rid(r), "change": r["change"]} for r in rows if r["change"].startswith("unexpected")],
        "structure": [{"id": rid(r),
                       "yosys_decisive": (r["new"].get("structure") or {}).get("candidate", {}).get("decisive"),
                       "yosys_placements": {p: {k: len(v) for k, v in d.items() if isinstance(v, list) and v}
                                            for p, d in ((r["new"].get("structure") or {}).get("candidate", {})
                                                         .get("placements") or {}).items()},
                       "source_scan": r["new"].get("source_structure")} for r in struct],
        "costs_s": {
            "icarus_recorded_test": round(sum((r["new"].get("icarus_recorded_test") or {}).get("wall_s") or 0 for r in rows), 3),
            "icarus_v4_test": round(sum((r["new"].get("icarus_v4_test") or {}).get("wall_s") or 0 for r in rows), 3),
            "formal_v3": round(sum(r["new"].get("formal_wall_s") or 0 for r in rows), 3),
            "formal_v3_max": max((r["new"].get("formal_wall_s") or 0 for r in rows), default=0),
            "recorded_formal": round(sum(r["recorded"].get("formal_s") or 0 for r in rows), 3)},
    }


def rid(r: dict) -> str:
    return f"{r['batch']}/{r['seed']}/{r['task']}#{r['iteration']}"


def markdown(res: dict) -> str:
    s = res["summary"]
    L = [f"# Candidate re-check {res['recheck_id']}", "",
         f"{res['candidates']} saved candidates; target package {res['target_package']}, "
         f"{res['gate_contract']}, checker {res['checker']} (replay budget {res['replay_timeout_s']} s). "
         f"No model calls. Code {res['code']}. Tools {res['tools']}.", "",
         f"Original batches unchanged: before {[(k, v.get('ok')) for k, v in res['inventory_before'].items()]}, "
         f"after {[(k, v.get('ok')) for k, v in res['inventory_after'].items()]}.", "",
         "## Changes", "", "| Change | Candidates |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in s["by_change"].items()]
    L += ["", "## Unexpected (investigate)", ""] + ([f"- {u['id']}: {u['change']}" for u in s["unexpected"]] or ["- none"])
    L += ["", "## Unknown formal results", ""] + ([f"- {u['id']}: {u['reason']} ({u['error']})" for u in s["unknowns"]] or ["- none"])
    L += ["", "## Structural findings", ""] + ([f"- {x['id']}: Yosys decisive {x['yosys_decisive']}, "
                                                f"placements {x['yosys_placements']}, source scan "
                                                f"{x['source_scan'].get('multiply_driven')}/{x['source_scan'].get('self_referential')}"
                                                for x in s["structure"]] or ["- none"])
    if "comparison" in res:
        c = res["comparison"]
        L += ["", f"## Comparison with {c['previous']} (sha256 {c['previous_recheck_json_sha256'][:12]}…)", "",
              f"{c['candidates_compared']} compared on {', '.join(c['fields'])}: {c['identical']} identical, "
              f"{len(c['differences'])} different ({len(c['unexpected'])} unexpected).", ""]
        L += [f"- {d['id']}: {d['kind']}: {d['before']} -> {d['after']}" for d in c["differences"]] or ["- no differences"]
    L += ["", "## Costs (s)", "", json.dumps(s["costs_s"]), "", "## Per candidate", "",
          "| Candidate | Recorded | New | v4 Icarus | Change |", "|---|---|---|---|---|"]
    for r in res["rows"]:
        v4 = r["new"].get("icarus_v4_test") or {}
        L.append(f"| {rid(r)} | {r['recorded']['decision']}/{r['recorded']['formal_class']} | "
                 f"{r['new'].get('decision')}/{r['new'].get('formal_class')} | "
                 f"{'' if not v4 else ('pass' if v4.get('passed') else str(v4.get('mismatches')) + '/' + str(v4.get('samples')))} | {r['change']} |")
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--recheck-id", default="recheck-d94-r1")
    ap.add_argument("--out-root", type=pathlib.Path, default=ROOT / "results" / "ace" / "recheck")
    ap.add_argument("--list", action="store_true", help="list the candidates and their language status only")
    ap.add_argument("--reconcile", type=pathlib.Path, help="re-classify a finished recheck directory")
    ap.add_argument("--target-package", choices=sorted(TARGETS), default=TARGET_PACKAGE,
                    help="v4 (formal_gate/v3, checker v2; default) or v5 (formal_gate/v4, checker v3; D-97)")
    ap.add_argument("--compare-to", type=pathlib.Path,
                    help="an earlier recheck.json to compare with, candidate by candidate (read only)")
    a = ap.parse_args(argv)
    if a.reconcile:
        print(json.dumps(reconcile(a.reconcile), indent=1))
        return 0
    if a.list:
        cands = all_candidates()
        for c in cands:
            v = LC.scan(pathlib.Path(c["path"]).read_text())
            print(f"{c['batch']}/{c['seed']}/{c['task']}#{c['iteration']}: recorded {c['recorded']['decision']}; "
                  f"v4 language {'reject ' + ','.join(sorted({x.construct for x in v})) if v else 'ok'}")
        print(f"{len(cands)} candidates")
        return 0
    res = run(a.recheck_id, a.out_root, target=a.target_package, compare_to=a.compare_to)
    print(json.dumps({k: res["summary"][k] for k in ("by_change", "unexpected", "costs_s")}, indent=1))
    if "comparison" in res:
        c = res["comparison"]
        print(json.dumps({k: c[k] for k in ("previous", "candidates_compared", "identical", "unexpected",
                                            "not_in_previous", "not_rechecked_now")}, indent=1))
        print(f"differences: {len(c['differences'])}")
    ok = all(v.get("ok") is not False for v in res["inventory_after"].values())
    print(f"wrote {a.out_root / a.recheck_id}; originals unchanged: {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
