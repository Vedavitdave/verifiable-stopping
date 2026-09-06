"""The action library: one interface, four registered actions, STOP handled by the loop.

Each action is a way of producing the NEXT candidate. The three implemented ones are
the existing, measured rungs moved behind a common interface -- their generation logic
is imported from the frozen ladder, not reimplemented, so behaviour is identical:

    repair_in_place      rung 0  Reflexion-style edit of the current candidate
    reset_resample       rung 1  discard poisoned context, regenerate from spec (self-checking)
    reason_then_generate rung 2  explicit reasoning pass, then code
    waveform_window      --      EXTENSION POINT, deliberately unimplemented this phase

Adding a fifth action means adding a class and registering it. The loop does not change.
No learned routing here: the Coordinator picks, and for now it picks by rule.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, Protocol

from ._reuse import (
    GENERATE_INSTRUCTION,
    ask_model,
    build_repair_prompt,
    extract_verilog,
)
import run_escalation_loop as legacy


# A diversity retry re-runs the SAME action with a fresh seed and a bounded
# temperature bump. Used only when the top rung regenerates a known duplicate:
# there is no higher action to escalate to, so the last resort is to ask the same
# action for a genuinely different sample before declaring it exhausted.
DIVERSITY_SEED_OFFSET = 7919          # a prime, so it cannot alias the trial offsets
DIVERSITY_TEMPERATURE_BUMP = 0.3
DIVERSITY_TEMPERATURE_CAP = 1.2


def diversity_params(seed: int, temperature: float) -> tuple[int, float]:
    """The (seed, temperature) for one diversity retry. Bounded, deterministic."""
    return seed + DIVERSITY_SEED_OFFSET, min(temperature + DIVERSITY_TEMPERATURE_BUMP,
                                             DIVERSITY_TEMPERATURE_CAP)


@dataclass
class ActionResult:
    """What an action produced, plus everything needed to keep the log honest."""
    code: str
    raw_text: str
    calls: list[dict] = field(default_factory=list)      # every model call's telemetry
    temperature: Optional[float] = None
    seed: Optional[int] = None
    detail: dict[str, Any] = field(default_factory=dict)  # action-specific extras


class Action(Protocol):
    name: str
    description: str
    implemented: bool

    def applicable(self, ctx) -> bool: ...
    def run(self, ctx, *, seed: int, temperature: float) -> ActionResult: ...


class InitialGeneration:
    name = "initial_generation"
    description = "First candidate, generated from the specification alone."
    implemented = True

    def applicable(self, ctx) -> bool:
        return ctx.latest_candidate is None

    def run(self, ctx, *, seed: int, temperature: float) -> ActionResult:
        prompt = ctx.spec + GENERATE_INSTRUCTION
        text, telem = ask_model(prompt, temperature, seed=seed, call_type=self.name)
        return ActionResult(code=extract_verilog(text), raw_text=text, calls=[telem],
                            temperature=temperature, seed=seed)


class RepairInPlace:
    """Rung 0. Edit the current candidate given the verifier evidence and the diagnosis."""
    name = "repair_in_place"
    description = "Reflexion-style in-place repair of the current candidate."
    implemented = True

    def applicable(self, ctx) -> bool:
        return ctx.latest_candidate is not None

    def run(self, ctx, *, seed: int, temperature: float) -> ActionResult:
        prompt = build_repair_prompt(
            ctx.spec, ctx.interface, ctx.latest_candidate,
            ctx.latest_bounded_verifier_output or "", ctx.latest_reflection or {},
        )
        text, telem = ask_model(prompt, temperature, seed=seed, call_type=self.name)
        return ActionResult(code=extract_verilog(text), raw_text=text, calls=[telem],
                            temperature=temperature, seed=seed)


class ResetResample:
    """Rung 1. Discard the poisoned context and regenerate from the spec.

    ACE-RTL's `fresh_start`. Self-checking: if the regenerated module normalises to a
    hash already seen it retries with more heat, because at temperature 0.7 this model
    reproduces byte-identical greedy output and the 'resample' silently resamples nothing.
    """
    name = "reset_resample"
    description = "Fresh start from the specification at raised temperature (self-checking)."
    implemented = True

    def applicable(self, ctx) -> bool:
        return True

    def run(self, ctx, *, seed: int, temperature: float) -> ActionResult:
        prompt = ctx.spec + GENERATE_INSTRUCTION
        text, telem, temp_used, seed_used, retries, still_colliding = legacy._rung1_generate(
            prompt, seed, max(ctx.iteration, 1), temperature, list(ctx.seen_norm_hashes),
        )
        return ActionResult(
            code=extract_verilog(text), raw_text=text,
            calls=[telem] if telem else [], temperature=temp_used, seed=seed_used,
            detail={"retries": retries, "still_colliding": still_colliding},
        )


class ReasonThenGenerate:
    """Rung 2. An explicit reasoning pass with no code, then code informed by it."""
    name = "reason_then_generate"
    description = "Chain-of-thought pass, then generate code from that reasoning."
    implemented = True

    def applicable(self, ctx) -> bool:
        return True

    def run(self, ctx, *, seed: int, temperature: float) -> ActionResult:
        text, gen_telem, reasoning_telem = legacy._l2_generate(
            ctx.spec, ctx.interface, seed, temperature,
        )
        # _l2_generate raises the temperature internally and does not return it;
        # recompute from the same legacy constants so the log is not None and the
        # two cannot drift apart.
        temp_used = min(temperature + legacy.L2_TEMPERATURE_BUMP, legacy.L2_TEMPERATURE_CAP)
        return ActionResult(
            code=extract_verilog(text), raw_text=text,
            calls=[reasoning_telem, gen_telem], temperature=temp_used, seed=seed,
            detail={"reasoning_call": reasoning_telem},
        )


class WaveformWindow:
    """EXTENSION POINT -- deliberately unimplemented in this phase.

    The machinery exists and is measured (`vcd_to_json.py`, `dumper.v`: a 209-token
    window, 98.9% smaller than the raw dump, carrying information the Hint lines do
    not). It is NOT wired in here: this phase builds the harness, and a waveform rung
    must be validated as self-checking before it is trusted -- and ACE-RTL itself
    excludes waveforms, citing the risk of overfitting to test behaviour. Registering
    it now proves the action interface admits a new action without touching the loop.
    """
    name = "waveform_window"
    description = "Repair guided by a VCD divergence window. Not implemented this phase."
    implemented = False

    def applicable(self, ctx) -> bool:
        return False

    def run(self, ctx, *, seed: int, temperature: float) -> ActionResult:
        raise NotImplementedError(
            "waveform_window is a registered extension point, not an implemented action. "
            "See docs/waveform_rung_prototype.md; wire it in only with a self-check."
        )


REGISTRY: dict[str, Action] = {
    a.name: a for a in (
        InitialGeneration(), RepairInPlace(), ResetResample(),
        ReasonThenGenerate(), WaveformWindow(),
    )
}

IMPLEMENTED_ACTIONS = tuple(n for n, a in REGISTRY.items() if a.implemented)
STOP = "stop"


def get(name: str) -> Action:
    if name not in REGISTRY:
        raise KeyError(f"unknown action {name!r}; registered: {sorted(REGISTRY)}")
    return REGISTRY[name]
