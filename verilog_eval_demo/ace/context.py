"""The evolving agentic context (schema v1).

ACE-RTL's shared state, as documented in NVlabs/ACE-RTL
`skills/ace-rtl/references/agent-workflow.md`, carries:

    task id / category / dataset · role-to-model map · max iterations + sample id
    · iteration records · primary failure stage/signature
    · candidate hash and no-change streak · best candidate path and metric

This implements that, plus the improvement tracking the supervisor specified.

TWO INVARIANTS THAT MATTER
--------------------------
1. COMPLETE HISTORY ON DISK, SELECTED CONTEXT TO THE MODEL. `iteration_records`
   grows without bound and is logged in full. `to_prompt_context()` returns a
   bounded selection. The two must never be confused.

2. A DIAGNOSIS IS A HYPOTHESIS UNTIL EVIDENCE CONFIRMS IT. A reflection enters
   as `hypothesis`. It is promoted to `confirmed` only if the candidate produced
   from it measurably improved, and demoted to `refuted` if it did not while the
   same failure signature persisted. Only `confirmed` lessons are stated to the
   model as fact; `refuted` ones are passed as "already tried, did not work".
   This is what stops stale diagnoses being presented as confirmed facts.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Optional

from .metrics import Comparison, Metric, better_of, compare
from ._reuse import extract_features
from .seeds import SEED_SCHEME_VERSION

SCHEMA_VERSION = 1

# Bounds on what is CARRIED, never on what is LOGGED.
CONFIRMED_LESSON_CAP = 5
REFUTED_LESSON_CAP = 5
RECENT_SIGNATURE_WINDOW = 6


@dataclass
class Lesson:
    """A diagnosis with a provenance and an evidential status."""
    text: str
    iteration: int
    status: str = "hypothesis"          # hypothesis | confirmed | refuted
    evidence: str = ""
    failure_signature: str = ""

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


@dataclass
class ContextDelta:
    """An inspectable record of one context evolution step."""
    iteration: int
    retained: list[str] = field(default_factory=list)
    compressed: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def keep(self, what: str, why: str) -> None:
        self.retained.append(f"{what}: {why}")

    def squash(self, what: str, why: str) -> None:
        self.compressed.append(f"{what}: {why}")

    def drop(self, what: str, why: str) -> None:
        self.dropped.append(f"{what}: {why}")

    def note(self, msg: str) -> None:
        self.notes.append(msg)

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


# Value of verify_result["formal_gate"] for an Icarus pass rejected by the formal gate
# (formal_gate.FORMAL_REJECT); only gated runs ever set the key.
FORMAL_REJECT_GATE = "formal_reject"
# formal_gate/v2 only: a candidate with constructs the pilot's language contract prohibits.
LANGUAGE_REJECT_GATE = "language_reject"


def failure_signature(verify_result: Optional[dict]) -> str:
    """A compact, comparable description of HOW this candidate failed.

    Built with the same `extract_features.extract` used to analyse the 6,313-record
    corpus, so the loop and the offline analysis cannot drift apart. Divergence is
    bucketed by SAMPLE INDEX, never raw picoseconds -- testbench length varies
    97 ps to 1,000,000 ps across problems while the sampling period is ~5 ps.
    """
    if verify_result is None:
        return "none"
    # Formal-gated pilot only: an Icarus pass that Yosys rejected has its own signature.
    if verify_result.get("formal_gate") == FORMAL_REJECT_GATE:
        return "formal_reject"
    if verify_result.get("formal_gate") == LANGUAGE_REJECT_GATE:
        return "language_reject"
    if verify_result.get("passed"):
        return "pass"

    f = extract_features(verify_result)
    stage = f.get("stage")

    if stage == "compile_error":
        return f"compile:line={f.get('compile_first_line')}:n={f.get('compile_error_count')}"

    if verify_result.get("sim_timed_out"):
        return "timeout"

    sigs = ",".join(f.get("wrong_signals") or []) or "-"
    idx = f.get("first_div_sample_idx")
    if idx is None:
        bucket = "na"
    elif idx <= 2:
        bucket = "s<=2"
    elif idx <= 10:
        bucket = "s3-10"
    elif idx <= 100:
        bucket = "s11-100"
    else:
        bucket = "s>100"
    sem = "+".join(k[4:] for k in sorted(f) if k.startswith("sem_") and k != "sem_any"
                   and k != "sem_count" and f.get(k) is True) or "-"
    return f"func:{sigs}:{bucket}:{sem}"


@dataclass
class AgentContext:
    """Versioned agentic context. Mutated only through `record_evaluation`."""
    schema_version: int = SCHEMA_VERSION

    # --- task identity ---------------------------------------------------------
    problem_id: str = ""
    run_id: str = ""
    seed: int = 0
    dataset: str = "verilog-eval-spec-to-rtl"
    role_model_map: dict[str, str] = field(default_factory=dict)

    # --- immutable task material ----------------------------------------------
    spec: str = ""
    interface: str = ""

    # --- budget ----------------------------------------------------------------
    iteration: int = 0
    hard_cap: int = 20

    # --- escalation state (explicit, never inferred from latest_action) ---------
    # The deterministic ladder is MONOTONIC, matching the frozen legacy loop's
    # `rung` counter: current_rung never decreases within a run. A future learned
    # router may be non-monotonic; this baseline is not.
    #   pending_rung_entry -- the rung was just entered and its ENTRY action
    #   (reset_resample for 1, reason_then_generate for 2) has not run yet.
    current_rung: int = 0
    highest_rung_reached: int = 0
    pending_rung_entry: bool = False

    # --- duplicate routing / action exhaustion ---------------------------------
    # A regenerated duplicate never becomes an evaluated candidate. It is routed to
    # an unused, meaningfully different action; at the top rung it gets exactly one
    # self-checking diversity retry before the action is declared exhausted.
    duplicate_generations: int = 0        # duplicates produced across the whole run
    diversity_retries: int = 0            # diversity retries attempted
    action_exhausted: bool = False

    # --- seeding (scheme v2) ---------------------------------------------------
    # Seeds derive from PER-ACTION invocation counters, never from the iteration
    # number, so a policy that skips or adds an iteration gets the same samples.
    base_seed: int = 0
    seed_scheme_version: int = SEED_SCHEME_VERSION
    action_invocations: dict[str, int] = field(default_factory=dict)

    # --- latest cycle ----------------------------------------------------------
    latest_candidate: Optional[str] = None
    latest_candidate_path: Optional[str] = None
    latest_verifier_result: Optional[dict] = None
    latest_bounded_verifier_output: Optional[str] = None
    latest_reflection: Optional[dict] = None
    latest_action: Optional[str] = None

    # --- metrics / improvement tracking ---------------------------------------
    current_metric: Optional[Metric] = None
    previous_metric: Optional[Metric] = None
    best_metric: Optional[Metric] = None
    best_candidate_path: Optional[str] = None
    improvement_from_previous: Optional[str] = None   # Comparison name
    improvement_from_best: Optional[str] = None
    no_improvement_streak: int = 0

    # --- repeat state ----------------------------------------------------------
    candidate_hash: Optional[str] = None
    candidate_hash_norm: Optional[str] = None
    seen_hashes: list[str] = field(default_factory=list)
    seen_norm_hashes: list[str] = field(default_factory=list)
    exact_repeat: bool = False
    normalized_repeat: bool = False
    no_change_streak: int = 0

    # --- failure signature -----------------------------------------------------
    primary_failure_signature: Optional[str] = None
    recent_signatures: list[str] = field(default_factory=list)

    # --- knowledge -------------------------------------------------------------
    lessons: list[Lesson] = field(default_factory=list)

    # --- full history (logged, never sent wholesale to the model) --------------
    iteration_records: list[dict] = field(default_factory=list)

    # ------------------------------------------------------------------ helpers
    @property
    def passed(self) -> bool:
        return bool(self.latest_verifier_result and self.latest_verifier_result.get("passed"))

    def confirmed_lessons(self) -> list[Lesson]:
        return [l for l in self.lessons if l.status == "confirmed"][-CONFIRMED_LESSON_CAP:]

    def refuted_lessons(self) -> list[Lesson]:
        return [l for l in self.lessons if l.status == "refuted"][-REFUTED_LESSON_CAP:]

    def open_hypothesis(self) -> Optional[Lesson]:
        for l in reversed(self.lessons):
            if l.status == "hypothesis":
                return l
        return None

    # ------------------------------------------------------------ the evolution
    def record_evaluation(
        self,
        *,
        action: str,
        candidate: str,
        candidate_path: str,
        verify_result: dict,
        metric: Metric,
        bounded_verifier_output: Optional[str] = None,
        hash_exact: Optional[str] = None,
        hash_norm: Optional[str] = None,
    ) -> ContextDelta:
        """Fold one evaluated candidate into the context. Returns the audit delta."""
        d = ContextDelta(iteration=self.iteration)

        # -- repeat state --------------------------------------------------------
        self.exact_repeat = hash_exact in self.seen_hashes if hash_exact else False
        self.normalized_repeat = hash_norm in self.seen_norm_hashes if hash_norm else False
        if hash_exact:
            self.seen_hashes.append(hash_exact)
        if hash_norm:
            self.seen_norm_hashes.append(hash_norm)
        self.candidate_hash, self.candidate_hash_norm = hash_exact, hash_norm
        self.no_change_streak = self.no_change_streak + 1 if self.normalized_repeat else 0
        if self.normalized_repeat:
            d.note(f"normalised repeat (streak {self.no_change_streak})")

        # -- metrics -------------------------------------------------------------
        self.previous_metric = self.current_metric
        self.current_metric = metric
        cmp_prev = compare(metric, self.previous_metric)
        cmp_best = compare(metric, self.best_metric)
        self.improvement_from_previous = cmp_prev.name
        self.improvement_from_best = cmp_best.name

        improved = cmp_best is Comparison.BETTER or self.best_metric is None
        # Formal-gated pilot only: an Icarus pass that Yosys rejected is NOT progress.
        # Zero sampled mismatches says nothing reliable about formal correctness, so it
        # never becomes the best candidate, never resets the streak and never confirms
        # a pending hypothesis. Inert in ungated runs (the key is absent).
        formal_reject = verify_result.get("formal_gate") == FORMAL_REJECT_GATE
        language_reject = verify_result.get("formal_gate") == LANGUAGE_REJECT_GATE
        if formal_reject or language_reject:
            # Neither is progress: never best, streak +1, no hypothesis confirmed.
            label = "FORMAL_REJECT" if formal_reject else "LANGUAGE_REJECT"
            improved = False
            cmp_prev = Comparison.INCOMPARABLE
            self.improvement_from_previous = label
            self.improvement_from_best = label
        if improved:
            self.best_metric = better_of(self.best_metric, metric)
            if self.best_metric is metric:
                self.best_candidate_path = candidate_path
            self.no_improvement_streak = 0
            d.note("improved on best")
        else:
            # INCOMPARABLE and EQUAL both count as no measurable improvement.
            self.no_improvement_streak += 1
            d.note(f"no measurable improvement vs best "
                   f"({self.improvement_from_best if (formal_reject or language_reject) else cmp_best.name}), "
                   f"streak {self.no_improvement_streak}")

        # -- failure signature ---------------------------------------------------
        sig = failure_signature(verify_result)
        self.primary_failure_signature = sig
        self.recent_signatures.append(sig)
        if len(self.recent_signatures) > RECENT_SIGNATURE_WINDOW:
            dropped = self.recent_signatures[:-RECENT_SIGNATURE_WINDOW]
            self.recent_signatures = self.recent_signatures[-RECENT_SIGNATURE_WINDOW:]
            d.squash("recent_signatures", f"kept last {RECENT_SIGNATURE_WINDOW}, dropped {len(dropped)}")

        # -- adjudicate the open hypothesis --------------------------------------
        pending = self.open_hypothesis()
        if pending is not None:
            if cmp_prev is Comparison.BETTER:
                pending.status = "confirmed"
                pending.evidence = f"iteration {self.iteration}: improved ({cmp_prev.name})"
                d.keep("lesson", f"confirmed by evidence: {pending.text[:60]!r}")
            elif sig == pending.failure_signature:
                pending.status = "refuted"
                pending.evidence = (f"iteration {self.iteration}: no improvement and the same "
                                    f"failure signature persisted ({sig})")
                d.drop("lesson", f"refuted, same signature persisted: {pending.text[:60]!r}")
            else:
                pending.status = "refuted"
                pending.evidence = (f"iteration {self.iteration}: no measurable improvement "
                                    f"({cmp_prev.name})")
                d.drop("lesson", f"refuted, no improvement: {pending.text[:60]!r}")

        # -- latest cycle --------------------------------------------------------
        self.latest_action = action
        self.latest_candidate = candidate
        self.latest_candidate_path = candidate_path
        self.latest_verifier_result = verify_result
        self.latest_bounded_verifier_output = bounded_verifier_output
        d.keep("latest_candidate", "always carried")
        d.keep("latest_verifier_result", "always carried (bounded before prompting)")

        # -- history -------------------------------------------------------------
        self.iteration_records.append({
            "iteration": self.iteration,
            "action": action,
            "metric": metric.to_dict(),
            "signature": sig,
            "hash_norm": hash_norm,
            "normalized_repeat": self.normalized_repeat,
            "no_improvement_streak": self.no_improvement_streak,
        })
        d.keep("iteration_records", f"{len(self.iteration_records)} on disk, not sent to the model")
        return d

    def add_reflection(self, reflection: Optional[dict]) -> ContextDelta:
        """Attach a fresh diagnosis as a HYPOTHESIS, never as a fact."""
        d = ContextDelta(iteration=self.iteration)
        self.latest_reflection = reflection
        if not reflection:
            d.drop("reflection", "absent or malformed; no lesson created")
            return d
        text = (reflection.get("recommended_change")
                or reflection.get("root_cause") or "").strip()
        if not text:
            d.drop("reflection", "no root_cause/recommended_change field; no lesson created")
            return d
        self.lessons.append(Lesson(
            text=text, iteration=self.iteration, status="hypothesis",
            failure_signature=self.primary_failure_signature or "",
        ))
        d.keep("reflection", "recorded as HYPOTHESIS pending evidence")
        return d

    # --------------------------------------------------- what the model receives
    def to_prompt_context(self) -> dict[str, Any]:
        """The BOUNDED selection sent to the Generator/Reflector.

        Never the whole conversation, never every failed RTL. Confirmed lessons are
        stated as fact; refuted ones as dead ends; open hypotheses are labelled
        unverified so the model does not treat a guess as established.
        """
        return {
            "specification": self.spec,
            "required_interface": self.interface,
            "iteration": self.iteration,
            "hard_cap": self.hard_cap,
            "latest_candidate": self.latest_candidate,
            "latest_verifier_output": self.latest_bounded_verifier_output,
            "latest_reflection": self.latest_reflection,
            "confirmed_lessons": [l.text for l in self.confirmed_lessons()],
            "dead_ends": [l.text for l in self.refuted_lessons()],
            "open_hypothesis": (self.open_hypothesis().text
                                if self.open_hypothesis() else None),
            "attempted_hashes": self.seen_norm_hashes[-10:],
            "attempts_made": len(self.seen_norm_hashes),
            "primary_failure_signature": self.primary_failure_signature,
            "no_improvement_streak": self.no_improvement_streak,
            "current_rung": self.current_rung,
            "best_metric": self.best_metric.to_dict() if self.best_metric else None,
        }

    def to_log(self) -> dict[str, Any]:
        """The FULL inspectable state for the trajectory record."""
        return {
            "schema_version": self.schema_version,
            "problem_id": self.problem_id, "run_id": self.run_id, "seed": self.seed,
            "dataset": self.dataset, "role_model_map": dict(self.role_model_map),
            "iteration": self.iteration, "hard_cap": self.hard_cap,
            "current_rung": self.current_rung,
            "highest_rung_reached": self.highest_rung_reached,
            "pending_rung_entry": self.pending_rung_entry,
            "duplicate_generations": self.duplicate_generations,
            "diversity_retries": self.diversity_retries,
            "action_exhausted": self.action_exhausted,
            "base_seed": self.base_seed,
            "seed_scheme_version": self.seed_scheme_version,
            "action_invocations": dict(self.action_invocations),
            "latest_action": self.latest_action,
            "latest_candidate_path": self.latest_candidate_path,
            "current_metric": self.current_metric.to_dict() if self.current_metric else None,
            "previous_metric": self.previous_metric.to_dict() if self.previous_metric else None,
            "best_metric": self.best_metric.to_dict() if self.best_metric else None,
            "best_candidate_path": self.best_candidate_path,
            "improvement_from_previous": self.improvement_from_previous,
            "improvement_from_best": self.improvement_from_best,
            "no_improvement_streak": self.no_improvement_streak,
            "candidate_hash": self.candidate_hash,
            "candidate_hash_norm": self.candidate_hash_norm,
            "exact_repeat": self.exact_repeat,
            "normalized_repeat": self.normalized_repeat,
            "no_change_streak": self.no_change_streak,
            "attempted_hash_count": len(self.seen_norm_hashes),
            "primary_failure_signature": self.primary_failure_signature,
            "recent_signatures": list(self.recent_signatures),
            "lessons": [l.to_dict() for l in self.lessons],
            "iteration_record_count": len(self.iteration_records),
        }
