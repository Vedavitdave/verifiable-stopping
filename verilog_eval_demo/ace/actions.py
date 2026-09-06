"""The action library: one interface, four registered actions, STOP handled by the loop.

    repair_in_place      rung 0  Reflexion-style edit of the current candidate
    reset_resample       rung 1  discard poisoned context, regenerate from spec (self-checking)
    reason_then_generate rung 2  explicit reasoning pass, then code
    waveform_window      --      EXTENSION POINT, deliberately unimplemented

SEEDING (scheme v2). Every action receives a `SeedBook`, its own `invocation_index`
and a `retry_index`, and derives seeds from those -- never from the global iteration
number. The prompt templates, temperature constants and telemetry merging are still
the frozen pipeline's, imported through `ace/_reuse.py`; only the SEEDING differs.

Why the two multi-call actions are not delegated to the legacy helpers any more:
`_rung1_generate` and `_l2_generate` compute their own seeds as `base + trial_number`
and `base + 1000*attempt`, i.e. from the loop position. That is precisely the
policy-dependence scheme v2 exists to remove, and the legacy file is frozen. The
logic below mirrors theirs step for step, with derived seeds substituted.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, Protocol

from ._reuse import (
    ACTION_L2,
    ACTION_RESET,
    ACTION_RESET_RETRY,
    GENERATE_INSTRUCTION,
    L1_MAX_RETRIES,
    L1_RETRY_TEMPERATURE_STEP,
    L1_TEMPERATURE_BUMP,
    L1_TEMPERATURE_CAP,
    L2_CODE_TEMPLATE,
    L2_REASONING_TEMPLATE,
    L2_TEMPERATURE_BUMP,
    L2_TEMPERATURE_CAP,
    _merge_generation_telemetry,
    ask_model,
    build_repair_prompt,
    candidate_hash,
    candidate_hash_norm,
    extract_verilog,
)
from .seeds import SeedBook, SeedProvenance

# A diversity retry re-runs the SAME action at a higher retry_index. Used only when the
# top rung regenerates a known duplicate: there is no higher action to escalate to, so
# the last resort is to ask the same action for a genuinely different sample.
DIVERSITY_TEMPERATURE_BUMP = 0.3
DIVERSITY_TEMPERATURE_CAP = 1.2

# An action's internal self-check retries live in a sub-range of retry_index so they can
# never collide with the outer diversity retries.
_INTERNAL_RETRY_STRIDE = 100


def diversity_temperature(temperature: float) -> float:
    return min(temperature + DIVERSITY_TEMPERATURE_BUMP, DIVERSITY_TEMPERATURE_CAP)


def _internal_retry_index(retry_index: int, attempt: int) -> int:
    """Distinct, deterministic retry_index for an action's own self-check attempts."""
    return retry_index * _INTERNAL_RETRY_STRIDE + attempt


@dataclass
class ActionResult:
    code: str
    raw_text: str
    calls: list[dict] = field(default_factory=list)
    temperature: Optional[float] = None
    seed: Optional[int] = None
    provenance: list[dict] = field(default_factory=list)   # SeedProvenance dicts
    detail: dict[str, Any] = field(default_factory=dict)


class Action(Protocol):
    name: str
    description: str
    implemented: bool

    def applicable(self, ctx) -> bool: ...
    def run(self, ctx, *, seeds: SeedBook, invocation_index: int,
            retry_index: int, temperature: float) -> ActionResult: ...


class InitialGeneration:
    name = "initial_generation"
    description = "First candidate, generated from the specification alone."
    implemented = True

    def applicable(self, ctx) -> bool:
        return ctx.latest_candidate is None

    def run(self, ctx, *, seeds, invocation_index, retry_index, temperature):
        s, prov = seeds.generation(self.name, invocation_index, retry_index)
        text, telem = ask_model(ctx.spec + GENERATE_INSTRUCTION, temperature,
                                seed=s, call_type=self.name)
        return ActionResult(code=extract_verilog(text), raw_text=text, calls=[telem],
                            temperature=temperature, seed=s, provenance=[prov.to_dict()])


class RepairInPlace:
    """Rung 0. Edit the current candidate given the verifier evidence and diagnosis."""
    name = "repair_in_place"
    description = "Reflexion-style in-place repair of the current candidate."
    implemented = True

    def applicable(self, ctx) -> bool:
        return ctx.latest_candidate is not None

    def run(self, ctx, *, seeds, invocation_index, retry_index, temperature):
        s, prov = seeds.generation(self.name, invocation_index, retry_index)
        prompt = build_repair_prompt(
            ctx.spec, ctx.interface, ctx.latest_candidate,
            ctx.latest_bounded_verifier_output or "", ctx.latest_reflection or {},
        )
        text, telem = ask_model(prompt, temperature, seed=s, call_type=self.name)
        return ActionResult(code=extract_verilog(text), raw_text=text, calls=[telem],
                            temperature=temperature, seed=s, provenance=[prov.to_dict()])


