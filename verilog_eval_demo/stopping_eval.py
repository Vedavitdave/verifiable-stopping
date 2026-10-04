#!/usr/bin/env python3
"""Stopping-evaluation setup, parts A-D (docs/stopping_evaluation_setup_plan.md, D-68).

One question: if the harness had used a different STOP rule -- and nothing else had
changed -- how many tokens would it have saved, and which verified solves would it
have lost?

    A. metrics     tokens, verified solves, terminal reasons, paired outcomes
    B. replay      apply a stopping rule to an already-completed reference run
    C. recovery    at each early unsuccessful stop, what the recorded continuation did
    D. scoring     Brier score and reliability of a predicted chance of success

This file reads trajectories. It never calls a model, never runs a verifier and never
writes into a results directory.

WHAT REPLAY CAN AND CANNOT SAY
A replayed rule sees only what the agent had recorded up to the candidate it is
deciding on, and can only stop a run EARLIER than (or where) the reference stopped.
That is exact for a stopping-only change, because the termination policy decides when
to stop and never which action comes next (ace/coordinator.py). It says nothing about
continuing PAST the reference's own stop: no such candidates were ever generated.

DECISION POINT
The harness verifies a candidate, reflects on a failure, and only then decides whether
to stop (run_ace_loop.py). A stop "after candidate t" has therefore already paid for
the reflection on t, and token totals include it.

TOKENS
Every model call is counted: generation and reflection calls on each evaluated
candidate, PLUS generation calls made after the last evaluated candidate that never
produced a novel one (the terminal record's `failed_generation`). Earlier reports in
docs/ summed iteration records only, so reference totals here can be slightly higher;
`iteration_tokens` and `terminal_attempt_tokens` are reported separately so the two
reconcile.

    python3 verilog_eval_demo/stopping_eval.py selfcheck RUN_ROOT [RUN_ROOT ...]
    python3 verilog_eval_demo/stopping_eval.py replay    RUN_ROOT [RUN_ROOT ...]
    python3 verilog_eval_demo/stopping_eval.py longrun   RUN_ROOT [RUN_ROOT ...]

LONG REFERENCE RUNS (D-71)
A reference run made with the give-up rule switched off (it ends only on PASS, the hard
cap, or when no novel candidate can be generated) records what happens AFTER the point
where `baseline-v1` would have stopped. Cutting such a run with saturation(5) gives the
baseline's own behaviour exactly -- same reasoning as above -- and the candidates after
that cut answer the recovery question for the baseline's stops without a live probe.
`longrun` reports every rule against that emulated baseline; a rule that runs longer
than the baseline can therefore GAIN solves as well as lose them.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Sequence

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from ace import trajectory as TRAJ          # noqa: E402

PASS_REASON = "verifier_pass"
RULE_REASON_PREFIX = "stopped_by_rule:"


# ------------------------------------------------------------------ loading
def _call_tokens(call: Optional[dict]) -> int:
    if not call:
        return 0
    return (call.get("input_tokens") or 0) + (call.get("output_tokens") or 0)


@dataclass(frozen=True)
class Candidate:
    """One evaluated candidate, reduced to what a stopping rule may look at."""
    iteration: int
    passed: bool
    tier: Optional[str]                 # PASS / FUNCTIONAL / COMPILE_FAILURE
    mismatch_frac: Optional[float]
    no_improvement_streak: int
    duplicate_generations: int          # repeats rejected while producing this candidate
    action: Optional[str]
    rung: Optional[int]
    tokens: int                         # every model call charged to this candidate


@dataclass(frozen=True)
class ProblemRun:
    problem_id: str
    candidates: tuple                    # tuple[Candidate, ...]
    terminal_reason: str
    terminal_attempt_tokens: int         # calls after the last candidate that produced none

    @property
    def solve_iteration(self) -> Optional[int]:
        for c in self.candidates:
            if c.passed:
                return c.iteration
        return None

    @property
    def solved(self) -> bool:
        return self.solve_iteration is not None

    @property
    def iteration_tokens(self) -> int:
        return sum(c.tokens for c in self.candidates)

    @property
    def total_tokens(self) -> int:
        return self.iteration_tokens + self.terminal_attempt_tokens


@dataclass(frozen=True)
class Run:
    label: str
    path: str
    config: dict
    problems: tuple                      # tuple[ProblemRun, ...], sorted by problem_id


def _run_dir(root: pathlib.Path) -> pathlib.Path:
    return root if root.name == "run" else root / "run"


def load_problem(traj_path: pathlib.Path) -> ProblemRun:
    term = TRAJ.terminal(traj_path)
    if term is None:
        raise ValueError(f"{traj_path}: no terminal record -- the trajectory never finished")
    cands = []
    for rec in TRAJ.iterations(traj_path):
        metric = rec.get("metric") or {}
        after = rec.get("context_after") or {}
        tokens = sum(_call_tokens(c) for c in (rec.get("generation_calls") or []))
        tokens += _call_tokens(rec.get("reflection_call"))
        cands.append(Candidate(
            iteration=rec["iteration"], passed=bool(rec.get("pass")),
            tier=metric.get("tier_name"), mismatch_frac=metric.get("mismatch_frac"),
            no_improvement_streak=int(after.get("no_improvement_streak") or 0),
            duplicate_generations=int(rec.get("duplicate_generations_this_iteration") or 0),
            action=rec.get("coordinator_action"), rung=rec.get("current_rung"), tokens=tokens))
    its = [c.iteration for c in cands]
    if its != list(range(1, len(cands) + 1)):
        raise ValueError(f"{traj_path}: iterations are not 1..n in order: {its}")
    if any(c.passed for c in cands[:-1]):
        raise ValueError(f"{traj_path}: a candidate passed but the run continued")
    failed = term.get("failed_generation") or {}
    extra = sum(_call_tokens(c) for c in (failed.get("generation_calls") or []))
    return ProblemRun(traj_path.parent.name, tuple(cands),
                      str(term.get("termination_reason")), extra)


def load_run(root) -> Run:
    root = pathlib.Path(root)
    rd = _run_dir(root)
    paths = sorted(rd.glob("*/trajectory.jsonl"))
    if not paths:
        raise ValueError(f"no trajectories under {rd}")
    cfg_path = rd / "config.json"
    cfg = json.loads(cfg_path.read_text()) if cfg_path.exists() else {}
    return Run(root.name, str(root), cfg, tuple(load_problem(p) for p in paths))


# ------------------------------------------------------------------ rules
@dataclass(frozen=True)
class Rule:
    """A stopping rule. `fires(prefix)` is asked after each NON-passing candidate and
    receives only the candidates evaluated so far -- it cannot see the future."""
    name: str
    fires: Callable[[Sequence[Candidate]], bool]
    saturation_n: Optional[int] = None   # set for saturation rules, for the validity check


def reference_rule() -> Rule:
    """Never stops early: reproduces the reference run."""
    return Rule("reference", lambda prefix: False)


def saturation(n: int) -> Rule:
    """Stop after n consecutive candidates with no measurable improvement -- the
    baseline's own rule (n=5), using the streak the harness itself recorded."""
    if n < 1:
        raise ValueError("saturation n must be >= 1")
    return Rule(f"saturation({n})", lambda prefix: prefix[-1].no_improvement_streak >= n, n)


