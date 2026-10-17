"""D-97: checker formal_equivalence/v3 (Yosys `proc -norom`), formal_gate/v4, package v5,
candidate_recheck --target-package v5 / --compare-to, collection_b1 on v5.

Why: plain `proc` runs proc_rom, which turns a fully defined constant `case` table of >= 8
entries into a ROM ($meminit/$memrd_v2). The scope guard treats $mem* cells as state, so a purely
combinational table was refused as scope_violation (ot_ascon_sbox P1/W2/W3, PRESENT-SBOX). v3
skips only proc_rom; flip-flops, latches and real memories must still be refused.

Offline tests stub the tools. Real-tool tests (RealToolCheckerV3Test) need Icarus and Yosys and
run on the Mac; they are the evidence that the fix works on the actual failing candidates."""
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from verilog_eval_demo import formal_equivalence as FE
from verilog_eval_demo import formal_gate as FG
from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import candidate_recheck as CR
from verilog_eval_demo import source_audit as SA
from verilog_eval_demo.ace import schema

REPO = pathlib.Path(__file__).resolve().parents[2]
SPECS = REPO / "verilog_eval_demo" / "task_specs"
PKGS = REPO / "external_sources" / "task_packages"
FIX2 = pathlib.Path(__file__).resolve().parent / "fixtures" / "checker_v2"
HAVE_TOOLS = all(shutil.which(t) for t in ("iverilog", "vvp", "yosys"))
COLLECTION = ("oc13_qadd", "cvw_aplusbeq0", "cvw_prioritythermometer", "cv32_popcnt", "cv32_ff_one",
              "ot_onehot_enc", "ot_ascon_sbox", "present_permutation", "axis_priority_encoder",
              "nyuzi_oh_to_idx")
PILOT = ("oc02_bitscan", "oc22_gray2bin", "oc26_mux4to1")
HAVE_SOURCES = all((TP.ROOT / TP.load_spec(SPECS / f"{t}.json")["provenance"]["local_file"]).is_file()
                   for t in COLLECTION + PILOT)

# ------------------------------------------------------------------ Verilog fixtures (in-test)
ASCON = [4, 15, 27, 1, 11, 0, 23, 13, 31, 28, 2, 16, 18, 17, 12, 30,
         26, 25, 20, 6, 21, 22, 24, 10, 5, 14, 9, 19, 8, 3, 7, 29]
PRESENT = [0xC, 0x5, 0x6, 0xB, 0x9, 0x0, 0xA, 0xD, 0x3, 0xE, 0xF, 0x8, 0x4, 0x7, 0x1, 0x2]
GRAY2BIN4 = [g ^ (g >> 1) ^ (g >> 2) ^ (g >> 3) for g in range(16)]


def case_table(table, w_in, w_out, default=True, top="TopModule", i="x", o="y", skip=None):
    rows = "".join(f"      {w_in}'d{k}: {o} = {w_out}'d{v};\n" for k, v in enumerate(table) if k != skip)
    dflt = f"      default: {o} = {w_out}'d0;\n" if default else ""
    return (f"module {top}(input [{w_in - 1}:0] {i}, output reg [{w_out - 1}:0] {o});\n"
            f"  always @(*) begin\n    case ({i})\n{rows}{dflt}    endcase\n  end\nendmodule\n")


def ternary_chain(table, w_in, w_out, top="TopModule", i="x", o="y"):
    expr = f"{w_out}'d0"
    for k in reversed(range(len(table))):
        expr = f"({i} == {w_in}'d{k}) ? {w_out}'d{table[k]} : {expr}"
    return f"module {top}(input [{w_in - 1}:0] {i}, output [{w_out - 1}:0] {o});\n  assign {o} = {expr};\nendmodule\n"


GRAY2BIN_LOGIC = ("module TopModule(input [3:0] x, output [3:0] y);\n"
                  "  assign y[3] = x[3];\n  assign y[2] = y[3] ^ x[2];\n"
                  "  assign y[1] = y[2] ^ x[1];\n  assign y[0] = y[1] ^ x[0];\nendmodule\n")
