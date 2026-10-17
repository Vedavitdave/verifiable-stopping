"""D-94: checker formal_equivalence/v2 (structural check, replay budget), formal_gate/v3,
package v4 (vector_rule/v1), adapter v5 diagnostics and pooling guard, recheck tooling.
Offline tests use stubs; real-tool tests run only where Icarus and Yosys are installed."""
import hashlib
import json
import pathlib
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from verilog_eval_demo import formal_equivalence as FE
from verilog_eval_demo import formal_gate as FG
from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import stopping_dataset as SD
from verilog_eval_demo import pilot_review as PR
from verilog_eval_demo import candidate_recheck as CR
from verilog_eval_demo import replay_timeout_probe as RP
from verilog_eval_demo.ace import schema

REPO = pathlib.Path(__file__).resolve().parents[2]
FIX = pathlib.Path(__file__).resolve().parent / "fixtures" / "checker_v2"
SPECS = REPO / "verilog_eval_demo" / "task_specs"
V3 = REPO / "external_sources" / "task_packages" / "v3"
V4 = REPO / "external_sources" / "task_packages" / "v4"
HAVE_TOOLS = all(shutil.which(t) for t in ("iverilog", "vvp", "yosys"))
FIXTURE_SHA = {   # the real pilot-a2-r1 seed_1 bitscan candidates (hashes as recorded)
    "a2_seed1_bitscan_iter007.v": "869eaa37e6f78c0ebd5d885ec6c9ffe3e3f1abb8d28e1ffcf82f7b32c095b6b8",
    "a2_seed1_bitscan_iter008.v": "05433cb85ec1a6b933815cbed34197562c10db077f4bfbe36ee1615d29ac11c5",
    "a2_seed1_bitscan_iter010.v": "428b372520a7f23f4e143c5c4807fafa69a07cfe4a58451f6c0f77b8d9146ff4",
    # D-95: the two recheck-d94-r1 "unexpected" changes (pilot-a-r1 seed_0 gray2bin #4, #6)
    "a1_seed0_gray2bin_iter004.v": "e1301e432af789b75d8a40f31cb02dd21656d643d6fbf14a6bd22857dacea219",
    "a1_seed0_gray2bin_iter006.v": "17f49a0c86a5c4b23354d84aec82487b3c864f7643d5eda04353de0a4c9c2e91",
}

YOSYS_CHECK_LOG = """
-- Running command `log STRUCTURE_PLACEMENT after_proc' --
STRUCTURE_PLACEMENT after_proc
3. Executing CHECK pass (checking for obvious problems).
Checking module TopModule...
Warning: multiple conflicting drivers for TopModule.\\out [0]:
    port Y[0] of cell $ternary$x.v:3$1 ($mux)
    constant 1'0
Warning: found logic loop in module TopModule:
Found and reported 2 problems.
STRUCTURE_PLACEMENT after_flatten
5. Executing CHECK pass (checking for obvious problems).
Warning: Wire TopModule.\\x is used but has no driver.
Warning: something else entirely
Found and reported 2 problems.
"""


class FixtureTest(unittest.TestCase):
    def test_fixtures_are_the_recorded_candidates(self):
        for name, h in FIXTURE_SHA.items():
            self.assertEqual(hashlib.sha256((FIX / name).read_bytes()).hexdigest(), h, name)


