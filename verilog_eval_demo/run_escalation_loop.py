"""Rule-based escalating debug loop, plus a memory ablation, for VerilogEval.

Motivated by docs/reflexion_results.md: on the full 155-problem Reflexion sweep, 80% of
multi-trial runs (83/104) regenerated a byte-identical candidate they had already tried and
failed -- the loop cycles (A -> B -> A -> B) instead of converging, because the repair prompt
only ever sees the LATEST reflection and has no record of what it already tried. This module
runs the SAME 5-evaluated-candidate budget under three arms to answer which fix works:

  A) latest    -- CONTROL. Byte-for-byte the existing Reflexion loop's repair step: the
                  repair prompt sees only the latest RTL + latest verifier output + latest
                  reflection. Reuses run_reflexion_loop.build_repair_prompt directly (the
                  same function object -- not a copy), so this arm is a clean, same-seed
                  re-run of the already-published behaviour.
  B) memory    -- Reflexion's actual design: the repair prompt additionally lists ALL prior
                  failed attempts (truncated code + a short diagnosis summary each, capped
                  to the most recent MEMORY_CAP), so the model can be told "you already
                  tried X, it failed because Y -- do not repeat it." The real Ollama prompt
                  token count (generation_call.input_tokens) is what's logged as the cost of
                  this -- never estimated.
  C) escalate  -- rule-based ladder, no cross-attempt memory (that's arm B's job; keeping
                  this arm's only mechanism to the ladder isolates which fix actually
                  matters). Cycle detection (a repeated candidate hash) OR two consecutive
                  failing evaluated candidates (counting from trial 1) trigger an escalation
                  instead of another plain repair:
                    rung 0 -> repair with reflection (identical mechanic to arm A)
                    rung 1 -> RESET: regenerate from the original spec with a fresh context,
                              discarding all repair/reflection history (the "context rot"
                              fix), at a bumped temperature (L1_TEMPERATURE_BUMP) and a seed
                              offset by the trial number. A pure reset at the run's base
                              temperature/seed (typically 0/0) is a NO-OP -- same prompt +
                              same params = same output -- and even a fixed bumped
                              temperature can sit below a given prompt's diversity threshold
                              (observed on Prob030's real prompt: temp 0.7 still reproduced
                              the greedy candidate byte-for-byte; 0.9+ diverged). So rung 1
                              is SELF-CHECKING rather than trusting one temperature: after
                              generating, if the extracted module's hash collides with any
                              candidate already seen, it retries with a further +0.2
                              temperature bump (L1_RETRY_TEMPERATURE_STEP, capped at
                              L1_TEMPERATURE_CAP) and a fresh seed, at most L1_MAX_RETRIES
                              times. Every retry is logged (rung1_retries: temperature, seed,
                              resulting hash) and its Ollama call is folded into
                              generation_call so the trial's token cost stays honest. If even
                              the last retry still collides, the trial escalates straight to
                              rung 2 in place rather than spending the evaluated-candidate
                              slot on a known duplicate.
                    rung 2 -> regenerate with a different strategy: reason step-by-step about
                              the spec first (no code), then write code informed by that
                              reasoning, both calls at a raised temperature
                  Escalation is one-directional and caps at rung 2; once there, further
                  triggers just repeat rung 2's regeneration (each attempt is stochastic due
                  to the raised temperature, so not deterministically stuck). GUARD: a
                  candidate hash already seen at ANY rung (0, 1, or 2) escalates the very
                  next trial rather than spending one repeating -- this is the backstop that
                  covers the rare case where even rung 1's or rung 2's varied
                  temperature/seed still happens to coincide with a previously-seen hash.

  Verifier feedback (compile/sim output) is truncated before it enters any prompt, for all
  three arms -- raw dumps pasted verbatim were observed inflating repair prompts across
  trials (821 -> 8296 tokens/trial in the Prob030 "latest" smoke test). See
  _bounded_verifier_output(); raw and truncated lengths are both logged so what's dropped is
  measurable.

Reuses verilog_pipeline.py (ask_model / extract_verilog / extract_interface /
compile_and_simulate) and imports -- never duplicates or modifies -- run_reflexion_loop.py's
build_reflect_prompt, build_repair_prompt, parse_reflection, verifier_output_text,
GENERATE_INSTRUCTION, and constants, plus run_reflexion_all.py's discover_problems/is_done.

Layout: results/escalation/seed<N>/<arm>/<problem_id>/trajectory.jsonl (+ candidates/trial_NNN.v),
where <N> is --seed (default 0). Partitioning by seed lets the same three arms be re-run under
several seeds for a properly-powered solve-rate comparison (see compare_arms.py); resumability
is per (seed, arm, problem) -- a problem whose seed<N>/<arm>/<problem>/trajectory.jsonl already
exists and is non-empty is skipped. --out-dir overrides the whole path (it is used verbatim as
the <arm> directory, so pass the seed segment yourself if you use it).
Same per-candidate JSONL schema as run_reflexion_loop.py, plus: arm, rung, candidate_hash
(exact -- record only), candidate_hash_norm (comment/whitespace-insensitive -- what
cycle_detected, the rung-1 self-check and the escalation triggers all compare on; see
normalize_code), cycle_detected, escalation_trigger, reasoning_call (non-null only for rung-2
trials, logged so rung 2's extra reasoning-call tokens aren't invisible to the cost
comparison), rung1_retries (list; non-empty only when a rung-1 reset's self-check had to
retry -- each entry is {attempt, temperature, seed, candidate_hash, candidate_hash_norm}),
and verifier_output_raw_chars/verifier_output_truncated_chars (see _bounded_verifier_output).
decoding.{temperature,seed} in each record is the temperature/seed actually used for that
trial's generation call -- varies for rung 1 (reset, incl. its retries) and rung 2 (L2),
constant elsewhere. A rung-1 reset whose self-check never clears escalates to rung 2 within
the same trial: its record shows rung=2, escalation_trigger="rung1_selfcheck_exhausted",
a populated rung1_retries, and both the wasted reset calls and the L2 calls charged to
generation_call / reasoning_call.
Resumable (skips a problem whose trajectory.jsonl already exists and is non-empty -- same
semantics/caveats as run_reflexion_all.py), append-as-you-go, per-problem exception
isolation, never writes into problems/, never modifies testbenches, preserves the TopModule
interface (parsed from the problem's own _prompt.txt).

Run:
  cd ~/Documents/URECA/verifiable-stopping/verilog_eval_demo
  python3 run_escalation_loop.py --arm latest   Prob030_popcount255   # single problem
  python3 run_escalation_loop.py --arm memory   Prob030_popcount255
  python3 run_escalation_loop.py --arm escalate Prob030_popcount255
  python3 run_escalation_loop.py --arm escalate --problems all       # full sweep for one arm
"""
import argparse
import hashlib
import json
import pathlib
import re
import time
import traceback
from typing import Optional