def fixed_budget(n: int) -> Rule:
    """Stop after n evaluated candidates."""
    if n < 1:
        raise ValueError("fixed budget must be >= 1")
    return Rule(f"fixed_budget({n})", lambda prefix: len(prefix) >= n)


def stop_on_duplicate() -> Rule:
    """Stop after the first candidate whose generation produced a repeat. (A repeat is
    rejected before verification, so it never appears as a candidate itself.)"""
    return Rule("stop_on_duplicate", lambda prefix: prefix[-1].duplicate_generations > 0)


def default_rules() -> list:
    return ([saturation(n) for n in (1, 2, 3, 4, 5)]
            + [fixed_budget(n) for n in (1, 2, 3, 5)] + [stop_on_duplicate()])


BASELINE_SATURATION_N = 5                # baseline-v1's stop rule (D-33); not a parameter


def extended_rules() -> list:
    """For long reference runs: the default rules plus ones that run past the baseline."""
    return ([saturation(n) for n in (1, 2, 3, 4, 5, 6, 8, 10)]
            + [fixed_budget(n) for n in (1, 2, 3, 5, 8, 10, 15)] + [stop_on_duplicate()])


def reference_saturation_n(run: Run) -> Optional[int]:
    term = run.config.get("termination") or {}
    return term.get("n_no_improvement") if term.get("policy") == "saturation" else None


