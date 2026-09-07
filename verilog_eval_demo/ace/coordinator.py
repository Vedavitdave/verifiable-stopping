"""The Coordinator -- ACE-RTL's FreshStartCoordinator role.

This is the component that did not previously exist: in the frozen ladder the control
logic is inlined across ~180 lines of `run_escalation_loop.run_problem_arm`. Here it is
one object that owns the evolving context and answers one question per iteration:

    continue with this action, fresh-start, or stop?

which is ACE-RTL's `should_fresh_start(...) -> exhausted | fresh_start | continue`.

Every decision carries the `signals` it was made from, so the log shows not just what
was chosen but what the choice was based on. No learned routing in this phase: the
action policy is deterministic and configurable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from . import actions as A
from . import termination as T
from .context import AgentContext, ContextDelta


TOP_ACTION_EXHAUSTED = "top_action_exhausted_repeat"


@dataclass
class DuplicateRoute:
    """What to do when an action regenerates an already-seen normalised candidate.

    The general principle: a repeat routes to an UNUSED, MEANINGFULLY DIFFERENT
    action. Termination happens only when no such implemented action remains, or
    when the top action cannot produce a new candidate.

    kind:
      "escalate"        a higher rung exists -- climb and regenerate with its action
      "diversity_retry" at the top rung -- one self-checking retry that invokes the
                        rung's ENTRY action (not the steady action that just failed to
                        diversify), at a fresh invocation index and a bounded
                        temperature bump
      "exhausted"       the diversity retry also collided; terminate
    """
    kind: str
    reason: str
    rung: int = 0
    action: Optional[str] = None      # set for "escalate" and "diversity_retry"

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "reason": self.reason, "rung": self.rung,
                "action": self.action}


@dataclass
class Decision:
    action: str                       # an action name, or actions.STOP
    reason: str
    terminate: bool = False
    termination_reason: Optional[str] = None
    signals: dict[str, Any] = field(default_factory=dict)
    rung: int = 0

    def to_log(self) -> dict[str, Any]:
        return {
            "coordinator_action": self.action,
            "coordinator_reason": self.reason,
            "current_rung": self.rung,          # logged SEPARATELY from the action
            "terminate": self.terminate,
            "termination_reason": self.termination_reason,
            "coordinator_signals": self.signals,
        }


MAX_RUNG = 2

# The action that ENTERS each rung. Rung 0's entry action is in-place repair, which
# is also its steady-state action, so entering rung 0 is a no-op distinction.
RUNG_ENTRY_ACTION = {
    0: A.RepairInPlace.name,
    1: A.ResetResample.name,
    2: A.ReasonThenGenerate.name,
}
RUNG_STEADY_ACTION = A.RepairInPlace.name


def entry_action(rung: int) -> str:
    """The action that ENTERS a rung. A rung above the current table (a future
    waveform rung, say) falls back to the steady action until it is registered."""
    return RUNG_ENTRY_ACTION.get(rung, RUNG_STEADY_ACTION)


class LadderPolicy:
    """Deterministic, MONOTONIC escalation ladder.

    Escalation state lives in the context (`current_rung`), never inferred from
    `latest_action`. `current_rung` never decreases within a run -- this mirrors the
    frozen legacy loop's `rung` counter, and it is what stops the reset/reason
    oscillation observed in the first live validation run, where a memoryless policy
    alternated reset_resample -> reason_then_generate -> reset_resample forever.

    Semantics:
      Rung 0  repair_in_place; stagnation or a repeat escalates to rung 1
      Rung 1  entered by executing reset_resample ONCE; thereafter repair_in_place
              operates on the fresh candidate while the rung STAYS 1; further
              stagnation or a repeat escalates to rung 2; never returns to rung 0
      Rung 2  entered by executing reason_then_generate; stays at rung 2 until PASS,
              saturation or the hard cap; never falls back to rung 1. Further
              stagnation re-runs the rung-2 entry action rather than descending.

    A future LEARNED router may be non-monotonic. This deterministic baseline is not.
    """
    name = "ladder"

    def __init__(self, *, reset_after_no_improvement: int = 2,
                 allow_reason_rung: bool = True,
                 escalate_on_repeat: bool = True):
        self.reset_after_no_improvement = reset_after_no_improvement
        self.allow_reason_rung = allow_reason_rung
        self.escalate_on_repeat = escalate_on_repeat

    def config(self) -> dict:
        return {
            "policy": self.name,
            "monotonic": True,
            "max_rung": MAX_RUNG if self.allow_reason_rung else 1,
            "reset_after_no_improvement": self.reset_after_no_improvement,
            "allow_reason_rung": self.allow_reason_rung,
            "escalate_on_repeat": self.escalate_on_repeat,
        }

    # ------------------------------------------------------------- escalation
    def should_escalate(self, ctx: AgentContext) -> tuple[bool, str]:
        """Called once per evaluated candidate, never from decide()."""
        if ctx.passed:
            return False, ""
        if self.escalate_on_repeat and ctx.normalized_repeat:
            return True, f"candidate repeated a previous attempt (streak {ctx.no_change_streak})"
        if ctx.no_improvement_streak >= self.reset_after_no_improvement:
            return True, (f"{ctx.no_improvement_streak} consecutive candidates without "
                          f"measurable improvement")
        return False, ""

    def max_rung(self) -> int:
        return MAX_RUNG if self.allow_reason_rung else 1

    # ---------------------------------------------------------------- selection
    def select(self, ctx: AgentContext) -> tuple[str, str, dict]:
        signals = {
            "iteration": ctx.iteration,
            "current_rung": ctx.current_rung,
            "highest_rung_reached": ctx.highest_rung_reached,
            "pending_rung_entry": ctx.pending_rung_entry,
            "normalized_repeat": ctx.normalized_repeat,
            "no_change_streak": ctx.no_change_streak,
            "no_improvement_streak": ctx.no_improvement_streak,
            "improvement_from_best": ctx.improvement_from_best,
            "primary_failure_signature": ctx.primary_failure_signature,
            "last_action": ctx.latest_action,
        }

        if ctx.latest_candidate is None:
            return A.InitialGeneration.name, "no candidate yet", signals

        if ctx.pending_rung_entry:
            action = entry_action(ctx.current_rung)
            return action, f"entering rung {ctx.current_rung}: run its entry action", signals

        return (RUNG_STEADY_ACTION,
                f"in-place repair on fresh verifier evidence at rung {ctx.current_rung}",
                signals)


class Coordinator:
    """Owns the context, adjudicates evidence, and decides the next move."""

    def __init__(self, ctx: AgentContext, *,
                 termination: Optional[T.TerminationPolicy] = None,
                 action_policy: Optional[LadderPolicy] = None,
                 hard_cap: int = T.HARD_CAP_DEFAULT):
        self.ctx = ctx
        self.termination = termination or T.Saturation()
        self.action_policy = action_policy or LadderPolicy()
        self.hard_cap = hard_cap
        self.ctx.hard_cap = hard_cap
        self.deltas: list[ContextDelta] = []

    # ------------------------------------------------------------------ observe
    def observe_evaluation(self, **kw) -> ContextDelta:
        ctx = self.ctx
        # Whatever action just ran consumed any pending rung entry.
        ctx.pending_rung_entry = False

        d = ctx.record_evaluation(**kw)

        # Escalation is a consequence of an EVALUATION, applied exactly once per
        # evaluated candidate. Keeping it out of decide() means decide() is a pure
        # read and cannot double-advance the rung if called more than once.
        escalate, why = self.action_policy.should_escalate(ctx)
        if escalate:
            top = self.action_policy.max_rung()
            if ctx.current_rung < top:
                ctx.current_rung += 1
                ctx.highest_rung_reached = max(ctx.highest_rung_reached, ctx.current_rung)
                ctx.pending_rung_entry = True
                d.note(f"escalated to rung {ctx.current_rung}: {why}")
            else:
                # At the top rung there is nowhere to escalate to. Do NOT re-run the
                # entry action: reason_then_generate is by far the costliest action
                # (one live iteration burned 5,473 tokens, 37% of that problem's whole
                # budget), so re-running it every turn would spend the run on a
                # strategy that has already failed. The ladder has run out; the run
                # keeps repairing at the top rung until PASS, saturation or the cap.
                d.note(f"at top rung {ctx.current_rung}, no further escalation: {why}")
        self.deltas.append(d)
        return d

    def observe_reflection(self, reflection: Optional[dict]) -> ContextDelta:
        d = self.ctx.add_reflection(reflection)
        self.deltas.append(d)
        return d

    # ------------------------------------------------------------------- decide
    def decide(self) -> Decision:
        ctx = self.ctx

        if ctx.latest_candidate is None:
            return Decision(A.InitialGeneration.name, "no candidate yet",
                            signals={"iteration": ctx.iteration})

        # (1) PASS always stops. No policy can override this.
        if ctx.passed:
            return Decision(A.STOP, "verifier reported PASS", True, "verifier_pass",
                            {"iteration": ctx.iteration})

        # (2) The hard safety cap always stops. No policy can override this either.
        if ctx.iteration >= self.hard_cap:
            return Decision(A.STOP, f"hard safety cap reached ({self.hard_cap})",
                            True, f"hard_safety_cap({self.hard_cap})",
                            {"iteration": ctx.iteration, "hard_cap": self.hard_cap})

        # (3) The selected termination policy.
        td = self.termination.should_stop(ctx)
        if td.stop:
            return Decision(A.STOP, f"termination policy '{self.termination.name}' fired",
                            True, td.reason,
                            {"iteration": ctx.iteration,
                             "no_improvement_streak": ctx.no_improvement_streak,
                             "normalized_repeat": ctx.normalized_repeat})

        # (4) Otherwise choose an action.
        name, why, signals = self.action_policy.select(ctx)
        return Decision(name, why, signals=signals, rung=ctx.current_rung)

    # ------------------------------------------------------ duplicate routing
    def route_duplicate(self, *, retry_already_used: bool) -> DuplicateRoute:
        """Route a duplicate GENERATION. Never called for an evaluated candidate:
        a duplicate must not consume an evaluated-candidate slot."""
        ctx = self.ctx
        ctx.duplicate_generations += 1
        top = self.action_policy.max_rung()

        if ctx.current_rung < top:
            ctx.current_rung += 1
            ctx.highest_rung_reached = max(ctx.highest_rung_reached, ctx.current_rung)
            ctx.pending_rung_entry = True
            return DuplicateRoute(
                "escalate",
                f"regenerated a known candidate at rung {ctx.current_rung - 1}; "
                f"escalating to rung {ctx.current_rung} for a different action",
                ctx.current_rung, action=entry_action(ctx.current_rung))

        if not retry_already_used:
            ctx.diversity_retries += 1
            entry = entry_action(ctx.current_rung)
            return DuplicateRoute(
                "diversity_retry",
                f"regenerated a known candidate at the top rung ({top}); one "
                f"self-checking diversity retry using the rung's entry action "
                f"'{entry}' at a fresh invocation, rather than repeating the steady "
                f"action that just failed to diversify",
                ctx.current_rung, action=entry)

        ctx.action_exhausted = True
        return DuplicateRoute(
            "exhausted",
            f"the rung-{ctx.current_rung} entry action's diversity retry also collided "
            f"with a previously seen candidate; no unused, meaningfully different "
            f"action remains",
            ctx.current_rung)

    # -------------------------------------------------------------------- views
    def prompt_context(self) -> dict:
        return self.ctx.to_prompt_context()

    def config(self) -> dict:
        return {
            "termination": self.termination.config(),
            "action_policy": self.action_policy.config(),
            "hard_cap": self.hard_cap,
            "schema_version": self.ctx.schema_version,
            "registered_actions": sorted(A.REGISTRY),
            "implemented_actions": list(A.IMPLEMENTED_ACTIONS),
        }
