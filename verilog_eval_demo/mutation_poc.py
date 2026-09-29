"""Narrow combinational mutation pilot (D-50): formally confirmed buggy starting points.

WHAT THIS IS AND IS NOT
-----------------------
A feasibility pilot, NOT a training corpus. It applies a small, declarative,
source-version-pinned manifest of hand-chosen semantic mutations to two OpenCores
modules (mux4to1, gray2bin) at their shipped parameters, and keeps a mutation only
if the reusable verifier (formal_equivalence.py, D-48/D-49) proves it different
from the golden source with a replay-confirmed counterexample. The golden files
are reference implementations, not proven specifications. Verifier scope stays
combinational and 2-valued. No LLM, no repair loop, no stopping model.
Plan: docs/mutation_pilot_plan.md.

ACCEPTANCE RULE
---------------
ACCEPTED only if every step holds, in order:
  golden file present and SHA-256 equal to the pinned hash
  every edit's `old` string occurs exactly `count` times in the golden source,
      edits do not overlap, and the result differs from the golden source
  the mutant compiles under iverilog (-t null)
  check_equivalence(golden, mutant) == COUNTEREXAMPLE, replay confirmed
Anything else -- EQUIVALENT, UNKNOWN/TIMEOUT, a count mismatch, a compile failure,
an unconfirmed replay -- is REJECTED and recorded with its reason, never dropped.

Mutated RTL and logs go under the gitignored external_sources/mutation_poc/;
only the compact JSONL records are written under results/.

    python3 verilog_eval_demo/mutation_poc.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import sys
import time
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import formal_equivalence as FE                            # noqa: E402

ROOT = HERE.parent
PILOT = ROOT / "external_sources" / "opencores_pilot"
WORK = ROOT / "external_sources" / "mutation_poc"        # gitignored
RECORDS = ROOT / "results" / "mutation_poc" / "records.jsonl"

SCHEMA = "mutation_poc/v1"
ACCEPTED, REJECTED = "ACCEPTED", "REJECTED"
COMPILE_TIMEOUT_S = 60

CATEGORIES = frozenset({
    "case_branch_permutation", "condition_inversion", "operator_substitution",
    "index_off_by_one",
})
REJECTION_REASONS = frozenset({
    "golden_unavailable", "golden_hash_mismatch", "replacement_count_mismatch",
    "overlapping_edits", "no_change", "compile_failure",
    "equivalent_mutant", "verifier_unknown", "replay_not_confirmed",
})

# Golden sources, pinned to the exact bytes the formal PoC validated
# (results/formal_poc/records.jsonl). Shipped parameters only.
GOLDEN = {
    "mux4to1": {"oc_id": "OC-26", "top": "mux4to1", "params": {"WID": 4},
                "path": PILOT / "OC-26_mux4to1" / "mux4to1.v",
                "sha256": "43130abcca24607a3a063bcb96cb1bfe21c2acffc3ac187afdb31a3d8e965af5"},
    "gray2bin": {"oc_id": "OC-22", "top": "gray2bin", "params": {"lpm_size": 4},
                 "path": PILOT / "OC-22_gray2bin" / "gray2bin.v",
                 "sha256": "81a28a217f587c82c0cb04c7a1dc34ca7e43ae6bb67101ad78f5761331055e09"},
}

# Every `old` string was checked against the pinned golden bytes (tabs included);
# `count` is the exact number of occurrences required. Edits are applied
# simultaneously against the golden text, so a swap needs no ordering tricks.
MANIFEST = [
    {"id": "OC26-mux4to1-CBP01", "module": "mux4to1", "category": "case_branch_permutation",
     "description": "case arms for s=2'b01 and s=2'b10 swapped (i1 <-> i2)",
     "rationale": "wrong select-to-input mapping; reuses the validated formal-PoC negative",
     "edits": [{"old": "2'b01:\tz <= i1;", "new": "2'b01:\tz <= i2;", "count": 1},
               {"old": "2'b10:\tz <= i2;", "new": "2'b10:\tz <= i1;", "count": 1}]},
    {"id": "OC26-mux4to1-CINV01", "module": "mux4to1", "category": "condition_inversion",
     "description": "enable test `if (!e)` inverted to `if (e)`",
     "rationale": "enable polarity bug: output forced to zero while enabled, passes data while disabled",
     "edits": [{"old": "if (!e)", "new": "if (e)", "count": 1}]},
    {"id": "OC22-gray2bin-OPSUB01", "module": "gray2bin", "category": "operator_substitution",
     "description": "reduction XOR replaced by reduction OR: bin[i] = |(gray>>i)",
     "rationale": "wrong fold operator in the gray-to-binary prefix; reuses the validated formal-PoC negative",
     "edits": [{"old": "bin[i] = ^(gray>>i);", "new": "bin[i] = |(gray>>i);", "count": 1}]},
    {"id": "OC22-gray2bin-OBO01", "module": "gray2bin", "category": "index_off_by_one",
     "description": "shift amount off by one: bin[i] = ^(gray>>(i+1))",
     "rationale": "off-by-one: each bin[i] omits its own gray[i]; bin[MSB] is stuck at 0",
     "edits": [{"old": "bin[i] = ^(gray>>i);", "new": "bin[i] = ^(gray>>(i+1));", "count": 1}]},
]


class MutationError(Exception):
    """A mutation rejected before the verifier; `reason` is one of REJECTION_REASONS."""

    def __init__(self, reason: str, detail: str):
        if reason not in REJECTION_REASONS:
            raise ValueError(f"unknown rejection reason {reason!r}")
        super().__init__(detail)
        self.reason, self.detail = reason, detail


# ---------------------------------------------------------------- pure logic

def validate_manifest(manifest: list, golden: dict) -> None:
    """Structural checks on the manifest itself; raises ValueError on the first problem."""
    seen = set()
    for m in manifest:
        mid = m.get("id")
        if not mid or not re.fullmatch(r"[A-Za-z0-9_-]+", mid):
            raise ValueError(f"bad mutation id {mid!r}")
        if mid in seen:
            raise ValueError(f"duplicate mutation id {mid!r}")
        seen.add(mid)
        if m.get("module") not in golden:
            raise ValueError(f"{mid}: unknown module {m.get('module')!r}")
        if not re.fullmatch(r"[0-9a-f]{64}", golden[m["module"]].get("sha256", "")):
            raise ValueError(f"{mid}: golden source is not pinned to a SHA-256")
        if m.get("category") not in CATEGORIES:
            raise ValueError(f"{mid}: unknown category {m.get('category')!r}")
        if not m.get("description") or not m.get("edits"):
            raise ValueError(f"{mid}: needs a description and at least one edit")
        for e in m["edits"]:
            if not e.get("old") or e.get("new") is None or e["old"] == e["new"]:
                raise ValueError(f"{mid}: edit must replace a non-empty string with a different one")
            if not isinstance(e.get("count"), int) or isinstance(e["count"], bool) or e["count"] < 1:
                raise ValueError(f"{mid}: edit count must be an int >= 1")


def mutation_key(golden_sha256: str, mutation: dict) -> str:
    """Content key: changes if the pinned golden bytes or any edit changes."""
    payload = json.dumps({"golden_sha256": golden_sha256, "edits": mutation["edits"]},
                         sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def apply_edits(text: str, edits: list) -> tuple[str, list[int]]:
    """Apply every edit simultaneously against the ORIGINAL text.

    Each `old` must occur exactly `count` times (non-overlapping), and no two
    edits may touch overlapping spans. Returns (mutated_text, observed_counts).
    """
    spans, observed = [], []
    for i, e in enumerate(edits):
        starts = [m.start() for m in re.finditer(re.escape(e["old"]), text)]
        observed.append(len(starts))
        spans += [(s, s + len(e["old"]), i) for s in starts]
    bad = [(e["old"], e["count"], n) for e, n in zip(edits, observed) if n != e["count"]]
    if bad:
        raise MutationError("replacement_count_mismatch",
                            "; ".join(f"{o!r}: expected {c}, found {n}" for o, c, n in bad))
    spans.sort()
    for (s1, e1, i1), (s2, _, i2) in zip(spans, spans[1:]):
        if s2 < e1:
            raise MutationError("overlapping_edits", f"edits {i1} and {i2} overlap at {s2}")
    out, pos = [], 0
    for s, e, i in spans:
        out += [text[pos:s], edits[i]["new"]]
        pos = e
    out.append(text[pos:])
    mutated = "".join(out)
    if mutated == text:
        raise MutationError("no_change", "edits produced text identical to the golden source")
    return mutated, observed


def decide(result) -> tuple[str, str | None]:
    """Acceptance rule for a verifier result: only a replay-confirmed counterexample."""
    if result.result == FE.COUNTEREXAMPLE:
        if result.is_confirmed_counterexample:
            return ACCEPTED, None
        return REJECTED, "replay_not_confirmed"
    if result.result == FE.EQUIVALENT:
        return REJECTED, "equivalent_mutant"
    return REJECTED, "verifier_unknown"


# ---------------------------------------------------------------- one mutation

def rel(path) -> str:
    path = pathlib.Path(path).resolve()
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def run_mutation(mutation: dict, golden: dict, workdir: pathlib.Path) -> dict:
    g = golden[mutation["module"]]
    gpath = pathlib.Path(g["path"])
    rundir = workdir / "runs" / mutation["id"]
    if rundir.exists():
        shutil.rmtree(rundir)
    rundir.mkdir(parents=True)
    cand = workdir / "candidates" / f"{mutation['id']}.v"
    cand.parent.mkdir(parents=True, exist_ok=True)
    if cand.exists():
        cand.unlink()

    rec = {
        "schema": SCHEMA, "mutation_id": mutation["id"],
        "mutation_key": mutation_key(g["sha256"], mutation),
        "module": mutation["module"], "oc_id": g["oc_id"], "top": g["top"],
        "category": mutation["category"], "description": mutation["description"],
        "rationale": mutation.get("rationale"),
        "golden": {"path": rel(gpath), "sha256_pinned": g["sha256"], "sha256_observed": None},
        "params": g["params"],
        "edits": [dict(e, observed_count=None) for e in mutation["edits"]],
        "candidate": {"path": None, "sha256": None},
        "compile_check": None, "verifier": None,
        "decision": REJECTED, "rejection_reason": None, "detail": None,
    }
    start = time.monotonic()
    try:
        if not gpath.is_file():
            raise MutationError("golden_unavailable", f"{rel(gpath)} not found")
        rec["golden"]["sha256_observed"] = FE.sha256(gpath)
        if rec["golden"]["sha256_observed"] != g["sha256"]:
            raise MutationError("golden_hash_mismatch", "golden bytes differ from the pinned SHA-256")
        text = gpath.read_text()
        try:
            mutated, observed = apply_edits(text, mutation["edits"])
        except MutationError as err:
            if err.reason == "replacement_count_mismatch":
                for e, n in zip(rec["edits"], (text.count(x["old"]) for x in mutation["edits"])):
                    e["observed_count"] = n
            raise
        for e, n in zip(rec["edits"], observed):
            e["observed_count"] = n
        cand.write_text(mutated)
        rec["candidate"] = {"path": rel(cand), "sha256": FE.sha256(cand)}
        if rec["candidate"]["sha256"] == g["sha256"]:
            raise MutationError("no_change", "candidate SHA-256 equals the golden SHA-256")

        # Compile-valid only: the mutant must compile under the harness's own compiler.
        try:
            proc = FE.run_tool(["iverilog", "-g2012", "-t", "null", str(cand)],
                               time.monotonic() + COMPILE_TIMEOUT_S, rundir / "compile.log")
            ok, why = proc.returncode == 0, proc.stderr.strip()[-400:]
        except FE.Unresolved as u:
            ok, why = False, f"{u.reason}: {u.detail}"
        rec["compile_check"] = {"cmd": "iverilog -g2012 -t null <candidate>", "passed": ok}
        if not ok:
            raise MutationError("compile_failure", why)

        v = FE.check_equivalence(gpath, cand, g["top"], None, rundir / "verify",
                                 expected_parameters=g["params"])
        rec["verifier"] = {
            "result": v.result, "reason": v.reason, "error": v.error,
            "tool": v.tool, "timeout_s": v.timeout_s,
            "interface_match": v.interface_match, "params_elaborated": v.params_elaborated,
            "output_bits_compared": v.output_bits_compared,
            "counterexample": v.counterexample, "replay": v.replay,
            "replay_confirmed": v.is_confirmed_counterexample,
            "elapsed_s": v.elapsed_s, "log_dir": rel(v.output_dir),
        }
        rec["decision"], rec["rejection_reason"] = decide(v)
        if rec["decision"] == REJECTED:
            rec["detail"] = f"verifier result {v.result}" + (f" ({v.reason})" if v.reason else "")
    except MutationError as err:
        rec["decision"], rec["rejection_reason"], rec["detail"] = REJECTED, err.reason, err.detail
    rec["elapsed_s"] = round(time.monotonic() - start, 3)
    rec["timestamp"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.parse_args()
    validate_manifest(MANIFEST, GOLDEN)

    records = [run_mutation(m, GOLDEN, WORK) for m in MANIFEST]
    RECORDS.parent.mkdir(parents=True, exist_ok=True)
    RECORDS.write_text("".join(json.dumps(r) + "\n" for r in records))

    for r in records:
        v = r["verifier"] or {}
        print(f"{r['mutation_id']:22s} {r['category']:24s} {r['decision']:8s} "
              f"verifier={v.get('result', '-'):15s} replay_confirmed={v.get('replay_confirmed', '-')}"
              + (f" reason={r['rejection_reason']}" if r["rejection_reason"] else ""))
    n_acc = sum(r["decision"] == ACCEPTED for r in records)
    print(f"\n{n_acc}/{len(records)} accepted -> {rel(RECORDS)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
