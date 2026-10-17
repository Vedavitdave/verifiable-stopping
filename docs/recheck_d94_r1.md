# Offline re-check `recheck-d94-r1` and reconciliation (D-95)

**Run (user-reported, Codex on the Mac, 2026-10-16):** `candidate_recheck.py --recheck-id recheck-d94-r1`. It re-checked the 84 saved candidates (pilot-a-r1 26, pilot-a2-r1 58) under package v4 / `formal_gate/v3` (checker `formal_equivalence/v2`, 10 s replay budget). There were no model calls.

- **Tools:** Yosys 0.69+post (Homebrew), Icarus 13.0.
- **Code:** HEAD `e71b107` plus the uncommitted D-94 changes.
- **Full suite:** 590 tests, no failures, one skip (scikit-learn not installed).
- **Original batches:** unchanged before and after; both inventories match with nothing added.

**Preserved outputs:** `results/ace/recheck/recheck-d94-r1/`, 774 files, 8.2 MB. Its hash list is `results/ace/recheck/recheck-d94-r1.inventory.sha256` (sha256 `ae8358bf…`), and `recheck.json` (sha256 `002c0392…`) has not been modified. The reconciliation below is written to a new file in the same folder, `reconciliation.json`; the original classification stays as recorded.

## 1. Results

| Change | Candidates | What it means |
|---|---|---|
| unchanged | 70 | Same decision and formal class. The recorded Icarus verdict was reproduced for every candidate that was simulated. |
| expected: language contract not in the recorded run | 8 | pilot-a-r1 bitscan: 3 × `$clog2`, 5 × `break`. These are now language rejects. |
| expected: directed vectors fail a formally rejected Icarus pass | 2 | pilot-a2-r1 seed_1 bitscan #10 and #11. These are previously missed bugs that now fail Icarus on `0x0001`. |
| expected: structural check instead of a replay timeout | 2 | pilot-a2-r1 seed_1 bitscan #7 and #8, now `unsupported_structure` in well under a second |
| **unexpected** at run time; **reconciled** below | 2 | pilot-a-r1 seed_0 gray2bin #4 and #6: counterexample → `unsupported_structure` |

**Decisions:** every candidate kept its recorded decision except the 8 new language rejects and the 2 bitscan candidates (`formal_reject` → `continue_fail`). No labels or records were changed. The recheck does not relabel anything; it shows what the new checker would decide.

**Unknown formal results:** 4, all `unsupported_structure` (gray2bin #4/#6, bitscan #7/#8). There were no replay timeouts, no tool errors and no new disagreements.

**Placement verified on the real candidates:** Yosys `check` flagged all four multiply-driven candidates at both placements (after `proc` and after `flatten`). The token-level source scan agreed on every compiled candidate. It also flagged A2 seed_2 bitscan #5 and #6, but those never reach Yosys because Icarus already rejects them ("Variable 'out' cannot have multiple drivers"). All three references were structurally clean and self-equivalent.

**Cost:** formal checking took 4.1 s for the re-check, against 244.2 s recorded historically; Icarus took 1.2 s on the recorded tests and 1.2 s on the v4 tests. **This is not a controlled speed comparison:**
- it ran on a different machine (a laptop, not the NSCC node);
- it used different tool builds;
- it ran a different checker version;
- the historical total is dominated by the two replay timeouts (240 s).

What it does show is that, on these candidates, the replay budget and the structural check remove the 120 s stalls.

## 2. Reconciling the two unexpected changes (gray2bin #4 and #6)

**What the candidates are:**
- **#4** declares `xor_signals[2:0]` and assigns each bit three times: three continuous assignments drive each bit, from different `gray` bits.
- **#6** drives `bin[0]` twice: once as `gray[1] ^ gray[0]` and once as `gray[0]`.

Both fail Icarus on the pinned exhaustive test, with 15/16 and 14/16 mismatches, then and now.

**What Yosys sees** (from `candidate_structure.log`, kept as test fixtures with paths sanitised):

- In #4, Yosys reports *"multiple conflicting drivers for TopModule.\gray [0]: module input gray[0], gray[1], gray[2], gray[3]"*. Joining the conflicting assignments has **shorted the input bits together** in Yosys's netlist.
- In #6, the conflict merges `gray[0]` with the XOR output, so `check` also reports a **logic loop** (`$xor` B[0] → Y[0] → `gray[0]`). That loop is a consequence of the conflicting drivers, not a separate loop in the source.

**Why the recorded counterexamples were confirmed:**
- The SAT solver could only choose inputs consistent with the shorted nets.
- It chose `gray = 1111` for #4 and `gray = 1001` for #6. These are inputs on which every conflicting driver agrees.
- Icarus therefore reproduced Yosys's outputs, and the replay guard confirmed both.

The recorded counterexamples are valid evidence that the candidates are wrong: they are real failing inputs under Icarus. But the proof that produced them was about a different circuit, one with shorted inputs.

**Verdict:** this is a predictable consequence of the approved rule. It is not a checker fault and not a change in any decision.
- Checker v2 does not trust any proof on a netlist with conflicting drivers or logic loops.
- On an Icarus-failing candidate this withholds a counterexample that v1 had confirmed. The decision stays `continue_fail` and the label is unaffected.
- What is lost: such candidates now have formal class `unsupported_structure` instead of `counterexample`. If the run were collected under v3, the features `formal_cex_output_bit_fraction` and `formal_unknown_last` would be null for them, not computed.
- This is another reason not to pool v1/v2 data with v3 data, which the adapter already refuses.

**Why my expected-change list missed it:** I listed the structural rule's effects only for the timeout and halt cases. I did not foresee that a multiply-driven candidate could still yield a replay-confirmed counterexample. The classifier now has the category `expected:structure_rule_withholds_counterexample_on_icarus_fail`. It requires all of the following:
- the recorded decision and the new decision are both `continue_fail`;
- the recorded class was `counterexample`;
- the new class is `unsupported_structure`;
- Icarus failed both then and now.

This category was **added after seeing the result**, on the evidence above. It is not a criterion fixed before the run.

`candidate_recheck.py --reconcile results/ace/recheck/recheck-d94-r1` reclassifies the finished recheck with the current classifier without touching `recheck.json`. Result: no unexpected changes remain. The counts are 70 unchanged, 8 + 2 + 2 + 2 expected.

## 3. Regression evidence added

All of these live in `tests/test_checker_v2.py`; fixtures are in `tests/fixtures/checker_v2/`.

- **Candidate fixtures:** `a1_seed0_gray2bin_iter004.v` (`e1301e43…`) and `a1_seed0_gray2bin_iter006.v` (`17f49a0c…`), identical to the recorded candidates.
- **Real Yosys 0.69 `check` logs** (sanitised) for gray2bin #4 and #6, bitscan #7, and the clean bitscan #10. Parser tests on these logs pin the expected decisive kinds:
  - #4: `multiple_drivers`, on the merged input `gray[0]`, at both placements;
  - #6: `logic_loop` + `multiple_drivers`;
  - #7: `multiple_drivers`;
  - #10: none, with 0 problems at both placements.
- **Real-tool test** (`test_gray2bin_multiply_driven_candidates`; runs where the tools exist):
  - under checker v2 both gray2bin candidates are `unsupported_structure` with these kinds;
  - under checker v1 the same candidates give a replay-confirmed `COUNTEREXAMPLE`.

  This documents the trade-off deliberately.
- **Classifier and reconcile tests:**
  - the new category applies only when Icarus fails both then and now;
  - an Icarus pass with a structural finding is a halt and stays "unexpected" for this category;
  - `reconcile()` never rewrites `recheck.json`.
