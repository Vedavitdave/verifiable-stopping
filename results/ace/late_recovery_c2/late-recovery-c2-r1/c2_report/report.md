# Wave C C2 report

ok: **True**  problems: none

| Task | Family | Seed | Status | Candidates | First verified success | Reached 9 | Late (9-20) | Tokens |
|---|---|---|---|---|---|---|---|---|
| cvw_clmul | cvw | 2 | solved | 7 | 7 | False | False | 15,419 |
| cvw_comparator16 | cvw | 4 | cap | 20 | - | True | False | 64,506 |
| uhd_float_to_fixed | family:ettus | 4 | solved | 4 | 4 | False | False | 9,475 |
| jt12_pg_detune | family:jotego | 2 | cap | 20 | - | True | False | 139,271 |
| jt12_pg_inc | family:jotego | 2 | solved | 9 | 9 | True | True | 32,987 |
| c906_booth_code33 | family:thead | 4 | solved | 4 | 4 | False | False | 13,850 |
| c906_plic_arb4 | family:thead | 2 | cap | 20 | - | True | False | 113,281 |
| ot_hamming_dec22 | opentitan | 2 | action_exhausted | 5 | - | False | False | 59,533 |
| ot_hamming_enc22 | opentitan | 4 | solved | 14 | 14 | True | True | 66,886 |
| serv_rf_if | serv | 2 | cap | 20 | - | True | False | 184,421 |

**reached_attempt_9:** 6 runs; tasks ['c906_plic_arb4', 'cvw_comparator16', 'jt12_pg_detune', 'jt12_pg_inc', 'ot_hamming_enc22', 'serv_rf_if']; families ['cvw', 'family:jotego', 'family:thead', 'opentitan', 'serv']

**late_successes:** 2 runs; tasks ['jt12_pg_inc', 'ot_hamming_enc22']; families ['family:jotego', 'opentitan']

**early_successes:** 3 runs; tasks ['c906_booth_code33', 'cvw_clmul', 'uhd_float_to_fixed']; families ['cvw', 'family:ettus', 'family:thead']

Late successes / runs reaching attempt 9: **2/6**
Prior results: {'files_before': 2604, 'changed_or_missing': [], 'added_outside_wave_c': [], 'unchanged': True}

Interim stage count. The expansion decision is made once for the wave (C1+C2 if C2 runs): verified late successes from >=2 distinct tasks with a clean audit -> propose a larger collection; late successes from exactly 1 task -> audit, at most one replication wave; 0 -> record the exact denominator of runs that reached attempt 9 (with tasks and families) and end this repeat campaign.
