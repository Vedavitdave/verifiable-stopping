"""ask_model's generation cap and telemetry (D-37, D-43).

Prob089 ran away to ~36,700 tokens because no num_predict was ever sent, bounded
only by the client's 300s socket timeout (docs/prob089_diagnosis.md). The repair is
a length cap on every normal call, applied centrally in ask_model() so it covers
every caller -- the ACE harness, the Reflexion loop, and (should it ever be rerun)
the frozen legacy escalation loop, since all three import this one function. These
tests prove the cap is actually on the wire and that the stop reason is recorded,
without making a real network call.
"""
import json
import pathlib
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import verilog_pipeline as VP  # noqa: E402


def _mock_response(payload: dict):
    """A context-managed fake matching urllib.request.urlopen(...)'s usage as
    `with urlopen(req) as r: r.read()`."""
    cm = MagicMock()
    cm.__enter__.return_value.read.return_value = json.dumps(payload).encode()
    return cm


class NumPredictCapTest(unittest.TestCase):
    """The request payload sent to Ollama."""

    def _sent_options(self, mock_urlopen) -> dict:
        req = mock_urlopen.call_args[0][0]
        body = json.loads(req.data)
        return body["options"]

    @patch("verilog_pipeline.urllib.request.urlopen")
    def test_default_call_carries_the_cap(self, mock_urlopen):
        mock_urlopen.return_value = _mock_response(
            {"response": "x", "prompt_eval_count": 1, "eval_count": 1,
             "total_duration": 1, "eval_duration": 1, "done_reason": "stop"})
        VP.ask_model("prompt", 0.0, seed=1)
        options = self._sent_options(mock_urlopen)
        self.assertEqual(options["num_predict"], VP.MAX_OUTPUT_TOKENS)
        self.assertEqual(VP.MAX_OUTPUT_TOKENS, 2048)

    @patch("verilog_pipeline.urllib.request.urlopen")
    def test_cap_applies_regardless_of_call_type(self, mock_urlopen):
        """Not a Prob089 special case: generation, reflect, reset and reasoning
        calls all funnel through the same ask_model, so all get the cap."""
        mock_urlopen.return_value = _mock_response(
            {"response": "x", "prompt_eval_count": 1, "eval_count": 1,
             "total_duration": 1, "eval_duration": 1, "done_reason": "stop"})
        for call_type in ("initial_generation", "repair_in_place", "reset_resample",
                          "reason_then_generate", "reflect"):
            mock_urlopen.reset_mock()
            VP.ask_model("prompt", 0.0, seed=1, call_type=call_type)
            options = self._sent_options(mock_urlopen)
            self.assertEqual(options["num_predict"], 2048, call_type)

    @patch("verilog_pipeline.urllib.request.urlopen")
    def test_explicit_none_disables_the_cap(self, mock_urlopen):
        """The escape hatch exists for a diagnostic one-off; no caller in this repo
        uses it, so the default path above is what every real call takes."""
        mock_urlopen.return_value = _mock_response(
            {"response": "x", "prompt_eval_count": 1, "eval_count": 1,
             "total_duration": 1, "eval_duration": 1, "done_reason": "stop"})
        VP.ask_model("prompt", 0.0, seed=1, num_predict=None)
        options = self._sent_options(mock_urlopen)
        self.assertNotIn("num_predict", options)

    @patch("verilog_pipeline.urllib.request.urlopen")
    def test_2048_exceeds_every_previously_successful_completion(self, mock_urlopen):
        """Guards the safety argument itself: the largest completion ever observed
        in the calibration + repeatability sweeps was 1,349 output tokens (see
        docs/prob089_diagnosis.md / docs/reliability_audit_results.md). The cap
        must stay comfortably above that, not just above some round number."""
        LARGEST_OBSERVED_COMPLETION = 1349
        self.assertGreater(VP.MAX_OUTPUT_TOKENS, LARGEST_OBSERVED_COMPLETION)


class TelemetryDoneReasonTest(unittest.TestCase):
    """Telemetry records why a call stopped and how much it generated."""

    @patch("verilog_pipeline.urllib.request.urlopen")
    def test_done_reason_and_output_tokens_are_recorded(self, mock_urlopen):
        mock_urlopen.return_value = _mock_response(
            {"response": "code", "prompt_eval_count": 42, "eval_count": 2048,
             "total_duration": 999, "eval_duration": 900, "done_reason": "length"})
        _, telem = VP.ask_model("prompt", 0.0, seed=1, call_type="repair_in_place")
        self.assertEqual(telem["done_reason"], "length")
        self.assertEqual(telem["output_tokens"], 2048)

    @patch("verilog_pipeline.urllib.request.urlopen")
    def test_normal_stop_is_distinguishable_from_truncation(self, mock_urlopen):
        mock_urlopen.return_value = _mock_response(
            {"response": "code", "prompt_eval_count": 42, "eval_count": 130,
             "total_duration": 10, "eval_duration": 9, "done_reason": "stop"})
        _, telem = VP.ask_model("prompt", 0.0, seed=1)
        self.assertEqual(telem["done_reason"], "stop")

    @patch("verilog_pipeline.urllib.request.urlopen")
    def test_missing_done_reason_from_the_server_is_none_not_a_crash(self, mock_urlopen):
        """An older Ollama or a malformed response must not raise -- the field is
        read with .get(), matching every other telemetry field in this function."""
        mock_urlopen.return_value = _mock_response(
            {"response": "code", "prompt_eval_count": 1, "eval_count": 1,
             "total_duration": 1, "eval_duration": 1})
        _, telem = VP.ask_model("prompt", 0.0, seed=1)
        self.assertIsNone(telem["done_reason"])

    @patch("verilog_pipeline.urllib.request.urlopen")
    def test_telemetry_matches_the_frozen_schema_contract(self, mock_urlopen):
        """ask_model's output feeds every generation_call / reflection_call in a
        trajectory record; it must satisfy ace.schema's TELEMETRY contract."""
        from ace import schema
        mock_urlopen.return_value = _mock_response(
            {"response": "code", "prompt_eval_count": 1, "eval_count": 1,
             "total_duration": 1, "eval_duration": 1, "done_reason": "stop"})
        _, telem = VP.ask_model("prompt", 0.0, seed=1)
        missing, unexpected = schema.check(
            telem, schema.TELEMETRY_REQUIRED, schema.TELEMETRY_OPTIONAL)
        self.assertEqual(missing, set())
        self.assertEqual(unexpected, set())


if __name__ == "__main__":
    unittest.main()
