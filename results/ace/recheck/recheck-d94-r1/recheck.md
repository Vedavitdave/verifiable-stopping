# Candidate re-check recheck-d94-r1

84 saved candidates; target package v4, formal_gate/v3, checker formal_equivalence/v2 (replay budget 10.0 s). No model calls. Code {'head': 'e71b107ab51ce8b8e3aa4a1cbd5fcb81cff0fc06', 'tracked_changes': True}. Tools {'yosys': 'Yosys 0.69+post (git sha1 143eb14f9cc55d6f8927e68523b0c9d2166ed02c, Release, AppleClang clang++ 17.0.0.17000604)', 'iverilog': 'Icarus Verilog version 13.0 (stable) (v13_0)'}.

Original batches unchanged: before [('pilot-a-r1', True), ('pilot-a2-r1', True)], after [('pilot-a-r1', True), ('pilot-a2-r1', True)].

## Changes

| Change | Candidates |
|---|---|
| expected:directed_vectors_fail_a_formally_rejected_icarus_pass | 2 |
| expected:language_contract_not_in_recorded_run | 8 |
| expected:structural_check_instead_of_replay_timeout | 2 |
| unchanged | 70 |
| unexpected:continue_fail/counterexample -> continue_fail/unsupported_structure | 2 |

## Unexpected (investigate)

- pilot-a-r1/seed_0/oc22_gray2bin#4: unexpected:continue_fail/counterexample -> continue_fail/unsupported_structure
- pilot-a-r1/seed_0/oc22_gray2bin#6: unexpected:continue_fail/counterexample -> continue_fail/unsupported_structure

## Unknown formal results

- pilot-a-r1/seed_0/oc22_gray2bin#4: unsupported_structure (Yosys check reported {'candidate': ['multiple_drivers']}; a proof on this netlist is not trusted (unsupported structure, not a proven functional error))
- pilot-a-r1/seed_0/oc22_gray2bin#6: unsupported_structure (Yosys check reported {'candidate': ['logic_loop', 'multiple_drivers']}; a proof on this netlist is not trusted (unsupported structure, not a proven functional error))
- pilot-a2-r1/seed_1/oc02_bitscan#7: unsupported_structure (Yosys check reported {'candidate': ['multiple_drivers']}; a proof on this netlist is not trusted (unsupported structure, not a proven functional error))
- pilot-a2-r1/seed_1/oc02_bitscan#8: unsupported_structure (Yosys check reported {'candidate': ['multiple_drivers']}; a proof on this netlist is not trusted (unsupported structure, not a proven functional error))

## Structural findings

- pilot-a-r1/seed_0/oc22_gray2bin#4: Yosys decisive ['multiple_drivers'], placements {'after_proc': {'multiple_drivers': 1}, 'after_flatten': {'multiple_drivers': 1}}, source scan ['xor_signals']/[]
- pilot-a-r1/seed_0/oc22_gray2bin#6: Yosys decisive ['logic_loop', 'multiple_drivers'], placements {'after_proc': {'multiple_drivers': 1, 'logic_loop': 1}, 'after_flatten': {'multiple_drivers': 1, 'logic_loop': 1}}, source scan ['bin']/[]
- pilot-a2-r1/seed_1/oc02_bitscan#7: Yosys decisive ['multiple_drivers'], placements {'after_proc': {'multiple_drivers': 1}, 'after_flatten': {'multiple_drivers': 1}}, source scan ['out']/['out']
- pilot-a2-r1/seed_1/oc02_bitscan#8: Yosys decisive ['multiple_drivers'], placements {'after_proc': {'multiple_drivers': 1}, 'after_flatten': {'multiple_drivers': 1}}, source scan ['out']/['out']
- pilot-a2-r1/seed_2/oc02_bitscan#5: Yosys decisive None, placements {}, source scan ['out']/['out']
- pilot-a2-r1/seed_2/oc02_bitscan#6: Yosys decisive None, placements {}, source scan ['out']/['out']

## Costs (s)

{"icarus_recorded_test": 1.241, "icarus_v4_test": 1.242, "formal_v3": 4.103, "formal_v3_max": 0.163, "recorded_formal": 244.249}

