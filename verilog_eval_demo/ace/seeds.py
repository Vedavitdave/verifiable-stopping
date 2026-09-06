"""Deterministic, POLICY-INDEPENDENT seed derivation (seed scheme v2).

THE PROBLEM THIS FIXES
----------------------
Schema-v1 runs derived generation seeds from the GLOBAL ITERATION NUMBER. Any policy
that skips or adds an iteration therefore received a different sample stream, so two
termination policies could not be compared: a difference could never be attributed to
the policy rather than to reshuffled sampling.

It was observed live. The same `reset_resample` action gave a compile failure when it
happened to land at iteration 3 (internal seed 6) and a PASS at iteration 2 (internal
seed 4). That looked like a policy win and was not.

THE SCHEME
----------
A seed is derived from a stable key, never from a position in the run:

    v<scheme> | base_seed | problem_id | role | stream | invocation_index | retry_index

`invocation_index` counts invocations OF THAT ACTION within the run, not iterations.
So the first `reset_resample` for a given (base_seed, problem) gets the same seed
whether it occurs at global iteration 2, 3 or 8.

Streams are independent per action and per role, so adding a reflection call cannot
shift any future generation seed.

SHA-256, not Python's hash(): the built-in is randomised per process (PYTHONHASHSEED)
and is not guaranteed stable across versions, which would make runs irreproducible
across machines and processes.

REFLECTION seeds key on the CANDIDATE, not on a counter: the same candidate under
comparable context gets the same reflection seed regardless of how many calls a
different policy happened to make earlier.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

SEED_SCHEME_VERSION = 2

# Legacy runs (frozen pipeline) and ACE schema-v1 smoke runs used iteration-derived
# seeds. Recorded so a reader can tell the schemes apart and never mix them.
SEED_SCHEME_ITERATION_DERIVED = 1

# Ollama takes a signed 32-bit seed; stay inside the positive range.
_SEED_MODULUS = 2 ** 31 - 1

ROLE_GENERATOR = "generator"
ROLE_REFLECTOR = "reflector"


def derive_seed(*, base_seed: int, problem_id: str, stream: str,
                invocation_index: int, retry_index: int = 0,
                role: str = ROLE_GENERATOR) -> int:
    """The whole scheme, in one pure function.

    Stable across processes, machines and Python versions: SHA-256 over a
    canonically-joined key, first 8 bytes folded into the backend's seed range.
    """
    key = "|".join((
        f"v{SEED_SCHEME_VERSION}",
        str(base_seed),
        problem_id,
        role,
        stream,
        str(invocation_index),
        str(retry_index),
    ))
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % _SEED_MODULUS


@dataclass
class SeedProvenance:
    """Everything needed to reproduce one model call's seed."""
    base_seed: int
    derived_seed: int
    seed_scheme_version: int
    problem_id: str
    stream: str
    action: str
    action_invocation_index: int
    retry_index: int
    role: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "base_seed": self.base_seed,
            "derived_seed": self.derived_seed,
            "seed_scheme_version": self.seed_scheme_version,
            "problem_id": self.problem_id,
            "stream": self.stream,
            "action": self.action,
            "action_invocation_index": self.action_invocation_index,
            "retry_index": self.retry_index,
            "role": self.role,
        }


@dataclass
class SeedBook:
    """Per-run seed bookkeeping: one invocation counter per action, one per candidate
    for reflections. Counters are per ACTION, never per iteration -- that is the whole
    point of the scheme."""
    base_seed: int
    problem_id: str
    action_invocations: dict[str, int] = field(default_factory=dict)
    reflection_occurrences: dict[str, int] = field(default_factory=dict)

    # ------------------------------------------------------------------ generation
    def next_invocation(self, action: str) -> int:
        """Claim the next invocation index for `action` (1-based)."""
        n = self.action_invocations.get(action, 0) + 1
        self.action_invocations[action] = n
        return n

    def peek_invocation(self, action: str) -> int:
        """The index the NEXT invocation of `action` would get, without claiming it."""
        return self.action_invocations.get(action, 0) + 1

    def generation(self, action: str, invocation_index: int,
                   retry_index: int = 0, *, call_type: str | None = None
                   ) -> tuple[int, SeedProvenance]:
        """Seed for a generation call. `call_type` selects a sub-stream so that, for
        example, an action's reasoning call and its code call do not share a seed."""
        stream = action if call_type is None else f"{action}:{call_type}"
        s = derive_seed(base_seed=self.base_seed, problem_id=self.problem_id,
                        stream=stream, invocation_index=invocation_index,
                        retry_index=retry_index, role=ROLE_GENERATOR)
        return s, SeedProvenance(
            base_seed=self.base_seed, derived_seed=s,
            seed_scheme_version=SEED_SCHEME_VERSION, problem_id=self.problem_id,
            stream=stream, action=action, action_invocation_index=invocation_index,
            retry_index=retry_index, role=ROLE_GENERATOR)

    # ------------------------------------------------------------------ reflection
    def reflection(self, candidate_hash_norm: str) -> tuple[int, SeedProvenance]:
        """Seed for a reflection call, keyed on the CANDIDATE rather than a counter.

        The same candidate gets the same reflection seed however many calls another
        policy made earlier, and reflections cannot shift generation seeds because the
        role and stream differ.
        """
        occ = self.reflection_occurrences.get(candidate_hash_norm, 0) + 1
        self.reflection_occurrences[candidate_hash_norm] = occ
        stream = f"reflect:{candidate_hash_norm}"
        s = derive_seed(base_seed=self.base_seed, problem_id=self.problem_id,
                        stream=stream, invocation_index=occ, retry_index=0,
                        role=ROLE_REFLECTOR)
        return s, SeedProvenance(
            base_seed=self.base_seed, derived_seed=s,
            seed_scheme_version=SEED_SCHEME_VERSION, problem_id=self.problem_id,
            stream=stream, action="reflect", action_invocation_index=occ,
            retry_index=0, role=ROLE_REFLECTOR)

    def to_log(self) -> dict[str, Any]:
        return {
            "base_seed": self.base_seed,
            "seed_scheme_version": SEED_SCHEME_VERSION,
            "action_invocations": dict(self.action_invocations),
        }
