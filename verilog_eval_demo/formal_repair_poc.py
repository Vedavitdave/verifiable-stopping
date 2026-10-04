"""Four-mutant formal-repair trajectory proof of concept (harness only; dry run by default).

    known mutant -> repair attempt -> compile -> formal verifier
                 -> counterexample feedback -> next attempt, or a terminal outcome

WHAT THIS IS AND IS NOT
-----------------------
A feasibility harness for the four accepted D-50 mutants. It makes NO claim about
repair difficulty, stopping, or any learned model. The loop below uses one FIXED,
TEMPORARY policy -- revise the latest candidate, at most 3 repair attempts, stop on
EQUIVALENT -- which is a trajectory-collection cap, NOT our learned stopping
policy and NOT a research baseline. Judging is the D-49 verifier
(formal_equivalence.check_equivalence): combinational, 2-valued. Plan:
docs/formal_repair_poc_plan.md.

ISOLATION
---------
The golden RTL is passed ONLY to check_equivalence(). A prompt is built from
four things -- the module name, a fixed interface contract derived from the
starting mutant's elaboration, the latest candidate RTL, and bounded verifier feedback.
The contract contains only ports and parameters, not behaviour. Prompts cannot carry the
golden source, the mutation ID/category/description/rationale, or the original
edit. Every prompt is additionally checked against those strings before any
model call, and candidate paths are scrubbed out of compiler messages (paths
contain the mutation ID).

LIVE CALLS
----------
Without --live nothing is generated: the CLI validates the mutation records,
re-verifies each starting mutant, builds and isolation-checks the first prompt,
and writes those prompts under the gitignored external_sources/formal_repair_poc/dryrun/.
No trajectory record is written in a dry run, and no run ID is needed.

--live requires --run-id. Each live run gets its own immutable directories,
created exclusively (the run refuses to start if either already exists):
    results/formal_repair_poc/<run-id>/config.json          written before any model call
    results/formal_repair_poc/<run-id>/trajectories.jsonl   every record carries run_id
    external_sources/formal_repair_poc/<run-id>/...         prompts, responses, RTL, logs
A live run also requires a clean TRACKED worktree (git status --untracked-files=no):
any modified, staged or deleted tracked file refuses the run, so the recorded Git HEAD
reproduces the code that ran. Untracked files (e.g. the ledger-inspection .ndjson) are
ignored.
The model is called only through the existing verilog_pipeline.ask_model (Ollama).
The seed does NOT include the run ID, so a deliberately repeated run reuses the
same seeds and isolates model/server variation.

    python3 verilog_eval_demo/formal_repair_poc.py                          # dry run
    python3 verilog_eval_demo/formal_repair_poc.py --live --run-id <fresh-id>  # NSCC only
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import formal_equivalence as FE                            # noqa: E402
from ace._reuse import (                                   # noqa: E402
    MODEL as DEFAULT_MODEL,
    VERIFIER_OUTPUT_CHAR_CAP,
    VERIFIER_OUTPUT_LINE_CAP,
    candidate_hash,
    candidate_hash_norm,
    extract_verilog,
)
from verilog_pipeline import MAX_OUTPUT_TOKENS, OLLAMA_URL  # noqa: E402

ROOT = HERE.parent
MUTATION_RECORDS = ROOT / "results" / "mutation_poc" / "records.jsonl"
WORK = ROOT / "external_sources" / "formal_repair_poc"   # gitignored
RESULTS_DIR = ROOT / "results" / "formal_repair_poc"     # one immutable subdir per live run
TRAJECTORY_FILE = "trajectories.jsonl"
CONFIG_FILE = "config.json"
DRYRUN_DIR = "dryrun"                                    # under WORK; reserved as a run ID
RUN_ID_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}")
RESERVED_RUN_IDS = frozenset({".", "..", DRYRUN_DIR})

SCHEMA = "formal_repair_poc/v2"
PROMPT_VERSION = "fixed-starting-interface/v2"
POLICY_VERSION = "bounded-interface-retry/v1"
SEED_NAMESPACE = "formal-repair-poc/v1"
SEED_FORMULA = ("int(sha256('formal-repair-poc/v1 | <mutation ID> | <model name> | <trial ID> "
                "| <attempt>').hexdigest()[:8], 16) & 0x7FFFFFFF  (run ID deliberately excluded)")

# ---- the fixed, temporary trajectory-collection policy (NOT a stopping policy) ----
ACTION_INITIAL = "initial_verify"      # attempt 0: verify the starting mutant, no model call
ACTION_REVISE = "revise_latest"        # the only repair action
MAX_REPAIR_ATTEMPTS = 3
DEFAULT_TEMPERATURE = 0.0              # the existing loops' base (run_reflexion_loop.TEMPERATURE)
COMPILE_TIMEOUT_S = 60

SOLVED = "SOLVED"
REPAIR_BUDGET_EXHAUSTED = "REPAIR_BUDGET_EXHAUSTED"
MODEL_OUTPUT_INVALID = "MODEL_OUTPUT_INVALID"
VERIFIER_UNKNOWN = "VERIFIER_UNKNOWN"
TERMINAL_REASONS = (SOLVED, REPAIR_BUDGET_EXHAUSTED, MODEL_OUTPUT_INVALID, VERIFIER_UNKNOWN)
# D-64: only interface mismatches are retryable, within the SAME total attempt cap.
# Parameter mismatches and other UNKNOWNs retain their previous terminal behaviour.
RETRYABLE_INTERFACE_REASON = "interface_mismatch"

# Trajectory schema (formal_repair_poc/v2). One "attempt" record per attempt
# (attempt 0 = the starting mutant), then one "terminal" record per trial.
ATTEMPT_FIELDS = frozenset({
    "schema", "record_type", "run_id", "mutation_id", "mutation_key", "module", "top",
    "golden_sha256", "start_mutant_sha256", "trial_id", "attempt", "action", "seed",
    "model", "prompt_sha256", "prompt_chars", "response_sha256", "candidate",
    "compile", "formal", "telemetry", "artifact_dir", "timestamp", "interface_contract_sha256",
})
TERMINAL_FIELDS = frozenset({
    "schema", "record_type", "run_id", "mutation_id", "mutation_key", "module", "golden_sha256",
    "start_mutant_sha256", "trial_id", "model", "terminal_reason", "total_attempts",
    "solved_at_attempt", "total_input_tokens", "total_output_tokens", "timestamp",
    "interface_contract_sha256",
})


class IsolationError(RuntimeError):
    """A prompt would have carried golden RTL or mutation metadata. Never sent."""


def validate_run_id(run_id) -> str:
    """Letters, digits, `_`, `-`, `.` only (1-64 chars); not `.`, `..` or `dryrun`."""
    if not isinstance(run_id, str) or not RUN_ID_RE.fullmatch(run_id) \
            or run_id in RESERVED_RUN_IDS:
        raise ValueError(f"invalid run ID {run_id!r}: use 1-64 of [A-Za-z0-9_.-], "
                         f"not {sorted(RESERVED_RUN_IDS)}")
    return run_id


# ---------------------------------------------------------------- mutation records

@dataclass(frozen=True)
class MutantStart:
    mutation_id: str
    mutation_key: str
    module: str
    top: str
    params: dict
    golden_path: pathlib.Path
    golden_sha256: str
    mutant_path: pathlib.Path
    mutant_sha256: str
    secrets: tuple          # golden RTL + mutation metadata: never in ANY prompt
    original_code: tuple    # the edits' original strings: never in the attempt-1 prompt


def validate_mutation_record(rec: dict) -> None:
    """An accepted D-50 record with a replay-confirmed counterexample; raises ValueError."""
    for k in ("mutation_id", "mutation_key", "module", "top", "params", "golden",
              "candidate", "verifier", "decision"):
        if k not in rec:
            raise ValueError(f"mutation record missing {k!r}")
    mid = rec["mutation_id"]
    if rec["decision"] != "ACCEPTED":
        raise ValueError(f"{mid}: decision is {rec['decision']}, not ACCEPTED")
    g, v = rec["golden"], rec["verifier"] or {}
    if not g.get("sha256_pinned") or g.get("sha256_pinned") != g.get("sha256_observed"):
        raise ValueError(f"{mid}: golden hash not pinned/observed consistently")
    if v.get("result") != FE.COUNTEREXAMPLE:
        raise ValueError(f"{mid}: verifier result is {v.get('result')}, not COUNTEREXAMPLE")
    if v.get("replay_confirmed") is not True or not (v.get("replay") or {}).get("confirmed"):
        raise ValueError(f"{mid}: counterexample replay not confirmed")
    if not re.fullmatch(r"[0-9a-f]{64}", (rec["candidate"] or {}).get("sha256") or ""):
        raise ValueError(f"{mid}: no mutant SHA-256")
    if rec["candidate"]["sha256"] == g["sha256_pinned"]:
        raise ValueError(f"{mid}: mutant is identical to the golden source")


def load_accepted_mutations(path: pathlib.Path = MUTATION_RECORDS,
                            root: pathlib.Path = ROOT) -> list[MutantStart]:
    """Accepted records only (rejected ones are skipped); each fully validated, and the
    golden + mutant files present with exactly the recorded bytes."""
    starts = []
    for line in pathlib.Path(path).read_text().splitlines():
        rec = json.loads(line)
        if rec.get("decision") != "ACCEPTED":
            continue
        validate_mutation_record(rec)
        gpath = root / rec["golden"]["path"]
        mpath = root / rec["candidate"]["path"]
        for p, want, what in ((gpath, rec["golden"]["sha256_pinned"], "golden"),
                              (mpath, rec["candidate"]["sha256"], "mutant")):
            if not p.is_file():
                raise FileNotFoundError(f"{rec['mutation_id']}: {what} RTL {p} not found")
            if FE.sha256(p) != want:
                raise ValueError(f"{rec['mutation_id']}: {what} RTL bytes differ from the record")
        secrets = [rec["mutation_id"], rec["mutation_key"], rec.get("category"),
                   rec.get("description"), rec.get("rationale"), rec["golden"]["sha256_pinned"],
                   str(gpath), rec["golden"]["path"], gpath.read_text()]
        starts.append(MutantStart(
            mutation_id=rec["mutation_id"], mutation_key=rec["mutation_key"],
            module=rec["module"], top=rec["top"], params=rec["params"],
            golden_path=gpath, golden_sha256=rec["golden"]["sha256_pinned"],
            mutant_path=mpath, mutant_sha256=rec["candidate"]["sha256"],
            secrets=tuple(s for s in secrets if s),
            original_code=tuple(e["old"] for e in rec.get("edits", []) if e.get("old"))))
    return starts


# ---------------------------------------------------------------- seeds, prompt, feedback

def derive_seed(mutation_id: str, model: str, trial_id: int, attempt: int) -> int:
    """SHA-256 of 'formal-repair-poc/v1 | mutation ID | model | trial ID | attempt', as a
    31-bit non-negative int (a safe Ollama seed)."""
    key = f"{SEED_NAMESPACE} | {mutation_id} | {model} | {trial_id} | {attempt}"
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) & 0x7FFFFFFF


def bound_feedback(text: str) -> str:
    """Same caps as the existing loops (VERIFIER_OUTPUT_LINE_CAP / _CHAR_CAP)."""
    lines = text.splitlines()
    if len(lines) > VERIFIER_OUTPUT_LINE_CAP:
        text = "\n".join(lines[:VERIFIER_OUTPUT_LINE_CAP]) + "\n...[truncated]"
    if len(text) > VERIFIER_OUTPUT_CHAR_CAP:
        text = text[:VERIFIER_OUTPUT_CHAR_CAP] + " ...[truncated]"
    return text


def format_feedback(compile_result: dict, formal: dict | None, *,
                    interface_contract: dict | None = None) -> str:
    """Verifier feedback for the prompt: compile outcome, then the formal outcome with
    the counterexample if there is one. Contains no file paths and no golden RTL.

    D-66: an interface mismatch is described by comparing the candidate's ports with the
    fixed starting-module contract. The verifier's own error string quotes the REFERENCE's
    port metadata, so it is never placed in a prompt."""
    if not compile_result["passed"]:
        return bound_feedback("Compile: FAILED (iverilog)\n" + (compile_result["stderr"] or ""))
    out = ["Compile: OK"]
    if formal and formal["result"] == FE.COUNTEREXAMPLE and formal.get("counterexample"):
        cx = formal["counterexample"]
        out.append("Formal equivalence check: NOT EQUIVALENT to the reference design.")
        out.append("Counterexample input:")
        out += [f"  {k} = {v}" for k, v in sorted(cx["inputs"].items())]
        out.append("Outputs on that input:")
        for port in sorted(cx["yosys_gold_outputs"]):
            out.append(f"  {port}: expected {cx['yosys_gold_outputs'][port]}, "
                       f"your design gives {cx['yosys_gate_outputs'].get(port)}")
    elif formal and formal["reason"] == RETRYABLE_INTERFACE_REASON:
        out.append("Interface check: FAILED (interface_mismatch).")
        diff = (describe_interface_violation(interface_contract, formal.get("candidate_interface"))
                if interface_contract else [])
        if diff:
            out.append("Differences from the fixed interface:")
            out += diff
        out += ["Restore the fixed starting-module interface shown in the prompt, including",
                "the exact bit indices. Do not adopt the changed current candidate's interface.",
                "The equivalence proof was not run; functional correctness is still unknown."]
    return bound_feedback("\n".join(out))


def make_interface_contract(initial_formal: dict) -> dict:
    """Freeze ONLY the confirmed starting mutant's port/parameter metadata.

    Never use reference metadata or re-derive this from a model-generated candidate.
    A missing contract refuses the trial rather than silently weakening the prompt.
    """
    if (initial_formal.get("result") != FE.COUNTEREXAMPLE
            or initial_formal.get("replay_confirmed") is not True):
        raise ValueError("interface contract requires a confirmed starting counterexample")
    ports = initial_formal.get("candidate_interface")
    params = initial_formal.get("candidate_parameters")
    if not isinstance(ports, dict) or not ports or not isinstance(params, dict):
        raise ValueError("starting mutant has no port/parameter contract metadata")
    for name, port in ports.items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", name):
            raise ValueError(f"unsupported port identifier in fixed contract: {name!r}")
        if (not isinstance(port, dict)
                or set(port) != {"direction", "width", "offset", "upto", "signed"}
                or port["direction"] not in {"input", "output", "inout"}
                or not isinstance(port["width"], int) or port["width"] < 1
                or not isinstance(port["offset"], int)
                or port["upto"] not in (0, 1) or port["signed"] not in (0, 1)):
            raise ValueError(f"invalid fixed interface metadata for {name!r}")
    # Copy and canonicalise: later verdicts cannot mutate the starting contract.
    return json.loads(json.dumps({"source": "starting_mutant_elaboration",
                                  "parameters": params, "ports": ports}, sort_keys=True))


def _port_text(port: dict) -> str:
    """One port's direction, width and exact bit indices as prose, e.g.
    'input, 4 bits, bit indices [4:1]'. Deliberately NOT a Verilog declaration (D-66)."""
    low, high = port["offset"], port["offset"] + port["width"] - 1
    left, right = (low, high) if port["upto"] else (high, low)
    text = port["direction"] + (" signed" if port["signed"] else "")
    if port["width"] == 1 and low == 0:
        return text + ", 1 bit"
    bits = "1 bit" if port["width"] == 1 else f"{port['width']} bits"
    return f"{text}, {bits}, bit indices [{left}:{right}]"


def describe_interface_contract(contract: dict) -> str:
    """The fixed ports as a prose list at the audited parameter configuration.

    D-65 found that rendering these as `output [3:0] bin;` lines inside a verilog code
    block read like the module's complete declaration list: a live response reproduced
    that shape and dropped a needed `reg` line. So this is prose, and it says what it is not."""
    lines = ["Parameters: " + json.dumps(contract["parameters"], sort_keys=True),
             "Ports at that parameter configuration:"]
    lines += [f"- {name}: {_port_text(port)}" for name, port in sorted(contract["ports"].items())]
    lines += ["This list fixes the ports only. It is not the module's declaration list: keep every",
              "other declaration the module needs, such as `reg` or `wire` lines for ports assigned",
              "in `always` blocks. A range written with a parameter is fine when it evaluates to the",
              "bit indices above."]
    return "\n".join(lines)


def describe_interface_violation(contract: dict, candidate_ports) -> list[str]:
    """Per-port differences between a candidate and the fixed contract. Built from the
    contract and the candidate's own elaboration only -- no reference-derived value."""
    if not isinstance(candidate_ports, dict):
        return []
    want, out = contract["ports"], []
    for name in sorted(want):
        got = candidate_ports.get(name)
        if not isinstance(got, dict):
            out.append(f"- {name}: required {_port_text(want[name])}; your candidate has no such port")
        elif got != want[name]:
            try:
                shown = _port_text(got)
            except (KeyError, TypeError):
                shown = "a different declaration"
            out.append(f"- {name}: required {_port_text(want[name])}; your candidate declares {shown}")
    for name in sorted(set(candidate_ports) - set(want)):
        out.append(f"- {name}: not part of the fixed interface; remove this port")
    return out