POPCNT3_LOGIC = "module TopModule(input [2:0] x, output [1:0] y);\n  assign y = x[0] + x[1] + x[2];\nendmodule\n"
POPCNT3 = [bin(k).count("1") for k in range(8)]
# Genuine state, which v3 must still refuse (scope_violation):
FLOP = ("module TopModule(input clk, input [3:0] x, output reg [3:0] y);\n"
        "  always @(posedge clk) y <= x;\nendmodule\n")
FLOP_REF = "module TopModule(input clk, input [3:0] x, output [3:0] y);\n  assign y = x;\nendmodule\n"
LATCH = ("module TopModule(input en, input d, output reg q);\n"
         "  always @(*) if (en) q = d;\nendmodule\n")
LATCH_REF = "module TopModule(input en, input d, output q);\n  assign q = en ? d : 1'b0;\nendmodule\n"
WRITTEN_MEM = ("module TopModule(input clk, input we, input [1:0] a, input [3:0] d, output [3:0] q);\n"
               "  reg [3:0] m [0:3];\n  always @(posedge clk) if (we) m[a] <= d;\n"
               "  assign q = m[a];\nendmodule\n")
WRITTEN_MEM_REF = ("module TopModule(input clk, input we, input [1:0] a, input [3:0] d, output [3:0] q);\n"
                   "  assign q = d;\nendmodule\n")
INIT_ARRAY = ("module TopModule(input [3:0] x, output [3:0] y);\n  reg [3:0] t [0:15];\n  initial begin\n"
              + "".join(f"    t[{k}] = 4'd{GRAY2BIN4[k]};\n" for k in range(16))
              + "  end\n  assign y = t[x];\nendmodule\n")
CLOCKED_TABLE = case_table(PRESENT, 4, 4).replace(
    "module TopModule(input [3:0] x,", "module TopModule(input clk, input [3:0] x,").replace(
    "always @(*)", "always @(posedge clk)").replace(" = 4'd", " <= 4'd")
CLOCKED_TABLE_REF = "module TopModule(input clk, input [3:0] x, output [3:0] y);\n  assign y = x;\nendmodule\n"


def proc_lines(script):
    return [ln for ln in script.splitlines() if ln.split()[:1] == ["proc"]]


# ------------------------------------------------------------------ offline

class VersionTest(unittest.TestCase):
    def test_versions_and_proc_command(self):
        self.assertEqual(FE.CHECKER_VERSIONS, ("formal_equivalence/v1", "formal_equivalence/v2",
                                               "formal_equivalence/v3"))
        self.assertEqual([FE.proc_command(c) for c in FE.CHECKER_VERSIONS], ["proc", "proc", "proc -norom"])
        self.assertEqual(FE.STRUCTURAL_CHECKERS, (FE.CHECKER_V2, FE.CHECKER_V3))

    def test_default_is_still_v1(self):
        import inspect
        self.assertEqual(inspect.signature(FE.check_equivalence).parameters["checker"].default, FE.CHECKER_V1)
        self.assertEqual(inspect.signature(FE.elaborate).parameters["proc_cmd"].default, "proc")
        self.assertEqual(inspect.signature(FE.structural_check).parameters["proc_cmd"].default, "proc")
        self.assertEqual(FG.contract_for(FG.TaskGateSpec(reference_path=pathlib.Path("r"))), FG.GATE_CONTRACT_VERSION)


