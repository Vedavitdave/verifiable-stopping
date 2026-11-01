"""support_files/v1: bounded multi-file references (same pinned commit, at most three files).
Synthetic fixtures in a temporary root; no simulator needed."""
import copy
import json
import pathlib
import shutil
import tempfile
import unittest

from verilog_eval_demo import task_packager as TP

LIC = "// SPDX-License-Identifier: Apache-2.0\n"
COMMIT = "external_sources/source_audit/proj/0123456789ab"
FILES = {
    "rtl/top_m.v": LIC + "module top_m(input [3:0] a, output [3:0] y);\n`include \"defs.vh\"\n"
                         "  sub_m #(.W(4)) u_sub (.a(a ^ K), .y(y)); // sub_m in a comment stays\nendmodule\n",
    "rtl/sub_m.v": LIC + "module sub_m #(parameter W = 4) (input [W-1:0] a, output [W-1:0] y);\n"
                         "  assign y = ~a; /* \"sub_m\" */\nendmodule : sub_m\n",
    "inc/defs.vh": LIC + "localparam [3:0] K = 4'd5;\n",
    "rtl/prelude.sv": LIC + "`ifndef PRE\n`define PRE\ntypedef enum bit [1:0] { MODE_A = 2'd0, MODE_B = 2'd1 } mode_t;\n`endif\n",
    "rtl/nolicence.v": "module sub_m #(parameter W = 4) (input [W-1:0] a, output [W-1:0] y);\n  assign y = a;\nendmodule\n",
    "rtl/sub_dup.v": LIC + "module sub_m (input [3:0] a, output [3:0] y);\n  assign y = a;\nendmodule\n",
    "rtl/extra.v": LIC + "module extra_m (input a, output y);\n  assign y = a;\nendmodule\n",
}


def entry(root, path, role):
    p = root / COMMIT / path
    return {"path": path, "local_file": f"{COMMIT}/{path}", "sha256": TP.sha256_file(p), "role": role,
            "license_evidence": "per-file SPDX Apache-2.0 (fixture)"}


def make(root, support):
    for path, text in FILES.items():
        p = root / COMMIT / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    top = root / COMMIT / "rtl/top_m.v"
    return {"schema": "task_spec/v1", "task_id": "mf_fixture",
            "provenance": {"source": "fixture", "project": "proj", "commit": "0123456789ab" + "0" * 28,
                           "upstream_file": "rtl/top_m.v", "local_file": f"{COMMIT}/rtl/top_m.v",
                           "source_sha256": TP.sha256_file(top)},
            "reference": {"top": "top_m", "parameters": {}, "core_module_name": "pkg_mf_fixture_core",
                          "support_files": [entry(root, p, r) for p, r in support]},
            "interface": [{"name": "a", "direction": "input", "width": 4}, {"name": "y", "direction": "output", "width": 4}],
            "description": "This circuit inverts every bit of a after an exclusive-or with five. It is purely combinational.",
            "test": {"max_random_vectors": 512}, "gate": {}, "formal_available_at_evaluation": True}