PROMPT_TEMPLATE = """\
You are repairing a Verilog module that fails a formal equivalence check.

Requirements:
- Keep the module name `{top}` and the fixed ORIGINAL interface below: the same ports,
  directions, widths, bit indices, signedness and parameters. Change only the logic needed
  to fix the behaviour. Equal width does not make different index ranges interchangeable.
- The fixed interface remains authoritative even if the current candidate changed it.
- Keep every declaration the module needs that is not a port range, such as `reg` or `wire`
  lines. The interface list below describes the ports; it is not code to copy.
- Return ONLY the complete corrected Verilog module, from `module` to `endmodule`, in one
  ```verilog code block, with no explanation.

Fixed interface from the original starting module (unchanged across attempts):
{interface_contract}

Current candidate:
```verilog
{candidate}
```

Latest verifier feedback:
{feedback}
"""


def build_prompt(top: str, candidate_rtl: str, feedback: str, *, interface_contract: dict) -> str:
    """Four explicit inputs; no golden source, mutation metadata or repair answer."""
    return PROMPT_TEMPLATE.format(top=top, candidate=candidate_rtl.strip(), feedback=feedback,
                                  interface_contract=describe_interface_contract(interface_contract))


def assert_isolated(prompt: str, secrets) -> None:
    leaked = [s[:40] for s in secrets if s and s in prompt]
    if leaked:
        raise IsolationError(f"prompt would leak {len(leaked)} protected string(s): {leaked}")


