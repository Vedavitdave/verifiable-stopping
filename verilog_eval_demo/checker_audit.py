"""Checker feasibility audit: independent Icarus simulation versus the Yosys formal verifier.

WHAT THIS IS AND IS NOT
-----------------------
A bounded audit of two checkers on pairs whose answer is already established:
the 6 formal-PoC controls (mux4to1, gray2bin x identical / semantic rewrite /
one-edit negative) and the 4 accepted D-50 mutants. It measures how often random
reference-versus-candidate simulation (diff_sim.py) agrees with the formal
verifier (formal_equivalence.py, reused unchanged), how often simulation misses
a proven difference, and what each check costs. It is NOT a success definition
and does NOT decide which checker features enter the stopping model.

ORDER PER PAIR (so simulation is never informed by Yosys)
---------------------------------------------------------
  1. random simulation      every (vector budget, seed) in the grid
  2. exhaustive simulation  every 2-valued input vector (combinational, <= 20 input bits);
                            gives the exact fraction of inputs that expose a difference
  3. formal check           check_equivalence(), including its own Icarus replay
  4. counterexample-directed simulation
                            only after 3, only for a confirmed COUNTEREXAMPLE: the
                            Yosys witness driven through the diff-sim harness. Recorded
                            separately; never counted as random-simulation evidence.

Every verdict is kept as returned. SIM_UNKNOWN and UNKNOWN/TIMEOUT stay their own
outcome and are never folded into pass or fail; disagreements are listed by name.

Inputs are pinned by the committed records (results/formal_poc, results/mutation_poc):
a file whose SHA-256 differs from its record is refused. Outputs go to an immutable
per-run directory; an existing run ID is refused.

    python3 verilog_eval_demo/checker_audit.py --run-id audit-r1
"""
from __future__ import annotations

import argparse
import json
import pathlib
import platform
import shutil
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import diff_sim as DS                                      # noqa: E402
import formal_equivalence as FE                            # noqa: E402

ROOT = HERE.parent
FORMAL_RECORDS = ROOT / "results" / "formal_poc" / "records.jsonl"
MUTATION_RECORDS = ROOT / "results" / "mutation_poc" / "records.jsonl"
RESULTS_ROOT = ROOT / "results" / "checker_audit"
WORK_ROOT = ROOT / "external_sources" / "checker_audit"     # gitignored

SCHEMA = "checker_audit/v1"
BUDGETS = (4, 16, 64, 256)
SEEDS = (1, 2, 3)

# Declared interfaces at shipped parameters (WID=4, lpm_size=4), copied from the
# port declarations of the pinned reference sources. diff_sim checks them against
# each design at compile time; nothing here is read from Yosys.
INTERFACES = {
    "mux4to1": DS.Interface("mux4to1", (
        DS.Port("e", "input", 1), DS.Port("s", "input", 2),
        DS.Port("i0", "input", 4), DS.Port("i1", "input", 4),
        DS.Port("i2", "input", 4), DS.Port("i3", "input", 4),
        DS.Port("z", "output", 4))),
    "gray2bin": DS.Interface("gray2bin", (
        DS.Port("gray", "input", 4), DS.Port("bin", "output", 4))),
}
PARAMS = {"mux4to1": {"WID": 4}, "gray2bin": {"lpm_size": 4}}

# Classification of one simulation verdict against one formal verdict.
AGREE_EQUAL = "agree_equal"                  # EQUIVALENT and SIM_PASS
AGREE_DIFFER = "agree_differ"                # COUNTEREXAMPLE and SIM_FAIL
SIM_MISS = "sim_missed_proven_difference"    # COUNTEREXAMPLE and SIM_PASS
SIM_FALSE_ALARM = "sim_fail_on_proven_equal" # EQUIVALENT and SIM_FAIL
UNRESOLVED_SIM = "unresolved_simulation"
UNRESOLVED_FORMAL = "unresolved_formal"
OTHER = "other"                              # e.g. candidate compile error vs a proof


def classify(sim_verdict: str, formal_result: str) -> str:
    if formal_result == FE.UNKNOWN:
        return UNRESOLVED_FORMAL
    if sim_verdict == DS.SIM_UNKNOWN:
        return UNRESOLVED_SIM
    table = {(DS.SIM_PASS, FE.EQUIVALENT): AGREE_EQUAL,
             (DS.SIM_FAIL, FE.COUNTEREXAMPLE): AGREE_DIFFER,
             (DS.SIM_PASS, FE.COUNTEREXAMPLE): SIM_MISS,
             (DS.SIM_FAIL, FE.EQUIVALENT): SIM_FALSE_ALARM}
    return table.get((sim_verdict, formal_result), OTHER)


