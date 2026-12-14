# Wave C C1 report

ok: **True**  problems: none

| Task | Family | Seed | Status | Candidates | First verified success | Reached 9 | Late (9-20) | Tokens |
|---|---|---|---|---|---|---|---|---|
| cvw_clmul | cvw | 1 | solved | 19 | 19 | True | True | 68,630 |
| cvw_comparator16 | cvw | 3 | cap | 20 | - | True | False | 54,946 |
| uhd_float_to_fixed | family:ettus | 3 | cap | 20 | - | True | False | 80,009 |
| jt12_pg_detune | family:jotego | 1 | cap | 20 | - | True | False | 125,893 |
| jt12_pg_inc | family:jotego | 1 | cap | 20 | - | True | False | 84,123 |
| c906_booth_code33 | family:thead | 3 | cap | 20 | - | True | False | 82,959 |
| c906_plic_arb4 | family:thead | 1 | solved | 14 | 14 | True | True | 69,342 |
| ot_hamming_dec22 | opentitan | 1 | cap | 20 | - | True | False | 208,149 |
| ot_hamming_enc22 | opentitan | 3 | solved | 18 | 18 | True | True | 93,095 |
| serv_rf_if | serv | 1 | unresolved | 13 | - | True | False | 107,740 |

**reached_attempt_9:** 10 runs; tasks ['c906_booth_code33', 'c906_plic_arb4', 'cvw_clmul', 'cvw_comparator16', 'jt12_pg_detune', 'jt12_pg_inc', 'ot_hamming_dec22', 'ot_hamming_enc22', 'serv_rf_if', 'uhd_float_to_fixed']; families ['cvw', 'family:ettus', 'family:jotego', 'family:thead', 'opentitan', 'serv']

**late_successes:** 3 runs; tasks ['c906_plic_arb4', 'cvw_clmul', 'ot_hamming_enc22']; families ['cvw', 'family:thead', 'opentitan']

**early_successes:** 0 runs; tasks -; families -

Late successes / runs reaching attempt 9: **3/10**
Prior results: {'files_before': 2604, 'changed_or_missing': [], 'added_outside_wave_c': [], 'unchanged': True}

Interim stage count. The expansion decision is made once for the wave (C1+C2 if C2 runs): verified late successes from >=2 distinct tasks with a clean audit -> propose a larger collection; late successes from exactly 1 task -> audit, at most one replication wave; 0 -> record the exact denominator of runs that reached attempt 9 (with tasks and families) and end this repeat campaign.