class StructureParseTest(unittest.TestCase):
    def test_parse(self):
        s = FE.parse_structure_log(YOSYS_CHECK_LOG)
        self.assertTrue(s["after_proc"]["reached"] and s["after_flatten"]["reached"])
        self.assertEqual(len(s["after_proc"]["multiple_drivers"]), 1)
        self.assertEqual(len(s["after_proc"]["logic_loop"]), 1)
        self.assertEqual(s["after_proc"]["problems_reported"], 2)
        self.assertEqual(len(s["after_flatten"]["undriven"]), 1)
        self.assertEqual(s["after_flatten"]["other_warnings"], ["something else entirely"])
        self.assertEqual(s["after_flatten"]["multiple_drivers"], [])

    def _run(self, stdout, rc=0):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(FE, "run_tool", return_value=subprocess.CompletedProcess([], rc, stdout, "")):
            return FE.structural_check(pathlib.Path("x.v"), "TopModule", None, pathlib.Path(d), "candidate",
                                       time.monotonic() + 5)

    def test_decisive_kinds(self):
        self.assertEqual(self._run(YOSYS_CHECK_LOG)["decisive"], ["logic_loop", "multiple_drivers"])

    def test_undriven_is_not_decisive(self):
        log = "STRUCTURE_PLACEMENT after_proc\nWarning: Wire m.\\x is used but has no driver.\nSTRUCTURE_PLACEMENT after_flatten\n"
        self.assertEqual(self._run(log)["decisive"], [])

    def test_unreached_check_is_a_tool_error(self):
        with self.assertRaises(FE.Unresolved) as cm:
            self._run("STRUCTURE_PLACEMENT after_proc\n")
        self.assertEqual(cm.exception.reason, "tool_error")

    def test_script_runs_check_before_any_optimisation(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(FE, "run_tool", return_value=subprocess.CompletedProcess([], 0, YOSYS_CHECK_LOG, "")):
            s = FE.structural_check(pathlib.Path("x.v"), "TopModule", None, pathlib.Path(d), "candidate",
                                    time.monotonic() + 5)["script"]
        self.assertLess(s.index("\nproc\n"), s.index("\ncheck\n"))
        self.assertEqual(s.count("\ncheck\n"), 2)
        self.assertNotIn("opt", s)


class RealYosysLogTest(unittest.TestCase):
    """Parsing the REAL Yosys 0.69 `check` output recorded by recheck-d94-r1 on the Mac (paths
    sanitised). Regression evidence for the placement and the parser (D-95)."""

    def parse(self, name):
        return FE.parse_structure_log((FIX / name).read_text())

    def decisive(self, s):
        return sorted({k for p in FE.STRUCTURE_PLACEMENTS for k in FE.DECISIVE_STRUCTURE if s[p][k]})

    def test_gray2bin_iter004_conflicting_drivers_on_merged_inputs(self):
        s = self.parse("yosys_check_a1_gray2bin_iter004.log")
        self.assertEqual(self.decisive(s), ["multiple_drivers"])
        for p in FE.STRUCTURE_PLACEMENTS:     # Yosys names the merged INPUT net, not xor_signals
            self.assertIn("TopModule.\\gray [0]", s[p]["multiple_drivers"][0])
            self.assertEqual(s[p]["problems_reported"], 1)

    def test_gray2bin_iter006_loop_is_a_consequence_of_the_conflict(self):
        s = self.parse("yosys_check_a1_gray2bin_iter006.log")
        self.assertEqual(self.decisive(s), ["logic_loop", "multiple_drivers"])
        self.assertEqual(s["after_proc"]["problems_reported"], 2)

    def test_bitscan_loop_candidate(self):
        self.assertEqual(self.decisive(self.parse("yosys_check_a2_bitscan_iter007.log")), ["multiple_drivers"])

    def test_clean_candidate_has_no_findings(self):
        s = self.parse("yosys_check_a2_bitscan_iter010.log")
        self.assertEqual(self.decisive(s), [])
        self.assertTrue(all(s[p]["reached"] and s[p]["problems_reported"] == 0 for p in FE.STRUCTURE_PLACEMENTS))


class RunToolTimeoutTest(unittest.TestCase):
    def test_replay_timeout_reason_and_log(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(FE.subprocess, "run", side_effect=subprocess.TimeoutExpired(["vvp"], 1)):
            log = pathlib.Path(d) / "replay_candidate_vvp.log"
            with self.assertRaises(FE.Unresolved) as cm:
                FE.run_tool(["vvp", "x"], time.monotonic() + 1, log, "replay_timeout")
            self.assertEqual(cm.exception.reason, "replay_timeout")
            self.assertIn("TIMEOUT", log.read_text())

    def test_default_is_unchanged(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(FE.subprocess, "run", side_effect=subprocess.TimeoutExpired(["vvp"], 1)):
            log = pathlib.Path(d) / "x.log"
            with self.assertRaises(FE.Unresolved) as cm:
                FE.run_tool(["vvp", "x"], time.monotonic() + 1, log)
            self.assertEqual(cm.exception.reason, "wall_timeout")
            self.assertFalse(log.exists())


IFACE = {"in": {"direction": "input", "width": 2, "offset": 0, "upto": 0, "signed": 0},
         "out": {"direction": "output", "width": 2, "offset": 0, "upto": 0, "signed": 0}}
SAT_CEX = ("SAT proof finished - model found: FAIL!\n  Signal Name   Dec   Hex   Bin\n  ----- --- --- ---\n"
           "  \\in_in   1   1   01\n  \\gold_out   1   1   01\n  \\gate_out   0   0   00\n")


class CheckEquivalenceFlowTest(unittest.TestCase):
    """Control flow of check_equivalence with every tool call stubbed."""

    def _check(self, checker, decisive=(), sim=None, **kw):
        elab = FE.Elaboration({"cells": {}, "ports": {}}, "", IFACE, {}, [])
        calls = []

        def fake_run_tool(cmd, deadline, log, *a):
            calls.append(("run_tool", cmd[-1]))
            out = pathlib.Path(log).parent
            (out / "miter.json").write_text(json.dumps({"modules": {"miter": {"ports": {
                "in_in": {"bits": [1, 2]}, "gold_out": {"bits": [3, 4]}, "gate_out": {"bits": [5, 6]}}}}}))
            return subprocess.CompletedProcess(cmd, 0, SAT_CEX, "")

        def fake_struct(src, top, ov, outdir, tag, deadline):
            calls.append(("structure", tag))
            return {"placements": {}, "decisive": list(decisive) if tag == "candidate" else [], "script": "s"}

        def fake_sim(src, top, iface, inputs, outdir, tag, deadline, overrides=None, why="wall_timeout"):
            calls.append(("simulate", tag, why, round(deadline - time.monotonic())))
            if sim:
                return sim(tag, why)
            return {"out": "01"} if tag == "replay_reference" else {"out": "00"}

        with tempfile.TemporaryDirectory() as d:
            ref, cand = pathlib.Path(d) / "r.v", pathlib.Path(d) / "c.v"
            ref.write_text("r"), cand.write_text("c")
            with mock.patch.object(FE, "tool_versions", return_value={"yosys": "y", "iverilog": "i"}), \
                    mock.patch.object(FE, "elaborate", return_value=elab), \
                    mock.patch.object(FE, "structural_check", side_effect=fake_struct), \
                    mock.patch.object(FE, "run_tool", side_effect=fake_run_tool), \
                    mock.patch.object(FE, "simulate", side_effect=fake_sim):
                r = FE.check_equivalence(ref, cand, "TopModule", None, pathlib.Path(d) / "o", checker=checker, **kw)
        return r, calls

    def test_v1_has_no_structural_check_and_old_keys(self):
        r, calls = self._check(FE.CHECKER_V1)
        self.assertEqual(r.result, FE.COUNTEREXAMPLE)
        self.assertFalse(any(c[0] == "structure" for c in calls))
        self.assertNotIn("checker", r.to_dict())
        self.assertNotIn("structure", r.to_dict())
        self.assertNotIn("replay", r.timeout_s)

    def test_v2_counterexample_records_checker(self):
        r, calls = self._check(FE.CHECKER_V2)
        self.assertEqual(r.result, FE.COUNTEREXAMPLE)
        self.assertEqual(r.to_dict()["checker"], FE.CHECKER_V2)
        self.assertEqual(r.timeout_s["replay"], FE.DEFAULT_REPLAY_TIMEOUT_S)
        sims = [c for c in calls if c[0] == "simulate"]
        self.assertEqual([c[2] for c in sims], ["replay_timeout", "replay_timeout"])
        self.assertTrue(all(c[3] <= FE.DEFAULT_REPLAY_TIMEOUT_S for c in sims))

    def test_v2_structure_stops_before_proof(self):
        r, calls = self._check(FE.CHECKER_V2, decisive=["multiple_drivers"])
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "unsupported_structure"))
        self.assertFalse(any(c[0] in ("run_tool", "simulate") for c in calls))
        self.assertEqual(r.structure["candidate"]["decisive"], ["multiple_drivers"])

    def test_v2_replay_timeout_is_its_own_unknown(self):
        def sim(tag, why):
            if tag == "replay_candidate":
                raise FE.Unresolved(why, "vvp exceeded the replay budget")
            return {"out": "01"}
        r, _ = self._check(FE.CHECKER_V2, sim=sim)
        self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "replay_timeout"))
        self.assertEqual(FG.classify_formal(r.to_dict()), FG.F_UNKNOWN)

    def test_replay_budget_capped_by_overall_budget(self):
        r, calls = self._check(FE.CHECKER_V2, wall_timeout_s=5, replay_timeout_s=5)
        self.assertEqual([c[2] for c in calls if c[0] == "simulate"], ["wall_timeout", "wall_timeout"])

    def test_argument_errors(self):
        with self.assertRaises(ValueError):
            FE.check_equivalence("a", "b", "T", None, "o", checker="nope")
        with self.assertRaises(ValueError):
            FE.check_equivalence("a", "b", "T", None, "o", replay_timeout_s=5)
        with self.assertRaises(ValueError):
            FE.check_equivalence("a", "b", "T", None, "o", checker=FE.CHECKER_V2, replay_timeout_s=500)