class ScriptTest(unittest.TestCase):
    """The Yosys scripts each checker writes, with the tools stubbed."""

    def _scripts(self, fn, *args, **kw):
        seen = []

        def fake(cmd, deadline, log, *a):
            seen.append(pathlib.Path(cmd[-1]).read_text())
            raise FE.Unresolved("tool_error", "stub")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(FE, "run_tool", side_effect=fake):
            with self.assertRaises(FE.Unresolved):
                fn(pathlib.Path("x.v"), "TopModule", None, pathlib.Path(d), "candidate", time.monotonic() + 5,
                   *args, **kw)
        return seen[0].replace(d, "<D>")

    def test_elaborate_and_structure_scripts(self):
        for fn in (FE.elaborate, FE.structural_check):
            old = self._scripts(fn)
            new = self._scripts(fn, proc_cmd=FE.proc_command(FE.CHECKER_V3))
            self.assertEqual(proc_lines(old), ["proc"])
            self.assertEqual(proc_lines(new), ["proc -norom"])
            self.assertEqual(new.replace("proc -norom", "proc"), old)      # nothing else differs

    def _flow(self, checker):
        """check_equivalence with elaborate/structural_check/run_tool stubbed; returns the kwargs
        each helper received and the miter script."""
        elab = FE.Elaboration({"cells": {}, "ports": {}}, "", {
            "a": {"direction": "input", "width": 1, "offset": 0, "upto": 0, "signed": 0},
            "b": {"direction": "output", "width": 1, "offset": 0, "upto": 0, "signed": 0}}, {}, [])
        kws = {"elaborate": [], "structure": []}

        def fake_elab(*a, **kw):
            kws["elaborate"].append(kw)
            return elab

        def fake_struct(*a, **kw):
            kws["structure"].append(kw)
            return {"placements": {}, "decisive": [], "script": "s"}

        def fake_run_tool(cmd, deadline, log, *a):
            out = pathlib.Path(log).parent
            (out / "miter.json").write_text(json.dumps({"modules": {"miter": {"ports": {
                "in_a": {"bits": [1]}, "gold_b": {"bits": [2]}, "gate_b": {"bits": [3]}}}}}))
            return subprocess.CompletedProcess(cmd, 0, FE.MARK_EQ, "")

        with tempfile.TemporaryDirectory() as d:
            ref, cand = pathlib.Path(d) / "r.v", pathlib.Path(d) / "c.v"
            ref.write_text("r"), cand.write_text("c")
            with mock.patch.object(FE, "tool_versions", return_value={}), \
                    mock.patch.object(FE, "elaborate", side_effect=fake_elab), \
                    mock.patch.object(FE, "structural_check", side_effect=fake_struct), \
                    mock.patch.object(FE, "run_tool", side_effect=fake_run_tool):
                r = FE.check_equivalence(ref, cand, "TopModule", None, pathlib.Path(d) / "o", checker=checker)
            formal = next(c["script"] for c in r.commands if c["cmd"] == "yosys -s formal.ys").replace(d, "<D>")
        return r, kws, formal

    def test_flow_per_checker(self):
        r1, k1, f1 = self._flow(FE.CHECKER_V1)
        r2, k2, f2 = self._flow(FE.CHECKER_V2)
        r3, k3, f3 = self._flow(FE.CHECKER_V3)
        self.assertEqual((r1.result, r2.result, r3.result), (FE.EQUIVALENT,) * 3)
        # v1 and v2: helpers are called exactly as before D-97 (no proc_cmd argument at all)
        self.assertEqual(k1, {"elaborate": [{}, {}], "structure": []})
        self.assertEqual(k2, {"elaborate": [{}, {}], "structure": [{}, {}]})
        self.assertEqual(proc_lines(f1), ["proc", "proc"])
        self.assertEqual(f1, f2)
        # v3: every elaboration (alone, structural, miter) uses proc -norom
        want = {"proc_cmd": "proc -norom"}
        self.assertEqual(k3, {"elaborate": [want, want], "structure": [want, want]})
        self.assertEqual(proc_lines(f3), ["proc -norom", "proc -norom"])
        self.assertEqual(f3.replace("proc -norom", "proc"), f1)
        self.assertEqual(r3.to_dict()["checker"], FE.CHECKER_V3)
        self.assertNotIn("checker", r1.to_dict())

    def test_stateful_markers_unchanged(self):
        """v3 changes how tables are elaborated, never what counts as state."""
        self.assertEqual(FE.STATEFUL_CELL_MARKERS, ("ff", "latch", "$sr", "$mem", "$fsm"))
        mod = {"cells": {"a": {"type": "$dlatch"}, "b": {"type": "$dff"}, "c": {"type": "$memrd_v2"},
                         "d": {"type": "$pmux"}}}
        self.assertEqual(sorted(FE.stateful_cells(mod)), ["$dff", "$dlatch", "$memrd_v2"])

    def test_argument_errors(self):
        with self.assertRaises(ValueError):
            FE.check_equivalence("a", "b", "T", None, "o", checker="formal_equivalence/v4")
        with self.assertRaises(ValueError):
            FE.check_equivalence("a", "b", "T", None, "o", checker=FE.CHECKER_V3, replay_timeout_s=500)


