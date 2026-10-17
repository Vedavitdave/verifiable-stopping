"""FROZEN trajectory schema, version 2.

VERSION HISTORY
    v1  2026-09-07  first freeze. Generation seeds were ITERATION-DERIVED.
    v2  2026-09-07  seed scheme v2: policy-independent per-action seed streams, plus
                    the provenance fields needed to reproduce any call. Bumped
                    deliberately rather than changed silently -- v1 and v2 runs use
                    different sampling and MUST NOT be compared for performance.
    v3  2026-09-15  telemetry gained `done_reason` (D-43: every generation call now
                    carries a num_predict cap, so `done_reason` distinguishes a normal
                    stop from a truncation). Sampling, prompts, actions, thresholds and
                    seed scheme are UNCHANGED from v2 -- this is a telemetry-only bump,
                    unlike v1->v2. A v2 run and a v3 run remain policy-comparable; they
                    differ only in whether `done_reason` is present on each call.


These field sets are a CONTRACT. The reward model's training set will be built from
trajectories written against them, so a silent change would split the corpus into
incompatible halves without anything failing. Changing any set below means bumping
TRAJECTORY_SCHEMA_VERSION and deciding what happens to already-collected data.

REQUIRED  present on every record of that kind
OPTIONAL  may be present; nothing outside REQUIRED | OPTIONAL is allowed

Invariant that holds everything together:
    a record with record_type == "iteration" ALWAYS corresponds to an evaluated
    candidate -- one written, compiled, simulated and (unless it passed) reflected on.
A generation that produced only duplicates evaluates nothing, so it is reported on
the terminal event under `failed_generation`, never as an iteration.
"""
from __future__ import annotations

VERSION = 3

RECORD_TYPE_ITERATION = "iteration"
RECORD_TYPE_TERMINATION = "termination"

ITERATION_REQUIRED = frozenset({
    "trajectory_schema_version", "record_type", "problem_id", "run_id", "seed",
    "base_seed", "seed_scheme_version",
    "iteration", "model",
    # coordinator decision
    "coordinator_action", "coordinator_reason", "coordinator_signals", "current_rung",
    "terminate", "termination_reason",
    # context
    "context_fields_supplied", "context_before", "context_after",
    "context_delta_evaluation",
    # generation
    "generation_attempts", "generation_calls", "generation_seed",
    "generation_temperature", "action_detail", "duplicate_generations_this_iteration",
    "candidate_path", "candidate_hash", "candidate_hash_norm",
    # verification
    "compile_ok", "compile_output", "compile_latency_s",
    "sim_ran", "sim_timed_out", "sim_output", "sim_latency_s",
    "pass", "mismatches", "mismatch_total", "metric",
    "verifier_output_bounded", "verifier_output_bounded_chars", "verifier_output_raw_chars",
})

# Reflection runs only when a candidate failed, so these are conditional.
# The formal-gate fields appear ONLY in runs with a success gate (GATE_* below); an
# ungated (default VerilogEval) record never carries them.
ITERATION_OPTIONAL = frozenset({
    "reflection", "reflection_parse_ok", "reflection_raw", "reflection_error",
    "reflection_contained_code", "reflection_call", "reflection_prompt_chars",
    "reflection_fields_supplied", "context_delta_reflection",
    "reflection_seed_provenance",
    "sim_pass", "formal_gate",
})

TERMINAL_REQUIRED = frozenset({
    "trajectory_schema_version", "record_type", "problem_id", "run_id", "seed",
    "base_seed", "seed_scheme_version", "action_invocations",
    "iteration", "terminate", "termination_reason", "solved", "iterations_run",
    "best_metric", "best_candidate_path", "no_improvement_streak",
    "attempted_candidates", "distinct_normalised_candidates",
    "current_rung", "highest_rung_reached",
    "duplicate_generations", "diversity_retries", "action_exhausted",
    "failed_generation", "context_final",
})
TERMINAL_OPTIONAL = frozenset({"formal_gate", "task_identity"})   # gated / external-task runs only

# ---- External-task identity (runs with --problems-dir only). The default VerilogEval
# path never writes it and keeps context.dataset = "verilog-eval-spec-to-rtl".
TASK_IDENTITY_VERSION = "task_identity/v1"
TASK_IDENTITY_REQUIRED = frozenset({"identity_version", "dataset", "packaged", "task_id"})
TASK_IDENTITY_PACKAGED = frozenset({
    "source", "project", "oc_id", "package_schema", "package_version", "packager",
    "manifest_sha256", "spec_sha256", "source_sha256", "prompt_sha256",
})

# ---- Formal success gate (formal-gated combinational pilot), versioned on its own.
# Adding these optional fields does not change VERSION: ungated runs write exactly the
# v3 records they always did (tests/fixtures/default_path_golden.json pins this).
# Gated iteration records carry `sim_pass` (the raw Icarus verdict) and `formal_gate`
# (dict below); their `pass` field is the GATED verdict (Icarus PASS and Yosys
# EQUIVALENT). Changing any set below means bumping GATE_CONTRACT_VERSION.
GATE_CONTRACT_VERSION = "formal_gate/v1"
GATE_ITERATION_FIELDS = frozenset({"sim_pass", "formal_gate"})
GATE_TERMINAL_FIELDS = frozenset({"formal_gate"})
GATE_ITERATION_REQUIRED = frozenset({
    "contract", "decision", "sim_pass", "icarus_metric", "formal", "notice_policy",
    "notice_sha256", "notice_applied", "halt_reason",
})
GATE_FORMAL_REQUIRED = frozenset({
    "result", "class", "reason", "error", "elapsed_s", "counterexample",
    "replay_confirmed", "tool",
})
GATE_TERMINAL_REQUIRED = frozenset({
    "contract", "decisions", "halt_reason", "success_definition", "notice_policy",
    "notice_sha256",
})

