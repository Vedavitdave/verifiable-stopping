"""Seed scheme v2: deterministic, policy-independent per-action seed streams.

The bug this prevents was observed live: seeds derived from the global iteration
number meant a policy that skipped an iteration got a different sample. The same
`reset_resample` gave a compile failure at one iteration index and a PASS at another,
which looked like a policy win and was not.
"""
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import run_ace_loop as loop                            # noqa: E402
from ace import schema, termination as T, trajectory   # noqa: E402
from ace.coordinator import Coordinator, LadderPolicy  # noqa: E402
from ace.seeds import (                                # noqa: E402
    ROLE_GENERATOR, ROLE_REFLECTOR, SEED_SCHEME_VERSION, SeedBook, derive_seed,
)
from tests.test_ace_loop import (                      # noqa: E402
    MODULE, REFLECTION_JSON, TELEM, distinct_module, verify_functional, verify_pass,
)

KEY = dict(base_seed=0, problem_id="Prob083", stream="reset_resample",
           invocation_index=1, retry_index=0, role=ROLE_GENERATOR)


# =========================================================== E, F, D: the function
class DerivationTest(unittest.TestCase):
    def test_E_same_key_same_seed(self):
        self.assertEqual(derive_seed(**KEY), derive_seed(**KEY))

    def test_D_different_retry_indices_differ(self):
        seeds = {derive_seed(**{**KEY, "retry_index": r}) for r in range(5)}
        self.assertEqual(len(seeds), 5)

    def test_F_every_key_component_changes_the_seed(self):
        base = derive_seed(**KEY)
        for field, other in (("base_seed", 1), ("problem_id", "Prob102"),
                             ("stream", "repair_in_place"), ("invocation_index", 2),
                             ("retry_index", 1), ("role", ROLE_REFLECTOR)):
            self.assertNotEqual(derive_seed(**{**KEY, field: other}), base,
                                f"changing {field} did not change the seed")

    def test_seed_is_in_the_backend_range(self):
        for i in range(200):
            s = derive_seed(**{**KEY, "invocation_index": i})
            self.assertGreaterEqual(s, 0)
            self.assertLess(s, 2 ** 31)

    def test_does_not_use_builtin_hash(self):
        """Python's built-in hash() is randomised per process (PYTHONHASHSEED), so a
        seed derived from it would not reproduce. Checked on the AST, not the text --
        the module's own prose mentions it."""
        import ast
        src = (pathlib.Path(__file__).resolve().parent.parent / "ace" / "seeds.py").read_text()
        tree = ast.parse(src)
        called = {n.func.id for n in ast.walk(tree)
                  if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        self.assertNotIn("hash", called, "seeds.py calls the built-in hash()")
        self.assertIn("sha256", src)


# ================================================================ G: cross-process
class CrossProcessTest(unittest.TestCase):
    def test_G_stable_across_separate_python_processes(self):
        demo = pathlib.Path(__file__).resolve().parent.parent
        code = (f"import sys; sys.path.insert(0, {str(demo)!r});"
                "from ace.seeds import derive_seed;"
                f"print(derive_seed(**{KEY!r}))")
        outs = set()
        for env_hashseed in ("0", "1", "random"):
            r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                               text=True, env={"PYTHONHASHSEED": env_hashseed,
                                               "PATH": "/usr/bin:/bin"})
            self.assertEqual(r.returncode, 0, r.stderr)
            outs.add(r.stdout.strip())
        self.assertEqual(len(outs), 1, f"seed varied across processes: {outs}")
        self.assertEqual(outs.pop(), str(derive_seed(**KEY)))