class GateV4Test(unittest.TestCase):
    def spec(self, **kw):
        d = dict(reference_path=pathlib.Path("r.sv"), language_contract="rtl_language/v1",
                 checker_version=FE.CHECKER_V3, replay_timeout_s=10.0)
        d.update(kw)
        return FG.TaskGateSpec(**d)

    def test_contracts(self):
        self.assertEqual(FG.contract_for(self.spec()), FG.GATE_CONTRACT_V4)
        self.assertEqual(FG.contract_for(self.spec(checker_version=FE.CHECKER_V2)), FG.GATE_CONTRACT_V3)
        self.assertEqual(FG.contract_for(self.spec(checker_version=None, replay_timeout_s=None)), FG.GATE_CONTRACT_V2)
        self.assertEqual(FG.CHECKER_CONTRACTS, {FG.GATE_CONTRACT_V3: FE.CHECKER_V2, FG.GATE_CONTRACT_V4: FE.CHECKER_V3})
        self.assertIn(FG.GATE_CONTRACT_V4, FG.LANGUAGE_CONTRACTS)
        self.assertEqual(schema.GATE_CONTRACT_VERSIONS[-1], "formal_gate/v4")

    def test_spec_validation(self):
        for bad in (dict(language_contract=None), dict(replay_timeout_s=None), dict(replay_timeout_s=999),
                    dict(checker_version=FE.CHECKER_V1)):
            with self.assertRaises(FG.GateError):
                self.spec(**bad)

    def test_settings(self):
        v2 = FG.checker_settings(self.spec(checker_version=FE.CHECKER_V2))
        v3 = FG.checker_settings(self.spec())
        self.assertNotIn("proc", v2)                                   # v3 gate settings unchanged
        self.assertEqual(v3.pop("proc"), "proc -norom")
        self.assertEqual({k: v for k, v in v3.items() if k != "checker"},
                         {k: v for k, v in v2.items() if k != "checker"})

    def test_gate_passes_checker_v3(self):
        seen = {}

        def checker(ref, cand, top, ov, out, solver, wall, **kw):
            seen.update(kw)
            return {"result": FE.EQUIVALENT, "reason": None}
        with tempfile.TemporaryDirectory() as d:
            ref = pathlib.Path(d) / "ref.sv"
            ref.write_text("module RefModule(input a, output b); assign b = a; endmodule\n")
            FG.FormalGate(self.spec(reference_path=ref), checker=checker).check(ref, pathlib.Path(d) / "w")
        self.assertEqual(seen, {"expected_parameters": None, "checker": FE.CHECKER_V3, "replay_timeout_s": 10.0})

    def test_v4_record_fields(self):
        self.assertEqual(schema.GATE_ITERATION_REQUIRED_V4, schema.GATE_ITERATION_REQUIRED_V3)
        self.assertEqual(schema.GATE_FORMAL_REQUIRED_V4, schema.GATE_FORMAL_REQUIRED_V3)
        self.assertEqual(schema.GATE_TERMINAL_REQUIRED_V4, schema.GATE_TERMINAL_REQUIRED_V3)
        fr = {"result": FE.COUNTEREXAMPLE, "reason": None, "checker": FE.CHECKER_V3,
              "structure": {"candidate": {"decisive": []}}}
        verify = {"compile_ok": True, "passed": False, "sim_ran": True, "sim_timed_out": False}
        rec = FG.iteration_record(FG.adjudicate(verify, fr), verify, fr, {}, contract=FG.GATE_CONTRACT_V4)
        self.assertEqual(set(rec), schema.GATE_ITERATION_REQUIRED_V4)
        self.assertEqual(set(rec["formal"]), schema.GATE_FORMAL_REQUIRED_V4)
        self.assertEqual(rec["formal"]["checker"], FE.CHECKER_V3)