from verilog_pipeline import MODEL, ask_model, compile_and_simulate, extract_interface, extract_verilog
from run_reflexion_loop import (
    GENERATE_INSTRUCTION,
    MAX_TRIALS,
    PROB_DIR,
    SEED,
    TEMPERATURE,
    _relative_path,
    build_reflect_prompt,
    build_repair_prompt,
    parse_reflection,
    verifier_output_text,
)
from run_reflexion_all import discover_problems, is_done

HERE = pathlib.Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DEFAULT_OUT_ROOT = REPO_ROOT / "results" / "escalation"


def default_out_dir(seed: int, arm: str) -> pathlib.Path:
    """results/escalation/seed<N>/<arm> -- the per-(seed, arm) trajectory directory."""
    return DEFAULT_OUT_ROOT / f"seed{seed}" / arm

ARMS = ("latest", "memory", "escalate")

ACTION_INITIAL = "initial_generation"
ACTION_REPAIR = "repair"
ACTION_RESET = "reset_regenerate"
ACTION_RESET_RETRY = "reset_regenerate_retry"
ACTION_L2 = "l2_regenerate"

MEMORY_CAP = 4
MEMORY_CODE_CHARS = 600
MEMORY_OUTPUT_CHARS = 300

# Rung 1 (RESET): bumped temperature + a seed offset by trial number, so the "fresh
# context" reset doesn't deterministically reproduce trial 1 at the run's base temp/seed.
# The bump alone isn't trusted -- rung 1 self-checks the resulting candidate hash and
# retries with L1_RETRY_TEMPERATURE_STEP more heat (up to L1_TEMPERATURE_CAP) and a new
# seed, at most L1_MAX_RETRIES times, before giving up and escalating to rung 2 in place.
L1_TEMPERATURE_BUMP = 1.0
L1_TEMPERATURE_CAP = 1.2
L1_RETRY_TEMPERATURE_STEP = 0.2
L1_MAX_RETRIES = 2

