"""Turn external-RTL ACE repair trajectories into decision-state examples for a stopping model.

Two success contracts, chosen explicitly by `contract.success_definition` in the manifest
(never inferred, never mixed in one dataset):

icarus_and_formal  (formal-gated combinational pilot, formal_gate/v1; the current contract)
    The run was made with `run_ace_loop --success-gate formal`. Icarus gives the agent its
    feedback; SUCCESS = Icarus PASS and Yosys EQUIVALENT on the same candidate (the gated
    `pass` in the record). Gate fields are read from the trajectory itself.
simulation  (D-79, kept for comparison)
    Icarus PASS defines success; Yosys, if present, is an audit side file only.

Output: one row per decision state (a failed candidate with budget left):

  features   computed ONLY from that candidate and the ones before it
  label      1  a later candidate in the same run reaches success (per the contract) by the cap
             0  the run ended at the cap or by confirmed action exhaustion and no later
                candidate could still have been a success
             None (censored, with a reason) otherwise
  diagnostic_icarus_pass_later  (icarus_and_formal only) did Icarus accept ANY later candidate
             in this recorded run, formally rejected ones included? A diagnostic of
             simulation acceptance. It is NOT the label a simulation-only policy would have
             produced: after a formal reject the agent got the notice and kept repairing,
             so the continuation it saw differs from one that would have stopped.

CENSORING under icarus_and_formal (audited against the contract)
  interrupted                 no terminal record
  not_fixed_policy_end        stopped by another rule (saturation, verifier error, ...)
  success_gate_unresolved     the run halted: an Icarus pass whose formal check was unknown,
                              unsupported or an interface/parameter mismatch, or a formally
                              equivalent candidate whose Icarus run gave no result
  checker_disagreement        the run halted: Icarus FAIL on a formally equivalent candidate
  later_success_undecided     unsuccessful run in which a later compiled candidate had no
                              Icarus result AND no formal counterexample, so it might have
                              passed both
  Not censored: a formal unknown on a candidate Icarus FAILED (it cannot be a success,
  success needs an Icarus pass), and an Icarus timeout on a candidate with a formal
  counterexample (it cannot be a success either).
EXCLUDED: the state at the cap itself (no budget left).

DIAGNOSTICS (v5, D-94; never features, never labels): every row carries
  diagnostics.phase            what the state follows: after_language_reject (getting past the
                               pilot language restriction), after_compile_failure, or
                               after_evaluated (a candidate Icarus and Yosys actually checked:
                               functional-repair evidence)
  diagnostics.duplicate_group  id shared by rows of the same task with identical features (for
                               example seeds that share their opening candidates), else None
and the dataset reports phase_counts and duplicate_state_groups. Labels and features are
exactly v4's.

POOLING: one build = one collection contract. Runs whose gate contracts differ (formal_gate/v1,
v2, v3) are refused unless the caller names the reviewed decision that allows pooling them
(`allow_contract_pooling="D-..."`), which is recorded in the output.

REFUSED: VerilogEval, CVDP, ResBench (evaluation-only), checker-audit pairs, a gated
contract over ungated records (or the reverse), and a gated record without its gate field.
"""
from __future__ import annotations

import difflib
import json
import pathlib
import re
import sys
from dataclasses import dataclass
from typing import Optional

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from ace import trajectory as TRAJ                       # noqa: E402
from ace._reuse import normalize_code                    # noqa: E402
from ace.schema import GATE_CONTRACT_VERSION, GATE_CONTRACT_VERSIONS   # noqa: E402

SCHEMA = "stopping_dataset/v5"
SUCCESS_GATED = "icarus_and_formal"
SUCCESS_SIMULATION = "simulation"
SUCCESS_DEFINITIONS = (SUCCESS_GATED, SUCCESS_SIMULATION)

EVALUATION_ONLY_SOURCES = frozenset({"verilogeval", "cvdp", "resbench"})
CHECKER_AUDIT_SOURCES = frozenset({"checker_audit", "formal_poc", "formal_poc_control",
                                   "mutation_poc", "accepted_mutant"})
VERILOGEVAL_ID = re.compile(r"^Prob\d{3}_")

