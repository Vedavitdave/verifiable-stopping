"""Shared helpers for the Reflexion loop: Ollama calls (with real telemetry), RTL
extraction, interface extraction from the problem spec, and iverilog compile+simulate.

Used by run_reflexion_loop.py only. The three published baseline runners
(run_sampling_baseline.py, run_revision_baseline.py, run_reasoning_baseline.py) keep their
own inline copies of ask_model/extract_verilog/verify and are intentionally NOT changed to
import this module -- their published results must stay byte-identical.

compile_and_simulate() never writes into problems/: callers supply explicit candidate/sim
paths (the reflexion loop points them at its own per-run directory under results/reflexion/),
so concurrent runs can't collide and the shared problems/ benchmark directory never gets
polluted with scratch files. test_path/ref_path are only ever read here.
"""
import json
import re
import subprocess
import time
import os
import urllib.request
from pathlib import Path
from typing import Optional

# Model and endpoint are env-overridable so the same code runs on the laptop, on an
# NSCC compute node, or against any other OpenAI-shaped Ollama host, without editing
# the source. Defaults are exactly the historical values, so unset env == old behaviour.
MODEL = os.environ.get("URECA_MODEL", "qwen2.5-coder:7b")
IVERILOG = ["iverilog", "-Wall", "-Winfloop", "-Wno-timescale", "-g2012", "-s", "tb"]
OLLAMA_URL = os.environ.get("URECA_OLLAMA_URL", "http://localhost:11434/api/generate")

# Generation length cap for every normal model call (generation and reflection alike).
# See docs/prob089_diagnosis.md and decision D-37/D-43: with no num_predict set,
# generation is bounded only by the model's context window, and Prob089 hit a
# reproducible runaway completion (~36,700 tokens) that ran out the 300s client
# timeout below instead of the model choosing to stop. Across every call that ever
# succeeded in the calibration + repeatability sweeps (926 + more), the largest
# completion observed was 1,349 output tokens; 2048 sits 52% above that, so no call
# that would have succeeded is altered, while a runaway is now truncated in seconds
# rather than minutes. This is a stop-length cap, not a quality change: at fixed
# temperature and seed, the emitted tokens up to the cap are identical to what an
# uncapped call would have emitted -- capped generation either matches the eventual
# real output (if it was going to stop before 2048 anyway) or truncates a runaway
# into a compile failure, which the repair ladder already treats as first-class.
MAX_OUTPUT_TOKENS = 2048


def ask_model(
    prompt: str,
    temperature: float,
    *,
    model: str = MODEL,
    seed: Optional[int] = None,
    call_type: str = "generate",
    num_predict: Optional[int] = MAX_OUTPUT_TOKENS,
) -> tuple[str, dict]:
    """Call Ollama's /api/generate. Returns (response_text, telemetry).

    `num_predict` caps generation length (default MAX_OUTPUT_TOKENS, applied to
    every caller -- ACE harness, Reflexion loop and legacy escalation loop alike,
    since all three share this one function). Pass None only to disable the cap
    for a diagnostic/one-off call outside the normal loop; no caller in this repo
    does that.

    telemetry carries the real values Ollama reports -- never estimated:
      call_type, input_tokens (prompt_eval_count), output_tokens (eval_count),
      total_duration_ns, eval_duration_ns, wall_latency_s measured locally around
      the request, and done_reason (why generation stopped -- "stop" for a normal
      end-of-sequence, "length" if the num_predict cap was hit).
    """
    options = {"temperature": temperature}
    if seed is not None:
        options["seed"] = seed
    if num_predict is not None:
        options["num_predict"] = num_predict
    payload = json.dumps({
        "model": model, "prompt": prompt, "stream": False, "options": options,
    }).encode()
    req = urllib.request.Request(
        OLLAMA_URL, data=payload, headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=300) as r:
        data = json.loads(r.read())
    wall = time.perf_counter() - t0
    telemetry = {
        "call_type": call_type,
        "input_tokens": data.get("prompt_eval_count"),
        "output_tokens": data.get("eval_count"),
        "total_duration_ns": data.get("total_duration"),
        "eval_duration_ns": data.get("eval_duration"),
        "wall_latency_s": round(wall, 4),
        "done_reason": data.get("done_reason"),
    }
    return data.get("response", ""), telemetry


