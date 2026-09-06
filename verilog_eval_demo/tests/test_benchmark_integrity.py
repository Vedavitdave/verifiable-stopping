"""The official VerilogEval testbenches and reference modules must never change.

The harness reads them and writes candidates/sim binaries elsewhere. If this test
fails, something wrote into problems/ and every result produced since is suspect.
"""
import hashlib
import json
import pathlib
import unittest

HERE = pathlib.Path(__file__).resolve().parent
PROBLEMS = HERE.parent / "problems"
MANIFEST = HERE / "benchmark_manifest.json"


class BenchmarkIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads(MANIFEST.read_text())

    def test_manifest_covers_every_testbench_and_reference(self):
        on_disk = {p.name for p in PROBLEMS.glob("*_test.sv")} | \
                  {p.name for p in PROBLEMS.glob("*_ref.sv")}
        self.assertEqual(on_disk, set(self.manifest["files"]),
                         "a testbench or reference was added or removed")

    def test_no_testbench_or_reference_has_been_modified(self):
        changed = []
        for name, expected in self.manifest["files"].items():
            actual = hashlib.sha256((PROBLEMS / name).read_bytes()).hexdigest()
            if actual != expected:
                changed.append(name)
        self.assertEqual(changed, [], f"official benchmark files modified: {changed}")

    def test_harness_writes_no_artifacts_into_problems(self):
        strays = [p.name for p in PROBLEMS.iterdir()
                  if p.suffix in {".vcd", ".jsonl", ".json"} or p.name.startswith("iter_")]
        self.assertEqual(strays, [], f"harness artifacts leaked into problems/: {strays}")


if __name__ == "__main__":
    unittest.main()