def extract_candidate(response: str, top: str) -> str | None:
    """Reuses verilog_pipeline.extract_verilog; valid only if it yields `module <top> ... endmodule`."""
    code = extract_verilog(response or "")
    if not re.search(rf"^\s*module\s+{re.escape(top)}\b", code, re.M) or "endmodule" not in code:
        return None
    return code + "\n"


# ---------------------------------------------------------------- compile / judge

def compile_candidate(path: pathlib.Path, logdir: pathlib.Path) -> dict:
    """iverilog -t null; the candidate path is scrubbed from messages (it names the mutant)."""
    try:
        proc = FE.run_tool(["iverilog", "-g2012", "-t", "null", str(path)],
                           time.monotonic() + COMPILE_TIMEOUT_S, logdir / "compile.log")
        passed, stderr = proc.returncode == 0, proc.stderr
    except FE.Unresolved as u:
        passed, stderr = False, f"{u.reason}: {u.detail}"
    stderr = stderr.replace(str(path), "candidate.v").replace(str(path.parent), ".")
    return {"passed": passed, "stderr": stderr.strip()}


def _formal_summary(v) -> dict:
    return {"result": v.result, "reason": v.reason, "error": v.error,
            "counterexample": v.counterexample, "replay": v.replay,
            "replay_confirmed": v.is_confirmed_counterexample,
            "output_bits_compared": v.output_bits_compared,
            "tool": v.tool, "elapsed_s": v.elapsed_s,
            "candidate_interface": v.candidate_interface,
            "candidate_parameters": (v.params_elaborated or {}).get("candidate")}