def expected_sim(expected: str) -> str:
    return {FE.EQUIVALENT: DS.SIM_PASS, FE.COUNTEREXAMPLE: DS.SIM_FAIL}[expected]


def rel(path) -> str:
    path = pathlib.Path(path).resolve()
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


# ---------------------------------------------------------------- inputs

class InputError(Exception):
    pass


def load_pairs(formal_records=FORMAL_RECORDS, mutation_records=MUTATION_RECORDS,
               root=ROOT) -> list:
    """The 10 audit pairs, each pinned to the SHA-256 in its committed record."""
    pairs = []
    for line in pathlib.Path(formal_records).read_text().splitlines():
        r = json.loads(line)
        if r["run"] != 1:
            continue
        basis = {"positive_identical": "byte identity with the reference",
                 "positive_semantic": "exhaustive iverilog comparison (formal PoC pre-check)",
                 "negative": "hand-derived distinguishing witness (formal PoC pre-check)"}[r["control"]]
        pairs.append({"pair_id": f"{r['module']}:{r['control']}", "source": "formal_poc_control",
                      "module": r["module"], "top": r["top"],
                      "reference": r["reference"], "candidate": {k: r["candidate"][k] for k in ("path", "sha256")},
                      "expected": r["expected"], "expected_basis": basis})
    for line in pathlib.Path(mutation_records).read_text().splitlines():
        r = json.loads(line)
        if r.get("decision") != "ACCEPTED":
            continue
        pairs.append({"pair_id": f"{r['module']}:{r['mutation_id']}", "source": "accepted_mutant",
                      "module": r["module"], "top": r["top"],
                      "reference": {"path": r["golden"]["path"], "sha256": r["golden"]["sha256_pinned"]},
                      "candidate": {k: r["candidate"][k] for k in ("path", "sha256")},
                      "expected": FE.COUNTEREXAMPLE,
                      "expected_basis": "earlier Yosys verdict with confirmed Icarus replay (mutation pilot)"})
    by_sha = {}
    for p in pairs:
        for side in ("reference", "candidate"):
            path = pathlib.Path(root) / p[side]["path"]
            if not path.is_file():
                raise InputError(f"{p['pair_id']}: {side} {p[side]['path']} not found")
            if FE.sha256(path) != p[side]["sha256"]:
                raise InputError(f"{p['pair_id']}: {side} SHA-256 differs from its committed record")
        if p["module"] not in INTERFACES:
            raise InputError(f"{p['pair_id']}: no declared interface for {p['module']}")
        p["same_bytes_as"] = by_sha.get(p["candidate"]["sha256"])
        by_sha.setdefault(p["candidate"]["sha256"], p["pair_id"])
    return pairs


# ---------------------------------------------------------------- one pair

