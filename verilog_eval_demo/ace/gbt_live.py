"""Opt-in live GBT stopping policy -- PROVISIONAL DEVELOPMENT CANDIDATE, not a validated controller.

Selected with `--termination gbt`. Nothing else in the harness changes: the Coordinator still
accepts a verifier PASS and enforces the hard cap BEFORE this policy is asked, and this policy
never chooses actions, seeds or rungs.

When it is asked
    Coordinator.decide() runs at the top of the next loop iteration, i.e. after candidate t was
    verified, reflected on, and its iteration record (including the reflection call's tokens) was
    written and flushed to trajectory.jsonl. So the decision for state t has already paid for the
    reflection on t, exactly as in the offline replay.

What it reads
    Only this problem's own trajectory.jsonl and the candidate files those records name: records
    1..t (later records do not exist yet; any record beyond ctx.iteration is refused as an
    inconsistency). Inputs are built by the REVIEWED REPLAY ADAPTER, unchanged:
    work/benchmark_bridge_text/text_adapter.features (history inputs from
    work/benchmark_bridge/replay.features; text inputs are computed by the same adapter but the
    pinned history-only model does not use them). Prediction uses text_adapter.TextPredictor.

Pinned candidate (work/retention_target_95_2026_11_02/candidate.json)
    model    results/gbt/late-recovery-refit-mac-2026-11-02-r1/history.joblib  sha256 be926cba...
    contract text_input_comparison/v1, 15 history inputs in training order; cutoff 0.2; cap 20.
    stop iff predicted chance of later success < 0.2. No override of the cutoff is offered.

What it records
    <run>/<problem>/gbt_decisions.jsonl, one row per evaluated, non-passing candidate: all inputs,
    the probability, the decision, and controller runtime split into read / inputs / predict.
    A re-consultation inside the same iteration (the escalation route calls decide() again before a
    new candidate exists) reuses the decision for the latest candidate and is logged as such.

Failure handling
    Startup problems (missing or changed model, wrong hash, contract, feature order, candidate
    settings, adapter code) always raise before any model call. A per-decision error is recorded
    and, with the default on_error="continue", the run continues (never stops because of an error);
    on_error="raise" aborts instead.
"""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
import sys
import time
from typing import Optional

from ace.termination import TerminationDecision

REPO = pathlib.Path(__file__).resolve().parents[2]
PINNED = {
    "candidate_json": "work/retention_target_95_2026_11_02/candidate.json",
    "model": "results/gbt/late-recovery-refit-mac-2026-11-02-r1/history.joblib",
    "model_sha256": "be926cba51b0b0340d6bb01a0fb3cdf499bf1598421f0dae278df81cc708c09e",
    "feature_contract": "text_input_comparison/v1",
    "arm": "history",
    "features": 15,
    "cutoff": 0.2,
    "hard_cap": 20,
}
# Reviewed replay code, pinned by content in gbt_live_pins.json (adapter, bridge, extractor).
ADAPTER_PINS_FILE = pathlib.Path(__file__).with_name("gbt_live_pins.json")
DECISION_LOG = "gbt_decisions.jsonl"
POLICY_NAME = "gbt"


class GbtStoppingError(RuntimeError):
    """Refused configuration or artifact. Raised before any model call."""


class FutureRecordError(GbtStoppingError):
    """The trajectory holds a record beyond the current iteration. Always raised: the controller
    must never see information from a later attempt."""


def _sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


_LOADED: dict = {}


def _load_adapter(repo: pathlib.Path):
    pins = json.loads(ADAPTER_PINS_FILE.read_text())
    for rel, want in pins["adapter_files"].items():
        p = repo / rel
        if not p.is_file() or _sha(p) != want:
            raise GbtStoppingError(f"reviewed replay code missing or changed: {rel}")
    if str(repo / "work/benchmark_bridge_text") not in sys.path:
        sys.path.insert(0, str(repo / "work/benchmark_bridge_text"))
    try:
        import text_adapter as adapter   # verifies the frozen extractor hashes on import
    except RuntimeError as exc:
        raise GbtStoppingError(f"replay adapter refused: {exc}") from exc
    return adapter