class GateV3Test(unittest.TestCase):
    def spec(self, **kw):
        d = dict(reference_path=pathlib.Path("r.sv"), language_contract="rtl_language/v1",
                 checker_version=FE.CHECKER_V2, replay_timeout_s=10.0)
        d.update(kw)
        return FG.TaskGateSpec(**d)

    def test_contracts(self):
        self.assertEqual(FG.contract_for(self.spec()), FG.GATE_CONTRACT_V3)
        self.assertEqual(FG.contract_for(self.spec(checker_version=None, replay_timeout_s=None)), FG.GATE_CONTRACT_V2)
        self.assertEqual(FG.contract_for(FG.TaskGateSpec(reference_path=pathlib.Path("r"))), FG.GATE_CONTRACT_VERSION)

    def test_spec_validation(self):
        for bad in (dict(language_contract=None), dict(replay_timeout_s=None), dict(replay_timeout_s=999),
                    dict(checker_version="formal_equivalence/v9")):
            with self.assertRaises(FG.GateError):
                self.spec(**bad)
        with self.assertRaises(FG.GateError):
            FG.TaskGateSpec(reference_path=pathlib.Path("r"), replay_timeout_s=5)

    def _gate_kwargs(self, spec):
        seen = {}

        def checker(ref, cand, top, ov, out, solver, wall, **kw):
            seen.update(kw)
            return {"result": FE.EQUIVALENT, "reason": None}
        with tempfile.TemporaryDirectory() as d:
            ref = pathlib.Path(d) / "ref.sv"
            ref.write_text("module RefModule(input a, output b); assign b = a; endmodule\n")
            spec.reference_path = ref
            FG.FormalGate(spec, checker=checker).check(ref, pathlib.Path(d) / "w")
        return seen

    def test_gate_passes_checker_only_for_v3(self):
        self.assertEqual(self._gate_kwargs(self.spec()),
                         {"expected_parameters": None, "checker": FE.CHECKER_V2, "replay_timeout_s": 10.0})
        self.assertEqual(self._gate_kwargs(self.spec(checker_version=None, replay_timeout_s=None)),
                         {"expected_parameters": None})

    def test_structure_is_never_a_functional_verdict(self):
        fr = {"result": FE.UNKNOWN, "reason": "unsupported_structure", "structure": {"candidate": {}}}
        self.assertEqual(FG.classify_formal(fr), FG.F_STRUCTURE)
        base = {"compile_ok": True, "sim_ran": True, "sim_timed_out": False}
        self.assertEqual(FG.adjudicate(dict(base, passed=True), fr).decision, FG.HALT_UNRESOLVED)
        out = FG.adjudicate(dict(base, passed=False), fr)
        self.assertEqual((out.decision, out.notice_applied), (FG.CONTINUE_FAIL, False))

    def test_v3_record_fields(self):
        fr = {"result": FE.UNKNOWN, "reason": "unsupported_structure", "checker": FE.CHECKER_V2,
              "structure": {"candidate": {"decisive": ["multiple_drivers"]}}}
        verify = {"compile_ok": True, "passed": False, "sim_ran": True, "sim_timed_out": False}
        rec = FG.iteration_record(FG.adjudicate(verify, fr), verify, fr, {}, contract=FG.GATE_CONTRACT_V3)
        self.assertEqual(set(rec), schema.GATE_ITERATION_REQUIRED_V3)
        self.assertEqual(set(rec["formal"]), schema.GATE_FORMAL_REQUIRED_V3)
        rec2 = FG.iteration_record(FG.adjudicate(verify, fr), verify, fr, {}, contract=FG.GATE_CONTRACT_V2)
        self.assertEqual(set(rec2["formal"]), schema.GATE_FORMAL_REQUIRED)    # v2 unchanged
        self.assertIn("formal_gate/v3", schema.GATE_CONTRACT_VERSIONS)


