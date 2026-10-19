"""Formal success gate for the formal-gated combinational feasibility pilot.

CONTRACT  formal_gate/v1 (docs/formal_gate_proposal.md)
--------------------------------------------------------
Icarus (the task's pinned sampled testbench) supplies repair feedback and model
measurements. Yosys equivalence (formal_equivalence.check_equivalence, unchanged) is
the final success gate. SUCCESS = Icarus PASS **and** Yosys EQUIVALENT on the same
candidate. Yosys runs on every compiled candidate.

Per candidate (`adjudicate`):

  Icarus            Yosys                          decision            loop
  ----------------  -----------------------------  ------------------  ------------------------------
  compile failure   not run                        not_run             continue (ordinary failure)
  PASS              EQUIVALENT                     accept              stop: success
  PASS              COUNTEREXAMPLE                 formal_reject       continue; fixed notice appended
  PASS              unknown / unsupported /        halt_unresolved     halt: success_gate_unresolved
                    interface or parameter mismatch
  FAIL              EQUIVALENT                     halt_disagreement   halt: checker_disagreement
  no result         EQUIVALENT                     halt_unresolved     halt: success_gate_unresolved
  (sim timeout)
  FAIL / no result  COUNTEREXAMPLE / unknown /     continue_fail       continue (ordinary failure);
                    unsupported                                         Yosys verdict kept as audit

formal_gate/v3 (D-94; package v4 gate settings `checker_version: formal_equivalence/v2`) = v2 with
checker formal_equivalence/v2: a structural check before the proof (Yosys `check`: multiple or
conflicting drivers, logic loops -> formal class `unsupported_structure`, which the table above
treats exactly like `unknown`: an Icarus PASS halts as unresolved, an Icarus FAIL continues as an
ordinary failure; never a proven functional error, and no structural notice is shown to the agent,
who sees only the ordinary Icarus feedback) and a separate counterexample-replay budget
(`replay_timeout_s`, reason `replay_timeout`, also `unknown`).

formal_gate/v4 (D-97; package v5 gate settings `checker_version: formal_equivalence/v3`) = v3 with
checker formal_equivalence/v3: identical rules, but Yosys elaborates with `proc -norom`, so a
constant `case` lookup table is checked as combinational logic instead of being converted to a
ROM and refused as state. Flip-flops, latches and real memories are still refused.

A formally rejected Icarus pass is handed to the loop as NOT passed, with NO usable
mismatch fraction: it never becomes the best candidate, never counts as improvement,
never confirms a reflection hypothesis, and adds one to the no-improvement streak
(ace/context.py, guarded by the `formal_gate` key). Zero sampled mismatches is
therefore never read as progress toward formal success.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
from dataclasses import dataclass, field
from typing import Optional

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import diff_sim as DS                                    # noqa: E402
import formal_equivalence as FE                          # noqa: E402
import language_contract as LC                           # noqa: E402

GATE_CONTRACT_VERSION = "formal_gate/v1"      # gated runs WITHOUT a language contract
GATE_CONTRACT_V2 = "formal_gate/v2"           # v1 + the restricted-language pilot contract
GATE_CONTRACT_V3 = "formal_gate/v3"           # v2 + checker formal_equivalence/v2 (D-94)
GATE_CONTRACT_V4 = "formal_gate/v4"           # v2 + checker formal_equivalence/v3 (D-97: proc -norom)
LANGUAGE_CONTRACTS = (GATE_CONTRACT_V2, GATE_CONTRACT_V3, GATE_CONTRACT_V4)   # check the language
CHECKER_CONTRACTS = {GATE_CONTRACT_V3: FE.CHECKER_V2, GATE_CONTRACT_V4: FE.CHECKER_V3}  # gate -> checker

NOTICE_POLICY_VERSION = "formal-reject-notice/v1"
NOTICE_TEXT = (
    "FORMAL CHECK: FAILED. The simulation output above reports 0 mismatches on the sampled "
    "test vectors, but a formal equivalence check proved that your design's outputs differ "
    "from the required behaviour for at least one input that those sampled vectors did not "
    "include. The design is not correct yet.")
NOTICE_SHA256 = hashlib.sha256(NOTICE_TEXT.encode()).hexdigest()

ACCEPT = "accept"
FORMAL_REJECT = "formal_reject"
CONTINUE_FAIL = "continue_fail"
NOT_RUN = "not_run"
HALT_UNRESOLVED = "halt_unresolved"
HALT_DISAGREEMENT = "halt_disagreement"
LANGUAGE_REJECT = "language_reject"           # v2 only: a positively identified contract violation
DECISIONS = (ACCEPT, FORMAL_REJECT, CONTINUE_FAIL, NOT_RUN, HALT_UNRESOLVED, HALT_DISAGREEMENT,
             LANGUAGE_REJECT)

TERMINATION_UNRESOLVED = "success_gate_unresolved"
TERMINATION_DISAGREEMENT = "checker_disagreement"
HALT_REASONS = {HALT_UNRESOLVED: TERMINATION_UNRESOLVED, HALT_DISAGREEMENT: TERMINATION_DISAGREEMENT}

# Formal classes.
F_EQUIVALENT, F_COUNTEREXAMPLE = "equivalent", "counterexample"
F_UNSUPPORTED, F_INTERFACE, F_UNKNOWN = "unsupported", "interface_or_parameter_mismatch", "unknown"
F_STRUCTURE = "unsupported_structure"   # v3: Yosys `check` reported multiple drivers / a logic loop

MISMATCH_LINE = re.compile(r"Mismatches:\s*(\d+)\s+in\s+(\d+)\s+samples")

# The record contract (field sets and version) lives in ace/schema.py with the rest
# of the trajectory contract; re-exported here for callers.
from ace.schema import (GATE_CONTRACT_VERSION as _SCHEMA_GATE_VERSION,   # noqa: E402
                        GATE_CONTRACT_V2 as _SCHEMA_GATE_V2, GATE_CONTRACT_V3 as _SCHEMA_GATE_V3,
                        GATE_CONTRACT_V4 as _SCHEMA_GATE_V4,
                        GATE_FORMAL_REQUIRED, GATE_ITERATION_REQUIRED, GATE_TERMINAL_REQUIRED)
assert _SCHEMA_GATE_VERSION == GATE_CONTRACT_VERSION and _SCHEMA_GATE_V2 == GATE_CONTRACT_V2
assert _SCHEMA_GATE_V3 == GATE_CONTRACT_V3 and _SCHEMA_GATE_V4 == GATE_CONTRACT_V4


class GateError(RuntimeError):
    """A configuration or consistency fault: the gated run must not proceed."""


def classify_formal(result: Optional[dict]) -> Optional[str]:
    """Map a check_equivalence result dict to a gate class. None = not run."""
    if result is None:
        return None
    r, reason = result.get("result"), result.get("reason")
    if r == FE.EQUIVALENT:
        return F_EQUIVALENT
    if r == FE.COUNTEREXAMPLE and (result.get("replay") or {}).get("confirmed") is True:
        return F_COUNTEREXAMPLE
    if r == FE.UNKNOWN and reason == "scope_violation":
        return F_UNSUPPORTED
    if r == FE.UNKNOWN and reason in ("interface_mismatch", "parameter_mismatch"):
        return F_INTERFACE
    if r == FE.UNKNOWN and reason == "unsupported_structure":
        return F_STRUCTURE    # never a proven functional error; treated like any other unknown
    return F_UNKNOWN          # timeouts, tool errors, replay mismatch, unconfirmed counterexample


@dataclass
class Outcome:
    decision: str
    verify_for_loop: dict                 # what the coordinator/context sees
    formal_class: Optional[str]
    halt_reason: Optional[str] = None
    notice_applied: bool = False
    notes: list = field(default_factory=list)


def adjudicate(verify: dict, formal_result: Optional[dict]) -> Outcome:
    """Apply the table in the module docstring. Never mutates `verify`."""
    fclass = classify_formal(formal_result)
    loop_view = dict(verify)
    if not verify.get("compile_ok"):
        if formal_result is not None:
            raise GateError("formal must not run on a candidate that did not compile")
        loop_view["formal_gate"] = NOT_RUN
        return Outcome(NOT_RUN, loop_view, None)
    if fclass is None:
        raise GateError("every compiled candidate needs a formal result")
    sim_pass = bool(verify.get("passed"))
    sim_unresolved = bool(verify.get("sim_timed_out")) or not verify.get("sim_ran", True)

    if sim_pass:
        if fclass == F_EQUIVALENT:
            loop_view["formal_gate"] = ACCEPT
            return Outcome(ACCEPT, loop_view, fclass)
        loop_view["passed"] = False
        if fclass == F_COUNTEREXAMPLE:
            loop_view["formal_gate"] = FORMAL_REJECT
            return Outcome(FORMAL_REJECT, loop_view, fclass, notice_applied=True)
        loop_view["formal_gate"] = HALT_UNRESOLVED
        return Outcome(HALT_UNRESOLVED, loop_view, fclass, TERMINATION_UNRESOLVED,
                       notes=[f"Icarus PASS but formal {fclass}"])
    if fclass == F_EQUIVALENT:
        decision = HALT_UNRESOLVED if sim_unresolved else HALT_DISAGREEMENT
        loop_view["formal_gate"] = decision
        return Outcome(decision, loop_view, fclass, HALT_REASONS[decision],
                       notes=["formally EQUIVALENT candidate that Icarus did not pass"])
    loop_view["formal_gate"] = CONTINUE_FAIL
    return Outcome(CONTINUE_FAIL, loop_view, fclass)


def language_outcome(verify: dict, violations: list) -> Outcome:
    """formal_gate/v2: the candidate contains constructs this pilot's contract prohibits
    (language_contract.scan found them; nothing was rewritten). Neither Icarus nor Yosys ran.
    It is not success, not progress, and not a functional failure: the loop sees a decision of
    its own, which ace/context.py keeps out of best / streak reset / hypothesis confirmation."""
    if not violations:
        raise GateError("language_reject needs at least one identified violation")
    loop_view = dict(verify)
    loop_view["passed"] = False
    loop_view["formal_gate"] = LANGUAGE_REJECT
    return Outcome(LANGUAGE_REJECT, loop_view, None, notice_applied=True,
                   notes=[f"{v.construct} at line {v.line}" for v in violations])


def language_record(violations: list) -> dict:
    return {"contract": LC.CONTRACT_VERSION, "violations": [v.to_dict() for v in violations],
            "notice_policy": LC.NOTICE_POLICY_VERSION, "notice_sha256": LC.NOTICE_SHA256,
            "notice_text": LC.notice(violations) if violations else None}


def feedback_with_notice(bounded: str, verify: dict) -> str:
    """Bounded Icarus feedback plus the fixed notice. Refuses to append the notice
    unless the feedback the agent sees really reports 0 mismatches on N samples, so
    the notice can never contradict the Icarus output it refers to."""
    m = MISMATCH_LINE.search(bounded or "")
    if not verify.get("passed") or m is None or int(m.group(1)) != 0:
        raise GateError("fixed notice would contradict the Icarus output shown to the agent")
    return f"{bounded}\n\n{NOTICE_TEXT}"


def formal_record(result: Optional[dict]) -> Optional[dict]:
    if result is None:
        return None
    return {"result": result.get("result"), "class": classify_formal(result),
            "reason": result.get("reason"), "error": result.get("error"),
            "elapsed_s": result.get("elapsed_s"), "counterexample": result.get("counterexample"),
            "replay_confirmed": (result.get("replay") or {}).get("confirmed"),
            "tool": result.get("tool")}


def iteration_record(outcome: Outcome, verify: dict, formal_result: Optional[dict],
                     icarus_metric: dict, contract: str = GATE_CONTRACT_VERSION,
                     language: Optional[dict] = None) -> dict:
    """`notice_*` describe the formal-reject notice (v1 meaning, unchanged). Under v2 the
    `language` field is None unless this candidate was a language reject, in which case it
    carries the violations and the language notice that was shown."""
    rec = {"contract": contract, "decision": outcome.decision,
           "icarus_metric": icarus_metric,
           "sim_pass": bool(verify.get("passed")), "formal": formal_record(formal_result),
           "notice_policy": NOTICE_POLICY_VERSION, "notice_sha256": NOTICE_SHA256,
           "notice_applied": outcome.notice_applied and outcome.decision == FORMAL_REJECT,
           "halt_reason": outcome.halt_reason}
    if contract in LANGUAGE_CONTRACTS:
        rec["language"] = language
    elif language is not None:
        raise GateError("a language record needs formal_gate/v2 or v3")
    if contract in CHECKER_CONTRACTS and rec["formal"] is not None:
        rec["formal"]["checker"] = (formal_result or {}).get("checker")
        rec["formal"]["structure"] = (formal_result or {}).get("structure")
    return rec


def reference_as_candidate(text: str, reference_top: str, candidate_top: str) -> str:
    """See FormalGate.candidate_form_reference."""
    no_comments = re.sub(r"//.*?$|/\*.*?\*/", " ", text, flags=re.S | re.M)
    names = re.findall(r"\bmodule\s+([A-Za-z_][A-Za-z0-9_$]*)", no_comments)
    if names.count(reference_top) != 1:
        raise GateError(f"reference must define {reference_top} exactly once")
    for n in sorted(set(names) - {reference_top}, key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(n)}\b", f"{n}__selfcheck", text)   # renames their end labels too
    # D-103: the top's own end label (if any) is renamed with its declaration, via DS.rename_top's
    # rule; the declaration count was checked above on comment-free text, as before.
    decl = re.compile(rf"\bmodule(\s+){re.escape(reference_top)}\b")
    for m in reversed(list(decl.finditer(text))):
        text = DS.relabel_end(text, m.end(), reference_top, candidate_top)
    return decl.sub(lambda m: "module" + m.group(1) + candidate_top, text)


# ---------------------------------------------------------------- the gate object

@dataclass
class TaskGateSpec:
    """Per-task settings, read from `<problem_id>_gate.json` in the problems directory."""
    reference_path: pathlib.Path          # the task's _ref.sv (module named `reference_top`)
    reference_top: str = "RefModule"
    candidate_top: str = "TopModule"
    expected_parameters: Optional[dict] = None
    solver_timeout_s: int = FE.DEFAULT_SOLVER_TIMEOUT_S
    wall_timeout_s: float = FE.DEFAULT_WALL_TIMEOUT_S
    language_contract: Optional[str] = None   # e.g. "rtl_language/v1" (package v3); None = v1 gate
    checker_version: Optional[str] = None     # formal_equivalence/v2 (pkg v4) -> formal_gate/v3;
                                              # formal_equivalence/v3 (pkg v5) -> formal_gate/v4
    replay_timeout_s: Optional[float] = None  # checker v2 only

    def __post_init__(self):
        LC.check_version(self.language_contract)
        if self.checker_version is None:
            if self.replay_timeout_s is not None:
                raise GateError("replay_timeout_s needs checker_version formal_equivalence/v2 or v3")
            return
        if self.checker_version not in CHECKER_CONTRACTS.values():
            raise GateError(f"unknown checker_version {self.checker_version!r}")
        if self.language_contract is None:
            raise GateError("formal_gate/v3 and v4 (checker v2/v3) are defined only with a language contract")
        if self.replay_timeout_s is None or not 0 < self.replay_timeout_s <= self.wall_timeout_s:
            raise GateError(f"replay_timeout_s must be in (0, wall_timeout_s]: {self.replay_timeout_s}")

    @classmethod
    def load(cls, path: pathlib.Path, reference_path: pathlib.Path) -> "TaskGateSpec":
        d = json.loads(pathlib.Path(path).read_text())
        allowed = {"reference_top", "candidate_top", "expected_parameters",
                   "solver_timeout_s", "wall_timeout_s", "language_contract",
                   "checker_version", "replay_timeout_s"}
        extra = set(d) - allowed
        if extra:
            raise GateError(f"{path}: unknown gate settings {sorted(extra)}")
        return cls(reference_path=pathlib.Path(reference_path), **d)

    def to_dict(self) -> dict:
        d = {"reference_path": str(self.reference_path), "reference_top": self.reference_top,
             "candidate_top": self.candidate_top, "expected_parameters": self.expected_parameters,
             "solver_timeout_s": self.solver_timeout_s, "wall_timeout_s": self.wall_timeout_s,
             "reference_sha256": FE.sha256(self.reference_path)}
        if self.language_contract is not None:
            d["language_contract"] = self.language_contract
        if self.checker_version is not None:
            d["checker_version"] = self.checker_version
            d["replay_timeout_s"] = self.replay_timeout_s
        return d


class FormalGate:
    """Runs check_equivalence(reference renamed to the candidate's top, candidate)."""

    def __init__(self, spec: TaskGateSpec, checker=FE.check_equivalence):
        self.spec = spec
        self._check = checker
        self.preflight_result: Optional[dict] = None

    def _reference_copy(self, workdir: pathlib.Path) -> pathlib.Path:
        workdir.mkdir(parents=True, exist_ok=True)
        dst = workdir / "gate_reference.v"
        text = pathlib.Path(self.spec.reference_path).read_text()
        try:
            dst.write_text(DS.rename_top(text, self.spec.reference_top, self.spec.candidate_top))
        except DS.SimUnknown as e:
            raise GateError(f"reference rename failed: {e.detail}")
        return dst

    def candidate_form_reference(self, workdir: pathlib.Path) -> pathlib.Path:
        """The reference written as a CANDIDATE, for the Icarus preflight: its top renamed to
        the candidate top and every other module it defines given a `__selfcheck` suffix
        (declarations and instantiations), so it can be compiled together with the
        reference file without duplicate module names."""
        workdir.mkdir(parents=True, exist_ok=True)
        dst = workdir / "reference_as_candidate.v"
        dst.write_text(reference_as_candidate(pathlib.Path(self.spec.reference_path).read_text(),
                                              self.spec.reference_top, self.spec.candidate_top))
        return dst

    def check(self, candidate_path, workdir) -> dict:
        workdir = pathlib.Path(workdir)
        ref = self._reference_copy(workdir / "ref")
        try:
            extra = ({"checker": self.spec.checker_version, "replay_timeout_s": self.spec.replay_timeout_s}
                     if self.spec.checker_version else {})
            r = self._check(ref, candidate_path, self.spec.candidate_top, None, workdir / "check",
                            self.spec.solver_timeout_s, self.spec.wall_timeout_s,
                            expected_parameters=self.spec.expected_parameters, **extra)
            return r.to_dict() if hasattr(r, "to_dict") else dict(r)
        except Exception as e:           # a gate failure is unresolved evidence, never a verdict
            return {"result": FE.UNKNOWN, "reason": "tool_error",
                    "error": f"gate exception: {type(e).__name__}: {e}", "elapsed_s": None,
                    "counterexample": None, "replay": None, "tool": None}

    def preflight(self, workdir) -> dict:
        """Reference against itself must be EQUIVALENT before any model call."""
        workdir = pathlib.Path(workdir)
        ref = self._reference_copy(workdir / "preflight_src")
        r = self.check(ref, workdir / "preflight")
        self.preflight_result = {"result": r.get("result"), "reason": r.get("reason"),
                                 "class": classify_formal(r)}
        if classify_formal(r) != F_EQUIVALENT:
            raise GateError(f"preflight failed: reference vs itself is {r.get('result')} "
                            f"({r.get('reason')}); task refused for the gated pilot")
        return self.preflight_result

    @property
    def contract(self) -> str:
        return contract_for(self.spec)

    def language_violations(self, code: str) -> list:
        """Prohibited constructs in the candidate text ([] without a language contract).
        Read-only: the candidate is never rewritten."""
        return LC.scan(code) if self.spec.language_contract else []

    def config(self) -> dict:
        cfg = {"contract": self.contract,
               "success_definition": "icarus_pass AND yosys_equivalent on the same candidate",
               "formal_runs_on": "every compiled candidate",
               "notice_policy": NOTICE_POLICY_VERSION, "notice_text": NOTICE_TEXT,
               "notice_sha256": NOTICE_SHA256, "task": self.spec.to_dict(),
               "preflight": self.preflight_result}
        if self.spec.language_contract:
            cfg["language_contract"] = LC.describe()
            cfg["language_check_runs_on"] = "every evaluated candidate, before Icarus"
        if self.spec.checker_version:
            cfg.update(checker_settings(self.spec))
        return cfg


def contract_for(spec: TaskGateSpec) -> str:
    if spec.checker_version:
        return next(g for g, c in CHECKER_CONTRACTS.items() if c == spec.checker_version)
    return GATE_CONTRACT_V2 if spec.language_contract else GATE_CONTRACT_VERSION


def checker_settings(spec: TaskGateSpec) -> dict:
    out = {"checker": spec.checker_version, "replay_timeout_s": spec.replay_timeout_s,
           "structural_check": "Yosys `check` after proc and after flatten; multiple/conflicting "
                               "drivers or a logic loop -> UNKNOWN unsupported_structure (not a "
                               "proven functional error); Icarus feedback to the agent unchanged",
           "structural_notice": None}
    if spec.checker_version == FE.CHECKER_V3:     # D-97; checker v2 settings stay byte-identical
        out["proc"] = FE.proc_command(spec.checker_version)
    return out