def check_rule_is_replayable(rule: Rule, run: Run) -> None:
    """A rule more permissive than the reference would have continued where the
    reference stopped; replay cannot evaluate that, so it is refused outright."""
    ref_n = reference_saturation_n(run)
    if rule.saturation_n is not None and ref_n is not None and rule.saturation_n > ref_n:
        raise ValueError(f"{rule.name} is more permissive than the reference run's "
                         f"saturation({ref_n}); replay cannot evaluate continuing past it")


# ------------------------------------------------------------------ B. replay
@dataclass(frozen=True)
class Outcome:
    problem_id: str
    solved: bool
    stop_iteration: int                  # candidates evaluated under this rule
    tokens: int
    reason: str
    stopped_early: bool                  # the rule fired before the reference ended


def replay_problem(p: ProblemRun, rule: Rule) -> Outcome:
    spent = 0
    for i, c in enumerate(p.candidates):
        spent += c.tokens
        if c.passed:
            return Outcome(p.problem_id, True, c.iteration, spent, PASS_REASON, False)
        prefix = p.candidates[:i + 1]                       # the past only
        if rule.fires(prefix):
            is_last = i == len(p.candidates) - 1
            # Firing on the reference's final candidate is not an early stop: the
            # reference made no further evaluated candidate either. But the reference
            # may still have spent tokens on generation attempts after it.
            early = (not is_last) or p.terminal_attempt_tokens > 0
            return Outcome(p.problem_id, False, c.iteration, spent,
                           RULE_REASON_PREFIX + rule.name, early)
    return Outcome(p.problem_id, False, len(p.candidates), p.total_tokens,
                   p.terminal_reason, False)


def replay_run(run: Run, rule: Rule) -> list:
    check_rule_is_replayable(rule, run)
    return [replay_problem(p, rule) for p in run.problems]


# ------------------------------------------------------------------ A. metrics
def summarize(outcomes: Sequence[Outcome]) -> dict:
    solved = sum(o.solved for o in outcomes)
    tokens = sum(o.tokens for o in outcomes)
    return {
        "problems": len(outcomes), "solved": solved,
        "solve_rate": solved / len(outcomes) if outcomes else None,
        "total_tokens": tokens,                               # includes unsolved problems
        "tokens_per_verified_solve": tokens / solved if solved else None,   # pooled
        "candidates": sum(o.stop_iteration for o in outcomes),
        "reasons": dict(Counter(_reason_class(o.reason) for o in outcomes)),
    }


def _reason_class(reason: str) -> str:
    return reason.split("(")[0] if not reason.startswith(RULE_REASON_PREFIX) else "stopped_by_rule"


def compare(reference: Sequence[Outcome], policy: Sequence[Outcome]) -> dict:
    """Paired, per problem. Against the reference run itself nothing can be gained, only
    lost; against a baseline CUT from a longer run, a rule that runs longer can gain."""
    ref = {o.problem_id: o for o in reference}
    pol = {o.problem_id: o for o in policy}
    if set(ref) != set(pol):
        raise ValueError("reference and policy cover different problems")
    lost = sorted(k for k in ref if ref[k].solved and not pol[k].solved)
    gained = sorted(k for k in ref if pol[k].solved and not ref[k].solved)
    ref_tok, pol_tok = sum(o.tokens for o in reference), sum(o.tokens for o in policy)
    return {"tokens_saved": ref_tok - pol_tok,
            "tokens_saved_frac": (ref_tok - pol_tok) / ref_tok if ref_tok else None,
            "solves_lost": lost, "solves_gained": gained}