# ---------------------------------------------------------------- the model

class LiveOllamaClient:
    """The only path to a real model: verilog_pipeline.ask_model. Built only with --live."""

    def generate(self, prompt: str, *, model: str, temperature: float, seed: int,
                 num_predict: int) -> tuple[str, dict]:
        from verilog_pipeline import ask_model
        return ask_model(prompt, temperature, model=model, seed=seed,
                         call_type="formal_repair", num_predict=num_predict)


# ---------------------------------------------------------------- one trial

def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run_trial(start: MutantStart, client, trial_id: int, workdir: pathlib.Path, *,
              run_id: str, model: str = DEFAULT_MODEL, temperature: float = DEFAULT_TEMPERATURE,
              num_predict: int = MAX_OUTPUT_TOKENS,
              max_attempts: int = MAX_REPAIR_ATTEMPTS) -> list[dict]:
    """One trajectory. Returns its records: attempt 0..n, then one terminal record.
    `client` must be supplied explicitly; there is no default model."""
    if client is None:
        raise ValueError("run_trial needs an explicit model client")
    validate_run_id(run_id)
    model_cfg = {"name": model, "temperature": temperature, "num_predict": num_predict}
    base = {"schema": SCHEMA, "run_id": run_id, "mutation_id": start.mutation_id, "mutation_key": start.mutation_key,
            "module": start.module, "golden_sha256": start.golden_sha256,
            "start_mutant_sha256": start.mutant_sha256, "trial_id": trial_id}
    tdir = workdir / start.mutation_id / f"trial{trial_id}"
    if tdir.exists():
        shutil.rmtree(tdir)
    records, totals = [], {"in": 0, "out": 0}

    def attempt_record(attempt, action, seed, prompt, response, rtl, comp, formal, telem, adir):
        r = dict(base, record_type="attempt", top=start.top, attempt=attempt, action=action,
                 seed=seed, model=model_cfg,
                 prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest() if prompt else None,
                 prompt_chars=len(prompt) if prompt else None,
                 response_sha256=hashlib.sha256(response.encode()).hexdigest() if response is not None else None,
                 candidate={"extracted": rtl is not None,
                            "sha256": hashlib.sha256(rtl.encode()).hexdigest() if rtl else None,
                            "sha256_stripped": candidate_hash(rtl) if rtl else None,
                            "sha256_normalised": candidate_hash_norm(rtl) if rtl else None},
                 compile=comp and {"passed": comp["passed"]}, formal=formal,
                 telemetry=telem, artifact_dir=str(adir), timestamp=_now())
        records.append(r)

    def judge(rtl_path, adir):
        comp = compile_candidate(rtl_path, adir)
        if not comp["passed"]:
            return comp, None
        v = FE.check_equivalence(start.golden_path, rtl_path, start.top, None, adir / "verify",
                                 expected_parameters=start.params)
        return comp, _formal_summary(v)

    # Attempt 0: the known mutant, exactly as recorded. It must still be a confirmed bug.
    adir = tdir / "attempt0"
    adir.mkdir(parents=True)
    latest_rtl = start.mutant_path.read_text()
    cand0 = adir / "candidate.v"
    cand0.write_text(latest_rtl)
    comp, formal = judge(cand0, adir)
    if not (comp["passed"] and formal and formal["result"] == FE.COUNTEREXAMPLE
            and formal["replay_confirmed"]):
        raise RuntimeError(f"{start.mutation_id}: starting mutant is no longer a confirmed "
                           f"counterexample ({formal and formal['result']})")
    interface_contract = make_interface_contract(formal)
    contract_bytes = json.dumps(interface_contract, sort_keys=True, separators=(",", ":")).encode()
    base["interface_contract_sha256"] = hashlib.sha256(contract_bytes).hexdigest()
    (tdir / "interface_contract.json").write_text(json.dumps(interface_contract, indent=2, sort_keys=True))
    attempt_record(0, ACTION_INITIAL, None, None, None, latest_rtl, comp, formal, None, adir)
    latest_fb = format_feedback(comp, formal)

    terminal, solved_at, attempts = None, None, 0
    for attempt in range(1, max_attempts + 1):
        attempts = attempt
        adir = tdir / f"attempt{attempt}"
        adir.mkdir(parents=True)
        prompt = build_prompt(start.top, latest_rtl, latest_fb, interface_contract=interface_contract)
        # Attempt 1 is built only from the recorded mutant, so the original code must be
        # absent. Later prompts carry the model's own output, which may legitimately
        # re-derive it; only golden RTL and mutation metadata stay forbidden there.
        assert_isolated(prompt, start.secrets + (start.original_code if attempt == 1 else ()))
        seed = derive_seed(start.mutation_id, model, trial_id, attempt)
        (adir / "prompt.txt").write_text(prompt)
        response, telem = client.generate(prompt, model=model, temperature=temperature,
                                          seed=seed, num_predict=num_predict)
        (adir / "response.txt").write_text(response or "")
        totals["in"] += (telem or {}).get("input_tokens") or 0
        totals["out"] += (telem or {}).get("output_tokens") or 0
        rtl = extract_candidate(response, start.top)
        if rtl is None:
            attempt_record(attempt, ACTION_REVISE, seed, prompt, response, None, None, None, telem, adir)
            terminal = MODEL_OUTPUT_INVALID
            break
        cand = adir / "candidate.v"
        cand.write_text(rtl)
        comp, formal = judge(cand, adir)
        attempt_record(attempt, ACTION_REVISE, seed, prompt, response, rtl, comp, formal, telem, adir)
        if formal and formal["result"] == FE.EQUIVALENT:
            terminal, solved_at = SOLVED, attempt
            break
        if formal and formal["result"] == FE.UNKNOWN:
            if formal["reason"] == RETRYABLE_INTERFACE_REASON:
                if attempt == max_attempts:
                    terminal = MODEL_OUTPUT_INVALID
                    break
                latest_rtl = rtl
                latest_fb = format_feedback(comp, formal, interface_contract=interface_contract)
                continue
            terminal = (MODEL_OUTPUT_INVALID if formal["reason"] == "parameter_mismatch"
                        else VERIFIER_UNKNOWN)
            break
        latest_rtl, latest_fb = rtl, format_feedback(comp, formal)   # compile failure or cex
    if terminal is None:
        terminal = REPAIR_BUDGET_EXHAUSTED

    records.append(dict(base, record_type="terminal", model=model_cfg, terminal_reason=terminal,
                        total_attempts=attempts, solved_at_attempt=solved_at,
                        total_input_tokens=totals["in"], total_output_tokens=totals["out"],
                        timestamp=_now()))
    return records