class VectorRuleTest(unittest.TestCase):
    def test_port_patterns(self):
        self.assertEqual(TP.port_patterns(1), [0, 1])
        self.assertEqual(TP.port_patterns(4), [0, 15, 1, 2, 4, 8, 3, 7, 14, 12])

    def test_bitscan_v4_vectors(self):
        spec = TP.load_spec(SPECS / "oc02_bitscan.json")
        v3, m3, _ = TP.test_vectors(spec, "v3")
        v4, m4, _ = TP.test_vectors(spec, "v4")
        self.assertEqual((m3, m4), ("uniform_random", "directed+uniform_random"))
        self.assertEqual(v4[-len(v3):], v3)                       # same seeded random part
        directed = v4[:-len(v3)]
        self.assertEqual(len(directed), 46)
        ints = {int(v, 2) for v in directed}
        self.assertIn(0, ints)
        self.assertIn(0xFFFF, ints)
        self.assertTrue(all(1 << k in ints for k in range(16)))
        hot = {PR.bitscan_model(x) for x in map(lambda v: int(v, 2), v4)}
        self.assertEqual(hot, {0} | {1 << k for k in range(16)})   # every output bit, and zero

    def test_small_tasks_unchanged_and_exhaustive(self):
        spec = TP.load_spec(SPECS / "oc22_gray2bin.json")
        self.assertEqual(TP.test_vectors(spec, "v4"), TP.test_vectors(spec, "v3"))
        self.assertEqual(TP.test_vectors(spec, "v4")[1], "every_input")

    def test_multi_port_backgrounds(self):
        spec = TP.load_spec(SPECS / "oc26_mux4to1.json")
        iface = TP.interface_of(spec)
        d = TP.directed_vectors(iface)
        self.assertEqual(len(d), len(set(d)))
        self.assertEqual(d[:2], ["0" * iface.input_bits, "1" * iface.input_bits])
        self.assertEqual(len(d), 82)

    def test_candidate_10_fails_a_directed_vector(self):
        """The formally rejected pilot candidate (msb_pos == 0 means both 'bit 0' and 'zero')
        is wrong on in = 0x0001, which vector_rule/v1 always includes. Python model of that
        candidate's behaviour, for this test only."""
        def cand10(x):
            pos = x.bit_length() - 1 if x else 0
            return (1 << pos) if pos != 0 else 0
        spec = TP.load_spec(SPECS / "oc02_bitscan.json")
        v3, _, _ = TP.test_vectors(spec, "v3")
        v4, _, _ = TP.test_vectors(spec, "v4")
        bad = lambda vs: [v for v in vs if cand10(int(v, 2)) != PR.bitscan_model(int(v, 2))]
        self.assertEqual(bad(v3), [])                # passes the recorded test
        self.assertIn("0" * 15 + "1", bad(v4))       # fails v4

    def test_v4_gate_settings(self):
        g = TP.build_gate(TP.load_spec(SPECS / "oc02_bitscan.json"), "v4")
        self.assertEqual((g["checker_version"], g["replay_timeout_s"], g["language_contract"]),
                         (FE.CHECKER_V2, 10.0, "rtl_language/v1"))
        self.assertNotIn("checker_version", TP.build_gate(TP.load_spec(SPECS / "oc02_bitscan.json"), "v3"))

    @unittest.skipUnless((V3 / "oc02_bitscan_package.json").exists(), "v3 packages not present")
    def test_v4_build_is_deterministic_and_keeps_v3_prompts(self):
        with tempfile.TemporaryDirectory() as d:
            for t in ("oc02_bitscan", "oc22_gray2bin", "oc26_mux4to1"):
                m = TP.build(SPECS / f"{t}.json", d, version="v4")
                self.assertEqual((pathlib.Path(d) / f"{t}_prompt.txt").read_bytes(),
                                 (V3 / f"{t}_prompt.txt").read_bytes())
                self.assertEqual(m["gate"]["checker_version"], FE.CHECKER_V2)
                if V4.exists():
                    for name in m["files"]:
                        self.assertEqual((pathlib.Path(d) / name).read_bytes(), (V4 / name).read_bytes(), name)


