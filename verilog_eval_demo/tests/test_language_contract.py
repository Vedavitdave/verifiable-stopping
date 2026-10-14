"""Regression fixtures for the pilot-a-r1 bitscan incompatibility (D-86, diagnosis).

pilot-a-r1: three bitscan candidates passed Icarus, then Yosys failed to ELABORATE the candidate
("ERROR: Can't resolve task name `\\break'"), so no equivalence verdict existed and the gate halted
each run as success_gate_unresolved. These tests pin that behaviour with real tools so that any
proposed fix is checked against it. They document formal_gate/v1 as it is; they change nothing.

Offline layer: fixture hashes and contents. Real-tool layer (skipped without Icarus/Yosys):
  - a `break` candidate passes the package's Icarus test AND is correct on all 2^16 inputs under
    Icarus semantics, yet Yosys cannot elaborate it -> UNKNOWN/tool_error -> v1 decision
    halt_unresolved (the pilot-a-r1 outcome);
  - the same behaviour without a jump statement -> EQUIVALENT -> accept;
  - the construct probe reproduces the split (break: Icarus only).
"""
import hashlib
import json
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import formal_equivalence as FE          # noqa: E402
import formal_gate as FG                  # noqa: E402
import pilot_diagnostics as PD            # noqa: E402
import task_packager as TP                # noqa: E402

FIX = pathlib.Path(__file__).resolve().parent / "fixtures" / "language_contract"
MANIFEST = json.loads((FIX / "manifest.json").read_text())
HAVE_TOOLS = all(shutil.which(t) for t in ("iverilog", "vvp", "yosys"))
SPEC = TP.HERE / "task_specs" / "oc02_bitscan.json"
HAVE_SOURCE = (TP.ROOT / TP.load_spec(SPEC)["provenance"]["local_file"]).is_file()
TID = "oc02_bitscan"


PILOT = {rel: meta for rel, meta in MANIFEST["files"].items() if rel.startswith("pilot_a_r1/")}
BATCH = TP.ROOT / "results" / "ace" / "pilot_batch_a" / "pilot-a-r1"


class FixtureIntegrityTest(unittest.TestCase):
    def test_hashes_match_manifest(self):
        for rel, meta in MANIFEST["files"].items():
            self.assertEqual(hashlib.sha256((FIX / rel).read_bytes()).hexdigest(), meta["sha256"], rel)

    def test_pilot_fixtures_are_the_recorded_candidates(self):
        self.assertEqual(len(PILOT), 4)
        for rel, meta in PILOT.items():
            self.assertEqual(meta["sha256"], meta["recorded_candidate_hash"], rel)
            src = (FIX / rel).read_text()
            if meta["role"] == "pilot_break_candidate":
                self.assertTrue(PD.find_construct(src, "break", "keyword"), rel)
            else:
                self.assertEqual(PD.find_construct(src, "break", "keyword"), [], rel)
                self.assertTrue(PD.find_construct(src, "$clog2", "system_function"), rel)

    @unittest.skipUnless(BATCH.is_dir(), "pilot-a-r1 batch not present locally")
    def test_pilot_fixtures_match_the_batch_records(self):
        for rel, meta in PILOT.items():
            for occ in meta["occurrences"]:
                traj = BATCH / occ["run"] / "trajectory.jsonl"
                rec = next(json.loads(l) for l in traj.read_text().splitlines()
                           if json.loads(l).get("iteration") == occ["iteration"]
                           and json.loads(l).get("record_type") == "iteration")
                self.assertEqual(rec["candidate_hash"], meta["sha256"], (rel, occ))
                self.assertEqual(rec["formal_gate"]["decision"], meta["recorded_gate_decision"], (rel, occ))
                self.assertEqual(rec["sim_pass"], meta["recorded_icarus_pinned_pass"], (rel, occ))
                cand = traj.parent / "candidates" / pathlib.Path(rec["candidate_path"]).name
                self.assertEqual(cand.read_bytes(), (FIX / rel).read_bytes(), (rel, occ))

    def test_token_scan_ignores_comments_strings_and_escaped_identifiers(self):
        src = ('// break\n/* break; */ wire \\break ; reg break_count; '
               'initial $display("break"); always @* begin break; end')
        self.assertEqual(PD.find_construct(src, "break", "keyword"), [2])
        self.assertEqual(PD.find_construct(src, "$display", "system_function"), [2])

    def test_fixture_roles(self):
        brk = (FIX / "bitscan_break_reconstructed.v").read_text()
        ctl = (FIX / "bitscan_nobreak_control.v").read_text()
        self.assertIn("break;", brk)
        self.assertNotIn("break", ctl)
        self.assertIn("RECONSTRUCTED", brk)               # never passed off as a pilot candidate
        self.assertGreaterEqual(len(list((FIX / "probe").glob("*.v"))), 10)


def _detail(v, ex, f) -> str:
    """Everything the checkers said, bounded, for assertion messages."""
    def cut(s, n=600):
        s = s or ""
        return s if len(s) <= n else s[:n] + f"... [{len(s)} chars]"
    return json.dumps({
        "icarus": {"compile_ok": v.get("compile_ok"), "passed": v.get("passed"),
                   "mismatches": v.get("mismatches"), "sim_timed_out": v.get("sim_timed_out"),
                   "compile_output": cut(v.get("compile_output")), "sim_output": cut(v.get("sim_output"))},
        "exhaustive": {k: ex.get(k) for k in ("ok", "error", "distinguishing_share", "mismatched_samples")},
        "formal": {"result": f.get("result"), "reason": f.get("reason"), "error": cut(f.get("error"))},
    }, indent=1, default=str)