@unittest.skipUnless(HAVE_SOURCES, "pinned task sources not present")
class PackageV5Test(unittest.TestCase):
    """v5 = v4 except the gate checker (and the version strings that name the packager)."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_v5_equals_v4_except_checker(self):
        for tid in COLLECTION + PILOT:
            with self.subTest(tid):
                m4 = TP.build(SPECS / f"{tid}.json", self.tmp / "v4", version="v4")
                m5 = TP.build(SPECS / f"{tid}.json", self.tmp / "v5", version="v5")
                p4, p5 = self.tmp / "v4", self.tmp / "v5"
                self.assertEqual((p4 / f"{tid}_prompt.txt").read_bytes(), (p5 / f"{tid}_prompt.txt").read_bytes())
                for suf in ("_ref.sv", "_test.sv"):
                    a, b = (p4 / f"{tid}{suf}").read_text(), (p5 / f"{tid}{suf}").read_text()
                    self.assertEqual(a.replace("task_packager/v4", "task_packager/v5"), b)
                g4, g5 = (json.loads((p / f"{tid}_gate.json").read_text()) for p in (p4, p5))
                self.assertEqual((g4.pop("checker_version"), g5.pop("checker_version")),
                                 (FE.CHECKER_V2, FE.CHECKER_V3))
                self.assertEqual(g4, g5)
                self.assertEqual(m4["test"], m5["test"])                    # same vectors
                self.assertEqual(m5["success_contract"]["gate_contract"], FG.GATE_CONTRACT_V4)
                self.assertEqual(FG.contract_for(FG.TaskGateSpec.load(p5 / f"{tid}_gate.json", p5 / f"{tid}_ref.sv")),
                                 FG.GATE_CONTRACT_V4)

    def test_built_v5_directories_match_a_fresh_build(self):
        for d, tids in (("v5", PILOT), ("v5_collection_r1", COLLECTION)):
            if not (PKGS / d).exists():
                self.skipTest(f"{d} not built here")
            for tid in tids:
                TP.build(SPECS / f"{tid}.json", self.tmp / d, version="v5")
                for f in sorted((self.tmp / d).glob(f"{tid}_*")):
                    self.assertEqual(f.read_bytes(), (PKGS / d / f.name).read_bytes(), f"{d}/{f.name}")

    def test_v4_packages_untouched(self):
        """The existing v4 directories are what v4 builds today (v5 did not change v4)."""
        for d, tids in (("v4", PILOT), ("v4_collection_r1", COLLECTION)):
            if not (PKGS / d).exists():
                continue
            for tid in tids:
                TP.build(SPECS / f"{tid}.json", self.tmp / d, version="v4")
                for f in sorted((self.tmp / d).glob(f"{tid}_*")):
                    self.assertEqual(f.read_bytes(), (PKGS / d / f.name).read_bytes(), f"{d}/{f.name}")


class RecheckTargetTest(unittest.TestCase):
    def test_targets(self):
        self.assertEqual(CR.TARGET_PACKAGE, "v4")                            # default unchanged
        self.assertEqual(CR.TARGETS["v5"], (FG.GATE_CONTRACT_V4, FE.CHECKER_V3))

    def test_target_check_refuses_a_mismatched_package(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d)
            (p / "t_gate.json").write_text(json.dumps({"checker_version": FE.CHECKER_V2}))
            CR._target_check(p, "v4")
            with self.assertRaises(CR.RecheckError):
                CR._target_check(p, "v5")
            with self.assertRaises(CR.RecheckError):
                CR._target_check(p, "v9")

    def _row(self, it, **new):
        base = {"decision": FG.CONTINUE_FAIL, "formal": FE.COUNTEREXAMPLE, "formal_reason": None,
                "formal_class": FG.F_COUNTEREXAMPLE, "replay_confirmed": True, "language": None}
        base.update(new)
        return {"batch": "b", "seed": "seed_0", "task": "t", "iteration": it, "new": base}

    def test_compare(self):
        prev = {"recheck_id": "old", "target_package": "v4", "rows": [
            self._row(1), self._row(2),
            self._row(3, decision=FG.HALT_UNRESOLVED, formal=FE.UNKNOWN, formal_reason="scope_violation",
                      formal_class=FG.F_UNKNOWN, replay_confirmed=None,
                      formal_error="stateful cells after proc: ['$meminit', '$memrd_v2']"),
            self._row(4, decision=FG.HALT_UNRESOLVED, formal=FE.UNKNOWN, formal_reason="scope_violation",
                      formal_class=FG.F_UNKNOWN, replay_confirmed=None,
                      formal_error="stateful cells after proc: ['$dlatch']"),
            self._row(9)]}
        rows = [self._row(1), self._row(2, formal_reason="x"),
                self._row(3, decision="accept", formal=FE.EQUIVALENT, formal_class="equivalent", replay_confirmed=None),
                self._row(4, decision="accept", formal=FE.EQUIVALENT, formal_class="equivalent", replay_confirmed=None),
                self._row(5)]
        c = CR.compare(prev, rows, "sha")
        self.assertEqual((c["candidates_compared"], c["identical"]), (4, 1))
        kinds = {d["id"]: d["kind"] for d in c["differences"]}
        self.assertEqual(kinds, {"b/seed_0/t#2": "unexpected",
                                 "b/seed_0/t#3": "expected:rom_table_no_longer_refused_as_state",
                                 "b/seed_0/t#4": "unexpected"})                # a latch is never "expected"
        self.assertEqual(c["not_in_previous"], ["b/seed_0/t#5"])
        self.assertEqual(c["not_rechecked_now"], ["b/seed_0/t#9"])
        self.assertEqual(sorted(c["unexpected"]), ["b/seed_0/t#2", "b/seed_0/t#4"])


class SourceAuditCheckerTest(unittest.TestCase):
    def test_v3_writes_a_separate_file(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(SA, "SPEC_DIR", pathlib.Path(d)), \
                mock.patch.object(SA, "load", return_value={"candidates": []}), \
                mock.patch.object(SA, "verilogeval_interfaces", return_value={}) as vi, \
                mock.patch.object(sys.modules["formal_equivalence"], "tool_versions", return_value={}):
            (pathlib.Path(d) / "r1_offline.json").write_text(json.dumps({"rows": []}))
            SA.tools("r1", checker=FE.CHECKER_V3)
            self.assertEqual(vi.call_args[0][1], FE.CHECKER_V3)
            self.assertEqual(sorted(p.name for p in pathlib.Path(d).iterdir()),
                             ["r1_offline.json", "r1_tools_checker_v3.json"])
            self.assertEqual(json.loads((pathlib.Path(d) / "r1_tools_checker_v3.json").read_text())["checker"],
                             FE.CHECKER_V3)
            SA.tools("r1")
            self.assertNotIn("checker", json.loads((pathlib.Path(d) / "r1_tools.json").read_text()))
            with self.assertRaises(ValueError):
                SA.tools("r1", checker=FE.CHECKER_V1)


# ------------------------------------------------------------------ real tools (Mac)

@unittest.skipUnless(HAVE_TOOLS, "Icarus/Yosys not present")
class RealToolCheckerV3Test(unittest.TestCase):
    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.n = 0

    def check(self, ref_code, cand_code, checker=FE.CHECKER_V3, top="TopModule"):
        self.n += 1
        d = self.tmp / f"c{self.n}"
        d.mkdir()
        (d / "ref.v").write_text(ref_code)
        (d / "cand.v").write_text(cand_code)
        return FE.check_equivalence(d / "ref.v", d / "cand.v", top, None, d / "out", checker=checker)

    def test_yosys_has_proc_norom(self):
        p = subprocess.run(["yosys", "-h", "proc"], capture_output=True, text=True)
        self.assertIn("-norom", p.stdout)

    def test_diagnosis_rom_cells_only_without_norom(self):
        src = self.tmp / "t.v"
        src.write_text(case_table(ASCON, 5, 5))
        for pc, want_mem in (("proc", True), ("proc -norom", False)):
            d = self.tmp / pc.replace(" ", "_")
            d.mkdir()
            e = FE.elaborate(src, "TopModule", None, d, "t", time.monotonic() + 60, proc_cmd=pc)
            self.assertEqual(any("$mem" in c for c in e.cell_types), want_mem, (pc, e.cell_types))
            self.assertEqual(FE.stateful_cells(e.module) != [], want_mem, pc)

    # correct and incorrect constant lookup tables
    def test_correct_tables_equivalent_under_v3_refused_under_v2(self):
        for table, wi, wo in ((ASCON, 5, 5), (PRESENT, 4, 4), (POPCNT3, 3, 2), (GRAY2BIN4, 4, 4)):
            ref, cand = ternary_chain(table, wi, wo), case_table(table, wi, wo)
            r3 = self.check(ref, cand)
            self.assertEqual(r3.result, FE.EQUIVALENT, (wi, r3.reason, r3.error))
            self.assertEqual(r3.structure["candidate"]["decisive"], [])
            r2 = self.check(ref, cand, checker=FE.CHECKER_V2)
            self.assertEqual((r2.result, r2.reason), (FE.UNKNOWN, "scope_violation"), wi)

    def test_full_case_without_default_is_not_a_latch(self):
        """PRESENT-SBOX style: 16 entries, no default. proc_rmdead marks it full_case."""
        r = self.check(ternary_chain(PRESENT, 4, 4), case_table(PRESENT, 4, 4, default=False))
        self.assertEqual(r.result, FE.EQUIVALENT, (r.reason, r.error))

    def test_wrong_tables_are_counterexamples_at_the_wrong_entry(self):
        for table, wi, wo, k in ((ASCON, 5, 5, 7), (PRESENT, 4, 4, 0), (GRAY2BIN4, 4, 4, 15)):
            bad = list(table)
            bad[k] ^= 1
            r = self.check(ternary_chain(table, wi, wo), case_table(bad, wi, wo))
            self.assertEqual(r.result, FE.COUNTEREXAMPLE, (wi, r.reason, r.error))
            self.assertTrue(r.replay["confirmed"])
            self.assertEqual(int(r.counterexample["inputs"]["x"], 2), k)

    def test_swapped_entries_counterexample(self):
        bad = list(ASCON)
        bad[7], bad[8] = bad[8], bad[7]
        r = self.check(case_table(ASCON, 5, 5), case_table(bad, 5, 5))       # table vs table
        self.assertEqual(r.result, FE.COUNTEREXAMPLE, (r.reason, r.error))
        self.assertIn(int(r.counterexample["inputs"]["x"], 2), (7, 8))
        self.assertTrue(r.replay["confirmed"])

    # equivalence between table-based and ordinary logic implementations (both directions)
    def test_table_vs_logic_both_directions(self):
        for logic, table, wi, wo in ((GRAY2BIN_LOGIC, GRAY2BIN4, 4, 4), (POPCNT3_LOGIC, POPCNT3, 3, 2)):
            for ref, cand in ((logic, case_table(table, wi, wo)), (case_table(table, wi, wo), logic)):
                r = self.check(ref, cand)
                self.assertEqual(r.result, FE.EQUIVALENT, (wi, r.reason, r.error))
        wrong = list(GRAY2BIN4)
        wrong[5] = 0
        r = self.check(GRAY2BIN_LOGIC, case_table(wrong, 4, 4))
        self.assertEqual(r.result, FE.COUNTEREXAMPLE)
        self.assertEqual(int(r.counterexample["inputs"]["x"], 2), 5)

    # continued refusal of genuine state
    def test_genuine_state_still_refused(self):
        for name, ref, cand in (("flop", FLOP_REF, FLOP), ("latch", LATCH_REF, LATCH),
                                ("incomplete_case_latch", ternary_chain(PRESENT, 4, 4),
                                 case_table(PRESENT, 4, 4, default=False, skip=3)),
                                ("written_memory", WRITTEN_MEM_REF, WRITTEN_MEM),
                                ("initialised_array", GRAY2BIN_LOGIC, INIT_ARRAY),
                                ("clocked_table", CLOCKED_TABLE_REF, CLOCKED_TABLE)):
            with self.subTest(name):
                r = self.check(ref, cand)
                self.assertEqual((r.result, r.reason), (FE.UNKNOWN, "scope_violation"), (name, r.error))

    def test_unsupported_structure_still_refused(self):
        spec = FG.TaskGateSpec.load(PKGS / "v5" / "oc22_gray2bin_gate.json", PKGS / "v5" / "oc22_gray2bin_ref.sv") \
            if (PKGS / "v5").exists() else None
        if spec is None:
            self.skipTest("v5 pilot packages not present")
        self.assertEqual(spec.checker_version, FE.CHECKER_V3)
        for name, kinds in (("a1_seed0_gray2bin_iter004.v", ["multiple_drivers"]),
                            ("a1_seed0_gray2bin_iter006.v", ["logic_loop", "multiple_drivers"])):
            r = FG.FormalGate(spec).check(FIX2 / name, self.tmp / name)
            self.assertEqual((r["result"], r["reason"]), (FE.UNKNOWN, "unsupported_structure"), name)
            self.assertEqual(r["structure"]["candidate"]["decisive"], kinds, name)
        bspec = FG.TaskGateSpec.load(PKGS / "v5" / "oc02_bitscan_gate.json", PKGS / "v5" / "oc02_bitscan_ref.sv")
        for name in ("a2_seed1_bitscan_iter007.v", "a2_seed1_bitscan_iter008.v"):
            r = FG.FormalGate(bspec).check(FIX2 / name, self.tmp / name)
            self.assertEqual(r["reason"], "unsupported_structure", name)
        r = FG.FormalGate(bspec).check(FIX2 / "a2_seed1_bitscan_iter010.v", self.tmp / "i10")
        self.assertEqual(r["result"], FE.COUNTEREXAMPLE)

    # the actual failing candidates
    def test_ascon_validation_candidates_under_v5(self):
        if not (PKGS / "v5_collection_r1" / "ot_ascon_sbox_gate.json").exists():
            self.skipTest("v5 collection packages not present")
        spec = TP.load_spec(SPECS / "ot_ascon_sbox.json")
        cands = {c["id"]: c for c in spec["validation_candidates"]}
        want = {"P1": FE.EQUIVALENT, "W1": FE.COUNTEREXAMPLE, "W2": FE.COUNTEREXAMPLE, "W3": FE.COUNTEREXAMPLE}
        self.assertEqual(sorted(cands), sorted(want))
        for ver, d in (("v5", "v5_collection_r1"), ("v4", "v4_collection_r1")):
            gs = FG.TaskGateSpec.load(PKGS / d / "ot_ascon_sbox_gate.json", PKGS / d / "ot_ascon_sbox_ref.sv")
            for cid, c in cands.items():
                p = self.tmp / f"{ver}_{cid}.v"
                p.write_text(c["code"])
                r = FG.FormalGate(gs).check(p, self.tmp / f"{ver}_{cid}")
                if ver == "v5":
                    self.assertEqual(r["result"], want[cid], (cid, r.get("reason"), r.get("error")))
                    if want[cid] == FE.COUNTEREXAMPLE:
                        self.assertTrue(r["replay"]["confirmed"], cid)
                elif cid != "W1":     # recorded v4 behaviour (D-96): the case tables were refused
                    self.assertEqual((r["result"], r["reason"]), (FE.UNKNOWN, "scope_violation"), cid)

    def test_present_sbox_source_self_equivalent_under_v3(self):
        src = next(iter(sorted((REPO / "external_sources" / "source_audit" / "present_encryptor").glob(
            "*/rtl/verilog/sbox.v"))), None)
        if src is None:
            self.skipTest("PRESENT source not pinned here")
        code = src.read_text()
        r = self.check(code, code, top="sbox")
        self.assertEqual(r.result, FE.EQUIVALENT, (r.reason, r.error))
        r2 = self.check(code, code, checker=FE.CHECKER_V2, top="sbox")
        self.assertEqual((r2.result, r2.reason), (FE.UNKNOWN, "scope_violation"))
        alt = ternary_chain(PRESENT, 4, 4, top="sbox", i="data_i", o="data_o")
        self.assertEqual(self.check(code, alt, top="sbox").result, FE.EQUIVALENT)

    def test_validate_v5_packages(self):
        from verilog_eval_demo import package_validation as PV
        for d, tids in (("v5", PILOT), ("v5_collection_r1", COLLECTION)):
            if not (PKGS / d).exists():
                continue
            for tid in tids:
                with self.subTest(tid):
                    rep = PV.validate(SPECS / f"{tid}.json", PKGS / d, self.tmp / f"val_{tid}")
                    self.assertTrue(rep["summary"]["all_checks_passed"], json.dumps(rep["summary"], indent=1))


if __name__ == "__main__":
    unittest.main()
