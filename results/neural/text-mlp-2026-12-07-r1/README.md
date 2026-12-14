# Does repair text help the neural stopping model? (7 Dec 2026, run 2)

**Question.** Does adding the text recorded at each stopping decision improve held-out prediction and replayed stopping beyond the history-only MLP? Everything else is held fixed: the same 545 external decisions (15 censored excluded), the same 16 source-family folds, the same task weights, and the same 1×16 MLP with the same settings. Everything was frozen in `plan.json` after the availability audit (`text_audit.json`) and before any text-arm fit.

**Arms.**
- **Controls:**
  - `gbt_history`: the saved Mac-refit history GBT.
  - `mlp_history`: the 7 Dec MLP, refitted here; it reproduced the saved predictions exactly.
- **`mlp_history_text8`:** history plus the 8 existing frozen text features (23 inputs).
- **`mlp_history_tfidf`:** history plus 8 TF-IDF/SVD components, 4 from the current compiler output and 4 from the current reflection.
  - The reflection fields used are failure category, observed problem, root cause and recommended change.
  - Within each training fold, the vocabulary keeps only words that appear in ≥3 training tasks spanning ≥2 families. The IDF weights, SVD and scaler are also fitted within each training fold.

## Input audit (before fitting)
- Both text fields exist at every decision on both sides. Compiler output is present for 545/545 training decisions and 971/971 VerilogEval decisions (empty when the attempt compiled). A parsed reflection is present for 542/545 training decisions and 971/971 VerilogEval decisions.
- The 3 training decisions without a parsed reflection are all labelled 0: jt12_pg_detune attempts 11–12 and c910_pmp_comp_hit attempt 13. Their repair text was left empty. One censored decision also lacks a reflection.
- Both sides used the same reflector (`ace/reflector.py`). Its recorded prompt inputs are the spec, the interface, the latest candidate and the bounded verifier output. No reference code was supplied, and this is recorded on both sides.
- Cleaning removes file paths, file names and line numbers, the task and problem ids, and digits. Afterwards, 0 texts contain a path, their own id or a digit.
- Also excluded: candidate code, simulator/testbench/formal output, labels, pass flags, termination records and later attempts. A check rewrote, for every one of the 971 replay decisions, the later attempts and the non-text fields of the current record; the text and score did not change.
- **Mismatch between the two sides (recorded; the arm was still fitted as planned):**
  - Training reflections saw DIFFSIM/formal verifier output. VerilogEval reflections saw testbench output.
  - 7.3% of training repair texts describe the pilot's restricted-language rejections ("break … frontend unsupported"); none do in VerilogEval.
  - "mismatch" appears in 11.6% of training repair texts vs 37.7% on VerilogEval; "expected" in 1.8% vs 23.1%.
  - Compiler output is non-empty in 53% of training decisions vs 31% on VerilogEval.
  - Only 31% of VerilogEval compiler texts contain any word from the final vocabulary; 100% of repair texts do.

## Held-out prediction (weighted Brier, 545 rows; lower is better)

| | gbt_history | mlp_history | mlp_history_text8 | mlp_history_tfidf |
|---|---:|---:|---:|---:|
| Brier | 0.1542 | 0.1381 | **0.1351** | 0.1454 |
| vs mlp_history, family bootstrap [95%] | | | −0.003 [−0.017, +0.017] | +0.007 [−0.015, +0.039] |
| Families better / worse vs mlp_history | | | 9 / 7 | 10 / 6 |
| Seeds 1–4 | | | 0.1345–0.1353 | 0.1446–0.1462 |

Neither text arm differs clearly from the history MLP. The TF-IDF arm is worse on the overall score but better in 10 of 16 families. It improves several families (opentitan 0.148 → 0.126, serv 0.078 → 0.040, core_usb_host 0.261 → 0.221) and is much worse on others (or_encoder_overlap 0.181 → 0.271, pulp-platform 0.107 → 0.247). On the 275 decisions after attempt 8 (all negative), every arm predicts a mean of 0.03–0.04. Per-family values for all four arms are in `scores.json`.

## Replay (4 fixed-20 development runs, frozen 14-point grid, no cutoff selected)

Best saving at a matched number of successful runs kept (the best grid cutoff that keeps at least that many):

