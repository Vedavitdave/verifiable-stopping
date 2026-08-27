"""Minimal Reflexion-style repair loop for a single VerilogEval problem.

Not one of the three published step-type baselines (sampling / revision / reasoning) --
this is a first exploratory "reflection-aware" repair loop, run and logged separately so it
can never alter their published results.

Loop, per problem:
  1. Generate an initial RTL candidate.
  2. Compile with iverilog.
  3. If it compiles, simulate with vvp.
  4. If it passes, stop successfully.
  5. If it fails, a SEPARATE Qwen call diagnoses the failure only (structured JSON, no code).
  6. A SECOND Qwen call repairs the RTL, given: original spec, exact module interface
     (parsed from the problem's own _prompt.txt, never from the candidate's own code or
     from _ref.sv), the latest RTL, the latest raw verifier output, and the latest reflection.
  7. Verify the repaired candidate and repeat, up to --max-trials evaluated candidates (5).

Every evaluated candidate is preserved as trial_001.v, trial_002.v, ... under
results/reflexion/<run_id>/candidates/ -- never under problems/, so parallel runs can't
collide and the shared benchmark directory never gets polluted. One JSON record per
evaluated candidate is appended (as it happens, so a crash mid-run still leaves a usable
partial log) to results/reflexion/<run_id>/trajectory.jsonl.

Run (model + iverilog must be set up):
  cd ~/Documents/URECA/verifiable-stopping/verilog_eval_demo
  python3 run_reflexion_loop.py Prob030_popcount255
"""
import argparse
import json
import pathlib
import re
import time
import uuid
from typing import Optional

from verilog_pipeline import (
    MODEL,
    ask_model,
    compile_and_simulate,
    extract_interface,
    extract_verilog,
)

HERE = pathlib.Path(__file__).resolve().parent
PROB_DIR = HERE / "problems"
RESULTS = HERE.parent / "results" / "reflexion"

MAX_TRIALS = 5
TEMPERATURE = 0.0
SEED = 0

GENERATE_INSTRUCTION = "\n\nReply with ONLY the SystemVerilog code for module TopModule."

REFLECT_TEMPLATE = """You are diagnosing why a Verilog implementation failed verification. Do NOT write any code -- only diagnosis.

Original specification:
{spec}

{interface}

Candidate RTL that failed:
```systemverilog
{code}
```

Verifier output:
{verifier_output}

Respond with ONLY a single JSON object (no markdown fences, no prose, no extra keys) with exactly these keys:
{{"failure_category": one of "syntax", "semantic", "interface", "timing", "incomplete", "other",
 "observed_problem": what the verifier output shows went wrong,
 "root_cause": your best hypothesis for the underlying bug in the RTL,
 "recommended_change": a concrete instruction for how to fix it,
 "confidence": a float between 0.0 and 1.0}}
"""

REPAIR_TEMPLATE = """You are repairing a Verilog module that failed verification.

Original specification:
{spec}

{interface}

Current RTL (has a bug):
```systemverilog
{code}
```

Verifier output:
{verifier_output}

Diagnosis of the failure:
{reflection}

Fix the bug(s) described above. Keep the exact module name and port list from the specification unchanged.
Reply with ONLY the corrected SystemVerilog code for module TopModule.
"""

REQUIRED_REFLECTION_KEYS = (
    "failure_category", "observed_problem", "root_cause", "recommended_change", "confidence",
)


def _relative_path(path: pathlib.Path) -> str:
    """Path relative to the repo root when possible (e.g. for candidates_dir under
    results/reflexion/), falling back to the absolute path otherwise (e.g. in tests, where
    candidates_dir is a tempdir outside the repo)."""
    try:
        return str(path.relative_to(HERE.parent))
    except ValueError:
        return str(path)


def verifier_output_text(verify_result: dict) -> str:
    if not verify_result["compile_ok"]:
        return f"COMPILE ERROR:\n{verify_result['compile_output']}"
    if verify_result["sim_timed_out"]:
        return "SIMULATION TIMEOUT"
    if verify_result["sim_output"] is None:
        return "(no simulator output)"
    return f"SIMULATION OUTPUT:\n{verify_result['sim_output'].strip()[:2000]}"


def build_reflect_prompt(spec: str, interface: str, code: str, verifier_output: str) -> str:
    return REFLECT_TEMPLATE.format(spec=spec, interface=interface, code=code, verifier_output=verifier_output)


def build_repair_prompt(spec: str, interface: str, code: str, verifier_output: str, reflection: dict) -> str:
    return REPAIR_TEMPLATE.format(
        spec=spec, interface=interface, code=code, verifier_output=verifier_output,
        reflection=json.dumps(reflection, indent=2),
    )