class SupportFilesTest(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.ok = [("rtl/sub_m.v", "submodule"), ("inc/defs.vh", "include")]

    def build(self, spec, out="pkg"):
        sp = self.root / "spec.json"
        sp.write_text(json.dumps(spec))
        return TP.build(sp, self.root / out, root=self.root, version="v5")

    def test_assembly_order_renames_and_comments(self):
        m = self.build(make(self.root, self.ok))
        ref = (self.root / "pkg/mf_fixture_ref.sv").read_text()
        i_sub, i_core = ref.index("module pkg_mf_fixture__sub_m"), ref.index("module pkg_mf_fixture_core")
        self.assertLess(i_sub, i_core)                                    # submodules before the top
        self.assertIn("pkg_mf_fixture__sub_m #(.W(4)) u_sub", ref)       # instantiation renamed
        self.assertIn("endmodule : pkg_mf_fixture__sub_m", ref)           # end label renamed
        self.assertIn("// sub_m in a comment stays", ref)                # comments untouched
        self.assertIn('/* "sub_m" */', ref)                               # strings/comments untouched
        self.assertIn("localparam [3:0] K = 4'd5;", ref)                  # include inlined in place
        self.assertNotIn("`include", ref.split("supporting files")[1].replace("begin include", ""))
        self.assertEqual(m["support_files"]["renames"], {"sub_m": "pkg_mf_fixture__sub_m"})
        self.assertEqual([f["sha256"] for f in m["support_files"]["files"]],
                         [TP.sha256_file(self.root / COMMIT / p) for p, _ in self.ok])

    def test_prompt_has_no_supporting_code(self):
        self.build(make(self.root, self.ok))
        prompt = (self.root / "pkg/mf_fixture_prompt.txt").read_text()
        for word in ("sub_m", "defs.vh", "localparam", "4'd5", "top_m"):
            self.assertNotIn(word, prompt)

    def test_reproducible(self):
        spec = make(self.root, self.ok)
        self.build(spec, "a")
        self.build(copy.deepcopy(spec), "b")
        for f in sorted((self.root / "a").iterdir()):
            self.assertEqual(f.read_bytes(), (self.root / "b" / f.name).read_bytes(), f.name)

    def test_unit_prelude_goes_first(self):
        spec = make(self.root, [("rtl/sub_m.v", "submodule"), ("inc/defs.vh", "include"), ("rtl/prelude.sv", "unit_prelude")])
        m = self.build(spec)
        ref = (self.root / "pkg/mf_fixture_ref.sv").read_text()
        self.assertLess(ref.index("typedef enum"), ref.index("module pkg_mf_fixture__sub_m"))
        self.assertEqual(m["support_files"]["prelude_names"], ["MODE_A", "MODE_B", "mode_t"])

    def assertRefused(self, spec, text):
        with self.assertRaises(TP.PackageError) as cm:
            self.build(spec)
        self.assertIn(text, str(cm.exception))

    # ---- missing dependencies
    def test_missing_submodule_declaration(self):
        self.assertRefused(make(self.root, [("inc/defs.vh", "include")]), "undeclared submodule 'sub_m'")

    def test_missing_include_declaration(self):
        self.assertRefused(make(self.root, [("rtl/sub_m.v", "submodule")]), "undeclared include 'defs.vh'")

    def test_missing_file(self):
        spec = make(self.root, self.ok)
        (self.root / COMMIT / "inc/defs.vh").unlink()
        self.assertRefused(spec, "missing supporting file")

    def test_unused_submodule(self):
        self.assertRefused(make(self.root, self.ok + [("rtl/extra.v", "submodule")]), "never instantiated")

    # ---- changed hashes
    def test_changed_hash(self):
        spec = make(self.root, self.ok)
        (self.root / COMMIT / "rtl/sub_m.v").write_text(FILES["rtl/sub_m.v"] + "// edited\n")
        self.assertRefused(spec, "SHA-256 of rtl/sub_m.v differs")

    def test_wrong_declared_hash(self):
        spec = make(self.root, self.ok)
        spec["reference"]["support_files"][1]["sha256"] = "0" * 64
        self.assertRefused(spec, "SHA-256 of inc/defs.vh differs")

    # ---- conflicting names
    def test_two_files_same_module(self):
        self.assertRefused(make(self.root, self.ok + [("rtl/sub_dup.v", "submodule")]), "conflicting module or package names")

    def test_renamed_name_already_used(self):
        spec = make(self.root, self.ok)
        p = self.root / COMMIT / "rtl/top_m.v"
        p.write_text(FILES["rtl/top_m.v"].replace("endmodule", "  wire pkg_mf_fixture__sub_m;\nendmodule"))
        spec["provenance"]["source_sha256"] = TP.sha256_file(p)
        self.assertRefused(spec, "already in use")

    def test_prelude_name_conflicts_with_port(self):
        spec = make(self.root, self.ok + [("rtl/prelude.sv", "unit_prelude")])
        p = self.root / COMMIT / "rtl/prelude.sv"
        p.write_text(FILES["rtl/prelude.sv"].replace("MODE_B", "y"))
        spec["reference"]["support_files"][2]["sha256"] = TP.sha256_file(p)
        self.assertRefused(spec, "unit_prelude names conflict")

    # ---- bounds, provenance and licence
    def test_at_most_three(self):
        spec = make(self.root, self.ok + [("rtl/prelude.sv", "unit_prelude"), ("rtl/extra.v", "submodule")])
        self.assertRefused(spec, "at most 3")

    def test_same_commit_only(self):
        spec = make(self.root, self.ok)
        spec["reference"]["support_files"][0]["local_file"] = "external_sources/source_audit/proj/fedcba987654/rtl/sub_m.v"
        self.assertRefused(spec, "not from the top file's pinned repository commit")

    def test_licence_required(self):
        spec = make(self.root, [("rtl/nolicence.v", "submodule"), ("inc/defs.vh", "include")])
        self.assertRefused(spec, "no per-file licence")

    def test_unknown_role(self):
        spec = make(self.root, self.ok)
        spec["reference"]["support_files"][0]["role"] = "anything"
        self.assertRefused(spec, "bad entry")


if __name__ == "__main__":
    unittest.main()
