# Reflexion loop on full VerilogEval — results

**Setup.** Qwen2.5-Coder-7B (Ollama, temp 0, seed 0) writes Verilog; Icarus Verilog runs the official
VerilogEval spec-to-RTL testbenches (PASS iff `Mismatches: 0`). On failure, a **separate** LLM call
diagnoses the failure as structured JSON; a **second** call repairs the RTL given the spec, the exact
interface (parsed from `_prompt.txt`), the current RTL, the raw verifier output, and that diagnosis.
Budget: 5 evaluated candidates per problem. Run on 1× NVIDIA A100 (NSCC ASPIRE 2A).

**Scale.** 155 problems, 538 evaluated candidates, 474 reflection calls.

---

## 1. Reflexion helps, modestly

| Condition | Solve rate |
|---|---|
| Trial 1 only (no reflection) | **32.9%** (51/155) |
| Up to 5 trials with reflection | **41.3%** (64/155) |

**+8.4 pp — 13 problems rescued.**

Solved-at-trial: `{1: 51, 2: 9, 3: 2, 4: 2, 5: 0}`. Gains concentrate almost entirely in trial 2;
**trial 5 rescued nothing.**

> Note: an earlier run on the first 30 (easy) problems showed solve rates of 87–93% and effects of
> 1–2 problems — too close to ceiling to be informative. The full benchmark is where the signal is.

## 2. The loop cycles — the dominant failure mode

**Byte-identical (exact hash): 83 of the 104 problems that required >1 trial — 79.8%.**
**Normalised hash (comment- and whitespace-insensitive): 84 of 104 — 80.8%.** The loop
oscillates A → B → A → B rather than converging.

> Exact hashing **undercounts** cycling: it misses a re-tried answer that the model reformatted
> or re-commented. On this run the gap is one problem (`Prob127_lemmings1`: trials 1 and 4 are
> the same module, differing only by an added inline comment — `walk_left_reg <= bump_right;`
> vs `walk_left_reg <= bump_right;  // Switch direction if bumped on either side`). The
> normalised hash (strip `//` and `/* */` comments, collapse whitespace runs, drop whitespace
> around `( ) [ ] , ;`, trim) is the
> honest denominator and is what the escalation loop now uses for cycle detection; both numbers
> are reported by `compare_arms.py`. On a larger or more paraphrase-happy model the gap would
> be wider.

Illustrative case (`Prob030_popcount255`): the compiler reported `line 8: Malformed statement`
(an `integer i;` declaration illegally placed mid-block). The diagnosis instead blamed **line 11**
(`out = out + 1;` — valid Verilog), "fixed" line 11, failed, then reverted it, at confidence
0.95–1.0. Line 8 was never touched across all 5 trials.

**Cause (by construction):** the repair prompt sees only the *latest* reflection, so the model has no
record that it already tried a given fix. This is precisely the memory/"context rot" tension.

## 3. Most compute is wasted — and a free stopping rule falls out

| Trial | Tokens | Share of compute | Problems solved |
|---|---|---|---|
| 1 | 184,864 | 17% | 51 |
| 2 | 233,234 | 22% | 9 |
| 3 | 218,317 | 21% | 2 |
| 4 | 212,774 | 20% | 2 |
| 5 | 209,578 | 20% | 0 |

**Trials 3–5: 61% of all compute to rescue 4 problems.**

Applying the rule *"stop as soon as the model regenerates a candidate it already tried"*:

> **Saves 53% of total compute. Loses 0 solved problems.**

This is **deployable, not an oracle** — the hash is computable the moment the candidate is generated.
It is now the baseline any learned stopping policy must beat. (The 53% figure counts exact repeats
only; the normalised hash would stop the same problems slightly earlier, so it is a lower bound.)

## 4. Diagnosis quality and cost

- **Localisation: 0/143.** In every compile failure where the compiler printed a line number, the
  reflection cited **no line number at all** — it paraphrases code instead. It does not exploit the
  most precise signal available. (Measured: citation, not correctness.)
- **Structured output is reliable:** 0 malformed JSON across 474 reflection calls.
- **Reflection costs ~91% token overhead** relative to generation, for +8.4 pp solve rate.

## 5. Failure classes at trial 1

`pass 51 · functional mismatch 55 · compile error 49`

Two distinct failure classes of similar size, plausibly needing different repair strategies — the
empirical basis for the bottom rungs of an escalation ladder.

---

## Implications

1. **Escalation is justified empirically, not just intuitively.** A ~81% cycle rate (80.8% normalised,
   79.8% exact) means the loop is provably stuck, not slowly progressing. Repeated failure at one rung
   should trigger a *different* technique.
2. **Train the value model on better data.** On the current trajectories the dominant learnable
   pattern is "about to repeat", which a hash already detects perfectly and for free. Fix the loop
   first; then learn the harder decisions.
3. **Open question worth an experiment:** cycling could be fixed by (a) **memory** — showing the model
   all past failed attempts (Reflexion's actual design), or (b) **reset/escalate** — discarding the
   poisoned context and regenerating fresh. Which wins is a real, cheap-to-answer research question.

## Limitations

Single model (7B), single benchmark, single seed, greedy decoding. Solve rates are model-specific.
"Diagnosis quality" is measured only by line-number citation, not semantic correctness. The stop-on-
repeat saving is computed retrospectively on these trajectories, not from a live run of that policy.