def parse_reflection(text: str) -> tuple[dict, bool, Optional[str]]:
    """Best-effort parse of the model's structured JSON reflection.

    Returns (reflection_dict, parse_ok, raw_text_if_parse_failed). reflection_dict always
    has exactly REQUIRED_REFLECTION_KEYS (None for anything missing/unparsed). raw text is
    kept only when parsing fails, so how often the model emits well-formed JSON is itself
    measurable from the logs (reflection_parse_ok) without losing the failed attempts.
    """
    stripped = (text or "").strip()
    obj = None
    if stripped:
        candidate = stripped
        fence = re.search(r"```(?:json)?\s*(.*?)```", stripped, re.DOTALL | re.IGNORECASE)
        if fence:
            candidate = fence.group(1).strip()
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            brace = re.search(r"\{.*\}", candidate, re.DOTALL)
            if brace:
                try:
                    obj = json.loads(brace.group(0))
                except json.JSONDecodeError:
                    obj = None
    if isinstance(obj, dict) and all(k in obj for k in REQUIRED_REFLECTION_KEYS):
        return {k: obj[k] for k in REQUIRED_REFLECTION_KEYS}, True, None
    partial = {k: (obj.get(k) if isinstance(obj, dict) else None) for k in REQUIRED_REFLECTION_KEYS}
    return partial, False, (stripped if stripped else "(empty response)")


def run_problem(
    problem_id: str,
    run_id: str,
    seed: int,
    max_trials: int,
    temperature: float,
    base_prompt: str,
    test_path: pathlib.Path,
    ref_path: pathlib.Path,
    candidates_dir: pathlib.Path,
    trajectory_path: pathlib.Path,
) -> list[dict]:
    interface = extract_interface(base_prompt) or "(interface not machine-extracted -- see specification above)"

    prompt = base_prompt + GENERATE_INSTRUCTION
    call_type = "initial_generation"
    records = []

    with trajectory_path.open("a") as log_f:
        for trial_number in range(1, max_trials + 1):
            gen_text, gen_telemetry = ask_model(prompt, temperature, seed=seed, call_type=call_type)
            code = extract_verilog(gen_text)

            cand_path = candidates_dir / f"trial_{trial_number:03d}.v"
            cand_path.write_text(code + "\n")
            sim_path = candidates_dir / f"trial_{trial_number:03d}_sim"

            verify_result = compile_and_simulate(cand_path, test_path, ref_path, sim_path)

            record = {
                "problem_id": problem_id,
                "run_id": run_id,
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
                "generation_call": gen_telemetry,
                "reflection_call": None,
                "model": MODEL,
                "decoding": {"temperature": temperature, "seed": seed},
                "termination_reason": None,
            }

            if verify_result["passed"]:
                record["termination_reason"] = "passed"
                records.append(record)
                log_f.write(json.dumps(record) + "\n")
                log_f.flush()
                break

            verifier_output = verifier_output_text(verify_result)

            reflect_prompt = build_reflect_prompt(base_prompt, interface, code, verifier_output)
            reflect_text, reflect_telemetry = ask_model(reflect_prompt, temperature, seed=seed, call_type="reflect")
            reflection, parse_ok, raw = parse_reflection(reflect_text)
            record["reflection"] = reflection
            record["reflection_parse_ok"] = parse_ok
            record["reflection_raw"] = raw
            record["reflection_call"] = reflect_telemetry

            if trial_number == max_trials:
                record["termination_reason"] = "max_trials_exhausted"
                records.append(record)
                log_f.write(json.dumps(record) + "\n")
                log_f.flush()
                break

            records.append(record)
            log_f.write(json.dumps(record) + "\n")
            log_f.flush()

            prompt = build_repair_prompt(base_prompt, interface, code, verifier_output, reflection)
            call_type = "repair"

    return records


def parse_args():
    p = argparse.ArgumentParser(description="Minimal Reflexion-style repair loop for one VerilogEval problem.")
    p.add_argument("problem_id", help="e.g. Prob030_popcount255")
    p.add_argument("--max-trials", type=int, default=MAX_TRIALS)
    p.add_argument("--temperature", type=float, default=TEMPERATURE)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--run-id", default=None)
    return p.parse_args()


def main():
    args = parse_args()
    prompt_path = PROB_DIR / f"{args.problem_id}_prompt.txt"
    if not prompt_path.exists():
        raise SystemExit(f"unknown problem: {args.problem_id} (no {prompt_path})")

    run_id = args.run_id or f"{args.problem_id}_{time.strftime('%Y%m%dT%H%M%S')}_{uuid.uuid4().hex[:6]}"
    run_dir = RESULTS / run_id
    candidates_dir = run_dir / "candidates"
    candidates_dir.mkdir(parents=True, exist_ok=True)
    trajectory_path = run_dir / "trajectory.jsonl"

    print(f"Reflexion loop: {args.problem_id} | run_id={run_id} | up to {args.max_trials} trials "
          f"@ temp {args.temperature} seed {args.seed} | {MODEL}\n")

    base_prompt = prompt_path.read_text()
    test_path = PROB_DIR / f"{args.problem_id}_test.sv"
    ref_path = PROB_DIR / f"{args.problem_id}_ref.sv"

    records = run_problem(
        problem_id=args.problem_id, run_id=run_id, seed=args.seed,
        max_trials=args.max_trials, temperature=args.temperature,
        base_prompt=base_prompt, test_path=test_path, ref_path=ref_path,
        candidates_dir=candidates_dir, trajectory_path=trajectory_path,
    )

    bar = "".join("P" if r["pass"] else "." for r in records)
    final = records[-1]
    print(f"  [{bar}]  {len(records)} trial(s)  termination={final['termination_reason']}")
    print(f"\nsaved {trajectory_path}")


if __name__ == "__main__":
    main()
