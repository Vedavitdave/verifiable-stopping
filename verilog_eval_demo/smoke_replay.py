"""Offline smoke test: the real harness, the real verifier, replayed model output.

WHAT THIS IS AND IS NOT
-----------------------
It runs the ACE harness end to end against the REAL iverilog/vvp verifier and the
REAL official VerilogEval testbench and reference, but the Generator and Reflector
are REPLAYED from candidates and reflections already stored in the legacy corpus
instead of calling Ollama. It therefore proves the control layer -- coordinator
decisions, context evolution, metric ranking, repeat detection, termination,
logging -- without needing a GPU or a model server.

It does NOT prove anything about model behaviour, and it is not an experiment.
A live-model smoke test needs Ollama, which is reachable from the NSCC node and
from the laptop shell, but not from the desktop workspace VM.

    python3 smoke_replay.py --problem Prob085_shift4 \
        --replay-from ../results/escalation/seed0/escalate --termination saturation
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
from unittest.mock import patch

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run_ace_loop as loop                            # noqa: E402
from ace import termination as T                       # noqa: E402
from ace.coordinator import Coordinator, LadderPolicy  # noqa: E402

TELEM = {"call_type": "replay", "input_tokens": None, "output_tokens": None,
         "total_duration_ns": None, "eval_duration_ns": None, "wall_latency_s": 0.0}


def load_replay(replay_dir: pathlib.Path, problem_id: str):
    """Stored candidates in trial order, and stored reflection texts if present."""
    cdir = replay_dir / problem_id / "candidates"
    cands = [p.read_text() for p in sorted(cdir.glob("trial_*.v"))]
    reflections = []
    traj = replay_dir / problem_id / "trajectory.jsonl"
    if traj.exists():
        for line in traj.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("reflection_raw"):
                    reflections.append(r["reflection_raw"])
    return cands, reflections


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--problem", required=True)
    ap.add_argument("--replay-from", type=pathlib.Path,
                    default=HERE.parent / "results" / "escalation" / "seed0" / "escalate")
    ap.add_argument("--termination", choices=T.POLICY_NAMES, default="saturation")
    ap.add_argument("--termination-n", type=int, default=None)
    ap.add_argument("--hard-cap", type=int, default=20)
    ap.add_argument("--out-root", type=pathlib.Path,
                    default=HERE.parent / "results" / "ace_smoke")
    args = ap.parse_args(argv)

    cands, reflections = load_replay(args.replay_from, args.problem)
    if not cands:
        print(f"no stored candidates under {args.replay_from}/{args.problem}", file=sys.stderr)
        return 2
    print(f"replaying {len(cands)} stored candidate(s), {len(reflections)} reflection(s)")

    gi, ri = iter(range(10**6)), iter(range(10**6))

    def fake_generate(prompt, temperature, **kw):
        i = next(gi)
        # once the stored candidates run out, repeat the last one -- which is exactly
        # the cycling behaviour the corpus shows, and exercises repeat detection
        return cands[min(i, len(cands) - 1)], dict(TELEM)

    def fake_reflect(prompt, temperature, **kw):
        i = next(ri)
        if reflections:
            return reflections[min(i, len(reflections) - 1)], dict(TELEM)
        return json.dumps({"failure_category": "functional", "observed_problem": "replayed",
                           "root_cause": "replayed", "recommended_change": "replayed",
                           "confidence": 0.5}), dict(TELEM)

    def factory(ctx):
        return Coordinator(ctx, termination=T.build(args.termination, n=args.termination_n),
                           action_policy=LadderPolicy(), hard_cap=args.hard_cap)

    run_id = "smoke-" + loop.new_run_id()
    run_dir = args.out_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)

    with patch("ace.actions.ask_model", side_effect=fake_generate), \
         patch("run_escalation_loop.ask_model", side_effect=fake_generate), \
         patch("ace.reflector.ask_model", side_effect=fake_reflect):
        summary = loop.run_problem(args.problem, run_dir=run_dir, run_id=run_id,
                                   seed=0, temperature=0.0, coordinator_factory=factory)

    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
