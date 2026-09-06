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


@dataclass
class Decision:
    action: str                       # an action name, or actions.STOP
    reason: str
    terminate: bool = False
    termination_reason: Optional[str] = None
    signals: dict[str, Any] = field(default_factory=dict)

    def to_log(self) -> dict[str, Any]:
        return {
            "coordinator_action": self.action,
            "coordinator_reason": self.reason,
            "terminate": self.terminate,
            "termination_reason": self.termination_reason,
            "coordinator_signals": self.signals,
        }


class LadderPolicy:
    """Deterministic action selection over the implemented rungs.

    Rules, in order:
      1. no candidate yet                       -> initial_generation
      2. the candidate repeated (normalised)    -> reset_resample   [ACE-RTL fresh_start]
      3. no measurable improvement for K turns  -> reset_resample
      4. a fresh start already failed to improve-> reason_then_generate
      5. otherwise                              -> repair_in_place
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
            "reset_after_no_improvement": self.reset_after_no_improvement,
            "allow_reason_rung": self.allow_reason_rung,
            "escalate_on_repeat": self.escalate_on_repeat,
        }

    def select(self, ctx: AgentContext) -> tuple[str, str, dict]:
        signals = {
            "iteration": ctx.iteration,
            "normalized_repeat": ctx.normalized_repeat,
            "no_change_streak": ctx.no_change_streak,
            "no_improvement_streak": ctx.no_improvement_streak,
            "improvement_from_best": ctx.improvement_from_best,
            "primary_failure_signature": ctx.primary_failure_signature,
            "last_action": ctx.latest_action,
        }

        if ctx.latest_candidate is None:
            return A.InitialGeneration.name, "no candidate yet", signals

        if self.escalate_on_repeat and ctx.normalized_repeat:
            if (self.allow_reason_rung
                    and ctx.latest_action == A.ResetResample.name):
                return (A.ReasonThenGenerate.name,
                        "fresh start still produced a repeat; escalating to reasoning", signals)
            return (A.ResetResample.name,
                    "candidate repeated a previous attempt; fresh start", signals)

        if ctx.no_improvement_streak >= self.reset_after_no_improvement:
            if (self.allow_reason_rung
                    and ctx.latest_action == A.ResetResample.name):
                return (A.ReasonThenGenerate.name,
                        f"fresh start did not improve after "
                        f"{ctx.no_improvement_streak} non-improving candidates", signals)
            return (A.ResetResample.name,
                    f"{ctx.no_improvement_streak} consecutive candidates without measurable "
                    f"improvement; fresh start", signals)

        return A.RepairInPlace.name, "in-place repair on fresh verifier evidence", signals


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
        d = self.ctx.record_evaluation(**kw)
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
        return Decision(name, why, signals=signals)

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