# Verifier feedback is truncated before it enters any prompt (all arms) -- see
# _bounded_verifier_output.
VERIFIER_OUTPUT_LINE_CAP = 40
VERIFIER_OUTPUT_CHAR_CAP = 2000

MEMORY_REPAIR_TEMPLATE = """You are repairing a Verilog module that failed verification. You have tried this problem before -- do NOT repeat a previous failed attempt.

Original specification:
{spec}

{interface}

Previous failed attempts (do not repeat these):
{history_block}

Most recent RTL (has a bug):
```systemverilog
{code}
```

Verifier output for the most recent attempt:
{verifier_output}

Diagnosis of the most recent failure:
{reflection}

Fix the bug(s) described above, taking the previous failed attempts into account so you do not repeat them. Keep the exact module name and port list from the specification unchanged.
Reply with ONLY the corrected SystemVerilog code for module TopModule.
"""

L2_TEMPERATURE_BUMP = 0.5
L2_TEMPERATURE_CAP = 0.9

L2_REASONING_TEMPLATE = """Think step by step about how you would implement module TopModule for the following specification. Number your reasoning steps clearly as "Step 1:", "Step 2:", etc. Do NOT write any Verilog code yet -- only reasoning.

Original specification:
{spec}

{interface}
"""

L2_CODE_TEMPLATE = """Original specification:
{spec}

{interface}

Reasoning about the implementation:
{reasoning}

Now write ONLY the final SystemVerilog code for module TopModule, informed by the reasoning above.
"""


_COMMENT_RE = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)
_WHITESPACE_RE = re.compile(r"\s+")
_PUNCT_SPACE_RE = re.compile(r"\s*([()\[\],;])\s*")


def normalize_code(code: str) -> str:
    """Canonicalise a candidate for cycle detection: strip comments (// line and /* block */),
    collapse every run of whitespace to a single space, drop whitespace immediately around the
    punctuation ( ) [ ] , ; (so "module TopModule (" and "module TopModule(" -- or "wire [7:0]"
    and "wire[7:0]" -- normalise identically), trim. Two candidates that differ only in
    comments or formatting normalise to the same string -- for "have we tried this already?"
    they are the same candidate. (Heuristic: a `//` inside a string literal would be stripped
    too; those don't occur in these single-module answers.)"""
    s = _WHITESPACE_RE.sub(" ", _COMMENT_RE.sub(" ", code or ""))
    return _PUNCT_SPACE_RE.sub(r"\1", s).strip()


def candidate_hash(code: str) -> str:
    """Exact hash (leading/trailing whitespace only). Kept for the record, never for control."""
    return hashlib.sha256((code or "").strip().encode()).hexdigest()


def candidate_hash_norm(code: str) -> str:
    """Normalised hash -- what all control logic (cycle_detected, the rung-1 self-check,
    escalation triggers) compares on, so a whitespace-only or comment-only reformat counts
    as the repeat it is. See normalize_code."""
    return hashlib.sha256(normalize_code(code).encode()).hexdigest()


def _truncate(text: Optional[str], n: int) -> str:
    text = text or ""
    return text if len(text) <= n else text[:n] + " ...[truncated]"