# ---------------------------------------------------------------- CLI

def dry_run(starts: list[MutantStart], workdir: pathlib.Path, model: str) -> list[dict]:
    """Everything up to (not including) the first model call, for every mutant."""
    out = []
    for s in starts:
        adir = workdir / DRYRUN_DIR / s.mutation_id
        if adir.exists():
            shutil.rmtree(adir)
        adir.mkdir(parents=True)
        cand = adir / "candidate.v"
        cand.write_text(s.mutant_path.read_text())
        comp = compile_candidate(cand, adir)
        v = FE.check_equivalence(s.golden_path, cand, s.top, None, adir / "verify",
                                 expected_parameters=s.params)
        formal = _formal_summary(v)
        contract = make_interface_contract(formal)
        prompt = build_prompt(s.top, cand.read_text(), format_feedback(comp, formal),
                              interface_contract=contract)
        assert_isolated(prompt, s.secrets + s.original_code)
        (adir / "prompt_attempt1.txt").write_text(prompt)
        out.append({"mutation_id": s.mutation_id, "start_verified": v.is_confirmed_counterexample,
                    "compile": comp["passed"], "prompt_chars": len(prompt),
                    "seed_attempt1": derive_seed(s.mutation_id, model, 0, 1),
                    "prompt_path": str(adir / "prompt_attempt1.txt")})
    return out