# ------------------------------------------------------------------ C. recovery
@dataclass(frozen=True)
class Recovery:
    problem_id: str
    stop_iteration: int
    recovered: Optional[bool]            # None = no recorded continuation: needs a live probe
    extra_candidates: int                # candidates the recorded continuation evaluated
    extra_tokens: int                    # tokens the recorded continuation spent
    continuation_end: Optional[str]      # how the recorded continuation ended


def recovery_check(run: Run, outcomes: Sequence[Outcome]) -> list:
    """For every unsuccessful stop: what did the reference's recorded continuation do?

    `recovered=True`  the reference went on to a verified solve; extra_* is the cost of
                      reaching it from the stop.
    `recovered=False` the reference continued and did not solve; extra_* is everything
                      it spent trying. This is NOT evidence the problem was unsolvable.
    `recovered=None`  the stop coincides with the reference's own end, so nothing was
                      recorded past it. Only a live probe can answer.
    """
    by_id = {p.problem_id: p for p in run.problems}
    out = []
    for o in outcomes:
        if o.solved:
            continue
        p = by_id[o.problem_id]
        if not o.stopped_early:
            out.append(Recovery(o.problem_id, o.stop_iteration, None, 0, 0, None))
            continue
        rest = p.candidates[o.stop_iteration:]
        if p.solved:
            upto = [c for c in rest if c.iteration <= p.solve_iteration]
            out.append(Recovery(o.problem_id, o.stop_iteration, True, len(upto),
                                sum(c.tokens for c in upto), PASS_REASON))
        else:
            out.append(Recovery(o.problem_id, o.stop_iteration, False, len(rest),
                                sum(c.tokens for c in rest) + p.terminal_attempt_tokens,
                                p.terminal_reason))
    return out


def summarize_recovery(recs: Sequence[Recovery]) -> dict:
    rec = [r for r in recs if r.recovered is True]
    return {"unsuccessful_stops": len(recs),
            "recovered": len(rec),
            "not_recovered_in_recorded_continuation": sum(r.recovered is False for r in recs),
            "needs_live_probe": sum(r.recovered is None for r in recs),
            "recovery_tokens": sum(r.extra_tokens for r in rec),
            "recovery_candidates": sum(r.extra_candidates for r in rec)}


# ------------------------------------------------------------------ D. scoring
@dataclass(frozen=True)
class State:
    """A decision point: after a non-passing candidate, should the run continue?
    `label` is the observed continuation under the policy that produced the run:
    1 if it later reached a verified solve, else 0."""
    problem_id: str
    iteration: int
    prefix: tuple
    label: int


def decision_states(run: Run) -> list:
    out = []
    for p in run.problems:
        for i, c in enumerate(p.candidates):
            if not c.passed:
                out.append(State(p.problem_id, c.iteration, p.candidates[:i + 1], int(p.solved)))
    return out


def _check_pairs(ps: Sequence[float], ys: Sequence[int]) -> None:
    if len(ps) != len(ys) or not ps:
        raise ValueError("predictions and labels must be non-empty and the same length")
    if any(not (0.0 <= p <= 1.0) for p in ps):
        raise ValueError("every prediction must be a probability in [0, 1]")
    if any(y not in (0, 1) for y in ys):
        raise ValueError("every label must be 0 or 1")


def brier(ps: Sequence[float], ys: Sequence[int]) -> float:
    _check_pairs(ps, ys)
    return sum((p - y) ** 2 for p, y in zip(ps, ys)) / len(ps)


def score(ps: Sequence[float], ys: Sequence[int], bins: int = 10) -> dict:
    """Brier score with the two trivial floors it must be read against, and a
    reliability table: within each probability bin, mean prediction vs observed rate."""
    _check_pairs(ps, ys)
    base = sum(ys) / len(ys)
    table = []
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(ps) if (lo <= p < hi) or (b == bins - 1 and p == 1.0)]
        if idx:
            table.append({"bin": f"[{lo:.1f}, {hi:.1f}{']' if b == bins - 1 else ')'}",
                          "n": len(idx),
                          "mean_predicted": sum(ps[i] for i in idx) / len(idx),
                          "observed_rate": sum(ys[i] for i in idx) / len(idx)})
    return {"n": len(ps), "base_rate": base, "brier": brier(ps, ys),
            "brier_always_base_rate": brier([base] * len(ys), ys),
            "brier_always_zero": brier([0.0] * len(ys), ys),
            "reliability": table}