def _bounded_verifier_output(verify_result: dict) -> tuple[str, int, int]:
    """Bounds run_reflexion_loop.verifier_output_text's result before it goes into any of
    OUR prompts (reflect/repair, all three arms). Raw compile-error dumps and simulator
    output can otherwise grow unboundedly trial-to-trial -- a longer verifier dump makes
    for a longer repair prompt, which tends to make for a longer/more rambling generation,
    which makes for a longer NEXT verifier dump (observed: 821 -> 8296 tokens/trial in the
    Prob030 "latest" smoke test). Truncates to the first VERIFIER_OUTPUT_LINE_CAP lines,
    then to VERIFIER_OUTPUT_CHAR_CAP characters, each with a "...[truncated]" marker.
    run_reflexion_loop.py's own verifier_output_text is reused unmodified; only its output
    is bounded here, so run_reflexion_loop.py's own behaviour is untouched.

    Returns (text_to_use_in_prompts, raw_length, truncated_length) -- both lengths are
    logged per record so what's actually dropped is measurable, not assumed.
    """
    raw = verifier_output_text(verify_result)
    raw_length = len(raw)
    lines = raw.splitlines()
    text = raw
    if len(lines) > VERIFIER_OUTPUT_LINE_CAP:
        text = "\n".join(lines[:VERIFIER_OUTPUT_LINE_CAP]) + "\n...[truncated]"
    if len(text) > VERIFIER_OUTPUT_CHAR_CAP:
        text = text[:VERIFIER_OUTPUT_CHAR_CAP] + " ...[truncated]"
    return text, raw_length, len(text)


def build_memory_repair_prompt(spec: str, interface: str, history: list[dict]) -> str:
    """history: list of {"trial","code","hash","verifier_output","reflection"}, in order,
    with history[-1] being the just-failed (most recent) attempt. Lists up to MEMORY_CAP
    earlier attempts (truncated) so the prompt stays bounded; the real cost of this larger
    prompt is whatever Ollama reports back as prompt_eval_count on the repair call -- not
    estimated here."""
    prior = history[:-1][-MEMORY_CAP:]
    if not prior:
        history_block = "(none yet -- this is the first repair attempt)"
    else:
        blocks = []
        for h in prior:
            refl = h["reflection"] or {}
            blocks.append(
                f"Attempt {h['trial']} (hash {h['hash'][:12]}):\n"
                f"```systemverilog\n{_truncate(h['code'], MEMORY_CODE_CHARS)}\n```\n"
                f"Result: {_truncate(h['verifier_output'], MEMORY_OUTPUT_CHARS)}\n"
                f"Diagnosis: {refl.get('root_cause') or '(no diagnosis)'} -- "
                f"tried: {refl.get('recommended_change') or '(n/a)'}"
            )
        history_block = "\n\n".join(blocks)

    last = history[-1]
    return MEMORY_REPAIR_TEMPLATE.format(
        spec=spec, interface=interface, history_block=history_block,
        code=last["code"], verifier_output=last["verifier_output"],
        reflection=json.dumps(last["reflection"], indent=2),
    )


_TELEMETRY_SUM_KEYS = ("input_tokens", "output_tokens", "total_duration_ns", "eval_duration_ns", "wall_latency_s")


def _merge_generation_telemetry(calls: list[Optional[dict]]) -> Optional[dict]:
    """Fold several ask_model telemetry dicts into one so a multi-call generation (a rung-1
    reset plus its self-check retries, or a reset that fell through to rung 2) is charged in
    full by compare_arms._record_tokens, which only sums generation_call/reflection_call/
    reasoning_call. Token and duration fields are added; call_type is kept from the first
    call; retry_calls records how many extra calls were folded in."""
    calls = [c for c in calls if c]
    if not calls:
        return None
    if len(calls) == 1:
        return calls[0]
    merged = dict(calls[0])
    for c in calls[1:]:
        for k in _TELEMETRY_SUM_KEYS:
            a, b = merged.get(k), c.get(k)
            if a is not None or b is not None:
                merged[k] = (a or 0) + (b or 0)
    merged["retry_calls"] = sum((c.get("retry_calls") or 0) for c in calls) + len(calls) - 1
    return merged