A1 = REPO / "results" / "ace" / "pilot_batch_a" / "pilot-a-r1"
A2 = REPO / "results" / "ace" / "pilot_batch_a2" / "pilot-a2-r1"


@unittest.skipUnless((A1 / "report").exists() and (A2 / "report").exists(), "pilot batches not present")
class AdapterV5Test(unittest.TestCase):
    def _build(self, batch, bid):
        from verilog_eval_demo import pilot_batch as PB
        PB.use(batch)
        root = REPO / "results" / "ace" / batch / bid
        return SD.build(sorted(root.glob("seed_*")), PB.adapter_manifest(PB.load_lock())), root, PB

    def test_a2_rows_identical_to_the_recorded_report_except_diagnostics(self):
        new, root, _ = self._build("pilot_batch_a2", "pilot-a2-r1")
        old = json.loads((root / "report" / "adapter_dataset.json").read_text())
        self.assertEqual([{k: v for k, v in r.items() if k != "diagnostics"} for r in new["rows"]], old["rows"])
        self.assertEqual(new["phase_counts"], {
            "after_compile_failure/label=0": 1, "after_compile_failure/label=1": 4,
            "after_evaluated/label=0": 5, "after_evaluated/label=1": 9,
            "after_language_reject/label=0": 13, "after_language_reject/label=1": 17})
        self.assertEqual([len(g["rows"]) for g in new["duplicate_state_groups"]], [3, 3, 2])
        self.assertEqual(sum(g["conflicting_labels"] for g in new["duplicate_state_groups"]), 2)

    def test_a1_labels_identical_to_the_recorded_report(self):
        new, root, _ = self._build("pilot_batch_a", "pilot-a-r1")
        old = json.loads((root / "report" / "adapter_dataset.json").read_text())
        key = lambda r: (r["run_id"], r["state_index"], r["label"], r["censor_reason"], r["weight"])
        self.assertEqual([key(r) for r in new["rows"]], [key(r) for r in old["rows"]])

    def test_pooling_across_contracts_is_refused_unless_reviewed(self):
        from verilog_eval_demo import pilot_batch as PB
        PB.use("pilot_batch_a2")
        manifest = PB.adapter_manifest(PB.load_lock())
        runs = [A1 / "seed_0", A2 / "seed_1"]
        with self.assertRaises(SD.AdapterError):
            SD.build(runs, manifest)
        d = SD.build(runs, manifest, allow_contract_pooling="D-test")
        self.assertEqual(d["contract_pooling"]["allowed_by"], "D-test")
        self.assertEqual(d["gate_contracts"], ["formal_gate/v1", "formal_gate/v2"])