class ResetResample:
    """Rung 1. Discard the poisoned context and regenerate from the spec.

    ACE-RTL's `fresh_start`. Self-checking: if the regenerated module normalises to a
    hash already seen it retries with more heat, because at temperature 0.7 this model
    reproduces byte-identical greedy output and the 'resample' silently resamples
    nothing. Mirrors the frozen `_rung1_generate` with derived seeds.
    """
    name = "reset_resample"
    description = "Fresh start from the specification at raised temperature (self-checking)."
    implemented = True

    def applicable(self, ctx) -> bool:
        return True

    def run(self, ctx, *, seeds, invocation_index, retry_index, temperature):
        prompt = ctx.spec + GENERATE_INSTRUCTION
        temp_used = min(temperature + L1_TEMPERATURE_BUMP, L1_TEMPERATURE_CAP)

        ri = _internal_retry_index(retry_index, 0)
        s, prov = seeds.generation(self.name, invocation_index, ri)
        text, telem = ask_model(prompt, temp_used, seed=s, call_type=ACTION_RESET)
        calls, provs, retries = [telem], [prov.to_dict()], []

        for attempt in range(1, L1_MAX_RETRIES + 1):
            if candidate_hash_norm(extract_verilog(text)) not in ctx.seen_norm_hashes:
                break
            temp_used = min(temp_used + L1_RETRY_TEMPERATURE_STEP, L1_TEMPERATURE_CAP)
            ri = _internal_retry_index(retry_index, attempt)
            s, prov = seeds.generation(self.name, invocation_index, ri)
            text, telem = ask_model(prompt, temp_used, seed=s, call_type=ACTION_RESET_RETRY)
            calls.append(telem); provs.append(prov.to_dict())
            code = extract_verilog(text)
            retries.append({"attempt": attempt, "temperature": temp_used, "seed": s,
                            "retry_index": ri,
                            "candidate_hash": candidate_hash(code),
                            "candidate_hash_norm": candidate_hash_norm(code)})

        still_colliding = candidate_hash_norm(extract_verilog(text)) in ctx.seen_norm_hashes
        return ActionResult(
            code=extract_verilog(text), raw_text=text,
            calls=[c for c in calls if c], temperature=temp_used, seed=s,
            provenance=provs,
            detail={"retries": retries, "still_colliding": still_colliding,
                    "merged_telemetry": _merge_generation_telemetry(calls)},
        )


class ReasonThenGenerate:
    """Rung 2. An explicit reasoning pass with no code, then code informed by it.

    The reasoning call and the code call draw from SEPARATE sub-streams, so they cannot
    share a seed and neither shifts the other.
    """
    name = "reason_then_generate"
    description = "Chain-of-thought pass, then generate code from that reasoning."
    implemented = True

    def applicable(self, ctx) -> bool:
        return True

    def run(self, ctx, *, seeds, invocation_index, retry_index, temperature):
        temp_used = min(temperature + L2_TEMPERATURE_BUMP, L2_TEMPERATURE_CAP)

        s_reason, p_reason = seeds.generation(self.name, invocation_index, retry_index,
                                              call_type="reasoning")
        reasoning_prompt = L2_REASONING_TEMPLATE.format(spec=ctx.spec,
                                                        interface=ctx.interface)
        reasoning_text, reasoning_telem = ask_model(
            reasoning_prompt, temp_used, seed=s_reason, call_type="l2_reasoning")

        s_code, p_code = seeds.generation(self.name, invocation_index, retry_index,
                                          call_type="code")
        code_prompt = L2_CODE_TEMPLATE.format(spec=ctx.spec, interface=ctx.interface,
                                              reasoning=reasoning_text.strip())
        text, gen_telem = ask_model(code_prompt, temp_used, seed=s_code,
                                    call_type=ACTION_L2)

        return ActionResult(
            code=extract_verilog(text), raw_text=text,
            calls=[reasoning_telem, gen_telem], temperature=temp_used, seed=s_code,
            provenance=[p_reason.to_dict(), p_code.to_dict()],
            detail={"reasoning_call": reasoning_telem},
        )


class WaveformWindow:
    """EXTENSION POINT -- deliberately unimplemented in this phase.

    The machinery exists and is measured (`vcd_to_json.py`, `dumper.v`: a 209-token
    window, 98.9% smaller than the raw dump). Registering it now proves the action
    interface admits a new action without touching the loop, and the duplicate routing
    reads `max_rung()`, so placing it above the reasoning rung makes a repeat there
    escalate into it rather than terminate.
    """
    name = "waveform_window"
    description = "Repair guided by a VCD divergence window. Not implemented this phase."
    implemented = False

    def applicable(self, ctx) -> bool:
        return False

    def run(self, ctx, *, seeds, invocation_index, retry_index, temperature):
        raise NotImplementedError(
            "waveform_window is a registered extension point, not an implemented action. "
            "See docs/waveform_rung_prototype.md; wire it in only with a self-check.")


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