def _rung1_generate(
    prompt: str, seed: int, trial_number: int, temperature: float, seen_norm_hashes: list[str],
) -> tuple[str, Optional[dict], float, int, list[dict], bool]:
    """Rung 1 (RESET) generation with a self-check. Regenerate from the original spec at a
    bumped temperature (L1_TEMPERATURE_BUMP) and a trial-offset seed, then verify the
    extracted module is genuinely new: if its NORMALISED hash (candidate_hash_norm --
    whitespace- and comment-insensitive) collides with any candidate already seen, retry with
    a further L1_RETRY_TEMPERATURE_STEP of heat (capped at L1_TEMPERATURE_CAP) and a fresh
    seed, at most L1_MAX_RETRIES times. Every attempt's Ollama call is merged into the
    returned telemetry so the trial's token cost stays honest.

    Returns (gen_text, merged_telemetry, temp_used, seed_used, retries, still_colliding):
      retries         -- [{attempt, temperature, seed, candidate_hash, candidate_hash_norm}]
                         for each retry, so the trajectory shows exactly what was tried
      still_colliding -- True iff even the final attempt repeats a seen normalised hash; the
                         caller then escalates straight to rung 2 in place.
    """
    temp_used = min(temperature + L1_TEMPERATURE_BUMP, L1_TEMPERATURE_CAP)
    seed_used = seed + trial_number
    gen_text, telem = ask_model(prompt, temp_used, seed=seed_used, call_type=ACTION_RESET)
    telemetry_calls: list[Optional[dict]] = [telem]
    retries: list[dict] = []

    for attempt in range(1, L1_MAX_RETRIES + 1):
        if candidate_hash_norm(extract_verilog(gen_text)) not in seen_norm_hashes:
            break
        temp_used = min(temp_used + L1_RETRY_TEMPERATURE_STEP, L1_TEMPERATURE_CAP)
        seed_used = seed + trial_number + 1000 * attempt
        gen_text, telem = ask_model(prompt, temp_used, seed=seed_used, call_type=ACTION_RESET_RETRY)
        telemetry_calls.append(telem)
        retry_code = extract_verilog(gen_text)
        retries.append({
            "attempt": attempt, "temperature": temp_used, "seed": seed_used,
            "candidate_hash": candidate_hash(retry_code),
            "candidate_hash_norm": candidate_hash_norm(retry_code),
        })

    still_colliding = candidate_hash_norm(extract_verilog(gen_text)) in seen_norm_hashes
    return gen_text, _merge_generation_telemetry(telemetry_calls), temp_used, seed_used, retries, still_colliding


def _l2_generate(base_prompt: str, interface: str, seed: int, temperature: float) -> tuple[str, dict, dict]:
    """Rung 2's strategy: reason step-by-step first (no code), then write code informed by
    that reasoning -- both calls at a raised temperature, so a repeated rung-2 attempt isn't
    guaranteed to deterministically reproduce a previous failure. Returns
    (code_text, generation_telemetry, reasoning_telemetry)."""
    l2_temp = min(temperature + L2_TEMPERATURE_BUMP, L2_TEMPERATURE_CAP)
    reasoning_prompt = L2_REASONING_TEMPLATE.format(spec=base_prompt, interface=interface)
    reasoning_text, reasoning_telemetry = ask_model(reasoning_prompt, l2_temp, seed=seed, call_type="l2_reasoning")
    code_prompt = L2_CODE_TEMPLATE.format(spec=base_prompt, interface=interface, reasoning=reasoning_text.strip())
    gen_text, gen_telemetry = ask_model(code_prompt, l2_temp, seed=seed, call_type=ACTION_L2)
    return gen_text, gen_telemetry, reasoning_telemetry