class ProbeRelativePathTest(unittest.TestCase):
    """Regression: the probe changes working directory per variant, so relative --test/--ref/--out
    paths broke every compile (Mac report, D-94). Every path handed to a tool must be absolute."""

    def test_relative_paths(self):
        tb = ("module tb;\n  reg [1:0] in;\n  wire [1:0] out;\n  TopModule dut(.in(in), .out(out));\n"
              "  initial begin\n    in = 2'b01;\n    #1;\n    $display(\"OUT out=%b\", out);\n    $finish;\n  end\nendmodule\n")
        cmds = []

        def fake_run(cmd, cwd, timeout):
            cmds.append((cmd, cwd))
            return {"finished": True, "exit": 0, "s": 0.0, "stdout": "", "stderr": ""}
        with tempfile.TemporaryDirectory() as d:
            base = pathlib.Path(d)
            (base / "c" / "iter_007_formal" / "check").mkdir(parents=True)
            (base / "c" / "iter_007.v").write_text("module TopModule(input [1:0] in, output [1:0] out); endmodule\n")
            (base / "c" / "iter_007_formal" / "check" / "replay_candidate_tb.v").write_text(tb)
            (base / "t.sv").write_text("t"), (base / "r.sv").write_text("r")
            import os
            old = os.getcwd()
            os.chdir(base)
            try:
                with mock.patch.object(RP.shutil, "which", return_value="/bin/true"), \
                        mock.patch.object(RP, "run", side_effect=fake_run), \
                        mock.patch.object(RP.subprocess, "run",
                                          return_value=subprocess.CompletedProcess([], 0, "Icarus Verilog version 13.0\n", "")):
                    RP.probe(pathlib.Path("c/iter_007.v"), pathlib.Path("t.sv"), pathlib.Path("r.sv"),
                             pathlib.Path("out/p"), 1.0)
            finally:
                os.chdir(old)
            for cmd, cwd in cmds:
                for arg in cmd[1:]:
                    if arg.endswith((".v", ".sv")) and arg != "tb.v":
                        self.assertTrue(pathlib.Path(arg).is_absolute(), (arg, cwd))
                        self.assertTrue(pathlib.Path(arg).exists(), arg)
            self.assertTrue((base / "out" / "p" / "probe.json").exists())