def audit_pair(p: dict, workdir: pathlib.Path, budgets=BUDGETS, seeds=SEEDS) -> dict:
    iface = INTERFACES[p["module"]]
    ref, cand = ROOT / p["reference"]["path"], ROOT / p["candidate"]["path"]
    w = workdir / p["pair_id"].replace(":", "__")

    sims = []
    for n in budgets:                                      # 1. random simulation
        for seed in seeds:
            vecs = DS.random_vectors(iface, n, seed)
            sims.append(DS.run_diffsim(ref, cand, iface, vecs, w / f"random_n{n}_s{seed}",
                                       mode="random", seed=seed))
    exhaustive = None                                      # 2. exhaustive simulation
    if iface.input_bits <= DS.MAX_EXHAUSTIVE_INPUT_BITS:
        exhaustive = DS.run_diffsim(ref, cand, iface, DS.exhaustive_vectors(iface),
                                    w / "exhaustive", mode="exhaustive")
        if exhaustive["verdict"] in (DS.SIM_PASS, DS.SIM_FAIL):
            exhaustive["distinguishing_fraction"] = exhaustive["mismatched_samples"] / exhaustive["vectors"]

    v = FE.check_equivalence(ref, cand, p["top"], None, w / "formal",      # 3. formal
                             expected_parameters=PARAMS[p["module"]])
    formal = {"result": v.result, "reason": v.reason, "error": v.error,
              "elapsed_s": v.elapsed_s, "counterexample": v.counterexample,
              "output_bits_compared": v.output_bits_compared, "tool": v.tool,
              "timeout_s": v.timeout_s}
    replay = v.replay                                       # kept apart from simulation evidence

    directed = None                                         # 4. counterexample-directed
    if v.is_confirmed_counterexample:
        try:
            vec = DS.directed_vector(iface, v.counterexample["inputs"])
            directed = DS.run_diffsim(ref, cand, iface, [vec], w / "cex_directed", mode="cex_directed")
        except ValueError as e:
            directed = {"verdict": DS.SIM_UNKNOWN, "reason": "malformed_output",
                        "error": f"could not map the counterexample: {e}"}

    for s in sims:
        s["vs_formal"] = classify(s["verdict"], v.result)
        s["matches_expected"] = s["verdict"] == expected_sim(p["expected"])
    if exhaustive:
        exhaustive["vs_formal"] = classify(exhaustive["verdict"], v.result)
        exhaustive["matches_expected"] = exhaustive["verdict"] == expected_sim(p["expected"])
    return {**p, "schema": SCHEMA, "interface": iface.to_dict(), "params": PARAMS[p["module"]],
            "random_sims": sims, "exhaustive_sim": exhaustive, "formal": formal,
            "formal_replay": replay, "cex_directed_sim": directed,
            "formal_matches_expected": v.result == p["expected"],
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds")}


# ---------------------------------------------------------------- summary

def summarize(records: list, budgets=BUDGETS) -> dict:
    """Counts only; every disagreement and unresolved check is listed by name."""
    out = {"pairs": len(records),
           "distinct_candidates": len({r["candidate"]["sha256"] for r in records}),
           "formal": {}, "random_by_budget": {}, "exhaustive": {}, "cex_directed": {},
           "disagreements": [], "unresolved": [], "cost_s": {}}
    for r in records:
        out["formal"][r["formal"]["result"]] = out["formal"].get(r["formal"]["result"], 0) + 1
        if not r["formal_matches_expected"]:
            out["disagreements"].append({"pair_id": r["pair_id"], "check": "formal",
                                         "expected": r["expected"], "got": r["formal"]["result"]})
        if r["formal"]["result"] == FE.UNKNOWN:
            out["unresolved"].append({"pair_id": r["pair_id"], "check": "formal",
                                      "reason": r["formal"]["reason"]})
    for n in budgets:
        rows = [s for r in records for s in r["random_sims"] if s["vectors"] == n]
        counts = {}
        for s in rows:
            counts[s["vs_formal"]] = counts.get(s["vs_formal"], 0) + 1
        out["random_by_budget"][str(n)] = {"checks": len(rows), **counts}
    for r in records:
        for s in r["random_sims"] + ([r["exhaustive_sim"]] if r["exhaustive_sim"] else []):
            label = f"{s['mode']} n={s['vectors']}" + (f" seed={s['seed']}" if s["seed"] is not None else "")
            if s["vs_formal"] in (SIM_MISS, SIM_FALSE_ALARM, OTHER):
                out["disagreements"].append({"pair_id": r["pair_id"], "check": label,
                                             "kind": s["vs_formal"], "sim": s["verdict"],
                                             "formal": r["formal"]["result"]})
            if s["verdict"] == DS.SIM_UNKNOWN:
                out["unresolved"].append({"pair_id": r["pair_id"], "check": label, "reason": s["reason"]})
    ex = [r["exhaustive_sim"] for r in records if r["exhaustive_sim"]]
    for s in ex:
        out["exhaustive"][s["vs_formal"]] = out["exhaustive"].get(s["vs_formal"], 0) + 1
    out["distinguishing_fraction"] = {r["pair_id"]: r["exhaustive_sim"].get("distinguishing_fraction")
                                      for r in records if r["exhaustive_sim"]}
    for r in records:
        d = r["cex_directed_sim"]
        if d is not None:
            out["cex_directed"][d["verdict"]] = out["cex_directed"].get(d["verdict"], 0) + 1
            if d["verdict"] != DS.SIM_FAIL:
                out["disagreements"].append({"pair_id": r["pair_id"], "check": "cex_directed",
                                             "kind": "formal_counterexample_not_reproduced_by_diffsim",
                                             "sim": d["verdict"], "formal": r["formal"]["result"]})

    def stats(xs):
        xs = [x for x in xs if x is not None]
        return {"n": len(xs), "median": round(statistics.median(xs), 4) if xs else None,
                "max": round(max(xs), 4) if xs else None, "total": round(sum(xs), 4)}
    for n in budgets:
        rows = [s for r in records for s in r["random_sims"] if s["vectors"] == n]
        out["cost_s"][f"random_n{n}_total"] = stats([s["timing_s"]["total"] for s in rows])
        out["cost_s"][f"random_n{n}_check_only"] = stats(
            [(s["timing_s"]["compile"] or 0) + (s["timing_s"]["run"] or 0)
             for s in rows if s["timing_s"]["compile"] is not None])
    out["cost_s"]["exhaustive_total"] = stats([s["timing_s"]["total"] for s in ex])
    out["cost_s"]["formal"] = stats([r["formal"]["elapsed_s"] for r in records])
    return out


# ---------------------------------------------------------------- main

def _git(*args) -> str | None:
    try:
        p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30)
        return p.stdout.strip() if p.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run-id", required=True, help="new, unused identifier for this run")
    args = ap.parse_args(argv)
    if not all(shutil.which(t) for t in ("iverilog", "vvp", "yosys")):
        print("REFUSED: iverilog, vvp and yosys must all be on PATH", file=sys.stderr)
        return 2
    out_dir, work = RESULTS_ROOT / args.run_id, WORK_ROOT / args.run_id
    if out_dir.exists() or work.exists():
        print(f"REFUSED: run ID {args.run_id} already has output; choose a new one", file=sys.stderr)
        return 2
    try:
        pairs = load_pairs()
    except InputError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2

    out_dir.mkdir(parents=True)
    work.mkdir(parents=True)
    config = {"schema": SCHEMA, "run_id": args.run_id,
              "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "git_commit": _git("rev-parse", "HEAD"),
              "git_tracked_changes": _git("status", "--porcelain", "--untracked-files=no"),
              "platform": platform.platform(), "python": platform.python_version(),
              "tools": FE.tool_versions(), "budgets": list(BUDGETS), "seeds": list(SEEDS),
              "exhaustive_limit_bits": DS.MAX_EXHAUSTIVE_INPUT_BITS,
              "formal_timeouts_s": {"solver": FE.DEFAULT_SOLVER_TIMEOUT_S, "wall": FE.DEFAULT_WALL_TIMEOUT_S},
              "sim_timeouts_s": {"compile": DS.DEFAULT_COMPILE_TIMEOUT_S, "sim": DS.DEFAULT_SIM_TIMEOUT_S},
              "pairs": [{k: p[k] for k in ("pair_id", "source", "expected", "expected_basis",
                                           "candidate", "same_bytes_as")} for p in pairs]}
    (out_dir / "config.json").write_text(json.dumps(config, indent=2) + "\n")

    t0 = time.monotonic()
    records = []
    with open(out_dir / "records.jsonl", "w") as fh:
        for p in pairs:
            rec = audit_pair(p, work)
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            records.append(rec)
            rs = rec["random_sims"]
            print(f"{p['pair_id']:28s} expected={p['expected']:14s} formal={rec['formal']['result']:15s} "
                  f"random fail={sum(s['verdict'] == DS.SIM_FAIL for s in rs)}/{len(rs)} "
                  f"exhaustive={rec['exhaustive_sim']['verdict'] if rec['exhaustive_sim'] else '-'}")
    summary = summarize(records)
    summary["wall_s"] = round(time.monotonic() - t0, 2)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")

    print(f"\n{len(records)} pairs ({summary['distinct_candidates']} distinct candidate files) "
          f"-> {rel(out_dir)}")
    print(f"formal: {summary['formal']}")
    for n, c in summary["random_by_budget"].items():
        print(f"random n={n:>4}: {c}")
    print(f"exhaustive: {summary['exhaustive']}   cex-directed: {summary['cex_directed']}")
    print(f"disagreements: {len(summary['disagreements'])}   unresolved: {len(summary['unresolved'])}")
    for d in summary["disagreements"]:
        print(f"  DISAGREE {d}")
    for u in summary["unresolved"]:
        print(f"  UNRESOLVED {u}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
