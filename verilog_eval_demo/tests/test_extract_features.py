"""Tests for extract_features.py.

Every fixture below is VERBATIM text taken from the stored trajectories, not
invented -- the point of the parser is to survive the real grammar, so the tests
must exercise the real grammar.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from extract_features import extract, parse_sim_output, parse_compile_output  # noqa: E402


SIMPLE_FAIL = """Hint: Output 'z' has 205 mismatches. First mismatch occurred at time 20.
Hint: Total mismatched samples is 205 out of 436 samples

Simulation finished at 2180 ps
Mismatches: 205 in 436 samples
"""

PASS = """Hint: Output 'out' has no mismatches.
Hint: Total mismatched samples is 0 out of 219 samples

Simulation finished at 1096 ps
Mismatches: 0 in 219 samples
"""

SEMANTIC = """Hint: Your reset should be asynchronous, but doesn't appear to be.
/path/Prob085_shift4_test.sv:76: $finish called at 2136 (1ps)
Hint: Output 'q' has 73 mismatches. First mismatch occurred at time 40.
Hint: Total mismatched samples is 73 out of 427 samples

Simulation finished at 2136 ps
Mismatches: 73 in 427 samples
"""

MULTI_SIGNAL = """Hint: next_state[0] is incorrect.
Hint: next_state[1] is incorrect.
Hint: next_state[2] is   correct.
Hint: Output 'next_state' has 203 mismatches. First mismatch occurred at time 20.
Hint: Output 'out1' has 18 mismatches. First mismatch occurred at time 60.
Hint: Output 'out2' has 63 mismatches. First mismatch occurred at time 55.
Hint: Output 'done' has no mismatches.
Hint: Total mismatched samples is 203 out of 224 samples

Simulation finished at 1121 ps
Mismatches: 203 in 224 samples
"""

WAVEFORM_X = """Hint: The first test case is a blinker (initial state = 256'h7). First mismatch occurred at cycle 2.
Hint:
Hint: Cycle 2:         Your game state       Reference game state
Hint:   q[255:240]     xxxxxxxxxxxxxxxx      0000000000000010
Hint:   q[ 15:  0]     xxxxxxxxxxxxxxxx      0000000000000010
Hint: Output 'q' has 900 mismatches. First mismatch occurred at time 15.
Hint: Total mismatched samples is 900 out of 1000 samples

Simulation finished at 5000 ps
Mismatches: 900 in 1000 samples
"""

COMPILE_ERR = """/path/gen.sv:12: syntax error
/path/gen.sv:12: error: Invalid module instantiation
/path/gen.sv:19: error: Unknown module type: foo
2 error(s) during elaboration.
"""


def test_simple_fail():
    f = parse_sim_output(SIMPLE_FAIL)
    assert f["wrong_signals"] == ["z"]
    assert f["per_signal_mismatches"] == {"z": 205}
    assert f["first_div_time_raw"] == 20
    assert f["tb_end_time"] == 2180
    assert f["sample_total"] == 436
    assert abs(f["mismatch_frac"] - 205 / 436) < 1e-12
    assert abs(f["sample_period_ps"] - 5.0) < 0.05
    assert abs(f["first_div_sample_idx"] - 4.0) < 0.05
    assert f["hint_unparsed"] == 0


def test_pass_row_has_no_divergence():
    # via extract(), not parse_sim_output(): parse_* returns a PARTIAL dict that
    # the caller merges into the defaulted schema, so absent-vs-None only has a
    # defined meaning on a full row.
    f = extract({"compile_ok": True, "sim_output": PASS})
    assert f["wrong_signals"] == []
    assert f["clean_signals"] == ["out"]
    assert f["n_outputs_wrong"] == 0
    assert f["frac_outputs_wrong"] == 0.0
    assert f["first_div_time_raw"] is None
    assert f["first_div_sample_idx"] is None
    assert f["mismatch_frac"] == 0.0
    assert f["hint_unparsed"] == 0


def test_semantic_flag():
    f = parse_sim_output(SEMANTIC)
    assert f["sem_reset_should_be_async"] is True
    assert f["sem_reset_should_be_sync"] is False
    assert f["sem_any"] is True
    assert f["sem_count"] == 1
    assert f["hint_unparsed"] == 0


def test_multi_signal_and_next_state():
    f = parse_sim_output(MULTI_SIGNAL)
    assert f["wrong_signals"] == ["next_state", "out1", "out2"]
    assert f["clean_signals"] == ["done"]
    assert f["n_outputs_reported"] == 4
    assert abs(f["frac_outputs_wrong"] - 0.75) < 1e-12
    # earliest and latest divergence across signals
    assert f["first_div_time_raw"] == 20
    assert f["last_div_time_raw"] == 60
    assert f["div_time_spread_raw"] == 40
    # 2 of 3 reported next_state bits are wrong
    assert f["next_state_bits_wrong"] == 2
    assert f["next_state_bits_total"] == 3
    assert f["hint_unparsed"] == 0


def test_waveform_x_propagation():
    f = parse_sim_output(WAVEFORM_X)
    assert f["has_x_output"] is True
    assert f["first_div_cycle"] == 2
    assert f["hint_unparsed"] == 0


def test_compile_errors():
    f = parse_compile_output(COMPILE_ERR)
    assert f["compile_first_line"] == 12
    assert f["compile_distinct_lines"] == 2
    assert f["compile_error_count"] >= 2


def test_extract_routes_by_stage():
    assert extract({"compile_ok": False, "compile_output": COMPILE_ERR})["stage"] == "compile_error"
    assert extract({"compile_ok": True, "sim_output": PASS})["stage"] == "sim_ran"
    assert extract({"compile_ok": True, "sim_timed_out": True, "sim_output": ""})["stage"] == "sim_timeout"


def test_every_row_has_every_key():
    """A missing key and a null value must never be confusable downstream."""
    a = extract({"compile_ok": False, "compile_output": COMPILE_ERR})
    b = extract({"compile_ok": True, "sim_output": MULTI_SIGNAL})
    assert set(a) == set(b)