class RecheckClassificationTest(unittest.TestCase):
    def c(self, **rec):
        base = {"gate_contract": FG.GATE_CONTRACT_V2, "decision": FG.CONTINUE_FAIL, "compile_ok": True,
                "sim_pass": False, "formal": FE.COUNTEREXAMPLE, "formal_reason": None,
                "formal_class": FG.F_COUNTEREXAMPLE, "language": None}
        base.update(rec)
        return {"recorded": base}

    def n(self, **new):
        base = {"hash_matches_record": True, "decision": FG.CONTINUE_FAIL, "formal_class": FG.F_COUNTEREXAMPLE,
                "icarus_recorded_test": {"compile_ok": True, "passed": False},
                "icarus_v4_test": {"compile_ok": True, "passed": False}}
        base.update(new)
        return base

    def test_cases(self):
        f = CR.classify_change
        self.assertEqual(f(self.c(), self.n()), "unchanged")
        self.assertEqual(f(self.c(decision=FG.HALT_UNRESOLVED, gate_contract=FG.GATE_CONTRACT_VERSION, sim_pass=True),
                           self.n(decision=FG.LANGUAGE_REJECT, language=["break"])),
                         "expected:language_contract_not_in_recorded_run")
        self.assertEqual(f(self.c(decision=FG.FORMAL_REJECT, sim_pass=True),
                           self.n(icarus_recorded_test={"compile_ok": True, "passed": True})),
                         "expected:directed_vectors_fail_a_formally_rejected_icarus_pass")
        self.assertEqual(f(self.c(formal=FE.UNKNOWN, formal_reason="wall_timeout", formal_class=FG.F_UNKNOWN),
                           self.n(formal_reason="unsupported_structure", formal_class=FG.F_STRUCTURE)),
                         "expected:structural_check_instead_of_replay_timeout")
        self.assertTrue(f(self.c(), self.n(icarus_recorded_test={"compile_ok": True, "passed": True}))
                        .startswith("unexpected:recorded_icarus_verdict_not_reproduced"))
        self.assertTrue(f(self.c(), self.n(decision=FG.ACCEPT, formal_class=FG.F_EQUIVALENT)).startswith("unexpected"))
        self.assertTrue(f(self.c(), self.n(hash_matches_record=False)).startswith("unexpected"))

    def test_structure_withholding_a_counterexample_on_an_icarus_fail(self):
        self.assertEqual(CR.classify_change(
            self.c(decision=FG.CONTINUE_FAIL, sim_pass=False),
            self.n(decision=FG.CONTINUE_FAIL, formal_class=FG.F_STRUCTURE, formal_reason="unsupported_structure")),
            "expected:structure_rule_withholds_counterexample_on_icarus_fail")
        # ...but never when Icarus passes now (that would be a halt, and is not this category)
        self.assertTrue(CR.classify_change(
            self.c(decision=FG.CONTINUE_FAIL, sim_pass=False),
            self.n(decision=FG.HALT_UNRESOLVED, formal_class=FG.F_STRUCTURE,
                   icarus_v4_test={"compile_ok": True, "passed": True})).startswith("unexpected"))

    def test_reconcile_never_rewrites_the_recheck(self):
        row = {"batch": "b", "seed": "s", "task": "t", "iteration": 1, **self.c(decision=FG.CONTINUE_FAIL),
               "new": self.n(decision=FG.CONTINUE_FAIL, formal_class=FG.F_STRUCTURE),
               "change": "unexpected:old"}
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "recheck.json"
            p.write_text(json.dumps({"recheck_id": "x", "rows": [row]}))
            before = p.read_bytes()
            out = CR.reconcile(pathlib.Path(d))
            self.assertEqual(p.read_bytes(), before)
            self.assertEqual(out["reclassified"][0]["current_classifier"],
                             "expected:structure_rule_withholds_counterexample_on_icarus_fail")
            self.assertEqual(out["unexpected_remaining"], [])

    @unittest.skipUnless((A1 / "report").exists() and (A2 / "report").exists() and V4.exists(), "batches/v4 absent")
    def test_run_writes_only_a_new_directory(self):
        with tempfile.TemporaryDirectory() as d:
            fake = lambda c, a, b, w: {"decision": c["recorded"]["decision"],
                                       "formal_class": c["recorded"]["formal_class"],
                                       "hash_matches_record": True,
                                       "language": c["recorded"]["language"]}
            res = CR.run("t1", pathlib.Path(d), recheck_fn=fake, tool_versions=lambda: {"fake": True})
            self.assertEqual(res["candidates"], 84)
            self.assertTrue(all(v["ok"] for v in res["inventory_after"].values()))
            self.assertTrue((pathlib.Path(d) / "t1" / "recheck.md").exists())
            with self.assertRaises(CR.RecheckError):
                CR.run("t1", pathlib.Path(d), recheck_fn=fake)
        with self.assertRaises(CR.RecheckError):
            CR.run("x", A2, recheck_fn=fake)