EQUIVALENT, COUNTEREXAMPLE, UNKNOWN = "EQUIVALENT", "COUNTEREXAMPLE", "UNKNOWN/TIMEOUT"
FORMAL_NOT_RUN = "NOT_RUN_COMPILE_FAILURE"
FORMAL_UNSUPPORTED = "NOT_SUPPORTED"
FORMAL_NOT_RUN_LANGUAGE = "NOT_RUN_LANGUAGE_REJECT"     # formal_gate/v2: contract violation, no checker ran
LANGUAGE_REJECT = "language_reject"
FORMAL_VALUES = frozenset({EQUIVALENT, COUNTEREXAMPLE, UNKNOWN, FORMAL_NOT_RUN, FORMAL_UNSUPPORTED})
UNSUPPORTED_REASONS = frozenset({"scope_violation", "unsupported_structure"})   # the latter: formal_gate/v3 only

PASS_REASON = "verifier_pass"
EXHAUSTION_REASON = "top_action_exhausted_repeat"
CAP_PREFIX = "hard_safety_cap"
GATE_HALTS = ("success_gate_unresolved", "checker_disagreement")

HISTORY = ("candidate_index", "remaining_budget", "current_rung", "highest_rung_so_far",
           "distinct_actions_so_far", "no_improvement_streak", "compile_failures_so_far",
           "last_compiled", "duplicate_generations_so_far", "truncated_generations_so_far",
           "cumulative_tokens", "last_step_tokens", "last_edit_fraction", "min_novelty",
           "candidate_lines", "language_reject_last", "language_rejects_so_far")
SIMULATION = ("sim_pass_last", "sim_mismatch_fraction", "best_mismatch_fraction_so_far",
              "mismatch_fraction_change", "sim_outputs_mismatching_fraction",
              "sim_first_mismatch_index", "sim_unknown")
FORMAL = ("formal_reject_last", "formal_rejects_so_far", "formal_unknown_last",
          "formal_cex_output_bit_fraction")
ALL_FEATURES = HISTORY + SIMULATION + FORMAL

HINT_OUT = re.compile(r"Hint: Output '([^']+)' has (\d+) mismatches\. First mismatch occurred at time (\d+)\.")
HINT_CLEAN = re.compile(r"Hint: Output '([^']+)' has no mismatches\.")
SAMPLE_PERIOD = 5


class AdapterError(ValueError):
    """A caller or data error that must stop the build (never a quiet censoring)."""


# ---------------------------------------------------------------- inputs

def load_manifest(path_or_dict) -> dict:
    m = path_or_dict if isinstance(path_or_dict, dict) else json.loads(pathlib.Path(path_or_dict).read_text())
    contract = m.get("contract") or {}
    for k in ("policy_id", "checker_contract_id", "cap", "success_definition"):
        if k not in contract:
            raise AdapterError(f"manifest contract missing {k}")
    if contract["success_definition"] not in SUCCESS_DEFINITIONS:
        raise AdapterError(f"success_definition must be one of {SUCCESS_DEFINITIONS}")
    if not isinstance(contract["cap"], int) or contract["cap"] < 2:
        raise AdapterError("contract cap must be an int >= 2")
    tasks = m.get("tasks") or {}
    if not tasks:
        raise AdapterError("manifest has no tasks")
    for pid, t in tasks.items():
        for k in ("task_id", "project_id", "source"):
            if not t.get(k):
                raise AdapterError(f"task {pid}: missing {k}")
        src = t["source"].lower()
        if src in EVALUATION_ONLY_SOURCES or VERILOGEVAL_ID.match(pid) or VERILOGEVAL_ID.match(t["task_id"]):
            raise AdapterError(f"task {pid}: evaluation-only benchmark, never training data")
        if src in CHECKER_AUDIT_SOURCES:
            raise AdapterError(f"task {pid}: checker-audit pair, not a training task")
        if not isinstance(t.get("formal_available_at_evaluation", False), bool):
            raise AdapterError(f"task {pid}: formal_available_at_evaluation must be a bool")
    return {"contract": contract, "tasks": tasks}


def load_formal(path) -> dict:
    """Optional audit side file (simulation contract): one JSON line per evaluated candidate."""
    out = {}
    if path is None:
        return out
    for line in pathlib.Path(path).read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("result") == UNKNOWN and r.get("reason") in UNSUPPORTED_REASONS:
            r = dict(r, result=FORMAL_UNSUPPORTED)
        if r.get("result") not in FORMAL_VALUES:
            raise AdapterError(f"formal record with unknown result {r.get('result')!r}")
        key = (r["problem_id"], int(r["iteration"]))
        if key in out:
            raise AdapterError(f"duplicate formal record for {key}")
        out[key] = r
    return out