| | gbt_history | mlp_history | mlp_history_text8 | mlp_history_tfidf |
|---|---:|---:|---:|---:|
| **80/80 kept** | 2.15% | 10.91% | 0.00% (no non-zero cutoff keeps 80) | **11.30%** |
| 77/80 kept | 2.15% | 10.91% | **14.83%** | 11.30% |
| **76/80 kept** | **57.86%** | 46.94% | 46.58% | 51.42% |
| Tasks lost at 76 | Prob079 ×4 | Prob079 ×4 | Prob079 ×4 | Prob079 ×4 |
| 74/80 kept | 59.16% | 62.88% | **64.46%** | 59.97% |

- **Simple rules:** saturation(8) saves 31.2% and keeps 76. saturation(5) saves 56.8% and keeps 71. stop_on_duplicate saves 77.1% and keeps 56. fixed_budget(5) saves 70.7% and keeps 59.
- **Second task lost:** the text8 MLP loses Prob028 (2 runs) from cutoff 0.15. The TF-IDF MLP keeps Prob028 up to cutoff 0.2 and loses it (2 runs) only at 0.3.

**Prob079** (successes at attempts 18–19):
- Every arm loses all 4 repeats once the cutoff is 0.01 or higher (0.02 for the GBT).
- text8 pushes Prob079 lower: minimum scores fall to 0.002–0.008, and 3 repeats are lost already at cutoff 0.005, after attempts 12–13. That is why text8 cannot keep 80/80 at any non-zero cutoff.
- TF-IDF behaves like the history MLP (minimum 0.006–0.010).

## Cost (macOS 15.5 arm64, warm process, same 971 decisions)

| | gbt_history | mlp_history | mlp_history_text8 | mlp_history_tfidf |
|---|---:|---:|---:|---:|
| Median fit time per fold, including text preparation and TF-IDF/SVD fitting | 0.044 s* | 0.052 s | 0.083 s | 0.108 s |
| Full per-decision cost, median (p95) | 2.63 ms (19.9) | 2.61 ms (19.9) | 3.52 ms (21.2) | 2.92 ms (20.2) |

\*GBT fit time is from the 7 Dec run on the same machine.

- **What the full per-decision cost includes:** history inputs (2.12 ms median, shared by all arms), plus 8-feature text extraction (0.44 ms) or TF-IDF cleaning (0.05 ms), plus prediction. Prediction takes 0.49–0.51 ms for the history/text8 models and 0.74 ms for TF-IDF, including vectorising and SVD.
- **What it excludes:** start-up, disk reads and all LLM calls. The reflection is already paid for in every arm.
- **Training text preparation** for all 545 decisions took 0.09 s.

## Reading
- **Established, development data only:** with the network fixed, neither text representation clearly improves held-out prediction over the history MLP. Neither improves matched-retention savings at both headline levels. The TF-IDF arm is the best neural arm at 80/80 (11.3%) and at 76/80 (51.4%), but it is still below the GBT at 76/80 (57.9%).
- **Hypothesis:** the text arms are limited by the same missing late positives as the history arm. They also carry a training-to-VerilogEval shift in the repair text itself (DIFFSIM/formal versus testbench evidence, plus the pilot's language-rejection messages).
- **What this does not show:** that text is useless. With 16 families the bootstrap intervals are wide, and this tests only one fixed representation per text type.

## Checks (all passed)
- **Controls:** the GBT and the history MLP reproduce their saved held-out predictions and their saved replay grids exactly.
- **Folds and preprocessing:** folds are task- and family-disjoint. Preprocessing, vocabulary, IDF weights, SVD and scaling are fitted on training rows only, and no vocabulary word equals any task id.
- **Convergence:** all 178 MLP fits converged (at most 1,488 of 5,000 iterations) with no warnings.
- **Replay:** 971 decisions were scored; the future-change and current-record checks passed; the 2,095 history files were unchanged.
- **Reload:** `verify_reload.py` reproduces the final in-sample predictions, the held-out refits, the replay probabilities and both Brier scores exactly (`reload_check.json`).
- **Scope:** no VerilogEval data in any fit, no cutoff or arm selected, no model calls, NSCC jobs, installs, commits or pushes.

## Files
- **Plan and audit:** `plan.json`, `text_audit.json`
- **Held-out results:** `scores.json`, `predictions.json` (includes the cleaned texts), `vocabulary.json`, `convergence.json`, `fit_costs.json`
- **Final models:** `history_text.joblib`, `tfidf_mlp.joblib`
- **Replay:** `replay.json`, `matched_retention.json`, `prob079.json`, `replay_predictions.json`, `decision_cost.json`, `replay_validation.json`
- **Reload check:** `reload_check.json`
- **Code and checksums:** `code/` (scripts and run log), `SHA256SUMS`