@unittest.skipUnless(HAVE_TOOLS and V4.exists(), "Icarus/Yosys or v4 packages not present")
class RealToolCheckerV2Test(unittest.TestCase):
    def gate(self, task="oc02_bitscan"):
        spec = FG.TaskGateSpec.load(V4 / f"{task}_gate.json", V4 / f"{task}_ref.sv")
        return FG.FormalGate(spec)

    def test_references_are_structurally_clean_and_self_equivalent(self):
        for t in ("oc02_bitscan", "oc22_gray2bin", "oc26_mux4to1"):
            with tempfile.TemporaryDirectory() as d:
                g = self.gate(t)
                r = g.check(g.candidate_form_reference(pathlib.Path(d) / "src"), pathlib.Path(d) / "w")
                self.assertEqual(r["result"], FE.EQUIVALENT, (t, r.get("reason"), r.get("error")))
                self.assertEqual(r["structure"]["candidate"]["decisive"], [], t)

    def test_pilot_loop_candidates_end_unknown_quickly(self):
        """Whatever detects them, candidates 7/8 must end UNKNOWN (never a verdict) well inside
        the old 120 s budget: structural finding, or at worst the 10 s replay budget."""
        for name in ("a2_seed1_bitscan_iter007.v", "a2_seed1_bitscan_iter008.v"):
            with tempfile.TemporaryDirectory() as d:
                t = time.monotonic()
                r = self.gate().check(FIX / name, pathlib.Path(d) / "w")
                self.assertEqual(r["result"], FE.UNKNOWN, name)
                self.assertIn(r["reason"], ("unsupported_structure", "replay_timeout"), name)
                self.assertLess(time.monotonic() - t, 40, name)

    def test_structural_check_flags_the_pilot_loop_candidates(self):
        """Placement check against the REAL candidates: Yosys `check` after proc/flatten must report
        them. If this fails, the check placement does not detect this structure (see D-94)."""
        for name in ("a2_seed1_bitscan_iter007.v", "a2_seed1_bitscan_iter008.v"):
            with tempfile.TemporaryDirectory() as d:
                r = self.gate().check(FIX / name, pathlib.Path(d) / "w")
                self.assertEqual(r["reason"], "unsupported_structure",
                                 f"{name}: {json.dumps(r.get('structure'))[:600]}")

    def test_validate_all_v4_packages(self):
        from verilog_eval_demo import package_validation as PV
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for tid in ("oc26_mux4to1", "oc22_gray2bin", "oc02_bitscan"):
            with self.subTest(tid):
                TP.build(SPECS / f"{tid}.json", tmp / "pkg", version="v4")
                rep = PV.validate(SPECS / f"{tid}.json", tmp / "pkg", tmp / f"validate_{tid}")
                self.assertTrue(rep["summary"]["all_checks_passed"], json.dumps(rep["summary"], indent=1))

    def test_gray2bin_multiply_driven_candidates(self):
        """D-95 reconciliation, real tools: under checker v2 both pilot-a-r1 gray2bin candidates are
        unsupported_structure; under v1 the same candidates give a replay-confirmed counterexample
        (Yosys picked an input where the conflicting drivers agree, so Icarus could reproduce it)."""
        spec = FG.TaskGateSpec.load(V4 / "oc22_gray2bin_gate.json", V4 / "oc22_gray2bin_ref.sv")
        for name, kinds in (("a1_seed0_gray2bin_iter004.v", ["multiple_drivers"]),
                            ("a1_seed0_gray2bin_iter006.v", ["logic_loop", "multiple_drivers"])):
            with tempfile.TemporaryDirectory() as d:
                r = FG.FormalGate(spec).check(FIX / name, pathlib.Path(d) / "v2")
                self.assertEqual((r["result"], r["reason"]), (FE.UNKNOWN, "unsupported_structure"), name)
                self.assertEqual(r["structure"]["candidate"]["decisive"], kinds, name)
                v1 = FG.FormalGate(FG.TaskGateSpec(reference_path=V4 / "oc22_gray2bin_ref.sv")).check(
                    FIX / name, pathlib.Path(d) / "v1")
                self.assertEqual(v1["result"], FE.COUNTEREXAMPLE, name)
                self.assertTrue(v1["replay"]["confirmed"], name)

    def test_formally_rejected_candidate_is_clean_and_still_a_counterexample(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.gate().check(FIX / "a2_seed1_bitscan_iter010.v", pathlib.Path(d) / "w")
            self.assertEqual(r["result"], FE.COUNTEREXAMPLE)
            self.assertEqual(r["structure"]["candidate"]["decisive"], [])


if __name__ == "__main__":
    unittest.main()
