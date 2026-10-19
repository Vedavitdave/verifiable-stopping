"""D-101: source audit r2 registry and its offline result. No simulator."""
import hashlib
import json
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

from verilog_eval_demo import source_audit as SA

SPEC = SA.SPEC_DIR


class R2RegistryTest(unittest.TestCase):
    def setUp(self):
        self.d = SA.load("r2")

    def test_declared_and_flags_known(self):
        self.assertEqual(len(self.d["candidates"]), 18)
        self.assertEqual(len({c["id"] for c in self.d["candidates"]}), 18)
        known = set(SA.EXCLUDING_FLAGS) | SA.NOTE_FLAGS
        for c in self.d["candidates"]:
            self.assertTrue(set(c["manual_flags"]) <= known | {"no_file_license_header"}, c["id"])
            self.assertIn(c["repo"], self.d["repos"])
            if c["input_bits"] is not None:
                self.assertLessEqual(c["input_bits"], SA.MAX_INPUT_BITS, c["id"])

    def test_configured_parameters_are_declared(self):
        for c in self.d["candidates"]:
            if {"no_parameter_default", "default_over_input_bound_configured"} & set(c["manual_flags"]):
                self.assertTrue(c["defaults"] and c.get("note"), c["id"])

    def test_r1_files_unchanged(self):
        self.assertEqual(hashlib.sha256((SPEC / "r1_offline.json").read_bytes()).hexdigest()[:12], "46e30e8f3952")

    @unittest.skipUnless(all(SA.pinned_path(SA.load("r2"), c).is_file() for c in SA.load("r2")["candidates"]),
                         "r2 sources not pinned here")
    def test_offline_is_reproducible(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for f in ("r2_candidates.json", "r2_pinned.json"):
            shutil.copy(SPEC / f, tmp / f)
        with mock.patch.object(SA, "SPEC_DIR", tmp):
            SA.offline("r2")
        self.assertEqual((tmp / "r2_offline.json").read_bytes(), (SPEC / "r2_offline.json").read_bytes())
        s = json.loads((SPEC / "r2_offline.json").read_text())["summary"]
        self.assertEqual(s["by_status"], {"eligible_pending_tools": 8, "parameter_configured": 4, "excluded": 6})


if __name__ == "__main__":
    unittest.main()
