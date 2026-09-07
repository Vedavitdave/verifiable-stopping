"""Live harness validation: two problems, real model, real verifier, automatic checks.

Runs `run_ace_loop` against a live Ollama on exactly two problems -- one that fails
to COMPILE on the first candidate, one that compiles but MISMATCHES -- then checks
every acceptance criterion against the produced trajectories and prints the report.

This is a smoke test, not an experiment. It touches 2 problems with a small hard cap.

Prerequisites (this is why it cannot run in the Cowork workspace VM):
  * ollama serve, with qwen2.5-coder:7b pulled
  * iverilog + vvp on PATH
Optional:
  URECA_OLLAMA_URL=http://<host>:11434/api/generate
  URECA_MODEL=qwen2.5-coder:7b

Usage:
    python3 validate_live.py
    python3 validate_live.py --hard-cap 6 --compile-problem Prob083_mt2015_q4b \
                             --functional-problem Prob102_circuit3
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_ace_loop as loop                            # noqa: E402
from ace import termination as T                       # noqa: E402
from ace import schema                                 # noqa: E402
from ace import trajectory                             # noqa: E402
from ace._reuse import MODEL                           # noqa: E402
from ace.coordinator import Coordinator, LadderPolicy  # noqa: E402
from verilog_pipeline import OLLAMA_URL                 # noqa: E402

REQUIRED_REFLECTION_FIELDS = ("failure_category", "observed_problem", "root_cause",
                              "recommended_change", "confidence")
OK, BAD = "PASS", "FAIL"


# ---------------------------------------------------------------- preflight
def preflight() -> list[tuple[str, bool, str]]:
    out = []
    for tool in ("iverilog", "vvp"):
        p = subprocess.run(["which", tool], capture_output=True, text=True)
        out.append((f"{tool} on PATH", p.returncode == 0, p.stdout.strip() or "MISSING"))
    tags = OLLAMA_URL.replace("/api/generate", "/api/tags")
    try:
        with urllib.request.urlopen(tags, timeout=8) as r:
            names = [m["name"] for m in json.load(r).get("models", [])]
        out.append(("ollama reachable", True, tags))
        out.append((f"model {MODEL} present", MODEL in names,
                    ", ".join(names) if names else "no models"))
    except Exception as exc:
        out.append(("ollama reachable", False, f"{tags}: {exc}"))
        out.append((f"model {MODEL} present", False, "unreachable"))
    return out


# ------------------------------------------------------------------ checks
def check_run(records: list[dict], run_dir: pathlib.Path, problem: str,
              expect_first_stage: str) -> list[tuple[str, bool, str]]:
    c: list[tuple[str, bool, str]] = []
    if not records:
        return [("any iterations recorded", False, "trajectory is empty")]
    first = records[0]

    def gen_calls(r):
        return [x for x in (r.get("generation_calls") or []) if x]

    # 1. live initial generation
    tok = sum((x.get("output_tokens") or 0) for x in gen_calls(first))
    c.append(("live initial-generation call",
              first["coordinator_action"] == "initial_generation" and tok > 0,
              f"action={first['coordinator_action']}, output_tokens={tok}"))

    # the failure mode this problem was chosen for
    got = "compile_error" if not first["compile_ok"] else (
        "pass" if first["pass"] else "functional")
    c.append((f"first candidate is a {expect_first_stage}", got == expect_first_stage,
              f"observed: {got}"))

    failing = [r for r in records if not r.get("pass")]

    # 2. live reflection call
    rc = [r.get("reflection_call") for r in failing if r.get("reflection_call")]
    c.append(("live reflection call", bool(rc) and all(x.get("output_tokens") for x in rc),
              f"{len(rc)} reflection call(s) with real telemetry"))

    # 3. structured reflection parses
    parsed = [r for r in failing if r.get("reflection_parse_ok")]
    complete = [r for r in parsed
                if all(k in (r.get("reflection") or {}) for k in REQUIRED_REFLECTION_FIELDS)]
    c.append(("structured reflection parses",
              len(parsed) == len(failing) and len(complete) == len(parsed),
              f"{len(parsed)}/{len(failing)} parsed, {len(complete)} with all 5 fields"))
    c.append(("reflector produced no RTL",
              not any(r.get("reflection_contained_code") for r in failing),
              f"{sum(1 for r in failing if r.get('reflection_contained_code'))} call(s) leaked code"))

    # 4. coordinator receives updated context
    later = records[1:]
    fed = all(r.get("coordinator_signals", {}).get("primary_failure_signature") is not None
              for r in later)
    c.append(("Coordinator sees updated context", bool(later) and fed,
              f"{len(later)} follow-up decision(s) carried a failure signature"
              if later else "single-iteration run (PASS or cap)"))

    # 5. selected action executed
    c.append(("every selected action executed",
              all("error" not in r for r in records) and all(r.get("candidate_path") for r in records),
              f"{len(records)} iteration(s), 0 errors"))

    # 6. candidates preserved
    cands = sorted((run_dir / problem / "candidates").glob("iter_*.v"))
    c.append(("candidate files preserved", len(cands) == len(records),
              f"{len(cands)} file(s) for {len(records)} iteration(s)"))

    # 7. raw verifier output stored
    raw_ok = all((r["compile_output"] if not r["compile_ok"] else r["sim_output"]) not in (None, "")
                 for r in records)
    c.append(("raw verifier output stored", raw_ok, "full compile/sim text on every record"))

    # 8. bounded output entered the prompt
    b = [r for r in failing if r.get("verifier_output_bounded")]
    within = all(r["verifier_output_bounded_chars"] <= 2000 + 64 for r in b)
    c.append(("bounded verifier output used in prompts", len(b) == len(failing) and within,
              f"{len(b)}/{len(failing)} bounded, max "
              f"{max((r['verifier_output_bounded_chars'] for r in b), default=0)} chars"))

    # 9. telemetry
    calls = [x for r in records for x in gen_calls(r)] + \
            [r["reflection_call"] for r in failing if r.get("reflection_call")]
    full = [x for x in calls if x.get("input_tokens") is not None
            and x.get("output_tokens") is not None and x.get("wall_latency_s") is not None]
    c.append(("token + latency telemetry on every call", len(full) == len(calls),
              f"{len(full)}/{len(calls)} call(s) fully instrumented"))

    # 10. context before/after
    c.append(("context-before / context-after present",
              all(r.get("context_before") is not None and r.get("context_after") is not None
                  for r in records)
              and any(r["context_before"] != r["context_after"] for r in records),
              "present on every iteration and observably changing"))
    return c


def check_terminal(all_records: list[dict], iterations_: list[dict],
                   terminal: dict | None, summary: dict) -> list[tuple[str, bool, str]]:
    """The terminal event, the record-type split, and the monotonic rung."""
    c: list[tuple[str, bool, str]] = []
    c.append(("every record declares a record_type",
              all("record_type" in r for r in all_records),
              f"{len(all_records)} record(s)"))
    n_term = sum(1 for r in all_records if r.get("record_type") == "termination")
    c.append(("exactly one terminal record", n_term == 1 and terminal is not None,
              f"{n_term} terminal, {len(iterations_)} iteration(s)"))
    c.append(("terminal event is not an evaluated candidate",
              len(all_records) == len(iterations_) + 1
              and all(k not in (terminal or {}) for k in ("candidate_path", "metric")),
              f"{len(all_records)} records = {len(iterations_)} candidates + 1 terminal"))
    if terminal:
        c.append(("terminal carries reason, best candidate and counts",
                  all(k in terminal for k in ("termination_reason", "best_metric",
                                              "best_candidate_path", "attempted_candidates",
                                              "context_final")),
                  f"reason={terminal.get('termination_reason')}"))
        c.append(("terminal reason matches the summary",
                  terminal.get("termination_reason") == summary.get("termination_reason"),
                  f"{terminal.get('termination_reason')!r}"))
    # --- the FROZEN schema contract, checked against live records --------------
    def contract(records, req, opt, label):
        bad = []
        for r in records:
            missing, unexpected = schema.check(r, req, opt)
            if missing or unexpected:
                bad.append((label, sorted(missing), sorted(unexpected)))
        return bad

    problems = contract(iterations_, schema.ITERATION_REQUIRED,
                        schema.ITERATION_OPTIONAL, "iteration")
    if terminal:
        problems += contract([terminal], schema.TERMINAL_REQUIRED,
                             schema.TERMINAL_OPTIONAL, "terminal")
    ctxs = ([r["context_before"] for r in iterations_]
            + [r["context_after"] for r in iterations_]
            + ([terminal["context_final"]] if terminal else []))
    problems += contract(ctxs, schema.CONTEXT_REQUIRED, schema.CONTEXT_OPTIONAL, "context")
    calls = [c for r in iterations_ for c in (r.get("generation_calls") or [])]
    calls += [r["reflection_call"] for r in iterations_ if r.get("reflection_call")]
    problems += contract(calls, schema.TELEMETRY_REQUIRED, schema.TELEMETRY_OPTIONAL,
                         "telemetry")
    atts = [a for r in iterations_ for a in r.get("generation_attempts", [])]
    problems += contract(atts, schema.GENERATION_ATTEMPT_REQUIRED,
                         schema.GENERATION_ATTEMPT_OPTIONAL, "attempt")
    provs = [pv for a in atts for pv in a.get("seed_provenance", [])]
    provs += [r["reflection_seed_provenance"] for r in iterations_
              if r.get("reflection_seed_provenance")]
    problems += contract(provs, schema.SEED_PROVENANCE_REQUIRED,
                         schema.SEED_PROVENANCE_OPTIONAL, "seed_provenance")
    c.append((f"frozen schema v{schema.VERSION} contract holds", not problems,
              f"{len(iterations_)} iteration + 1 terminal + {len(ctxs)} context + "
              f"{len(calls)} call + {len(atts)} attempt records"
              if not problems else f"violations: {problems[:2]}"))

    # --- duplicates must never have consumed a candidate slot -------------------
    dups = sum(a["duplicate"] for r in iterations_ for a in r.get("generation_attempts", []))
    c.append(("no duplicate consumed a candidate slot",
              all(r["candidate_path"] and r["metric"] for r in iterations_),
              f"{len(iterations_)} evaluated candidate(s), {dups} duplicate "
              f"generation(s) routed instead"))
    if terminal and terminal.get("failed_generation"):
        fg = terminal["failed_generation"]
        c.append(("exhausted generation recorded on the terminal event",
                  fg.get("reason") is not None and bool(fg.get("generation_attempts")),
                  f"{fg.get('reason')}, {len(fg.get('generation_attempts', []))} attempt(s), "
                  f"{len(fg.get('generation_calls', []))} call(s) charged"))

    # --- seed scheme v2: policy-independent, reproducible ----------------------
    from ace.seeds import SEED_SCHEME_VERSION, derive_seed
    c.append((f"seed scheme v{SEED_SCHEME_VERSION} on every record",
              all(r.get("seed_scheme_version") == SEED_SCHEME_VERSION
                  for r in iterations_),
              f"{len(provs)} provenance record(s)"))
    mismatched = [pv for pv in provs
                  if derive_seed(base_seed=pv["base_seed"], problem_id=pv["problem_id"],
                                 stream=pv["stream"],
                                 invocation_index=pv["action_invocation_index"],
                                 retry_index=pv["retry_index"], role=pv["role"])
                  != pv["derived_seed"]]
    c.append(("every derived seed reproduces from its provenance", not mismatched,
              f"{len(provs) - len(mismatched)}/{len(provs)} re-derived exactly"))
    seeds_seen = {(pv["stream"], pv["action_invocation_index"], pv["retry_index"]):
                  pv["derived_seed"] for pv in provs}
    c.append(("no seed collision across distinct keys",
              len(set(seeds_seen.values())) == len(seeds_seen),
              f"{len(seeds_seen)} distinct key(s)"))

    rungs = [r.get("current_rung") for r in iterations_]
    c.append(("rung is monotonic and logged per iteration",
              all(r is not None for r in rungs) and rungs == sorted(rungs),
              f"rungs {rungs}"))
    # A rung's entry action runs ONCE on entry (the rung is monotonic, so each rung is
    # entered at most once). Under D-28 it may ALSO run as a diversity retry, which is
    # the point of option (c): the single retry is spent on the entry action rather
    # than on repeating the steady action that just failed to diversify. So the two
    # cases are counted separately rather than lumped into "at most once".
    entry_actions = ("reset_resample", "reason_then_generate")
    on_entry = {a: sum(1 for r in iterations_ for att in r.get("generation_attempts", [])
                       if att["action"] == a and not att["diversity_retry"])
                for a in entry_actions}
    c.append(("each rung entry action ran once on entry",
              all(v <= 1 for v in on_entry.values()), str(on_entry)))

    retries = [att for r in iterations_ for att in r.get("generation_attempts", [])
               if att["diversity_retry"]]
    if terminal and terminal.get("failed_generation"):
        retries += [a for a in terminal["failed_generation"]["generation_attempts"]
                    if a["diversity_retry"]]
    c.append(("every diversity retry used a rung entry action",
              all(a["action"] in entry_actions for a in retries),
              f"{len(retries)} retry/retries: "
              f"{[a['action'] for a in retries] or 'none'}"))

    declared = (terminal or {}).get("diversity_retries")
    c.append(("retry count matches the terminal record",
              declared is None or declared == len(retries),
              f"terminal says {declared}, attempts show {len(retries)}"))
    return c


def token_table(records: list[dict]) -> tuple[list[tuple], int]:
    rows, total = [], 0
    for r in records:
        for x in (r.get("generation_calls") or []):
            if not x:
                continue
            i, o = x.get("input_tokens") or 0, x.get("output_tokens") or 0
            rows.append((r["iteration"], x.get("call_type", "generate"), i, o,
                         x.get("wall_latency_s")))
            total += i + o
        rc = r.get("reflection_call")
        if rc:
            i, o = rc.get("input_tokens") or 0, rc.get("output_tokens") or 0
            rows.append((r["iteration"], "reflect", i, o, rc.get("wall_latency_s")))
            total += i + o
    return rows, total


def checksums_unchanged() -> tuple[bool, str]:
    man = json.loads((HERE / "tests" / "benchmark_manifest.json").read_text())
    bad = [n for n, h in man["files"].items()
           if hashlib.sha256((HERE / "problems" / n).read_bytes()).hexdigest() != h]
    return not bad, f"{len(man['files'])} files verified" if not bad else f"CHANGED: {bad[:5]}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compile-problem", default="Prob083_mt2015_q4b")
    ap.add_argument("--functional-problem", default="Prob102_circuit3")
    ap.add_argument("--hard-cap", type=int, default=6)
    ap.add_argument("--saturation-n", type=int, default=5)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--out-root", type=pathlib.Path,
                    default=HERE.parent / "results" / "ace_live")
    args = ap.parse_args(argv)

    print("=" * 78)
    print("LIVE HARNESS VALIDATION")
    print("=" * 78)
    print(f"model      {MODEL}\nendpoint   {OLLAMA_URL}")
    from ace.seeds import SEED_SCHEME_VERSION as _SSV
    print(f"policy     saturation(n={args.saturation_n}), hard cap {args.hard_cap}, "
          f"base seed {args.seed}, temperature {args.temperature}")
    print(f"schema     trajectory v{loop.TRAJECTORY_SCHEMA_VERSION}, "
          f"seed scheme v{_SSV} (policy-independent per-action streams)\n")

    print("-- preflight " + "-" * 64)
    pf = preflight()
    for name, ok, detail in pf:
        print(f"  [{OK if ok else BAD}] {name:<34} {detail}")
    if not all(ok for _, ok, _ in pf):
        print("\npreflight failed -- start `ollama serve` and ensure iverilog is installed")
        return 2

    def factory(ctx):
        return Coordinator(ctx, termination=T.Saturation(args.saturation_n),
                           action_policy=LadderPolicy(), hard_cap=args.hard_cap)

    run_id = "live-" + loop.new_run_id()
    run_dir = args.out_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    print(f"\nrun directory: {run_dir}")

    plan = [(args.compile_problem, "compile_error"), (args.functional_problem, "functional")]
    all_ok, grand_total = True, 0
    terminations: list[tuple[str, str]] = []

    for problem, expect in plan:
        print("\n" + "=" * 78)
        print(f"{problem}   (expecting a {expect} on the first candidate)")
        print("=" * 78)
        summary = loop.run_problem(problem, run_dir=run_dir, run_id=run_id, seed=args.seed,
                                   temperature=args.temperature, coordinator_factory=factory)
        traj = run_dir / problem / "trajectory.jsonl"
        # iterations() excludes the terminal event, which carries no candidate,
        # metric or model calls and must never be counted as an evaluated candidate
        records = trajectory.iterations(traj)
        terminal = trajectory.terminal(traj)
        all_records = trajectory.read_records(traj)

        print("\n-- action sequence " + "-" * 58)
        print(f"  {'it':<3}{'rung':<5}{'action':<22}{'why':<40}{'outcome':<22}"
              f"{'vs best':<14}streak")
        for r in records:
            atts = r.get("generation_attempts", [])
            if len(atts) > 1:
                chain = " -> ".join(
                    f"{a['action']}@r{a['rung']}{'(dup)' if a['duplicate'] else ''}"
                    f"{'[retry]' if a['diversity_retry'] else ''}" for a in atts)
                print(f"      routed: {chain}")
            m, ca = r.get("metric") or {}, r.get("context_after") or {}
            out = "PASS" if r.get("pass") else (
                f"{m.get('tier_name','?')} {m['mismatch_frac']:.3f}"
                if m.get("mismatch_frac") is not None else m.get("tier_name", "?"))
            print(f"  {r['iteration']:<3}{r.get('current_rung','?'):<5}"
                  f"{r['coordinator_action']:<22}"
                  f"{r['coordinator_reason'][:38]:<40}{out:<22}"
                  f"{str(ca.get('improvement_from_best')):<14}{ca.get('no_improvement_streak')}")

        terminations.append((problem, summary["termination_reason"]))
        print(f"\n  result: {'SOLVED' if summary['solved'] else 'not solved'} "
              f"after {summary['iterations']} iteration(s)")
        print(f"  termination_reason: {summary['termination_reason']}")
        if summary.get("best_metric"):
            bm = summary["best_metric"]
            print(f"  best: {bm['tier_name']}"
                  + (f" {bm['mismatch_frac']:.3f}" if bm.get("mismatch_frac") is not None else ""))

        print("\n-- tokens per model call " + "-" * 52)
        rows, total = token_table(records)
        print(f"  {'it':<4}{'call':<24}{'in':>8}{'out':>8}{'latency s':>12}")
        for it, kind, i, o, lat in rows:
            print(f"  {it:<4}{kind:<24}{i:>8}{o:>8}{(f'{lat:.2f}' if lat else '-'):>12}")
        print(f"  {'':<4}{'TOTAL':<24}{'':>8}{'':>8}{total:>12} tokens")
        grand_total += total

        print("\n-- checks " + "-" * 67)
        checks = check_run(records, run_dir, problem, expect)
        checks += check_terminal(all_records, records, terminal, summary)
        for name, ok, detail in checks:
            all_ok &= ok
            print(f"  [{OK if ok else BAD}] {name:<42} {detail}")

    print("\n" + "=" * 78)
    ok, detail = checksums_unchanged()
    all_ok &= ok
    print(f"  [{OK if ok else BAD}] {'benchmark checksums unchanged':<42} {detail}")
    print("\n  termination causes:")
    for pid, reason in terminations:
        by_sat = reason and reason.startswith("saturated")
        print(f"    {pid:<28} {reason}"
              f"{'   <- saturation (the policy under test)' if by_sat else ''}")
    print(f"\n  grand total tokens across both problems: {grand_total:,}")
    print(f"  overall: {'ALL CHECKS PASSED' if all_ok else 'SOME CHECKS FAILED'}")
    print(f"  artifacts: {run_dir}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