# ---------------------------------------------------------------- per candidate

def _tokens(call: Optional[dict]) -> int:
    return 0 if not call else (call.get("input_tokens") or 0) + (call.get("output_tokens") or 0)


@dataclass
class Cand:
    iteration: int
    success: bool                          # per the contract
    sim_pass: bool                         # raw Icarus verdict
    compiled: bool
    mismatch_frac: Optional[float]         # raw Icarus measurement
    sim_unknown: bool
    outputs_mismatching_frac: Optional[float]
    first_mismatch_index: Optional[int]
    no_improvement_streak: int
    rung: Optional[int]
    action: Optional[str]
    duplicates: int
    truncations: int
    tokens: int
    code: Optional[str]
    formal: Optional[str]                  # EQUIVALENT / COUNTEREXAMPLE / UNKNOWN / NOT_SUPPORTED / NOT_RUN / None
    gate_decision: Optional[str]
    cex_output_bit_fraction: Optional[float]
    sim_s: float
    formal_s: Optional[float]
    language_checked: bool = False         # formal_gate/v2 runs only
    language_reject: bool = False          # a positively identified contract violation


def _sim_outputs(sim_output: Optional[str]) -> tuple:
    if not sim_output:
        return None, None
    bad, clean = HINT_OUT.findall(sim_output), HINT_CLEAN.findall(sim_output)
    total = len(bad) + len(clean)
    if total == 0:
        return None, None
    first = min((int(t) for _, _, t in bad), default=None)
    return len(bad) / total, (None if first is None else first // SAMPLE_PERIOD)


def _cex_fraction(cex: Optional[dict]) -> Optional[float]:
    if not cex:
        return None
    gold, gate = cex.get("yosys_gold_outputs") or {}, cex.get("yosys_gate_outputs") or {}
    if not gold or set(gold) != set(gate):
        return None
    bits = sum(len(v) for v in gold.values())
    diff = sum(a != b for k in gold for a, b in zip(gold[k], gate[k]))
    return diff / bits if bits else None


def _read_code(traj_path: pathlib.Path, rec: dict) -> Optional[str]:
    p = rec.get("candidate_path")
    if not p:
        return None
    for base in (traj_path.parent.parent, traj_path.parent):
        q = base / p
        if q.is_file():
            return q.read_text()
    return None


def _formal_label(result: Optional[str], reason: Optional[str]) -> Optional[str]:
    if result == UNKNOWN and reason in UNSUPPORTED_REASONS:
        return FORMAL_UNSUPPORTED
    return result


def _candidate(traj_path, rec, side: Optional[dict], success_definition: str) -> Cand:
    gate = rec.get("formal_gate")
    if success_definition == SUCCESS_GATED:
        if not gate or gate.get("contract") not in GATE_CONTRACT_VERSIONS:
            raise AdapterError(f"{traj_path}: iteration {rec['iteration']} has no formal-gate record "
                               f"({' or '.join(GATE_CONTRACT_VERSIONS)}); not a formal-gated run")
        if side is not None:
            raise AdapterError("gated runs carry their own formal results; no side file")
    elif gate is not None:
        raise AdapterError(f"{traj_path}: gated record under the simulation contract")
    compiled = bool(rec.get("compile_ok"))
    if gate:
        sim_pass = bool(gate["sim_pass"])
        raw_metric = gate.get("icarus_metric") or {}
        f = gate.get("formal") or {}
        decision = gate["decision"]
        language_checked = gate["contract"] != GATE_CONTRACT_VERSION
        language_reject = decision == LANGUAGE_REJECT
        if language_reject and not (gate.get("language") or {}).get("violations"):
            raise AdapterError(f"{traj_path}: iteration {rec['iteration']}: language_reject without "
                               "identified violations")
        formal = (FORMAL_NOT_RUN_LANGUAGE if language_reject else FORMAL_NOT_RUN if not compiled
                  else _formal_label(f.get("result"), f.get("reason")))
        cex, formal_s = f.get("counterexample"), f.get("elapsed_s")
        success = bool(rec.get("pass")) and decision == "accept"
    else:
        sim_pass = bool(rec.get("pass"))
        raw_metric = rec.get("metric") or {}
        if side and side.get("candidate_hash") != rec.get("candidate_hash"):
            raise AdapterError(f"{traj_path}: formal record for iteration {rec['iteration']} "
                               "is for a different candidate")
        formal = side.get("result") if side else None
        cex, formal_s = (side or {}).get("counterexample"), (side or {}).get("elapsed_s")
        success, decision = sim_pass, None
        language_checked = language_reject = False
    out_frac, first = _sim_outputs(rec.get("sim_output"))
    gens = rec.get("generation_calls") or []
    return Cand(
        iteration=rec["iteration"], success=success, sim_pass=sim_pass, compiled=compiled,
        mismatch_frac=raw_metric.get("mismatch_frac") if raw_metric.get("frac_comparable", True) else None,
        sim_unknown=compiled and (bool(rec.get("sim_timed_out")) or not rec.get("sim_ran", True)),
        outputs_mismatching_frac=out_frac, first_mismatch_index=first,
        no_improvement_streak=int((rec.get("context_after") or {}).get("no_improvement_streak") or 0),
        rung=rec.get("current_rung"), action=rec.get("coordinator_action"),
        duplicates=int(rec.get("duplicate_generations_this_iteration") or 0),
        truncations=sum(1 for c in gens if (c or {}).get("done_reason") == "length"),
        tokens=sum(_tokens(c) for c in gens) + _tokens(rec.get("reflection_call")),
        code=_read_code(traj_path, rec), formal=formal, gate_decision=decision,
        cex_output_bit_fraction=_cex_fraction(cex),
        sim_s=float(rec.get("compile_latency_s") or 0) + float(rec.get("sim_latency_s") or 0),
        formal_s=formal_s, language_checked=language_checked, language_reject=language_reject)


# ---------------------------------------------------------------- features (prefix only)

def _distance(a: str, b: str) -> float:
    return 1.0 - difflib.SequenceMatcher(None, normalize_code(a), normalize_code(b)).ratio()


def features_at(prefix: list, cap: int) -> dict:
    """Features of the decision state after the LAST candidate in `prefix`.
    Receives only the prefix, so later candidates cannot leak in by construction."""
    cur, prev = prefix[-1], prefix[:-1]
    fr = [c.mismatch_frac for c in prefix if c.mismatch_frac is not None]
    prev_fr = [c.mismatch_frac for c in prev if c.mismatch_frac is not None]
    codes_ok = cur.code is not None and all(c.code is not None for c in prev)
    decided = cur.formal in (EQUIVALENT, COUNTEREXAMPLE, UNKNOWN)
    f = {
        "candidate_index": cur.iteration,
        "remaining_budget": cap - cur.iteration,
        "current_rung": cur.rung,
        "highest_rung_so_far": max((c.rung for c in prefix if c.rung is not None), default=None),
        "distinct_actions_so_far": len({c.action for c in prefix if c.action}),
        "no_improvement_streak": cur.no_improvement_streak,
        "compile_failures_so_far": sum(not c.compiled and not c.language_reject for c in prefix),
        "last_compiled": int(cur.compiled),
        "duplicate_generations_so_far": sum(c.duplicates for c in prefix),
        "truncated_generations_so_far": sum(c.truncations for c in prefix),
        "cumulative_tokens": sum(c.tokens for c in prefix),
        "last_step_tokens": cur.tokens,
        "last_edit_fraction": _distance(prev[-1].code, cur.code) if prev and codes_ok else None,
        "min_novelty": min(_distance(c.code, cur.code) for c in prev) if prev and codes_ok else None,
        "candidate_lines": len(cur.code.splitlines()) if cur.code is not None else None,
        "language_reject_last": int(cur.language_reject) if cur.language_checked else None,
        "language_rejects_so_far": sum(c.language_reject for c in prefix) if cur.language_checked else None,
        "sim_pass_last": int(cur.sim_pass),
        "sim_mismatch_fraction": cur.mismatch_frac,
        "best_mismatch_fraction_so_far": min(fr) if fr else None,
        "mismatch_fraction_change": (cur.mismatch_frac - prev_fr[-1])
        if cur.mismatch_frac is not None and prev_fr else None,
        "sim_outputs_mismatching_fraction": cur.outputs_mismatching_frac,
        "sim_first_mismatch_index": cur.first_mismatch_index,
        "sim_unknown": int(cur.sim_unknown),
        "formal_reject_last": int(cur.gate_decision == "formal_reject") if cur.gate_decision else None,
        "formal_rejects_so_far": sum(c.gate_decision == "formal_reject" for c in prefix)
        if cur.gate_decision else None,
        "formal_unknown_last": int(cur.formal == UNKNOWN) if decided else None,
        "formal_cex_output_bit_fraction": cur.cex_output_bit_fraction,
    }
    assert set(f) == set(ALL_FEATURES)
    return f


PHASES = ("after_language_reject", "after_compile_failure", "after_evaluated")


def phase_of(c: Cand) -> str:
    """Diagnostic only: what kind of candidate the state follows."""
    if c.language_reject:
        return "after_language_reject"
    return "after_evaluated" if c.compiled else "after_compile_failure"


# ---------------------------------------------------------------- one trajectory

def _could_still_succeed(c: Cand, success_definition: str) -> bool:
    """Undecided candidate: its success under the contract is not ruled out by the record."""
    if not c.compiled or c.success:
        return False
    if success_definition == SUCCESS_GATED:
        # Success needs Icarus PASS and Yosys EQUIVALENT. A definite Icarus FAIL or a formal
        # counterexample rules it out; an Icarus non-result with no counterexample does not.
        return c.sim_unknown and c.formal != COUNTEREXAMPLE
    return c.sim_unknown


def adapt_trajectory(traj_path, task: dict, formal: dict, contract: dict, run_label: str) -> dict:
    traj_path = pathlib.Path(traj_path)
    cap, sdef = contract["cap"], contract["success_definition"]
    problem_id = traj_path.parent.name
    recs = TRAJ.iterations(traj_path)
    term = TRAJ.terminal(traj_path)
    its = [r["iteration"] for r in recs]
    if its != list(range(1, len(recs) + 1)):
        raise AdapterError(f"{traj_path}: iterations are not 1..n: {its}")
    if len(recs) > cap:
        raise AdapterError(f"{traj_path}: {len(recs)} candidates exceed the contract cap {cap}")
    cands = [_candidate(traj_path, r, formal.get((problem_id, r["iteration"])), sdef) for r in recs]
    contracts = {(r.get("formal_gate") or {}).get("contract") for r in recs}
    if term is not None and term.get("formal_gate"):
        contracts.add(term["formal_gate"].get("contract"))
    if len(contracts) > 1:
        raise AdapterError(f"{traj_path}: mixed gate contracts in one run: {sorted(map(str, contracts))}")
    if any(c.success for c in cands[:-1]):
        raise AdapterError(f"{traj_path}: a candidate succeeded but the run continued")
    if sdef == SUCCESS_SIMULATION and any(c.sim_pass for c in cands[:-1]):
        raise AdapterError(f"{traj_path}: a candidate passed simulation but the run continued")
    if term is not None and sdef == SUCCESS_GATED and not term.get("formal_gate"):
        raise AdapterError(f"{traj_path}: gated run without a terminal gate summary")
    ident = (term or {}).get("task_identity")
    if ident is not None:
        if ident.get("task_id") != task["task_id"]:
            raise AdapterError(f"{traj_path}: recorded task {ident.get('task_id')!r} != manifest {task['task_id']!r}")
        if (term.get("context_final") or {}).get("dataset") != ident.get("dataset"):
            raise AdapterError(f"{traj_path}: context dataset differs from the recorded task identity")
    run_id = f"{run_label}/{problem_id}"
    seed = recs[0].get("base_seed") if recs else None

    reason = (term or {}).get("termination_reason")
    if term is None:
        terminal = "interrupted"
    elif reason == PASS_REASON and cands and cands[-1].success:
        terminal = "success"
    elif sdef == SUCCESS_GATED and reason in GATE_HALTS:
        terminal = reason
    elif str(reason).startswith(CAP_PREFIX) and len(cands) == cap:
        terminal = "cap"
    elif reason == EXHAUSTION_REASON and term.get("action_exhausted"):
        terminal = "action_exhaustion"
    else:
        terminal = "not_fixed_policy_end"
    success_at = cands[-1].iteration if terminal == "success" else None
    genuine_fail = terminal in ("cap", "action_exhaustion")

    # Disagreements and audit (reported, never relabel).
    disagreements = []
    for c in cands:
        if c.sim_pass and c.formal == COUNTEREXAMPLE:
            disagreements.append({"iteration": c.iteration, "kind": "icarus_pass_formal_counterexample"})
        elif c.sim_pass and c.formal in (None, UNKNOWN, FORMAL_UNSUPPORTED):
            disagreements.append({"iteration": c.iteration, "kind": "icarus_pass_formal_unconfirmed"})
        elif c.compiled and not c.sim_pass and c.formal == EQUIVALENT:
            disagreements.append({"iteration": c.iteration, "kind": "icarus_fail_formal_equivalent"})

    rows, forced = [], 0
    for i, c in enumerate(cands):
        if c.iteration == success_at:
            break
        if c.iteration >= cap:
            forced += 1
            continue
        later = cands[i + 1:]
        if terminal == "success":
            label, why = 1, None
        elif genuine_fail:
            undecided = any(_could_still_succeed(d, sdef) for d in later)
            label, why = (None, "later_success_undecided") if undecided else (0, None)
        else:
            label, why = None, terminal
        row = {"run_id": run_id, "run_label": run_label, "problem_id": problem_id,
               "task_id": task["task_id"], "project_id": task["project_id"],
               "source": task["source"], "base_seed": seed, "state_index": c.iteration,
               "success_definition": sdef, "label": label, "censor_reason": why,
               "terminal_class": terminal,
               "formal_available_at_evaluation": bool(task.get("formal_available_at_evaluation", False)),
               "features": features_at(cands[: i + 1], cap),
               "diagnostics": {"phase": phase_of(c), "duplicate_group": None}}
        if sdef == SUCCESS_GATED:
            row["diagnostic_icarus_pass_later"] = (None if label is None
                                                   else int(any(d.sim_pass for d in later)))
        else:
            if label is None:
                audit = None
            elif any(d.formal == EQUIVALENT for d in later):
                audit = 1
            elif label == 1:
                audit = None
            else:
                audit = None if any(d.compiled and d.formal != COUNTEREXAMPLE for d in later) else 0
            row["label_formal_audit"] = audit
        rows.append(row)

    failed = (term or {}).get("failed_generation") or {}
    formal_counts, decisions = {}, {}
    for c in cands:
        formal_counts[c.formal or "MISSING"] = formal_counts.get(c.formal or "MISSING", 0) + 1
        if c.gate_decision:
            decisions[c.gate_decision] = decisions.get(c.gate_decision, 0) + 1
    summary = {"run_id": run_id, "problem_id": problem_id, "project_id": task["project_id"],
               "dataset": (ident or {}).get("dataset"),
               "manifest_sha256": (ident or {}).get("manifest_sha256"),
               "task_id": task["task_id"], "base_seed": seed, "success_definition": sdef,
               "terminal_class": terminal, "termination_reason": reason,
               "candidates": len(cands), "states": len(rows),
               "labelled": sum(r["label"] is not None for r in rows),
               "forced_stop_states_excluded": forced,
               "simulation_unknown_candidates": sum(c.sim_unknown for c in cands),
               "gate_contract": next(iter(contracts), None),
               "language_rejects": sum(c.language_reject for c in cands),
               "formal_audit": {"counts": formal_counts, "gate_decisions": decisions,
                                "final_candidate": cands[-1].formal if cands else None,
                                "disagreements": disagreements},
               "cost": {"model_tokens": sum(c.tokens for c in cands)
                        + sum(_tokens(x) for x in (failed.get("generation_calls") or [])),
                        "simulation_s": round(sum(c.sim_s for c in cands), 4),
                        "formal_s": round(sum(c.formal_s or 0 for c in cands), 4)}}
    return {"rows": rows, "summary": summary}


def duplicate_groups(rows: list) -> list:
    """Rows of the same task with identical features; sets diagnostics.duplicate_group."""
    groups = {}
    for r in rows:
        key = (r["project_id"], r["task_id"], json.dumps(r["features"], sort_keys=True))
        groups.setdefault(key, []).append(r)
    out = []
    for members in groups.values():
        if len(members) < 2:
            continue
        gid = f"dup-{len(out) + 1:03d}"
        for r in members:
            r["diagnostics"]["duplicate_group"] = gid
        out.append({"group": gid, "task_id": members[0]["task_id"],
                    "rows": [[r["run_id"], r["state_index"]] for r in members],
                    "labels": [r["label"] for r in members],
                    "conflicting_labels": len({r["label"] for r in members}) > 1})
    return out


def build(run_dirs: list, manifest, formal_paths: Optional[list] = None,
          allow_contract_pooling: Optional[str] = None) -> dict:
    """All trajectories in `run_dirs`. `formal_paths` (simulation contract only): one audit
    side file or None per run directory. Runs from different gate contracts are refused unless
    `allow_contract_pooling` names the reviewed decision that allows it."""
    m = load_manifest(manifest)
    formal_paths = formal_paths if formal_paths is not None else [None] * len(run_dirs)
    if len(run_dirs) != len(formal_paths):
        raise AdapterError("one formal side file (or None) per run directory")
    if m["contract"]["success_definition"] == SUCCESS_GATED and any(formal_paths):
        raise AdapterError("gated runs carry their own formal results; no side file")
    rows, runs, seen = [], [], set()
    for rd, fp in zip(run_dirs, formal_paths):
        rd = pathlib.Path(rd)
        formal = load_formal(fp)
        paths = sorted(rd.glob("*/trajectory.jsonl"))
        if not paths:
            raise AdapterError(f"no trajectories under {rd}")
        for p in paths:
            pid = p.parent.name
            if pid not in m["tasks"]:
                raise AdapterError(f"{p}: task {pid} is not in the manifest")
            out = adapt_trajectory(p, m["tasks"][pid], formal, m["contract"], rd.name)
            if out["summary"]["run_id"] in seen:
                raise AdapterError(f"duplicate run {out['summary']['run_id']}")
            seen.add(out["summary"]["run_id"])
            rows += out["rows"]
            runs.append(out["summary"])
    contracts = sorted({str(s["gate_contract"]) for s in runs})
    if len(contracts) > 1 and not allow_contract_pooling:
        raise AdapterError(f"runs from different collection contracts {contracts}; pooling them "
                           "needs a reviewed decision (allow_contract_pooling='D-...')")
    per_task = {}
    for r in rows:
        if r["label"] is not None:
            key = (r["project_id"], r["task_id"])
            per_task[key] = per_task.get(key, 0) + 1
    for r in rows:
        r["weight"] = 1 / per_task[(r["project_id"], r["task_id"])] if r["label"] is not None else 0.0
    terminal_counts, kinds, disagreements = {}, {}, []
    for s in runs:
        terminal_counts[s["terminal_class"]] = terminal_counts.get(s["terminal_class"], 0) + 1
        for d in s["formal_audit"]["disagreements"]:
            disagreements.append({"run_id": s["run_id"], **d})
            kinds[d["kind"]] = kinds.get(d["kind"], 0) + 1
    dups = duplicate_groups(rows)
    phase_counts = {}
    for r in rows:
        key = f"{r['diagnostics']['phase']}/label={r['label']}"
        phase_counts[key] = phase_counts.get(key, 0) + 1
    return {"schema": SCHEMA, "contract": m["contract"], "rows": rows, "runs": runs,
            "gate_contracts": contracts,
            "contract_pooling": ({"contracts": contracts, "allowed_by": allow_contract_pooling}
                                 if len(contracts) > 1 else None),
            "phase_counts": dict(sorted(phase_counts.items())),
            "duplicate_state_groups": dups,
            "terminal_counts": terminal_counts,
            "labelled_states": sum(r["label"] is not None for r in rows),
            "censored_states": sum(r["label"] is None for r in rows),
            "disagreements": disagreements, "disagreement_counts": kinds,
            "language_rejects": sum(s.get("language_rejects", 0) for s in runs)}


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--run", nargs="+", action="append", metavar="RUN_DIR [FORMAL_JSONL]", required=True)
    ap.add_argument("--out", required=True, type=pathlib.Path)
    a = ap.parse_args(argv)
    data = build([r[0] for r in a.run], a.manifest, [r[1] if len(r) > 1 else None for r in a.run])
    with a.out.open("x") as fh:
        json.dump(data, fh, indent=1, allow_nan=False)
    print(f"{data['labelled_states']} labelled, {data['censored_states']} censored states; "
          f"runs: {data['terminal_counts']}; disagreements: {data['disagreement_counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