# ------------------------------------------------------------------ self-check
def selfcheck(run: Run) -> list:
    """Replaying the reference's OWN saturation rule must reproduce every recorded stop.
    Returns a list of discrepancies; empty means the replay engine agrees with the run."""
    n = reference_saturation_n(run)
    if n is None:
        return [f"{run.label}: reference run does not use a saturation policy; nothing to check"]
    problems = []
    for p, o in zip(run.problems, replay_run(run, saturation(n))):
        recorded_saturated = p.terminal_reason.startswith("saturated")
        fired = o.reason.startswith(RULE_REASON_PREFIX)
        if p.solved != o.solved:
            problems.append(f"{p.problem_id}: solved {p.solved} recorded vs {o.solved} replayed")
        if o.stop_iteration != len(p.candidates):
            problems.append(f"{p.problem_id}: recorded {len(p.candidates)} candidates, "
                            f"replay stopped at {o.stop_iteration}")
        if recorded_saturated != fired:
            problems.append(f"{p.problem_id}: recorded '{p.terminal_reason}' but the replayed "
                            f"rule {'fired' if fired else 'did not fire'}")
        if o.tokens != p.total_tokens:
            problems.append(f"{p.problem_id}: recorded {p.total_tokens} tokens, replay {o.tokens}")
    return problems


# ------------------------------------------------------------------ long reference runs
def longrun_check(run: Run) -> list:
    """A run is usable as a LONG reference only if it ran past where the baseline stops.
    Returns the reasons it is not; empty means usable."""
    issues = []
    n = reference_saturation_n(run)
    if n is not None and n <= BASELINE_SATURATION_N:
        issues.append(f"{run.label}: recorded with saturation({n}); it stops where the baseline "
                      f"does, so it holds nothing past the baseline's stop")
    for p in run.problems:
        if not p.solved and p.terminal_reason.startswith(("saturated", "fixed_budget_exhausted")):
            issues.append(f"{p.problem_id}: ended by '{p.terminal_reason}' after "
                          f"{len(p.candidates)} candidates, not by the hard cap or exhaustion")
    return issues


def baseline_view(run: Run, n: int = BASELINE_SATURATION_N) -> dict:
    """Cut a long reference run with the baseline's rule and say what came after each cut."""
    issues = longrun_check(run)
    if issues:
        raise ValueError("not a long reference run: " + "; ".join(issues))
    base = replay_run(run, saturation(n))
    recs = recovery_check(run, base)
    return {"outcomes": base, "summary": summarize(base), "recovery": recs,
            "recovery_summary": summarize_recovery(recs)}


