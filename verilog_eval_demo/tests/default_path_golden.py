"""Default-path record equivalence for run_ace_loop (no success gate).

Runs a fixed set of scripted scenarios (mocked model, mocked verifier) through
`run_ace_loop.run_problem` and normalises the written records (temporary paths only).
`tests/fixtures/default_path_golden.json` was written with this module BEFORE the
formal-gate change; `test_formal_gate.DefaultPathTest` re-runs the scenarios and
requires identical records, so the VerilogEval path is provably unchanged.

    python3 -m verilog_eval_demo.tests.default_path_golden --write   # only to re-baseline
"""
import json
import pathlib
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import run_ace_loop as loop                                  # noqa: E402
from ace import termination as T                             # noqa: E402
from ace import trajectory                                   # noqa: E402
from ace.coordinator import Coordinator, LadderPolicy        # noqa: E402
from test_ace_loop import (REFLECTION_JSON, TELEM, distinct_module, verify_compile_fail,  # noqa: E402
                           verify_functional, verify_pass, verify_timeout)

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "default_path_golden.json"

SCENARIOS = {
    "pass_first": lambda: [verify_pass()],
    "compile_then_pass": lambda: [verify_compile_fail(), verify_pass()],
    "functional_then_pass": lambda: [verify_functional(50), verify_functional(30), verify_pass()],
    "timeout_and_cap": lambda: [verify_functional(50), verify_timeout()] + [verify_functional(40)] * 4,
    "never_solved_saturates": lambda: [verify_functional(50)] * 9,
}
HARD_CAPS = {"timeout_and_cap": 6}


def run_scenario(name: str, root: pathlib.Path, **run_kwargs) -> list:
    """Run one scenario; return every written record with temp paths normalised."""
    prompt = root / "P_prompt.txt"
    prompt.write_text("Implement a module named TopModule\n - input a\n - output b\n")
    paths = (prompt, root / "P_test.sv", root / "P_ref.sv")
    vers = list(SCENARIOS[name]())
    gens = [distinct_module(i) for i in range(len(vers) + 8)]

    def fake_gen(prompt, temperature, **kw):
        return gens.pop(0), dict(TELEM)

    def fake_reflect(prompt, temperature, **kw):
        return REFLECTION_JSON, dict(TELEM)

    def fake_verify(*a, **kw):
        return vers.pop(0) if vers else verify_functional()

    def factory(ctx):
        return Coordinator(ctx, termination=T.Saturation(), action_policy=LadderPolicy(),
                           hard_cap=HARD_CAPS.get(name, 20))

    run_dir = root / "run"
    with patch.object(loop, "problem_paths", return_value=paths), \
         patch.object(loop, "compile_and_simulate", side_effect=fake_verify), \
         patch("ace.actions.ask_model", side_effect=fake_gen), \
         patch("run_escalation_loop.ask_model", side_effect=fake_gen), \
         patch("ace.reflector.ask_model", side_effect=fake_reflect):
        loop.run_problem("P", run_dir=run_dir, run_id="rid", seed=0, temperature=0.0,
                         coordinator_factory=factory, **run_kwargs)
    text = (run_dir / "P" / "trajectory.jsonl").read_text().replace(str(root), "<TMP>")
    return [json.loads(l) for l in text.splitlines() if l.strip()]


def all_scenarios(**run_kwargs) -> dict:
    out = {}
    for name in SCENARIOS:
        with tempfile.TemporaryDirectory() as d:
            out[name] = run_scenario(name, pathlib.Path(d), **run_kwargs)
    return out


if __name__ == "__main__":
    if "--write" not in sys.argv:
        raise SystemExit("pass --write to (re)write the golden fixture")
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    data = all_scenarios()
    FIXTURE.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    print(f"wrote {FIXTURE} ({sum(len(v) for v in data.values())} records)")