## Per candidate

| Candidate | Recorded | New | v4 Icarus | Change |
|---|---|---|---|---|
| pilot-a-r1/seed_0/oc02_bitscan#1 | continue_fail/unknown | language_reject/None |  | expected:language_contract_not_in_recorded_run |
| pilot-a-r1/seed_0/oc02_bitscan#2 | not_run/None | language_reject/None |  | expected:language_contract_not_in_recorded_run |
| pilot-a-r1/seed_0/oc02_bitscan#3 | not_run/None | language_reject/None |  | expected:language_contract_not_in_recorded_run |
| pilot-a-r1/seed_0/oc02_bitscan#4 | halt_unresolved/unknown | language_reject/None |  | expected:language_contract_not_in_recorded_run |
| pilot-a-r1/seed_0/oc22_gray2bin#1 | continue_fail/counterexample | continue_fail/counterexample | 12/16 | unchanged |
| pilot-a-r1/seed_0/oc22_gray2bin#2 | not_run/None | not_run/None | None/None | unchanged |
| pilot-a-r1/seed_0/oc22_gray2bin#3 | continue_fail/counterexample | continue_fail/counterexample | 15/16 | unchanged |
| pilot-a-r1/seed_0/oc22_gray2bin#4 | continue_fail/counterexample | continue_fail/unsupported_structure | 15/16 | unexpected:continue_fail/counterexample -> continue_fail/unsupported_structure |
| pilot-a-r1/seed_0/oc22_gray2bin#5 | continue_fail/counterexample | continue_fail/counterexample | 14/16 | unchanged |
| pilot-a-r1/seed_0/oc22_gray2bin#6 | continue_fail/counterexample | continue_fail/unsupported_structure | 14/16 | unexpected:continue_fail/counterexample -> continue_fail/unsupported_structure |
| pilot-a-r1/seed_0/oc22_gray2bin#7 | not_run/None | not_run/None | None/None | unchanged |
| pilot-a-r1/seed_0/oc26_mux4to1#1 | accept/equivalent | accept/equivalent | pass | unchanged |
| pilot-a-r1/seed_1/oc02_bitscan#1 | continue_fail/unknown | language_reject/None |  | expected:language_contract_not_in_recorded_run |
| pilot-a-r1/seed_1/oc02_bitscan#2 | halt_unresolved/unknown | language_reject/None |  | expected:language_contract_not_in_recorded_run |
| pilot-a-r1/seed_1/oc22_gray2bin#1 | continue_fail/counterexample | continue_fail/counterexample | 12/16 | unchanged |
| pilot-a-r1/seed_1/oc22_gray2bin#2 | continue_fail/counterexample | continue_fail/counterexample | 12/16 | unchanged |
| pilot-a-r1/seed_1/oc22_gray2bin#3 | continue_fail/counterexample | continue_fail/counterexample | 12/16 | unchanged |
| pilot-a-r1/seed_1/oc22_gray2bin#4 | continue_fail/counterexample | continue_fail/counterexample | 14/16 | unchanged |
| pilot-a-r1/seed_1/oc22_gray2bin#5 | accept/equivalent | accept/equivalent | pass | unchanged |
| pilot-a-r1/seed_1/oc26_mux4to1#1 | accept/equivalent | accept/equivalent | pass | unchanged |
| pilot-a-r1/seed_2/oc02_bitscan#1 | continue_fail/unknown | language_reject/None |  | expected:language_contract_not_in_recorded_run |
| pilot-a-r1/seed_2/oc02_bitscan#2 | halt_unresolved/unknown | language_reject/None |  | expected:language_contract_not_in_recorded_run |
| pilot-a-r1/seed_2/oc22_gray2bin#1 | continue_fail/counterexample | continue_fail/counterexample | 12/16 | unchanged |
| pilot-a-r1/seed_2/oc22_gray2bin#2 | continue_fail/counterexample | continue_fail/counterexample | 14/16 | unchanged |
| pilot-a-r1/seed_2/oc22_gray2bin#3 | continue_fail/counterexample | continue_fail/counterexample | 15/16 | unchanged |
| pilot-a-r1/seed_2/oc26_mux4to1#1 | accept/equivalent | accept/equivalent | pass | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#1 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#2 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#3 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#4 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#5 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#6 | not_run/None | not_run/None | None/None | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#7 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#8 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#9 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#10 | not_run/None | not_run/None | None/None | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#11 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_0/oc02_bitscan#12 | accept/equivalent | accept/equivalent | pass | unchanged |
| pilot-a2-r1/seed_0/oc22_gray2bin#1 | continue_fail/counterexample | continue_fail/counterexample | 12/16 | unchanged |
| pilot-a2-r1/seed_0/oc22_gray2bin#2 | continue_fail/counterexample | continue_fail/counterexample | 12/16 | unchanged |
| pilot-a2-r1/seed_0/oc22_gray2bin#3 | accept/equivalent | accept/equivalent | pass | unchanged |
| pilot-a2-r1/seed_0/oc26_mux4to1#1 | accept/equivalent | accept/equivalent | pass | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#1 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#2 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#3 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#4 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#5 | not_run/None | not_run/None | None/None | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#6 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#7 | continue_fail/unknown | continue_fail/unsupported_structure | 558/558 | expected:structural_check_instead_of_replay_timeout |
| pilot-a2-r1/seed_1/oc02_bitscan#8 | continue_fail/unknown | continue_fail/unsupported_structure | 558/558 | expected:structural_check_instead_of_replay_timeout |
| pilot-a2-r1/seed_1/oc02_bitscan#9 | continue_fail/counterexample | continue_fail/counterexample | 557/558 | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#10 | formal_reject/counterexample | continue_fail/counterexample | 1/558 | expected:directed_vectors_fail_a_formally_rejected_icarus_pass |
| pilot-a2-r1/seed_1/oc02_bitscan#11 | formal_reject/counterexample | continue_fail/counterexample | 1/558 | expected:directed_vectors_fail_a_formally_rejected_icarus_pass |
| pilot-a2-r1/seed_1/oc02_bitscan#12 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#13 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#14 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#15 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#16 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#17 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#18 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#19 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc02_bitscan#20 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_1/oc22_gray2bin#1 | continue_fail/counterexample | continue_fail/counterexample | 12/16 | unchanged |
| pilot-a2-r1/seed_1/oc22_gray2bin#2 | continue_fail/counterexample | continue_fail/counterexample | 14/16 | unchanged |
| pilot-a2-r1/seed_1/oc22_gray2bin#3 | continue_fail/counterexample | continue_fail/counterexample | 15/16 | unchanged |
| pilot-a2-r1/seed_1/oc22_gray2bin#4 | accept/equivalent | accept/equivalent | pass | unchanged |
| pilot-a2-r1/seed_1/oc26_mux4to1#1 | accept/equivalent | accept/equivalent | pass | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#1 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#2 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#3 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#4 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#5 | not_run/None | not_run/None | None/None | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#6 | not_run/None | not_run/None | None/None | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#7 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#8 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#9 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#10 | language_reject/None | language_reject/None |  | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#11 | continue_fail/counterexample | continue_fail/counterexample | 557/558 | unchanged |
| pilot-a2-r1/seed_2/oc02_bitscan#12 | accept/equivalent | accept/equivalent | pass | unchanged |
| pilot-a2-r1/seed_2/oc22_gray2bin#1 | continue_fail/counterexample | continue_fail/counterexample | 12/16 | unchanged |
| pilot-a2-r1/seed_2/oc22_gray2bin#2 | continue_fail/counterexample | continue_fail/counterexample | 14/16 | unchanged |
| pilot-a2-r1/seed_2/oc22_gray2bin#3 | continue_fail/counterexample | continue_fail/counterexample | 12/16 | unchanged |
| pilot-a2-r1/seed_2/oc22_gray2bin#4 | accept/equivalent | accept/equivalent | pass | unchanged |
| pilot-a2-r1/seed_2/oc26_mux4to1#1 | accept/equivalent | accept/equivalent | pass | unchanged |
