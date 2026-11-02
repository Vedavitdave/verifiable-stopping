"""ACE-RTL-style agentic harness over the existing VerilogEval components.

    SPEC -> GENERATOR -> VERIFIER -> REFLECTOR -> COORDINATOR
         -> UPDATED AGENTIC CONTEXT -> GENERATOR ...

This is a NEW CONTROL LAYER, not a replacement pipeline. Generation, verification,
reflection parsing, normalisation, hashing and telemetry are imported unchanged
(see `ace/_reuse.py`). `run_escalation_loop.py` is FROZEN as the legacy fixed-ladder
baseline that produced the 6,313-record corpus and is not modified.

Termination is configurable and is NOT hard-coded to the legacy five-candidate budget:

    saturation      (default) stop after N consecutive evaluated candidates with no
                    measurable improvement, N=5
    fixed           legacy budget, N=5
    stop_on_repeat  stop on the first normalised candidate repeat
    learned         reserved, not implemented
    gbt             opt-in provisional GBT stopping candidate (ace/gbt_live.py); never default

Two rules the loop enforces regardless of policy: stop immediately on verifier PASS,
and never exceed the hard safety cap (default 20).

Usage:
    python3 run_ace_loop.py --problems Prob005_notgate --termination saturation
    python3 run_ace_loop.py --problems-from ../verilog_eval_demo/subset30.json --dry-run
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime as _dt
import json
import pathlib
import sys
import traceback
import uuid
from typing import Any, Optional

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from ace import actions as A                       # noqa: E402
from ace import termination as T                   # noqa: E402
from ace._reuse import (                           # noqa: E402
    MODEL,
    _bounded_verifier_output,
    candidate_hash,
    candidate_hash_norm,
    compile_and_simulate,
    extract_interface,
    verifier_output_text,
)
from ace.context import AgentContext                # noqa: E402
from ace.coordinator import (                          # noqa: E402
    TOP_ACTION_EXHAUSTED, Coordinator, LadderPolicy,
)
from ace.metrics import Metric, Tier, metric_from_verify  # noqa: E402
from ace.reflector import reflect                   # noqa: E402
from ace.schema import TASK_IDENTITY_VERSION  # noqa: E402
from ace.schema import VERSION as TRAJECTORY_SCHEMA_VERSION  # noqa: E402
from ace.seeds import SEED_SCHEME_VERSION, SeedBook  # noqa: E402
import formal_gate as FG                             # noqa: E402  (used only with a success gate)

PROB_DIR = HERE / "problems"
DEFAULT_OUT_ROOT = HERE.parent / "results" / "ace"


def new_run_id() -> str:
    return f"{_dt.datetime.now().strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"


def problem_paths(problem_id: str, problems_dir: Optional[pathlib.Path] = None
                  ) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]:
    d = PROB_DIR if problems_dir is None else pathlib.Path(problems_dir)
    return (d / f"{problem_id}_prompt.txt",
            d / f"{problem_id}_test.sv",
            d / f"{problem_id}_ref.sv")


class TaskIdentityError(RuntimeError):
    """An external task whose package does not match its own manifest: refused before any model call."""


def external_task_identity(problem_id: str, problems_dir) -> Optional[dict]:
    """The dataset/source identity of a task read from a --problems-dir.

    None for the VerilogEval problem directory (the default path keeps its records).
    A packaged task (<id>_package.json beside it) must match its manifest byte for byte;
    its dataset label is external:<source>/<project>/<task_id>. A directory without a
    manifest is labelled external:unpackaged/<dir>/<id>, never as VerilogEval."""
    import hashlib
    d = pathlib.Path(problems_dir)
    if d.resolve() == PROB_DIR.resolve():
        return None
    mpath = d / f"{problem_id}_package.json"
    if not mpath.is_file():
        return {"identity_version": TASK_IDENTITY_VERSION, "packaged": False, "task_id": problem_id,
                "dataset": f"external:unpackaged/{d.name}/{problem_id}"}
    raw = mpath.read_bytes()
    m = json.loads(raw)
    if m.get("task_id") != problem_id:
        raise TaskIdentityError(f"{mpath}: manifest task_id {m.get('task_id')!r} != {problem_id!r}")
    for name, want in m["files"].items():
        if hashlib.sha256((d / name).read_bytes()).hexdigest() != want:
            raise TaskIdentityError(f"{d / name}: differs from its package manifest")
    prov = m["provenance"]
    return {"identity_version": TASK_IDENTITY_VERSION, "packaged": True, "task_id": problem_id,
            "dataset": f"external:{prov['source']}/{prov['project']}/{problem_id}",
            "source": prov["source"], "project": prov["project"], "oc_id": prov.get("oc_id"),
            "package_schema": m["schema"], "package_version": m["package_version"],
            "packager": m["packager"], "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "spec_sha256": m["spec"]["sha256"], "source_sha256": prov["source_sha256"],
            "prompt_sha256": m["files"][f"{problem_id}_prompt.txt"]}


def run_problem(
    problem_id: str,
    *,
    run_dir: pathlib.Path,
    run_id: str,
    seed: int,
    temperature: float,
    coordinator_factory,
    success_gate=None,
    problems_dir: Optional[pathlib.Path] = None,
) -> dict:
    """One problem, one run. Returns a summary; writes trajectory.jsonl incrementally.

    success_gate  None (default): the VerilogEval path, byte-for-byte unchanged.
                  A formal_gate.FormalGate: the formal-gated pilot (formal_gate/v1) --
                  Yosys runs on every compiled candidate and success needs Icarus PASS
                  and Yosys EQUIVALENT on the same candidate (see formal_gate.py).
    """
    if problems_dir is None:
        prompt_path, test_path, ref_path = problem_paths(problem_id)
    else:
        prompt_path, test_path, ref_path = problem_paths(problem_id, problems_dir)
    spec = prompt_path.read_text()
    interface = extract_interface(spec) or "(interface not machine-extracted -- see specification above)"

    prob_dir = run_dir / problem_id
    cand_dir = prob_dir / "candidates"
    cand_dir.mkdir(parents=True, exist_ok=False)     # never overwrite an existing run
    traj_path = prob_dir / "trajectory.jsonl"
    identity = external_task_identity(problem_id, problems_dir) if problems_dir is not None else None
    if identity is not None:
        (prob_dir / "task_identity.json").write_text(json.dumps(identity, indent=2) + "\n")
    gate_decisions: dict[str, int] = {}
    gate_halt: Optional[str] = None
    if success_gate is not None:
        # Before any model call: reference vs itself must pass Icarus on the task's own
        # testbench and be EQUIVALENT under Yosys. Otherwise the task is refused.
        pre = prob_dir / "gate_preflight"
        ref_as_cand = success_gate.candidate_form_reference(pre / "icarus_src")
        v = compile_and_simulate(ref_as_cand, test_path, ref_path, pre / "icarus_sim")
        if not v.get("passed"):
            raise FG.GateError("preflight failed: the reference does not pass its own testbench")
        success_gate.preflight(pre)
        (prob_dir / "gate_config.json").write_text(json.dumps(success_gate.config(), indent=2) + "\n")

    ctx = AgentContext(
        problem_id=problem_id, run_id=run_id, seed=seed,
        spec=spec, interface=interface, base_seed=seed,
        role_model_map={"generator": MODEL, "reflector": MODEL},
        **({"dataset": identity["dataset"]} if identity is not None else {}),
    )
    # Seeds derive from per-action invocation counters, never from the iteration
    # number: two policies reaching the same numbered invocation of the same action
    # get the same sample, so a difference between them is attributable to the policy.
    seedbook = SeedBook(base_seed=seed, problem_id=problem_id)
    coord = coordinator_factory(ctx)

    termination_reason: Optional[str] = None
    failed_generation: Optional[dict] = None
    iteration = 0

    with traj_path.open("a") as traj:
        while True:
            decision = coord.decide()
            if decision.terminate:
                termination_reason = decision.termination_reason
                break

            iteration += 1
            ctx.iteration = iteration
            context_before = ctx.to_log()
            supplied = coord.prompt_context()

            record: dict[str, Any] = {
                "trajectory_schema_version": TRAJECTORY_SCHEMA_VERSION,
                "record_type": "iteration",
                "problem_id": problem_id, "run_id": run_id, "seed": seed,
                "base_seed": seed, "seed_scheme_version": SEED_SCHEME_VERSION,
                "iteration": iteration,
                "model": MODEL,
                **decision.to_log(),
                "context_fields_supplied": sorted(supplied),
                "context_before": context_before,
            }

            # ---------------------------------------------------------- GENERATOR
            # Generate until a NOVEL candidate appears, or the action library is
            # exhausted. A duplicate never consumes an evaluated-candidate slot: it
            # is not written, compiled, simulated or reflected on. It is routed to an
            # unused, meaningfully different action instead. Every model call made
            # along the way is charged to this iteration.
            attempts: list[dict[str, Any]] = []
            all_calls: list[dict] = []
            retry_used = False
            is_diversity_retry = False
            result = None
            fatal = None

            while True:
                action = A.get(decision.action)
                att_temp = temperature
                if is_diversity_retry:
                    att_temp = A.diversity_temperature(att_temp)
                else:
                    # a fresh invocation of this action (a diversity retry claims its
                    # own invocation index when it is set up, just below)
                    invocation_index = seedbook.next_invocation(decision.action)
                    retry_index = 0
                ctx.action_invocations = dict(seedbook.action_invocations)

                try:
                    result = action.run(ctx, seeds=seedbook,
                                        invocation_index=invocation_index,
                                        retry_index=retry_index, temperature=att_temp)
                except NotImplementedError as exc:
                    fatal = ("action_not_implemented", f"action_not_implemented: {exc}")
                    break
                except Exception as exc:      # a backend failure must not kill the batch
                    fatal = ("generation_failed", f"generation_failed: {exc}")
                    break

                h_exact = candidate_hash(result.code)
                h_norm = candidate_hash_norm(result.code)
                duplicate = h_norm in ctx.seen_norm_hashes
                all_calls += [c for c in result.calls if c]

                att: dict[str, Any] = {
                    "attempt": len(attempts) + 1,
                    "action": decision.action,
                    "rung": ctx.current_rung,
                    "seed": result.seed,
                    "temperature": att_temp,
                    "action_invocation_index": invocation_index,
                    "retry_index": retry_index,
                    "seed_provenance": result.provenance,
                    "diversity_retry": is_diversity_retry,
                    "candidate_hash": h_exact,
                    "candidate_hash_norm": h_norm,
                    "duplicate": duplicate,
                    "calls": [c for c in result.calls if c],
                }
                attempts.append(att)

                if not duplicate:
                    break

                route = coord.route_duplicate(retry_already_used=retry_used)
                att["route"] = route.to_dict()

                if route.kind == "exhausted":
                    fatal = (TOP_ACTION_EXHAUSTED, route.reason)
                    break
                if route.kind == "diversity_retry":
                    # Spend the single retry on the rung's ENTRY action at a FRESH
                    # invocation index, not on repeating the steady action that just
                    # failed to diversify. Under seed scheme v2 a fresh invocation of
                    # a different action is a genuinely different sample.
                    retry_used = True
                    is_diversity_retry = True
                    decision = dataclasses.replace(
                        decision, action=route.action,
                        reason=f"diversity retry via the rung-{ctx.current_rung} entry "
                               f"action after a duplicate")
                    invocation_index = seedbook.next_invocation(route.action)
                    retry_index = 0
                    continue
                # escalate: ask the Coordinator for the higher rung's entry action
                is_diversity_retry = False
                decision = coord.decide()
                if decision.terminate:
                    fatal = (decision.termination_reason, decision.reason)
                    break

            record.update({
                **decision.to_log(),
                "generation_attempts": attempts,
                "duplicate_generations_this_iteration":
                    sum(1 for a in attempts if a["duplicate"]),
                "generation_calls": all_calls,
            })

            if fatal is not None:
                # No candidate was evaluated, so this must NOT become an iteration
                # record: "iteration record implies an evaluated candidate" is the
                # invariant every downstream consumer relies on. The attempt detail
                # is carried on the terminal event instead.
                reason, detail = fatal
                termination_reason = reason
                failed_generation = {
                    "reason": reason,
                    "detail": detail,
                    "iteration_attempted": iteration,
                    "generation_attempts": attempts,
                    "generation_calls": all_calls,
                    "action": decision.action,
                    "rung": ctx.current_rung,
                }
                if reason == "generation_failed":
                    failed_generation["traceback"] = traceback.format_exc(limit=4)
                iteration -= 1        # no candidate was evaluated in this iteration
                break

            code = result.code
            cand_path = cand_dir / f"iter_{iteration:03d}.v"
            cand_path.write_text(code)
            h_exact = candidate_hash(code)
            h_norm = candidate_hash_norm(code)

            record.update({
                "candidate_path": str(cand_path.relative_to(run_dir)),
                "candidate_hash": h_exact, "candidate_hash_norm": h_norm,
                "generation_temperature": result.temperature,
                "generation_seed": result.seed,
                "action_detail": result.detail,
            })

            # ----------------------------------------------------------- VERIFIER
            # formal_gate/v2 only: the restricted-language pilot contract is checked first.
            # A positively identified violation is NOT simulated or proved, and the candidate
            # is never rewritten; without a language contract this list is always empty.
            violations = success_gate.language_violations(code) if success_gate is not None else []
            sim_path = cand_dir / f"iter_{iteration:03d}_sim"
            if violations:
                verify = {"compile_ok": False, "compile_output": "", "compile_latency_s": 0.0,
                          "sim_ran": False, "sim_timed_out": False, "sim_output": "",
                          "sim_latency_s": 0.0, "passed": False, "mismatches": None,
                          "mismatch_total": None}
            else:
                try:
                    verify = compile_and_simulate(cand_path, test_path, ref_path, sim_path)
                except Exception as exc:
                    record["error"] = f"verifier_failed: {exc}"
                    record["traceback"] = traceback.format_exc(limit=4)
                    traj.write(json.dumps(record) + "\n"); traj.flush()
                    termination_reason = "verifier_failed"
                    break

            bounded, raw_chars, bounded_chars = _bounded_verifier_output(verify)
            metric = metric_from_verify(verify)
            loop_verify, gate, language = verify, None, None
            if success_gate is not None and violations:
                formal_result, icarus_metric = None, None
                gate = FG.language_outcome(verify, violations)
                loop_verify = gate.verify_for_loop
                gate_decisions[gate.decision] = gate_decisions.get(gate.decision, 0) + 1
                language = FG.language_record(violations)
                bounded = language["notice_text"]           # factual compatibility feedback
                bounded_chars = len(bounded)
            elif success_gate is not None:
                formal_result = (success_gate.check(cand_path, cand_dir / f"iter_{iteration:03d}_formal")
                                 if verify["compile_ok"] else None)
                gate = FG.adjudicate(verify, formal_result)
                loop_verify = gate.verify_for_loop
                gate_decisions[gate.decision] = gate_decisions.get(gate.decision, 0) + 1
                icarus_metric = metric.to_dict()
                if verify["passed"] and not loop_verify["passed"]:
                    # Icarus PASS not accepted: no usable mismatch fraction for progress.
                    metric = Metric(tier=Tier.FUNCTIONAL)
                if gate.notice_applied:
                    bounded = FG.feedback_with_notice(bounded, verify)
                    bounded_chars = len(bounded)

            record.update({
                "compile_ok": verify["compile_ok"],
                "compile_output": verify["compile_output"],           # RAW, stored in full
                "compile_latency_s": verify["compile_latency_s"],
                "sim_ran": verify["sim_ran"], "sim_timed_out": verify["sim_timed_out"],
                "sim_output": verify["sim_output"],                   # RAW, stored in full
                "sim_latency_s": verify["sim_latency_s"],
                "pass": loop_verify["passed"],
                "mismatches": verify["mismatches"], "mismatch_total": verify["mismatch_total"],
                "verifier_output_bounded": bounded,                   # what may enter a prompt
                "verifier_output_raw_chars": raw_chars,
                "verifier_output_bounded_chars": bounded_chars,
                "metric": metric.to_dict(),
            })
            if gate is not None:
                record["sim_pass"] = bool(verify["passed"])
                record["formal_gate"] = FG.iteration_record(gate, verify, formal_result, icarus_metric,
                                                            contract=success_gate.contract,
                                                            language=language)

            delta_eval = coord.observe_evaluation(
                action=decision.action, candidate=code, candidate_path=str(cand_path),
                verify_result=loop_verify, metric=metric, bounded_verifier_output=bounded,
                hash_exact=h_exact, hash_norm=h_norm,
            )
            record["context_delta_evaluation"] = delta_eval.to_dict()

            halted = gate is not None and gate.halt_reason is not None
            # ---------------------------------------------------------- REFLECTOR
            if not loop_verify["passed"] and not halted:
                rr = reflect(ctx, seeds=seedbook)
                record.update(rr.to_log())
                delta_ref = coord.observe_reflection(rr.reflection)
                record["context_delta_reflection"] = delta_ref.to_dict()

            record["context_after"] = ctx.to_log()
            traj.write(json.dumps(record) + "\n"); traj.flush()

            if halted:
                # Unresolved success evidence or a checker disagreement: neither success
                # nor ordinary failure. Stop and leave it for investigation.
                termination_reason = gate_halt = gate.halt_reason
                break
            if loop_verify["passed"]:
                termination_reason = "verifier_pass"
                break

        gate_terminal = {}
        if success_gate is not None:
            gate_terminal = {"formal_gate": {
                "contract": success_gate.contract, "decisions": gate_decisions,
                "halt_reason": gate_halt,
                "success_definition": "icarus_pass AND yosys_equivalent on the same candidate",
                "notice_policy": FG.NOTICE_POLICY_VERSION, "notice_sha256": FG.NOTICE_SHA256}}
            if success_gate.contract in FG.LANGUAGE_CONTRACTS:
                gate_terminal["formal_gate"].update({
                    "language_contract": success_gate.spec.language_contract,
                    "language_notice_policy": FG.LC.NOTICE_POLICY_VERSION,
                    "language_notice_sha256": FG.LC.NOTICE_SHA256})
            if success_gate.contract in FG.CHECKER_CONTRACTS:
                gate_terminal["formal_gate"].update({
                    "checker": success_gate.spec.checker_version,
                    "replay_timeout_s": success_gate.spec.replay_timeout_s})
        # A terminal record, so trajectory.jsonl alone says why the run ended.
        # Iteration records carry termination_reason=None by construction: at the
        # moment one is written the Coordinator decided to ACT, not to stop. Without
        # this record a downstream consumer reading only the trajectory cannot tell
        # a saturated run from a capped one -- which the reward model will need.
        traj.write(json.dumps({
            "trajectory_schema_version": TRAJECTORY_SCHEMA_VERSION,
            "problem_id": problem_id, "run_id": run_id, "seed": seed,
            "iteration": iteration,
            "record_type": "termination",
            "base_seed": seed,
            "seed_scheme_version": SEED_SCHEME_VERSION,
            "action_invocations": dict(seedbook.action_invocations),
            "terminate": True,
            "current_rung": ctx.current_rung,
            "highest_rung_reached": ctx.highest_rung_reached,
            "termination_reason": termination_reason,
            "solved": ctx.passed,
            "iterations_run": iteration,
            "best_metric": ctx.best_metric.to_dict() if ctx.best_metric else None,
            "best_candidate_path": ctx.best_candidate_path,
            "no_improvement_streak": ctx.no_improvement_streak,
            "duplicate_generations": ctx.duplicate_generations,
            "diversity_retries": ctx.diversity_retries,
            "action_exhausted": ctx.action_exhausted,
            "failed_generation": failed_generation,
            "attempted_candidates": len(ctx.seen_norm_hashes),
            "distinct_normalised_candidates": len(set(ctx.seen_norm_hashes)),
            "context_final": ctx.to_log(),
            **gate_terminal,
            **({"task_identity": identity} if identity is not None else {}),
        }) + "\n")
        traj.flush()

    summary = {
        "problem_id": problem_id, "run_id": run_id, "seed": seed,
        "iterations": iteration,
        "solved": ctx.passed,
        "termination_reason": termination_reason,
        "best_metric": ctx.best_metric.to_dict() if ctx.best_metric else None,
        "best_candidate_path": ctx.best_candidate_path,
        "no_improvement_streak": ctx.no_improvement_streak,
        "attempted_candidates": len(ctx.seen_norm_hashes),
        "distinct_normalised_candidates": len(set(ctx.seen_norm_hashes)),
        "trajectory": str(traj_path),
    }
    (prob_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="ACE-RTL-style harness (control layer only)")
    p.add_argument("--problems", nargs="*", default=[], help="problem ids")
    p.add_argument("--problems-from", type=pathlib.Path,
                   help="a subset json with a 'problems' list of {problem_id}")
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--temperature", type=float, default=0.0)
    p.add_argument("--termination", choices=T.POLICY_NAMES, default="saturation")
    p.add_argument("--termination-n", type=int, default=None,
                   help="N for saturation (default 5) or fixed (default 5)")
    p.add_argument("--hard-cap", type=int, default=T.HARD_CAP_DEFAULT)
    p.add_argument("--reset-after-no-improvement", type=int, default=2)
    p.add_argument("--no-reason-rung", action="store_true")
    p.add_argument("--out-root", type=pathlib.Path, default=DEFAULT_OUT_ROOT)
    p.add_argument("--run-id", default=None)
    p.add_argument("--problems-dir", type=pathlib.Path, default=None,
                   help="directory of <id>_prompt.txt/_test.sv/_ref.sv triples (default: VerilogEval)")
    p.add_argument("--success-gate", choices=("none", "formal"), default="none",
                   help="formal: formal-gated combinational pilot (formal_gate/v1); "
                        "needs <id>_gate.json beside each task")
    p.add_argument("--dry-run", action="store_true",
                   help="print the resolved configuration and problem list, call no model")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    ids = list(args.problems)
    if args.problems_from:
        data = json.loads(args.problems_from.read_text())
        ids += [p["problem_id"] for p in data["problems"]]
    if args.limit:
        ids = ids[: args.limit]
    if not ids:
        print("no problems selected (use --problems or --problems-from)", file=sys.stderr)
        return 2

    if args.termination == "gbt":
        # Opt-in provisional controller: default VerilogEval checker path and the pinned cap only.
        if args.success_gate != "none":
            print("refusing: --termination gbt is defined for the default testbench path only", file=sys.stderr)
            return 2
        if args.hard_cap != T.HARD_CAP_DEFAULT:
            print(f"refusing: --termination gbt requires --hard-cap {T.HARD_CAP_DEFAULT}", file=sys.stderr)
            return 2

    def factory(ctx):
        return Coordinator(
            ctx,
            termination=(T.build(args.termination, n=args.termination_n) if args.termination != "gbt"
                         else T.build("gbt", n=args.termination_n, trajectory_root=run_dir)),
            action_policy=LadderPolicy(
                reset_after_no_improvement=args.reset_after_no_improvement,
                allow_reason_rung=not args.no_reason_rung,
            ),
            hard_cap=args.hard_cap,
        )

    run_id = args.run_id or new_run_id()
    run_dir = args.out_root / run_id
    cfg = factory(AgentContext()).config()
    cfg.update({"run_id": run_id, "seed": args.seed, "temperature": args.temperature,
                "model": MODEL, "problems": ids,
                "seed_scheme_version": SEED_SCHEME_VERSION,
                "trajectory_schema_version": TRAJECTORY_SCHEMA_VERSION})
    if args.problems_dir is not None:
        cfg["problems_dir"] = str(args.problems_dir)
    if args.success_gate == "formal":
        # One gate contract per run: every task's gate settings must agree on the language
        # contract and the checker (none -> formal_gate/v1, rtl_language/v1 -> formal_gate/v2,
        # rtl_language/v1 + checker formal_equivalence/v2 -> formal_gate/v3).
        langs, specs = set(), []
        for pid in ids:
            _, _, ref = problem_paths(pid, args.problems_dir)
            try:
                spec = FG.TaskGateSpec.load(ref.parent / f"{pid}_gate.json", ref)
            except Exception as exc:
                print(f"refusing: cannot read gate settings for {pid}: {exc}", file=sys.stderr)
                return 2
            specs.append(spec)
            langs.add(spec.language_contract)
        if len(langs) != 1:
            print(f"refusing: tasks disagree on the language contract: {sorted(map(str, langs))}",
                  file=sys.stderr)
            return 2
        checkers = {(s.checker_version, s.replay_timeout_s) for s in specs}
        if len(checkers) != 1:
            print(f"refusing: tasks disagree on the checker: {sorted(map(str, checkers))}", file=sys.stderr)
            return 2
        lang = langs.pop()
        cfg["success_gate"] = {
            "contract": FG.contract_for(specs[0]),
            "success_definition": "icarus_pass AND yosys_equivalent on the same candidate",
            "formal_runs_on": "every compiled candidate",
            "notice_policy": FG.NOTICE_POLICY_VERSION, "notice_text": FG.NOTICE_TEXT,
            "notice_sha256": FG.NOTICE_SHA256,
            "per_task_settings": "<problem>/gate_config.json"}
        if lang:
            cfg["success_gate"]["language_contract"] = FG.LC.describe()
            cfg["success_gate"]["language_notice_template"] = FG.LC.NOTICE_TEMPLATE
        if specs[0].checker_version:
            cfg["success_gate"].update(FG.checker_settings(specs[0]))

    print(f"ACE harness | run {run_id} | {len(ids)} problem(s)")
    print(json.dumps(cfg, indent=2))
    if args.dry_run:
        print("\n[dry run] no model calls made")
        return 0

    run_dir.mkdir(parents=True, exist_ok=False)      # never overwrite an existing run
    (run_dir / "config.json").write_text(json.dumps(cfg, indent=2) + "\n")

    summaries = []
    for pid in ids:
        try:
            extra = {}
            if args.problems_dir is not None:
                extra["problems_dir"] = args.problems_dir
            if args.success_gate == "formal":
                _, _, ref = problem_paths(pid, args.problems_dir)
                extra["success_gate"] = FG.FormalGate(FG.TaskGateSpec.load(
                    ref.parent / f"{pid}_gate.json", ref))
            s = run_problem(pid, run_dir=run_dir, run_id=run_id, seed=args.seed,
                            temperature=args.temperature, coordinator_factory=factory, **extra)
        except Exception as exc:                     # one bad problem must not kill the batch
            s = {"problem_id": pid, "error": str(exc),
                 "traceback": traceback.format_exc(limit=4), "solved": False}
            print(f"  {pid}: ERROR {exc}", file=sys.stderr)
        else:
            print(f"  {pid}: {'PASS' if s['solved'] else 'fail'} "
                  f"after {s['iterations']} iteration(s) -- {s['termination_reason']}")
        summaries.append(s)

    (run_dir / "summary.json").write_text(json.dumps(summaries, indent=2) + "\n")
    solved = sum(1 for s in summaries if s.get("solved"))
    print(f"\n{solved}/{len(summaries)} solved | {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
