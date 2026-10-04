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