class GbtStopping:
    name = POLICY_NAME

    def __init__(self, *, trajectory_root: Optional[pathlib.Path] = None, repo: pathlib.Path = REPO,
                 model_path: Optional[pathlib.Path] = None, expected_sha256: Optional[str] = None,
                 candidate_json: Optional[pathlib.Path] = None, on_error: str = "continue"):
        if on_error not in ("continue", "raise"):
            raise GbtStoppingError("on_error must be 'continue' or 'raise'")
        self.repo = pathlib.Path(repo)
        self.trajectory_root = pathlib.Path(trajectory_root) if trajectory_root is not None else None
        self.on_error = on_error
        cand_path = pathlib.Path(candidate_json) if candidate_json else self.repo / PINNED["candidate_json"]
        if not cand_path.is_file():
            raise GbtStoppingError(f"candidate file missing: {cand_path}")
        cand = json.loads(cand_path.read_text())
        for key in ("model", "model_sha256", "feature_contract", "features", "cutoff"):
            if cand.get(key) != PINNED[key]:
                raise GbtStoppingError(f"candidate.json {key}={cand.get(key)!r} differs from the pinned "
                                       f"provisional candidate {PINNED[key]!r}")
        self.candidate_status = cand.get("status")
        self.model_path = pathlib.Path(model_path) if model_path else self.repo / PINNED["model"]
        self.expected_sha256 = expected_sha256 or PINNED["model_sha256"]
        self.cutoff = PINNED["cutoff"]
        if not self.model_path.is_file():
            raise GbtStoppingError(f"model artifact missing: {self.model_path}")
        # Hash BEFORE unpickling: joblib/pickle must never load an unverified file.
        got = _sha(self.model_path)
        if got != self.expected_sha256:
            raise GbtStoppingError(f"model sha256 {got} != pinned {self.expected_sha256}")
        key = (str(self.model_path), got)
        if key not in _LOADED:
            self.A = _load_adapter(self.repo)
            try:
                pred = self.A.TextPredictor(PINNED["arm"], self.model_path.parent) \
                    if self.model_path.name == PINNED["arm"] + ".joblib" else None
            except ValueError as exc:
                raise GbtStoppingError(f"model refused: {exc}") from exc
            if pred is None:
                raise GbtStoppingError("model file must be named history.joblib (adapter convention)")
            if pred.sha256 != got:
                raise GbtStoppingError("model changed while loading")
            if pred.artifact.get("feature_contract") != PINNED["feature_contract"]:
                raise GbtStoppingError("wrong feature contract")
            if tuple(pred.names) != tuple(self.A.ARMS[PINNED["arm"]]) or len(pred.names) != PINNED["features"] \
                    or tuple(pred.names) != tuple(self.A.HISTORY):
                raise GbtStoppingError("feature names/order differ from the training contract")
            _LOADED[key] = (self.A, pred)
        self.A, self.predictor = _LOADED[key]
        self._decided: dict = {}          # (problem_id, iteration) -> TerminationDecision

    # --------------------------------------------------------------- policy API
    def _traj(self, ctx) -> pathlib.Path:
        if self.trajectory_root is None:
            raise GbtStoppingError("gbt policy needs the run directory (trajectory_root)")
        return self.trajectory_root / ctx.problem_id / "trajectory.jsonl"

    def should_stop(self, ctx) -> TerminationDecision:
        if getattr(ctx, "hard_cap", None) != PINNED["hard_cap"]:
            raise GbtStoppingError(f"gbt candidate requires hard cap {PINNED['hard_cap']}")
        t0 = time.perf_counter()
        path = self._traj(ctx)
        log = path.parent / DECISION_LOG
        row = {"problem_id": ctx.problem_id, "ctx_iteration": ctx.iteration}
        try:
            recs = self.A.B.TR.iterations(path)
            if not recs:
                raise GbtStoppingError("no evaluated candidate recorded yet")
            last = recs[-1]["iteration"]
            if last > ctx.iteration:
                raise FutureRecordError(f"trajectory has record {last} beyond current iteration {ctx.iteration}")
            if last == ctx.iteration - 1 and (ctx.problem_id, last) in self._decided:
                # decide() re-asked inside iteration ctx.iteration before its candidate exists
                # (escalation after a duplicate generation). The state is unchanged: reuse.
                d = self._decided[ctx.problem_id, last]
                row.update({"kind": "reconsult_same_state", "iteration": last, "stop": d.stop,
                            "runtime_s": {"total": time.perf_counter() - t0}})
                self._write(log, row)
                return d
            if last != ctx.iteration:
                raise GbtStoppingError(f"latest record {last} != current iteration {ctx.iteration}")
            if recs[-1].get("pass"):
                raise GbtStoppingError("asked to score a passing candidate (pass must take priority)")
            t1 = time.perf_counter()
            codes = [self.A.B.code_for(path, r) for r in recs]
            feats = self.A.features(recs, ctx.hard_cap, codes)
            t2 = time.perf_counter()
            p = self.predictor.predict(feats)
            t3 = time.perf_counter()
            stop = p < self.cutoff
            d = TerminationDecision(True, f"gbt_score_below_cutoff(p={p:.6f}<{self.cutoff})") if stop \
                else TerminationDecision.go()
            row.update({"kind": "decision", "iteration": last, "features": feats,
                        "inputs_missing": sorted(n for n in self.predictor.names if feats[n] is None),
                        "probability": p, "cutoff": self.cutoff, "stop": stop,
                        "model_sha256": self.predictor.sha256,
                        "runtime_s": {"read_records": t1 - t0, "inputs": t2 - t1, "predict": t3 - t2,
                                      "total": time.perf_counter() - t0}})
            self._decided[ctx.problem_id, last] = d
            self._write(log, row)
            return d
        except Exception as exc:
            row.update({"kind": "error", "error": f"{type(exc).__name__}: {exc}", "stop": False,
                        "runtime_s": {"total": time.perf_counter() - t0}})
            self._write(log, row)
            if self.on_error == "raise" or isinstance(exc, FutureRecordError):
                raise
            return TerminationDecision.go()

    @staticmethod
    def _write(log: pathlib.Path, row: dict) -> None:
        def clean(v):
            return None if isinstance(v, float) and not math.isfinite(v) else v
        row = {k: ({n: clean(x) for n, x in v.items()} if isinstance(v, dict) else clean(v)) for k, v in row.items()}
        with log.open("a") as fh:
            fh.write(json.dumps(row) + "\n")

    def config(self) -> dict:
        return {"policy": self.name, "status": "provisional development candidate; not validated",
                "candidate_status": self.candidate_status,
                "model": PINNED["model"], "model_sha256": self.predictor.sha256,
                "feature_contract": PINNED["feature_contract"], "features": list(self.predictor.names),
                "cutoff": self.cutoff, "hard_cap_required": PINNED["hard_cap"], "on_error": self.on_error,
                "rule": "after a failed candidate whose reflection is already paid: stop iff score < cutoff; "
                        "verifier pass and hard cap are checked first by the Coordinator",
                "inputs_from": "work/benchmark_bridge_text/text_adapter.features (reviewed replay adapter)",
                "decision_log": f"<problem>/{DECISION_LOG}",
                "success_target_note": "trained on formal-gated external-task success; default VerilogEval "
                                       "success is the testbench"}
