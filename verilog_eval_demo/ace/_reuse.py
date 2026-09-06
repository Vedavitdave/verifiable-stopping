"""Single point of reuse for the existing, tested components.

Everything the ACE layer needs from the legacy pipeline is imported HERE and
nowhere else, so the reuse contract is inspectable in one file and no module
quietly reimplements a tested helper.

`run_escalation_loop` is imported for its pure helpers only (normalisation,
hashing, verifier-output bounding, prompt builders). Importing it does not run
it: its entry point is guarded by `if __name__ == "__main__"`.
"""
from __future__ import annotations

import pathlib
import sys

_DEMO_DIR = pathlib.Path(__file__).resolve().parent.parent
if str(_DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(_DEMO_DIR))

# --- generation / verification -------------------------------------------------
from verilog_pipeline import (            # noqa: E402
    MODEL,
    ask_model,
    compile_and_simulate,
    extract_interface,
    extract_verilog,
)

# --- reflection ----------------------------------------------------------------
from run_reflexion_loop import (          # noqa: E402
    GENERATE_INSTRUCTION,
    REQUIRED_REFLECTION_KEYS,
    build_reflect_prompt,
    build_repair_prompt,
    parse_reflection,
    verifier_output_text,
)

# --- normalisation / hashing / bounding (frozen legacy ladder) -----------------
from run_escalation_loop import (         # noqa: E402
    ACTION_L2,
    ACTION_RESET,
    ACTION_RESET_RETRY,
    L1_MAX_RETRIES,
    L1_RETRY_TEMPERATURE_STEP,
    L1_TEMPERATURE_BUMP,
    L1_TEMPERATURE_CAP,
    L2_CODE_TEMPLATE,
    L2_REASONING_TEMPLATE,
    L2_TEMPERATURE_BUMP,
    L2_TEMPERATURE_CAP,
    VERIFIER_OUTPUT_CHAR_CAP,
    VERIFIER_OUTPUT_LINE_CAP,
    _bounded_verifier_output,
    _merge_generation_telemetry,
    candidate_hash,
    candidate_hash_norm,
    normalize_code,
)

# --- structured failure features (same parser the corpus was analysed with) ----
from extract_features import extract as extract_features  # noqa: E402

__all__ = [
    "MODEL", "ask_model", "compile_and_simulate", "extract_interface", "extract_verilog",
    "GENERATE_INSTRUCTION", "REQUIRED_REFLECTION_KEYS", "build_reflect_prompt",
    "build_repair_prompt", "parse_reflection", "verifier_output_text",
    "VERIFIER_OUTPUT_CHAR_CAP", "VERIFIER_OUTPUT_LINE_CAP", "_bounded_verifier_output",
    "candidate_hash", "candidate_hash_norm", "normalize_code", "extract_features",
    "ACTION_L2", "ACTION_RESET", "ACTION_RESET_RETRY",
    "L1_MAX_RETRIES", "L1_RETRY_TEMPERATURE_STEP", "L1_TEMPERATURE_BUMP",
    "L1_TEMPERATURE_CAP", "L2_CODE_TEMPLATE", "L2_REASONING_TEMPLATE",
    "L2_TEMPERATURE_BUMP", "L2_TEMPERATURE_CAP", "_merge_generation_telemetry",
]