def run_problem_arm(
    problem_id: str,
    run_id: str,
    arm: str,
    seed: int,
    max_trials: int,
    temperature: float,
    base_prompt: str,
    test_path: pathlib.Path,
    ref_path: pathlib.Path,
    candidates_dir: pathlib.Path,
    trajectory_path: pathlib.Path,
) -> list[dict]:
    assert arm in ARMS, f"unknown arm: {arm!r}"
    interface = extract_interface(base_prompt) or "(interface not machine-extracted -- see specification above)"

    records: list[dict] = []
    history: list[dict] = []
    # cycle detection / the rung-1 self-check compare on NORMALISED hashes (comment- and
    # whitespace-insensitive); the exact hash is logged per record but never used for control.
    seen_norm_hashes: list[str] = []
    rung = 0
    consecutive_failed_repairs = 0

    next_action = ACTION_INITIAL
    next_prompt = base_prompt + GENERATE_INSTRUCTION

    with trajectory_path.open("a") as log_f:
        for trial_number in range(1, max_trials + 1):
            rung1_retries: list[dict] = []
            rung1_selfcheck_exhausted = False
            if next_action == ACTION_L2:
                gen_text, gen_telemetry, reasoning_telemetry = _l2_generate(base_prompt, interface, seed, temperature)
                gen_temp_used = min(temperature + L2_TEMPERATURE_BUMP, L2_TEMPERATURE_CAP)
                gen_seed_used = seed
            elif next_action == ACTION_RESET:
                # See module docstring / L1_TEMPERATURE_BUMP: a reset at the base temp/seed
                # is a no-op, and a fixed bumped temperature can still land below a prompt's
                # diversity threshold -- so rung 1 self-checks its candidate hash and retries
                # hotter, then falls through to rung 2 if it still can't produce anything new.
                (gen_text, gen_telemetry, gen_temp_used, gen_seed_used,
                 rung1_retries, rung1_selfcheck_exhausted) = _rung1_generate(
                    next_prompt, seed, trial_number, temperature, seen_norm_hashes)
                reasoning_telemetry = None
                if rung1_selfcheck_exhausted:
                    # rung 1 cannot escape the collision for this prompt -- escalate straight
                    # to rung 2 in this same trial rather than evaluating a known duplicate.
                    l2_text, l2_gen_telemetry, reasoning_telemetry = _l2_generate(
                        base_prompt, interface, seed, temperature)
                    gen_text = l2_text
                    gen_telemetry = _merge_generation_telemetry([gen_telemetry, l2_gen_telemetry])
                    gen_temp_used = min(temperature + L2_TEMPERATURE_BUMP, L2_TEMPERATURE_CAP)
                    gen_seed_used = seed
                    rung = 2
            else:
                gen_text, gen_telemetry = ask_model(next_prompt, temperature, seed=seed, call_type=next_action)
                reasoning_telemetry = None
                gen_temp_used = temperature
                gen_seed_used = seed

            code = extract_verilog(gen_text)
            code_hash = candidate_hash(code)
            code_hash_norm = candidate_hash_norm(code)
            # cycle detection is on the NORMALISED hash: a candidate differing only in
            # whitespace or comments is the same candidate we already tried.
            cycle_detected = code_hash_norm in seen_norm_hashes
            seen_norm_hashes.append(code_hash_norm)

            cand_path = candidates_dir / f"trial_{trial_number:03d}.v"
            cand_path.write_text(code + "\n")
            sim_path = candidates_dir / f"trial_{trial_number:03d}_sim"
            verify_result = compile_and_simulate(cand_path, test_path, ref_path, sim_path)

            record = {
                "problem_id": problem_id,
                "run_id": run_id,
                "arm": arm,
                "seed": seed,
                "trial_number": trial_number,
                "candidate_path": _relative_path(cand_path),
                "compile_ok": verify_result["compile_ok"],
                "compile_output": verify_result["compile_output"],
                "compile_latency_s": verify_result["compile_latency_s"],
                "sim_ran": verify_result["sim_ran"],
                "sim_timed_out": verify_result["sim_timed_out"],
                "sim_output": verify_result["sim_output"],
                "sim_latency_s": verify_result["sim_latency_s"],
                "pass": verify_result["passed"],
                "mismatches": verify_result["mismatches"],
                "mismatch_total": verify_result["mismatch_total"],
                "reflection": None,
                "reflection_parse_ok": None,
                "reflection_raw": None,
                "verifier_output_raw_chars": None,
                "verifier_output_truncated_chars": None,
                "generation_call": gen_telemetry,
                "reasoning_call": reasoning_telemetry,
                "reflection_call": None,
                "model": MODEL,
                "decoding": {"temperature": gen_temp_used, "seed": gen_seed_used},
                "termination_reason": None,
                "rung": rung,
                "candidate_hash": code_hash,
                "candidate_hash_norm": code_hash_norm,
                "cycle_detected": cycle_detected,
                "escalation_trigger": "rung1_selfcheck_exhausted" if rung1_selfcheck_exhausted else None,
                "rung1_retries": rung1_retries,
            }

            if verify_result["passed"]:
                record["termination_reason"] = "passed"
                records.append(record)
                log_f.write(json.dumps(record) + "\n")
                log_f.flush()
                break

            verifier_output, raw_chars, truncated_chars = _bounded_verifier_output(verify_result)
            record["verifier_output_raw_chars"] = raw_chars
            record["verifier_output_truncated_chars"] = truncated_chars
            reflect_prompt = build_reflect_prompt(base_prompt, interface, code, verifier_output)
            reflect_text, reflect_telemetry = ask_model(reflect_prompt, temperature, seed=seed, call_type="reflect")
            reflection, parse_ok, raw = parse_reflection(reflect_text)
            record["reflection"] = reflection
            record["reflection_parse_ok"] = parse_ok
            record["reflection_raw"] = raw
            record["reflection_call"] = reflect_telemetry

            history.append({
                "trial": trial_number, "code": code, "hash": code_hash,
                "verifier_output": verifier_output, "reflection": reflection,
            })

            if trial_number == max_trials:
                record["termination_reason"] = "max_trials_exhausted"
                records.append(record)
                log_f.write(json.dumps(record) + "\n")
                log_f.flush()
                break

            if arm == "latest":
                next_prompt = build_repair_prompt(base_prompt, interface, code, verifier_output, reflection)
                next_action = ACTION_REPAIR

            elif arm == "memory":
                next_prompt = build_memory_repair_prompt(base_prompt, interface, history)
                next_action = ACTION_REPAIR

            else:  # escalate
                # every failing evaluated candidate counts toward the "2 consecutive
                # failures" rule, including the very first (trial 1) -- with only a
                # 5-candidate budget, requiring 3 trials before the count-based trigger can
                # ever fire would leave too little budget for L1/L2 to matter.
                consecutive_failed_repairs += 1
                # GUARD: cycle_detected fires this trial the moment a hash we've already
                # seen (at ANY prior trial, any rung) comes back -- so a repeat at rung 0,
                # rung 1's reset, or even a rung-2 retry always escalates on the very next
                # trial rather than spending another one repeating a known-bad candidate.
                should_escalate = cycle_detected or consecutive_failed_repairs >= 2
                if should_escalate and rung < 2:
                    rung += 1
                    record["escalation_trigger"] = (
                        "repeated_candidate_hash" if cycle_detected else "two_consecutive_failures"
                    )
                    consecutive_failed_repairs = 0
                    next_action = ACTION_RESET if rung == 1 else ACTION_L2
                    next_prompt = base_prompt + GENERATE_INSTRUCTION  # only used if next_action == ACTION_RESET
                elif rung == 2:
                    next_action = ACTION_L2
                else:
                    next_prompt = build_repair_prompt(base_prompt, interface, code, verifier_output, reflection)
                    next_action = ACTION_REPAIR

            records.append(record)
            log_f.write(json.dumps(record) + "\n")
            log_f.flush()

    return records