def extract_verilog(text: str) -> str:
    """Same logic as the baseline runners' extract_verilog (kept in sync by hand; this
    module is not imported by them, so their published behaviour never depends on it)."""
    fence = re.search(r"```(?:systemverilog|verilog)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    code = fence.group(1) if fence else text
    top = re.search(r"(module\s+TopModule\b.*endmodule)", code, re.DOTALL)
    if top:
        return top.group(1).strip()
    anym = re.search(r"(module\b.*endmodule)", code, re.DOTALL)
    return (anym.group(1) if anym else code).strip()


_INTERFACE_LINE_RE = re.compile(r"^[ \t]*-[ \t]*(?:input|output)\b.*$", re.MULTILINE)
_MODULE_NAME_RE = re.compile(r"module named\s+(\w+)", re.IGNORECASE)


def extract_interface(prompt_text: str) -> Optional[str]:
    """Pull the authoritative port list out of the problem's own _prompt.txt -- the spec
    already shown to the model, e.g. ' - input  in  (32 bits)'.

    Deliberately reads the spec, never the candidate's own code: a candidate with a wrong
    port list must not be able to feed that error back to itself as the "exact interface"
    and reinforce the bug. Returns None if the prompt doesn't contain the expected
    bullet-list format (callers should fall back to just showing the full spec).
    """
    lines = _INTERFACE_LINE_RE.findall(prompt_text)
    if not lines:
        return None
    name_m = _MODULE_NAME_RE.search(prompt_text)
    module_name = name_m.group(1) if name_m else "TopModule"
    body = "\n".join(line.strip() for line in lines)
    return f"module {module_name} -- required ports (from the specification; do not change):\n{body}"


def compile_and_simulate(cand_path: Path, test_path: Path, ref_path: Path, sim_path: Path, timeout: int = 40) -> dict:
    """Compile candidate+testbench+reference with iverilog and run vvp.

    Never writes into problems/ itself: cand_path/sim_path are caller-supplied; test_path
    and ref_path are only ever read. PASS iff the simulator output parses to 0 mismatches
    and no compile error/timeout occurred.
    """
    t0 = time.perf_counter()
    build = subprocess.run(
        IVERILOG + ["-o", str(sim_path), str(cand_path), str(test_path), str(ref_path)],
        capture_output=True, text=True,
    )
    compile_latency = time.perf_counter() - t0
    if build.returncode != 0:
        return {
            "compile_ok": False,
            "compile_output": build.stderr.strip() or "(no compiler message)",
            "compile_latency_s": round(compile_latency, 4),
            "sim_ran": False,
            "sim_timed_out": False,
            "sim_output": None,
            "sim_latency_s": None,
            "passed": False,
            "mismatches": None,
            "mismatch_total": None,
        }

    t1 = time.perf_counter()
    sim_output = None
    timed_out = False
    try:
        sim_output = subprocess.run(
            ["vvp", str(sim_path)], capture_output=True, text=True, timeout=timeout,
        ).stdout
    except subprocess.TimeoutExpired:
        timed_out = True
    sim_latency = time.perf_counter() - t1

    mismatches = mismatch_total = None
    passed = False
    if sim_output is not None:
        m = re.search(r"Mismatches:\s*(\d+)\s+in\s+(\d+)", sim_output)
        if m:
            mismatches = int(m.group(1))
            mismatch_total = int(m.group(2))
            passed = mismatches == 0 and "TIMEOUT" not in sim_output

    return {
        "compile_ok": True,
        "compile_output": build.stderr.strip(),
        "compile_latency_s": round(compile_latency, 4),
        "sim_ran": sim_output is not None,
        "sim_timed_out": timed_out,
        "sim_output": sim_output,
        "sim_latency_s": round(sim_latency, 4),
        "passed": passed,
        "mismatches": mismatches,
        "mismatch_total": mismatch_total,
    }