# ======================================================= A, B, C: policy independence
class SeedBookTest(unittest.TestCase):
    def test_counters_are_per_action_not_per_iteration(self):
        b = SeedBook(base_seed=0, problem_id="P")
        for a in ("initial_generation", "repair_in_place", "repair_in_place",
                  "reset_resample", "reason_then_generate", "reason_then_generate"):
            b.next_invocation(a)
        self.assertEqual(b.action_invocations, {
            "initial_generation": 1, "repair_in_place": 2,
            "reset_resample": 1, "reason_then_generate": 2})

    def test_A_first_reset_seed_is_the_same_whenever_it_is_reached(self):
        """Reached after 1 repair, or after 4 -- the first reset is invocation 1 either
        way, so it draws the same sample."""
        early = SeedBook(base_seed=0, problem_id="P")
        early.next_invocation("repair_in_place")
        i = early.next_invocation("reset_resample")
        s_early, _ = early.generation("reset_resample", i)

        late = SeedBook(base_seed=0, problem_id="P")
        for _ in range(4):
            late.next_invocation("repair_in_place")
        j = late.next_invocation("reset_resample")
        s_late, _ = late.generation("reset_resample", j)

        self.assertEqual(i, j, 1)
        self.assertEqual(s_early, s_late)

    def test_B_skipping_a_duplicate_repair_does_not_move_the_next_reset(self):
        with_repair = SeedBook(base_seed=0, problem_id="P")
        with_repair.next_invocation("repair_in_place")     # a repair that got routed
        s_with, _ = with_repair.generation(
            "reset_resample", with_repair.next_invocation("reset_resample"))

        without = SeedBook(base_seed=0, problem_id="P")
        s_without, _ = without.generation(
            "reset_resample", without.next_invocation("reset_resample"))
        self.assertEqual(s_with, s_without)

    def test_C_extra_reflection_calls_do_not_shift_generation_seeds(self):
        quiet = SeedBook(base_seed=0, problem_id="P")
        s_quiet, _ = quiet.generation("repair_in_place",
                                      quiet.next_invocation("repair_in_place"))

        chatty = SeedBook(base_seed=0, problem_id="P")
        for h in ("h1", "h2", "h3"):
            chatty.reflection(h)
        s_chatty, _ = chatty.generation("repair_in_place",
                                        chatty.next_invocation("repair_in_place"))
        self.assertEqual(s_quiet, s_chatty)

    def test_reflection_seed_is_keyed_on_the_candidate(self):
        a = SeedBook(base_seed=0, problem_id="P")
        b = SeedBook(base_seed=0, problem_id="P")
        b.reflection("other")                    # b made an unrelated call first
        self.assertEqual(a.reflection("cand")[0], b.reflection("cand")[0])

    def test_repeat_reflections_on_one_candidate_differ(self):
        b = SeedBook(base_seed=0, problem_id="P")
        self.assertNotEqual(b.reflection("cand")[0], b.reflection("cand")[0])

    def test_generation_and_reflection_streams_are_independent(self):
        b = SeedBook(base_seed=0, problem_id="P")
        self.assertNotEqual(b.generation("repair_in_place", 1)[0], b.reflection("x")[0])


# ============================================== A, B end to end, through the real loop
class PolicyIndependenceTest(unittest.TestCase):
    """Two policies reaching the same numbered invocation must get the same seed."""

    def _run(self, termination, tag, gen):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        root = pathlib.Path(tmp.name)
        (root / "P_prompt.txt").write_text("module named TopModule\n - input a\n - output b\n")
        paths = (root / "P_prompt.txt", root / "t.sv", root / "r.sv")
        with patch.object(loop, "problem_paths", return_value=paths), \
             patch.object(loop, "compile_and_simulate",
                          side_effect=lambda *a, **k: verify_functional(50)), \
             patch("ace.actions.ask_model", side_effect=gen), \
             patch("ace.reflector.ask_model",
                   side_effect=lambda p, t, **k: (REFLECTION_JSON, dict(TELEM))):
            loop.run_problem("P", run_dir=root / tag, run_id="r", seed=0, temperature=0.0,
                             coordinator_factory=lambda c: Coordinator(
                                 c, termination=termination,
                                 action_policy=LadderPolicy(), hard_cap=12))
        return trajectory.iterations(root / tag / "P" / "trajectory.jsonl")

    def test_two_policies_agree_on_every_numbered_invocation(self):
        i = {"n": 0}

        def gen(p, t, **k):
            i["n"] += 1
            return distinct_module(i["n"]), dict(TELEM)

        short = self._run(T.FixedBudget(3), "short", gen)
        i["n"] = 0
        long_ = self._run(T.Saturation(6), "long", gen)

        def seed_map(its):
            out = {}
            for r in its:
                for a in r["generation_attempts"]:
                    out[(a["action"], a["action_invocation_index"], a["retry_index"])] = \
                        a["seed"]
            return out

        a, b = seed_map(short), seed_map(long_)
        shared = set(a) & set(b)
        self.assertTrue(shared, "the two policies shared no invocation")
        self.assertGreater(len(long_), len(short), "policies did not diverge in length")
        for k in sorted(shared):
            self.assertEqual(a[k], b[k], f"seed differs for {k}")


# ======================================================================== H: contract
class ProvenanceContractTest(unittest.TestCase):
    def test_H_provenance_satisfies_the_schema_contract(self):
        b = SeedBook(base_seed=7, problem_id="P")
        _, gp = b.generation("reset_resample", 1, 2)
        _, rp = b.reflection("abc")
        for pv in (gp.to_dict(), rp.to_dict()):
            missing, unexpected = schema.check(pv, schema.SEED_PROVENANCE_REQUIRED,
                                               schema.SEED_PROVENANCE_OPTIONAL)
            self.assertEqual((missing, unexpected), (set(), set()))
            self.assertEqual(pv["seed_scheme_version"], SEED_SCHEME_VERSION)


if __name__ == "__main__":
    unittest.main()