class _RealToolBase(unittest.TestCase):
    """Shared real-tool setup: a fresh v2 bitscan package and per-fixture work directories."""

    @classmethod
    def setUpClass(cls):
        import package_validation as PV
        from verilog_pipeline import compile_and_simulate
        cls.tmp = pathlib.Path(tempfile.mkdtemp())
        TP.build(SPEC, cls.tmp / "pkg")
        cls.pkg = cls.tmp / "pkg"
        cls.ref, cls.test = cls.pkg / f"{TID}_ref.sv", cls.pkg / f"{TID}_test.sv"
        cls.iface = TP.interface_of(TP.load_spec(SPEC))
        cls.gate = FG.FormalGate(FG.TaskGateSpec.load(cls.pkg / f"{TID}_gate.json", cls.ref))
        cls.PV = PV
        cls.sim = staticmethod(compile_and_simulate)   # a plain function, not a method

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def run_all(self, name):
        """Test setup only: each fixture gets its own existing work directory, and Icarus writes
        to an explicit sim.vvp inside it. Production checkers are called unchanged."""
        cand = FIX / name
        w = self.tmp / pathlib.Path(name).stem
        w.mkdir(parents=True, exist_ok=False)
        v = self.sim(cand, self.test, self.ref, w / "sim.vvp")
        ex = self.PV.exhaustive(cand, self.ref, self.iface, w / "exhaustive")
        f = self.gate.check(cand, w / "formal")
        self.detail = _detail(v, ex, f)
        return v, ex, f


@unittest.skipUnless(HAVE_TOOLS and HAVE_SOURCE, "needs Icarus, Yosys and the pinned bitscan source")
class BreakCandidateRealToolTest(_RealToolBase):

    def test_break_candidate_reproduces_the_pilot_halt(self):
        v, ex, f = self.run_all("bitscan_break_reconstructed.v")
        d = self.detail
        self.assertTrue(v["passed"], "Icarus must pass the pinned test\n" + d)
        self.assertTrue(ex["ok"], d)
        self.assertEqual(ex["distinguishing_share"], 0.0, d)          # correct on every input under Icarus
        self.assertEqual((f["result"], f["reason"]), (FE.UNKNOWN, "tool_error"), d)   # "UNKNOWN/TIMEOUT"
        self.assertIn("elaboration of candidate failed", f["error"] or "", d)
        self.assertIn("break", f["error"] or "", d)
        out = FG.adjudicate(v, f)
        self.assertEqual((out.decision, out.halt_reason), (FG.HALT_UNRESOLVED, FG.TERMINATION_UNRESOLVED), d)

    def test_control_without_jump_statement_is_accepted(self):
        v, ex, f = self.run_all("bitscan_nobreak_control.v")
        d = self.detail
        self.assertTrue(v["passed"], d)
        self.assertTrue(ex["ok"], d)
        self.assertEqual(ex["distinguishing_share"], 0.0, d)
        self.assertEqual(f["result"], FE.EQUIVALENT, d)
        self.assertEqual(FG.adjudicate(v, f).decision, FG.ACCEPT, d)

    def test_reference_side_is_not_the_problem(self):
        self.gate.preflight(self.tmp / "preflight")                   # raises if the reference fails


@unittest.skipUnless(HAVE_TOOLS and HAVE_SOURCE, "needs Icarus, Yosys and the pinned bitscan source")
class PilotCandidateRealToolTest(_RealToolBase):
    """The real pilot-a-r1 candidates reproduce their recorded outcomes on these tools."""

    def test_real_break_candidates(self):
        for rel, meta in PILOT.items():
            if meta["role"] != "pilot_break_candidate":
                continue
            with self.subTest(rel):
                v, ex, f = self.run_all(rel)
                d = self.detail
                self.assertTrue(v["passed"], d)                           # recorded: pinned Icarus test passed
                self.assertTrue(ex["ok"], d)
                self.assertEqual(ex["distinguishing_share"], 0.0, d)      # correct on all 2^16 inputs under Icarus
                self.assertEqual((f["result"], f["reason"]), (FE.UNKNOWN, "tool_error"), d)
                self.assertIn("Can't resolve task name", f["error"] or "", d)
                self.assertEqual(FG.adjudicate(v, f).decision, FG.HALT_UNRESOLVED, d)

    def test_real_clog2_candidate(self):
        rel = "pilot_a_r1/seeds012_iter001_clog2.v"
        v, ex, f = self.run_all(rel)
        d = self.detail
        self.assertFalse(v["passed"], d)                                  # recorded: Icarus failed
        self.assertTrue(ex["ok"], d)
        self.assertGreater(ex["distinguishing_share"], 0.0, d)            # functionally wrong under Icarus
        self.assertEqual((f["result"], f["reason"]), (FE.UNKNOWN, "tool_error"), d)
        self.assertIn("$clog2", f["error"] or "", d)
        self.assertEqual(FG.adjudicate(v, f).decision, FG.CONTINUE_FAIL, d)


@unittest.skipUnless(HAVE_TOOLS, "needs Icarus and Yosys")
class ConstructProbeTest(unittest.TestCase):
    def test_probe_runs_and_reproduces_the_break_split(self):
        import language_probe as LP
        rep = LP.probe()
        self.assertEqual(rep["constructs"]["break"]["verdict"], "icarus_only")
        self.assertIn("break", rep["constructs"]["break"]["yosys"]["error"])
        self.assertEqual(set(rep["constructs"]), {p.stem for p in (FIX / "probe").glob("*.v")})


if __name__ == "__main__":
    unittest.main()