def run_all(problem_ids: list[str], arm: str, max_trials: int, temperature: float, seed: int, out_dir: pathlib.Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    run_count = 0
    solved_count = 0
    skipped = 0
    errored = 0

    for i, pid in enumerate(problem_ids, 1):
        prob_dir = out_dir / pid
        candidates_dir = prob_dir / "candidates"
        trajectory_path = prob_dir / "trajectory.jsonl"

        if is_done(trajectory_path):
            skipped += 1
            print(f"[{i}/{len(problem_ids)}] {pid:32} SKIP (trajectory already exists)")
            continue

        candidates_dir.mkdir(parents=True, exist_ok=True)
        base_prompt = (PROB_DIR / f"{pid}_prompt.txt").read_text()
        test_path = PROB_DIR / f"{pid}_test.sv"
        ref_path = PROB_DIR / f"{pid}_ref.sv"

        t0 = time.time()
        try:
            records = run_problem_arm(
                problem_id=pid, run_id=pid, arm=arm, seed=seed,
                max_trials=max_trials, temperature=temperature,
                base_prompt=base_prompt, test_path=test_path, ref_path=ref_path,
                candidates_dir=candidates_dir, trajectory_path=trajectory_path,
            )
        except Exception as exc:  # noqa: BLE001 -- one bad problem must never kill the sweep
            errored += 1
            print(f"[{i}/{len(problem_ids)}] {pid:32} ERROR: {exc!r}")
            traceback.print_exc()
            continue

        elapsed = time.time() - t0
        run_count += 1
        passed = any(r["pass"] for r in records)
        solved_count += passed
        bar = "".join("P" if r["pass"] else "." for r in records)
        rungs = "".join(str(r["rung"]) for r in records)
        running_rate = solved_count / run_count
        print(f"[{i}/{len(problem_ids)}] {pid:32} [{bar:5}] rungs=[{rungs:5}] "
              f"{records[-1]['termination_reason']:22} {elapsed:6.1f}s   "
              f"running solve-rate: {solved_count}/{run_count} = {running_rate:.1%}")

    print(f"\nthis invocation (arm={arm}): {run_count} run, {skipped} skipped (resumed), "
          f"{errored} errored out of {len(problem_ids)} selected")


def parse_args():
    p = argparse.ArgumentParser(description="Rule-based escalating debug loop + memory/control ablation arms.")
    p.add_argument("problem_id", nargs="?", default=None,
                    help="run exactly this one problem (e.g. Prob030_popcount255) -- single-problem/smoke-test mode")
    p.add_argument("--problems", default=None, help='"all" or a glob against problem_id, for a multi-problem sweep')
    p.add_argument("--arm", required=True, choices=list(ARMS))
    p.add_argument("--max-trials", type=int, default=MAX_TRIALS)
    p.add_argument("--temperature", type=float, default=TEMPERATURE)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--out-dir", default=None,
                    help="override the <arm> trajectory directory (default: results/escalation/seed<SEED>/<arm>)")
    return p.parse_args()


def main():
    args = parse_args()
    if args.problem_id and args.problems:
        raise SystemExit("pass either a single problem_id or --problems, not both")
    if not args.problem_id and not args.problems:
        raise SystemExit("pass a single problem_id (e.g. Prob030_popcount255) or --problems all|<glob>")

    problem_ids = [args.problem_id] if args.problem_id else discover_problems(args.problems)
    if not problem_ids:
        raise SystemExit(f"no problems matched --problems {args.problems!r}")

    out_dir = pathlib.Path(args.out_dir) if args.out_dir else default_out_dir(args.seed, args.arm)

    print(f"Escalation loop [{args.arm}]: {len(problem_ids)} problem(s) | up to {args.max_trials} "
          f"evaluated candidates/problem @ temp {args.temperature} seed {args.seed} | {MODEL}")
    print(f"  -> {out_dir}\n")

    run_all(problem_ids, args.arm, args.max_trials, args.temperature, args.seed, out_dir)


if __name__ == "__main__":
    main()