# formal_gate/v2 = v1 + the restricted-language pilot contract (language_contract.py,
# rtl_language/v1). Written only for tasks whose gate settings name a language contract;
# runs without one keep writing exactly the v1 records above.
GATE_CONTRACT_V2 = "formal_gate/v2"
GATE_CONTRACT_VERSIONS = (GATE_CONTRACT_VERSION, GATE_CONTRACT_V2, "formal_gate/v3", "formal_gate/v4")
GATE_ITERATION_REQUIRED_V2 = GATE_ITERATION_REQUIRED | {"language"}
GATE_LANGUAGE_REQUIRED = frozenset({
    "contract", "violations", "notice_policy", "notice_sha256", "notice_text",
})
GATE_TERMINAL_REQUIRED_V2 = GATE_TERMINAL_REQUIRED | {
    "language_contract", "language_notice_policy", "language_notice_sha256",
}

# formal_gate/v3 = v2 + checker formal_equivalence/v2 (D-94): a structural check before the
# proof and a separate counterexample-replay budget. Written only for tasks whose gate settings
# name `checker_version: formal_equivalence/v2` (package v4); v1/v2 records are unchanged.
GATE_CONTRACT_V3 = "formal_gate/v3"
GATE_ITERATION_REQUIRED_V3 = GATE_ITERATION_REQUIRED_V2
GATE_FORMAL_REQUIRED_V3 = GATE_FORMAL_REQUIRED | {"checker", "structure"}
GATE_TERMINAL_REQUIRED_V3 = GATE_TERMINAL_REQUIRED_V2 | {"checker", "replay_timeout_s"}

# formal_gate/v4 = v3 with checker formal_equivalence/v3 (D-97: Yosys `proc -norom`, so constant
# case tables are not turned into ROM cells and refused as state). Same record fields as v3; a
# separate contract id so v3 and v4 runs are never pooled silently.
GATE_CONTRACT_V4 = "formal_gate/v4"
GATE_ITERATION_REQUIRED_V4 = GATE_ITERATION_REQUIRED_V3
GATE_FORMAL_REQUIRED_V4 = GATE_FORMAL_REQUIRED_V3
GATE_TERMINAL_REQUIRED_V4 = GATE_TERMINAL_REQUIRED_V3

CONTEXT_REQUIRED = frozenset({
    "schema_version", "problem_id", "run_id", "seed", "dataset", "role_model_map",
    "base_seed", "seed_scheme_version", "action_invocations",
    "iteration", "hard_cap",
    "current_rung", "highest_rung_reached", "pending_rung_entry",
    "duplicate_generations", "diversity_retries", "action_exhausted",
    "latest_action", "latest_candidate_path",
    "current_metric", "previous_metric", "best_metric", "best_candidate_path",
    "improvement_from_previous", "improvement_from_best", "no_improvement_streak",
    "candidate_hash", "candidate_hash_norm", "exact_repeat", "normalized_repeat",
    "no_change_streak", "attempted_hash_count",
    "primary_failure_signature", "recent_signatures", "lessons",
    "iteration_record_count",
})
CONTEXT_OPTIONAL = frozenset()

# Every model call, whatever made it. Values come from Ollama, never estimated.
# done_reason (v3): "stop" is a normal end-of-sequence; "length" means the
# num_predict cap (MAX_OUTPUT_TOKENS in verilog_pipeline.ask_model) was hit --
# i.e. this call would otherwise have kept generating. Always present as a key
# (ask_model always reads it via .get), so it is REQUIRED, not OPTIONAL, even
# though its value can be None if a server ever omits the field.
TELEMETRY_REQUIRED = frozenset({
    "call_type", "input_tokens", "output_tokens",
    "total_duration_ns", "eval_duration_ns", "wall_latency_s", "done_reason",
})
TELEMETRY_OPTIONAL = frozenset()

DECISION_REQUIRED = frozenset({
    "coordinator_action", "coordinator_reason", "current_rung",
    "terminate", "termination_reason", "coordinator_signals",
})
DECISION_OPTIONAL = frozenset()

GENERATION_ATTEMPT_REQUIRED = frozenset({
    "attempt", "action", "rung", "seed", "temperature", "diversity_retry",
    "candidate_hash", "candidate_hash_norm", "duplicate", "calls",
    "action_invocation_index", "retry_index", "seed_provenance",
})

# Everything needed to reproduce one model call's seed.
SEED_PROVENANCE_REQUIRED = frozenset({
    "base_seed", "derived_seed", "seed_scheme_version", "problem_id", "stream",
    "action", "action_invocation_index", "retry_index", "role",
})
SEED_PROVENANCE_OPTIONAL = frozenset()
GENERATION_ATTEMPT_OPTIONAL = frozenset({"route"})   # present only on a duplicate


def check(record: dict, required: frozenset, optional: frozenset) -> tuple[set, set]:
    """Returns (missing, unexpected). Empty/empty means the record satisfies the contract."""
    keys = set(record)
    return set(required) - keys, keys - set(required) - set(optional)