def _git(*args, root: pathlib.Path | None = None, strip: bool = True) -> str | None:
    """stdout of a git command in the repo, or None if git is missing or the command fails."""
    try:
        proc = subprocess.run(["git", *args], cwd=root or ROOT, capture_output=True, text=True,
                              timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() if strip else proc.stdout


def tracked_changes(root: pathlib.Path | None = None) -> list[str] | None:
    """Modified, staged, deleted or renamed TRACKED files (untracked files are ignored),
    as porcelain lines; [] when clean; None when git cannot tell (not a repo, no git)."""
    # Unstripped: porcelain status codes are positional (" M" unstaged vs "M " staged).
    status = _git("status", "--porcelain", "--untracked-files=no", root=root, strip=False)
    return None if status is None else [l for l in status.splitlines() if l.strip()]


def _git_provenance() -> dict:
    changes = tracked_changes()
    return {"head": _git("rev-parse", "HEAD"),
            "tracked_changes": None if changes is None else bool(changes)}


def build_run_config(run_id: str, starts: list[MutantStart], *, model: str, temperature: float,
                     num_predict: int, trials: int, tools: dict) -> dict:
    """Compact provenance for one live run. Hashes and settings only -- never golden RTL,
    prompts, responses or candidate source."""
    return {
        "schema": "formal_repair_poc/config/v2",
        "run_id": run_id,
        "created_at": _now(),
        "record_schema": SCHEMA,
        "mutations": [{"mutation_id": s.mutation_id, "mutation_key": s.mutation_key,
                       "module": s.module, "top": s.top, "params": s.params,
                       "golden_sha256": s.golden_sha256, "start_mutant_sha256": s.mutant_sha256}
                      for s in starts],
        "trials_per_mutant": trials,
        "model": {"name": model, "temperature": temperature, "num_predict": num_predict,
                  "endpoint": OLLAMA_URL},
        "policy": {
            "version": POLICY_VERSION,
            "note": "temporary trajectory-collection cap; not a stopping policy or baseline",
            "action": ACTION_REVISE, "max_repair_attempts": MAX_REPAIR_ATTEMPTS,
            "terminal_reasons": list(TERMINAL_REASONS),
            "stop_on": "EQUIVALENT (SOLVED)",
            "compile_failure": "consumes an attempt; compiler feedback drives the next attempt",
            "interface_mismatch": "consumes an attempt; diagnostic drives retry within total cap; "
                                  "MODEL_OUTPUT_INVALID if final attempt is still mismatched",
            "parameter_mismatch": "MODEL_OUTPUT_INVALID (terminal)",
            "unextractable_output": "MODEL_OUTPUT_INVALID (terminal)",
            "other_verifier_unknown": "VERIFIER_UNKNOWN",
        },
        "prompt": {"version": PROMPT_VERSION,
                   "fixed_interface_source": "starting mutant's attempt-0 candidate metadata only",
                   "contract_artifact": "<mutation_id>/trial<k>/interface_contract.json",
                   "contract_hash_field": "interface_contract_sha256",
                   "ranges": "exact elaborated ranges at the shipped parameter configuration",
                   "rendering": "prose port list, not a Verilog code block (D-66)",
                   "mismatch_feedback": "per-port diff of candidate vs fixed contract; the "
                                        "verifier's reference-quoting error string is never used"},
        "seed": {"namespace": SEED_NAMESPACE, "formula": SEED_FORMULA, "includes_run_id": False},
        "verifier": {"module": "formal_equivalence.check_equivalence", "flow": FE.FLOW,
                     "yosys": tools.get("yosys"), "iverilog": tools.get("iverilog"),
                     "solver_timeout_s": FE.DEFAULT_SOLVER_TIMEOUT_S,
                     "wall_timeout_s": FE.DEFAULT_WALL_TIMEOUT_S},
        "feedback_caps": {"lines": VERIFIER_OUTPUT_LINE_CAP, "chars": VERIFIER_OUTPUT_CHAR_CAP},
        "code": _git_provenance(),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--live", action="store_true",
                    help="actually call the model (Ollama). Without it nothing is generated.")
    ap.add_argument("--run-id", help="required with --live: [A-Za-z0-9_.-], 1-64 chars; "
                                     "names this run's immutable output directories")
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--temperature", type=float, default=DEFAULT_TEMPERATURE)
    args = ap.parse_args(argv)

    # Every argument problem is fatal here, before any file is read or client built.
    if args.trials < 1:
        ap.error("--trials must be >= 1")
    if args.live and args.run_id is None:
        ap.error("--live requires --run-id")
    if args.run_id is not None:
        try:
            validate_run_id(args.run_id)
        except ValueError as e:
            ap.error(str(e))
    if args.live:
        # Reproducibility: the recorded HEAD must be the code that runs. Checked before
        # the mutation records are read or anything is created.
        changes = tracked_changes()
        if changes is None:
            print("refusing to run: cannot read git status, so the tracked worktree cannot be "
                  "confirmed clean", file=sys.stderr)
            return 2
        if changes:
            print("refusing to run: live runs require a clean tracked worktree (untracked files "
                  f"are ignored); {len(changes)} tracked change(s):\n  " + "\n  ".join(changes),
                  file=sys.stderr)
            return 2
        result_dir, work_dir = RESULTS_DIR / args.run_id, WORK / args.run_id
        taken = [p for p in (result_dir, result_dir / TRAJECTORY_FILE, work_dir) if p.exists()]
        if taken:
            print(f"refusing to run: run ID {args.run_id!r} already has output at "
                  f"{[str(p) for p in taken]}; live runs never append to earlier runs",
                  file=sys.stderr)
            return 2

    starts = load_accepted_mutations(MUTATION_RECORDS, ROOT)
    print(f"{len(starts)} accepted mutants validated from {MUTATION_RECORDS.relative_to(ROOT)}")
    if not args.live:
        for r in dry_run(starts, WORK, args.model):
            print(f"  {r['mutation_id']:22s} start_verified={r['start_verified']} "
                  f"prompt_chars={r['prompt_chars']} seed(trial0,attempt1)={r['seed_attempt1']}")
        print("DRY RUN: no model call, no candidate generated, no trajectory record written.")
        return 0

    try:
        tools = FE.tool_versions()
    except OSError as e:
        print(f"refusing to run: formal tools unavailable ({e})", file=sys.stderr)
        return 2
    result_dir.mkdir(parents=True, exist_ok=False)
    work_dir.mkdir(parents=True, exist_ok=False)
    config = build_run_config(args.run_id, starts, model=args.model,
                              temperature=args.temperature, num_predict=MAX_OUTPUT_TOKENS,
                              trials=args.trials, tools=tools)
    with (result_dir / CONFIG_FILE).open("x") as fh:          # before any model call
        json.dump(config, fh, indent=2)

    client = LiveOllamaClient()
    with (result_dir / TRAJECTORY_FILE).open("x") as fh:      # exclusive: never appends
        for s in starts:
            for trial in range(args.trials):
                recs = run_trial(s, client, trial, work_dir, run_id=args.run_id,
                                 model=args.model, temperature=args.temperature)
                fh.write("".join(json.dumps(r) + "\n" for r in recs))
                fh.flush()
                t = recs[-1]
                print(f"  {s.mutation_id:22s} trial{trial} {t['terminal_reason']} "
                      f"attempts={t['total_attempts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
