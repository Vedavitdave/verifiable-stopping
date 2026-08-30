"""Offline unit tests for compare_arms.py's statistics + layout helpers.

No Ollama, no iverilog, no network. Run:
  cd ~/Documents/URECA/verifiable-stopping/verilog_eval_demo
  python3 -m unittest discover -s tests -p "test_*.py" -v
"""
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import compare_arms as ca  # noqa: E402


class McNemarTestCase(unittest.TestCase):
    def test_no_discordant_pairs_is_p1(self):
        self.assertEqual(ca.mcnemar_exact_p(0, 0), 1.0)

    def test_matches_seed0_escalate_vs_latest(self):
        # b=9 c=2 -> two-sided exact = 2*(C(11,0)+C(11,1)+C(11,2))/2**11 = 2*67/2048
        self.assertAlmostEqual(ca.mcnemar_exact_p(9, 2), 2 * 67 / 2048, places=6)

    def test_symmetric_in_b_and_c(self):
        self.assertEqual(ca.mcnemar_exact_p(3, 8), ca.mcnemar_exact_p(8, 3))

    def test_large_imbalance_is_significant_and_capped(self):
        p = ca.mcnemar_exact_p(15, 1)
        self.assertLess(p, 0.05)
        self.assertLessEqual(p, 1.0)

    def test_even_split_is_p1(self):
        self.assertEqual(ca.mcnemar_exact_p(5, 5), 1.0)


class PairedBCTestCase(unittest.TestCase):
    def test_counts_only_shared_problems(self):
        x = {"a": True, "b": True, "c": False, "only_x": True}
        y = {"a": True, "b": False, "c": True, "only_y": True}
        b, c, n = ca.paired_bc(x, y)
        self.assertEqual((b, c, n), (1, 1, 3))  # b: {b}, c: {c}, n over a/b/c

    def test_all_concordant(self):
        x = {"a": True, "b": False}
        y = {"a": True, "b": False}
        self.assertEqual(ca.paired_bc(x, y), (0, 0, 2))


class MeanSdTestCase(unittest.TestCase):
    def test_single_value_has_no_sd(self):
        d = ca._mean_sd([0.5])
        self.assertEqual(d["mean"], 0.5)
        self.assertIsNone(d["sd"])
        self.assertEqual(d["n"], 1)

    def test_sample_sd(self):
        d = ca._mean_sd([0.4, 0.5, 0.6])
        self.assertAlmostEqual(d["mean"], 0.5)
        self.assertAlmostEqual(d["sd"], 0.1)  # sample sd of [.4,.5,.6]
        self.assertEqual((d["min"], d["max"], d["n"]), (0.4, 0.6, 3))

    def test_ignores_none(self):
        d = ca._mean_sd([None, 1.0, None, 3.0])
        self.assertAlmostEqual(d["mean"], 2.0)
        self.assertEqual(d["n"], 2)

    def test_all_none(self):
        self.assertEqual(ca._mean_sd([None, None])["n"], 0)


class DiscoverSeedDirsTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = pathlib.Path(self._tmp.name)

    def test_seed_layout(self):
        for s in (0, 2, 10):
            (self.root / f"seed{s}" / "latest").mkdir(parents=True)
        found = ca.discover_seed_dirs(self.root)
        self.assertEqual(sorted(found), [0, 2, 10])
        self.assertEqual(found[2], self.root / "seed2")

    def test_legacy_flat_layout_is_seed_0(self):
        for arm in ca.ARMS:
            (self.root / arm).mkdir(parents=True)
        found = ca.discover_seed_dirs(self.root)
        self.assertEqual(list(found), [0])
        self.assertEqual(found[0], self.root)

    def test_seed_layout_wins_over_flat(self):
        (self.root / "seed1" / "latest").mkdir(parents=True)
        (self.root / "latest").mkdir(parents=True)
        self.assertEqual(list(ca.discover_seed_dirs(self.root)), [1])

    def test_empty(self):
        self.assertEqual(ca.discover_seed_dirs(self.root), {})

    def test_ignores_non_seed_dirs(self):
        (self.root / "seedbank" / "latest").mkdir(parents=True)
        (self.root / "seed_3" / "latest").mkdir(parents=True)
        self.assertEqual(ca.discover_seed_dirs(self.root), {})


class VerdictTestCase(unittest.TestCase):
    def test_threshold(self):
        self.assertIn("not significant", ca.verdict(0.06))
        self.assertIn("significant", ca.verdict(0.04))
        self.assertNotIn("not", ca.verdict(0.001))


if __name__ == "__main__":
    unittest.main()
