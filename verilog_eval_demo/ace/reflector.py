"""The Reflector -- ACE-RTL's FocusedDebugger role.

A SEPARATE model call from code generation. It receives the specification, the
current candidate and the verifier evidence, and returns a structured diagnosis:

    failure_category · observed_problem · root_cause · recommended_change · confidence

It must not produce replacement RTL. The prompt says so; `contained_code` records
whether the model complied, so a silent contract violation shows up in the log
instead of leaking generated RTL into the diagnosis path.

Both prompt construction and parsing are imported from the tested Reflexion loop --
structured output there was reliable across 474 calls with 0 malformed responses.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from ._reuse import ask_model, build_reflect_prompt, parse_reflection

_CODE_RE = re.compile(r"\bmodule\b\s+\w+|\bendmodule\b|```", re.IGNORECASE)


@dataclass
class ReflectionResult:
    reflection: Optional[dict]
    parse_ok: bool
    raw: str
    error: Optional[str] = None
    contained_code: bool = False
    call: Optional[dict] = None
    prompt_chars: int = 0
    fields_supplied: list[str] = field(default_factory=list)

    def to_log(self) -> dict[str, Any]:
        return {
            "reflection": self.reflection,
            "reflection_parse_ok": self.parse_ok,
            "reflection_raw": self.raw,
            "reflection_error": self.error,
            "reflection_contained_code": self.contained_code,
            "reflection_call": self.call,
            "reflection_prompt_chars": self.prompt_chars,
            "reflection_fields_supplied": self.fields_supplied,
        }


def reflect(ctx, *, seed: int, temperature: float = 0.0) -> ReflectionResult:
    """Diagnose the current failure. Never raises on malformed model output."""
    supplied = ["specification", "required_interface", "latest_candidate",
                "bounded_verifier_output"]
    prompt = build_reflect_prompt(
        ctx.spec, ctx.interface, ctx.latest_candidate or "",
        ctx.latest_bounded_verifier_output or "",
    )
    try:
        raw, telem = ask_model(prompt, temperature, seed=seed, call_type="reflect")
    except Exception as exc:                     # a tool/backend failure must not kill a batch
        return ReflectionResult(None, False, "", error=f"model_call_failed: {exc}",
                                prompt_chars=len(prompt), fields_supplied=supplied)

    try:
        reflection, ok, err = parse_reflection(raw)
    except Exception as exc:
        return ReflectionResult(None, False, raw, error=f"parse_raised: {exc}", call=telem,
                                prompt_chars=len(prompt), fields_supplied=supplied)

    return ReflectionResult(
        reflection=reflection if ok else None,
        parse_ok=ok, raw=raw, error=err, call=telem,
        contained_code=bool(_CODE_RE.search(raw or "")),
        prompt_chars=len(prompt), fields_supplied=supplied,
    )