def cmd_longrun(roots) -> int:
    for root in roots:
        run = load_run(root)
        issues = longrun_check(run)
        print(f"\n=== {run.label}  ({run.path}) ===")
        if issues:
            print("NOT A LONG REFERENCE RUN:")
            for line in issues:
                print("   -", line)
            return 1
        ref = summarize(replay_run(run, reference_rule()))
        view = baseline_view(run)
        base_out, base, rs = view["outcomes"], view["summary"], view["recovery_summary"]
        print(f"long run (give-up rule off): {ref['solved']}/{ref['problems']} solved, "
              f"{ref['total_tokens']:,} tokens, {ref['candidates']} candidates; ended by {ref['reasons']}")
        print(f"baseline cut, saturation({BASELINE_SATURATION_N}): {base['solved']}/{base['problems']} "
              f"solved, {base['total_tokens']:,} tokens, {base['candidates']} candidates")
        print(f"\nthe baseline's {rs['unsuccessful_stops']} unsuccessful stops, continued to the cap:")
        print(f"  solved later            {rs['recovered']}  "
              f"({rs['recovery_tokens']:,} further tokens, {rs['recovery_candidates']} further candidates)")
        print(f"  still unsolved          {rs['not_recovered_in_recorded_continuation']}")
        print(f"  nothing recorded after  {rs['needs_live_probe']}  (the long run ended at the same point)")
        wasted = sum(r.extra_tokens for r in view["recovery"] if r.recovered is False)
        print(f"  tokens spent past the stop without a solve: {wasted:,}")
        by_id = {p.problem_id: p for p in run.problems}
        for r in view["recovery"]:
            if r.recovered:
                print(f"   - {r.problem_id}: baseline stops at {r.stop_iteration}, solved at "
                      f"{by_id[r.problem_id].solve_iteration}, {r.extra_tokens:,} further tokens")
        print(f"\n| {'rule':<18} | solved | tokens       | vs baseline | lost | gained |")
        print("|" + "-" * 20 + "|--------|--------------|-------------|------|--------|")
        for rule in extended_rules() + [reference_rule()]:
            out = replay_run(run, rule)
            s, c = summarize(out), compare(base_out, out)
            mark = "  <- baseline" if rule.saturation_n == BASELINE_SATURATION_N else ""
            print(f"| {rule.name:<18} | {s['solved']:>2}/{s['problems']:<3} | {s['total_tokens']:>12,} | "
                  f"{(-c['tokens_saved_frac'] or 0.0):>+10.1%} | {len(c['solves_lost']):>4} | "
                  f"{len(c['solves_gained']):>6} |{mark}")
    return 0


# ------------------------------------------------------------------ CLI
def _fmt(x, spec=",") -> str:
    return "n/a" if x is None else format(x, spec)


def cmd_selfcheck(roots) -> int:
    bad = 0
    for root in roots:
        run = load_run(root)
        issues = selfcheck(run)
        ref = summarize(replay_run(run, reference_rule()))
        print(f"{run.label}: {len(run.problems)} problems, {ref['solved']} solved, "
              f"{ref['total_tokens']:,} tokens "
              f"({sum(p.iteration_tokens for p in run.problems):,} on evaluated candidates + "
              f"{sum(p.terminal_attempt_tokens for p in run.problems):,} on attempts after the last)")
        print(f"  self-check: {'PASS' if not issues else 'FAIL'}")
        for line in issues:
            print("   -", line)
        bad += bool(issues)
    return 1 if bad else 0


def cmd_replay(roots) -> int:
    for root in roots:
        run = load_run(root)
        ref_out = replay_run(run, reference_rule())
        ref = summarize(ref_out)
        print(f"\n=== {run.label}  ({run.path}) ===")
        print(f"reference: {ref['solved']}/{ref['problems']} solved, {ref['total_tokens']:,} tokens, "
              f"{_fmt(ref['tokens_per_verified_solve'], ',.0f')} per verified solve")
        print(f"| {'rule':<18} | solved | tokens saved | saved % | lost | recovered later | needs probe |")
        print("|" + "-" * 20 + "|--------|--------------|---------|------|-----------------|-------------|")
        for rule in default_rules():
            try:
                out = replay_run(run, rule)
            except ValueError as exc:
                print(f"| {rule.name:<18} | not replayable: {exc}")
                continue
            s, c = summarize(out), compare(ref_out, out)
            r = summarize_recovery(recovery_check(run, out))
            print(f"| {rule.name:<18} | {s['solved']:>2}/{s['problems']:<3} | {c['tokens_saved']:>12,} | "
                  f"{c['tokens_saved_frac']:>6.1%} | {len(c['solves_lost']):>4} | "
                  f"{r['recovered']:>15} | {r['needs_live_probe']:>11} |")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("selfcheck", "replay", "longrun"))
    ap.add_argument("runs", nargs="+", type=pathlib.Path,
                    help="run roots (dirs containing run/<problem>/trajectory.jsonl)")
    args = ap.parse_args(argv)
    return {"selfcheck": cmd_selfcheck, "replay": cmd_replay,
            "longrun": cmd_longrun}[args.command](args.runs)


if __name__ == "__main__":
    sys.exit(main())
