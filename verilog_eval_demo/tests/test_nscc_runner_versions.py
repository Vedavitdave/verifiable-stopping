"""Exercise the actual PBS Icarus version block without NSCC or a model."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


class RunnerVersionTests(unittest.TestCase):
    def run_version_block(self, tool_body):
        source = (ROOT / "nscc" / "run_formal_repair_poc.pbs").read_text()
        start = source.index('IVERILOG_VER="$(iverilog -V')
        end = source.index('OLLAMA_VER=', start)
        block = source[start:end]
        script = (
            "set -euo pipefail\n"
            "fail() { printf '%s\\n' \"PREFLIGHT FAILED: $*\" >&2; exit 2; }\n"
            + block
            + '\nprintf "VERSION=%s\\n" "$IVERILOG_VER"\n'
        )
        with tempfile.TemporaryDirectory() as temp:
            tool = Path(temp) / "iverilog"
            tool.write_text("#!/bin/bash\n" + tool_body)
            tool.chmod(0o755)
            env = dict(os.environ, PATH=temp + ":/usr/bin:/bin")
            return subprocess.run(
                ["/bin/bash", "-c", script], env=env,
                capture_output=True, text=True, timeout=10,
            )

    def test_verbose_version_does_not_trigger_sigpipe(self):
        result = self.run_version_block(
            "printf 'Icarus Verilog test version\\n'\n"
            "for ((i=0; i<8192; i++)); do\n"
            "  printf 'Additional version/license text: %0128d\\n' \"$i\"\n"
            "done\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "VERSION=Icarus Verilog test version\n")

    def test_failed_version_command_still_refuses_preflight(self):
        result = self.run_version_block(
            "printf 'tool startup failed\\n' >&2\nexit 7\n"
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("PREFLIGHT FAILED: iverilog -V failed: tool startup failed", result.stderr)
        self.assertNotIn("VERSION=", result.stdout)

    def test_single_line_without_newline_is_retained(self):
        result = self.run_version_block("printf 'Icarus Verilog test version'\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "VERSION=Icarus Verilog test version\n")


class FollowupLauncherTests(unittest.TestCase):
    def test_wrappers_delegate_only_to_their_own_fresh_run_id_with_same_resources(self):
        for name, run_id in (("run_formal_repair_followup.pbs", "qwen25coder7b-t0-poc-r2"),
                             ("run_formal_repair_r3.pbs", "qwen25coder7b-t0-poc-r3")):
            with self.subTest(name):
                wrapper = ROOT / "nscc" / name
                source = wrapper.read_text()
                for line in ("#PBS -P personal-dave0015", "#PBS -q normal",
                             "#PBS -l select=1:ncpus=16:ngpus=1:mem=110gb",
                             "#PBS -l walltime=02:00:00"):
                    self.assertIn(line, source)
                with tempfile.TemporaryDirectory() as temp:
                    nscc = Path(temp) / "nscc"
                    nscc.mkdir()
                    (nscc / "run_formal_repair_poc.pbs").write_text(
                        'printf "RUN_ID=%s\\n" "$FORMAL_REPAIR_RUN_ID"\n'
                    )
                    result = subprocess.run(["/bin/bash", str(wrapper)],
                        env=dict(os.environ, PBS_O_WORKDIR=temp), capture_output=True, text=True,
                        timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, f"RUN_ID={run_id}\n")

    def test_shared_launcher_pins_schema_to_registered_run_id(self):
        source = (ROOT / "nscc" / "run_formal_repair_poc.pbs").read_text()
        start = source.index('case "$RUN_ID" in')
        block = source[start:source.index("esac", start) + len("esac")]
        for rid, schema in (("qwen25coder7b-t0-poc-r1", "formal_repair_poc/v1"),
                            ("qwen25coder7b-t0-poc-r2", "formal_repair_poc/v2"),
                            ("qwen25coder7b-t0-poc-r3", "formal_repair_poc/v2"),
                            ("unregistered-run", None)):
            with self.subTest(rid):
                script = ("set -euo pipefail\n"
                          "fail() { printf '%s\\n' \"$*\" >&2; exit 2; }\n"
                          + block + '\nprintf "%s\\n" "$EXPECTED_RECORD_SCHEMA"\n')
                result = subprocess.run(["/bin/bash", "-c", script],
                    env=dict(os.environ, RUN_ID=rid), capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0 if schema else 2, result.stderr)
                if schema:
                    self.assertEqual(result.stdout.strip(), schema)
                else:
                    self.assertIn("outside the registered pilot scopes", result.stderr)

    def test_shared_launcher_pins_prompt_version_for_runs_sharing_a_schema(self):
        source = (ROOT / "nscc" / "run_formal_repair_poc.pbs").read_text()
        start = source.rindex('case "$RUN_ID" in', 0, source.index("EXPECTED_PROMPT_VERSION"))
        block = source[start:source.index("esac", start) + len("esac")]
        for rid, version in (("qwen25coder7b-t0-poc-r1", ""),
                             ("qwen25coder7b-t0-poc-r2", "fixed-starting-interface/v1"),
                             ("qwen25coder7b-t0-poc-r3", "fixed-starting-interface/v2")):
            with self.subTest(rid):
                script = "set -euo pipefail\n" + block + '\nprintf "%s\\n" "$EXPECTED_PROMPT_VERSION"\n'
                result = subprocess.run(["/bin/bash", "-c", script],
                    env=dict(os.environ, RUN_ID=rid), capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), version)
        self.assertIn('"$EXPECTED_RECORD_SCHEMA" "$EXPECTED_PROMPT_VERSION"', source)
        self.assertIn("prompt version mismatch", source)
