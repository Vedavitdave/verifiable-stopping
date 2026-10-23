"""Explicit public/source port mapping; unmapped tasks retain identical bytes."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from verilog_eval_demo import task_packager as TP

ROOT = Path(__file__).resolve().parents[2]
SPECS = ROOT / "verilog_eval_demo/task_specs"


class SourcePortMapTest(unittest.TestCase):
    def setUp(self):
        self.spec = TP.load_spec(SPECS / "secworks_sha256_k.json")

    def test_wrapper_maps_source_name_without_changing_prompt(self):
        source = (ROOT / self.spec["provenance"]["local_file"]).read_text()
        ref = TP.build_reference(self.spec, source, "v5")
        self.assertIn(".K(K_val)", ref)
        self.assertNotIn(".K_val(K_val)", ref)
        old = copy.deepcopy(self.spec)
        del old["reference"]["port_map"]
        self.assertEqual(TP.build_prompt(old, "v5"), TP.build_prompt(self.spec, "v5"))
        recorded = ROOT / "external_sources/task_packages/v5_collection_b3/secworks_sha256_k_prompt.txt"
        self.assertEqual(hashlib.sha256(TP.build_prompt(self.spec, "v5").encode()).hexdigest(),
                         hashlib.sha256(recorded.read_bytes()).hexdigest())

    def test_invalid_mapping_refused(self):
        for mapping in ({"missing": "K"}, {"K_val": "round"}, {"K_val": "K); injected"}, []):
            with self.subTest(mapping=mapping):
                spec = copy.deepcopy(self.spec)
                spec["reference"]["port_map"] = mapping
                with self.assertRaises(TP.PackageError):
                    TP.source_port_map(spec)

    def test_manifest_records_mapping(self):
        with tempfile.TemporaryDirectory() as d:
            m = TP.build(SPECS / "secworks_sha256_k.json", Path(d), version="v5")
            self.assertEqual(m["source_port_mapping"],
                             {"rule": "source_port_map/v1", "ports": {"round": "round", "K_val": "K"}})

    def test_other_b3_packages_byte_identical(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            for task in ("nyuzi_reciprocal_rom", "zipcpu_iscachable", "caliptra_axi_addr"):
                TP.build(SPECS / (task + ".json"), out, version="v5")
                for p in out.glob(task + "_*"):
                    previous = ROOT / "external_sources/task_packages/v5_collection_b3" / p.name
                    self.assertEqual(p.read_bytes(), previous.read_bytes(), p.name)


if __name__ == "__main__":
    unittest.main()
