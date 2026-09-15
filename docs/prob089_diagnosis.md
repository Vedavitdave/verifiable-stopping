# Prob089 — diagnosis of the `generation_failed` timeout

**Status: diagnosed, PATCHED (D-44), and CONFIRMED against the live model (2026-09-15, local
recovery run — see "Recovery confirmed" at the end of this document).** The sections below record
the original diagnosis as written before the patch; nothing in them has been edited after the fact.

## The observation

`Prob089_ece241_2014_q5a` terminated with `generation_failed: timed out` after **0 iterations in all
three calibration arms**. The model never returned a first candidate, so no code was written,
compiled or simulated, and the trajectory contains only a termination record with
`attempted_candidates: 0` and `generation_calls: []`.

It is identical across arms, so it does not bias the threshold comparison — but it discards 1 problem
in 30 before the loop starts, and it is the only such failure in the sweep.

## Where the timeout is configured

`verilog_eval_demo/verilog_pipeline.py:56`, inside `ask_model()`:

```python
with urllib.request.urlopen(req, timeout=300) as r:
```

This is the **only** timeout on the model call. It is a client-side socket timeout on Ollama's
`/api/generate`, applied to every generation and reflection call the ACE harness makes. There is no
retry, no `num_predict` cap, and no server-side deadline.

The failure surfaces at `verilog_eval_demo/run_ace_loop.py:167`:

```python
except Exception as exc:      # a backend failure must not kill the batch
    fatal = ("generation_failed", f"generation_failed: {exc}")
```

`"timed out"` is the `str()` of Python's `socket.timeout`. That is the whole provenance of the
message — it is the client giving up, not the server reporting an error.

## What it is not

- **Not a parser failure.** `extract_verilog()` never ran. Telemetry is recorded only after a
  response is parsed, and `generation_calls` is empty, so the request never returned.
- **Not a model-server crash.** Every subsequent problem in every arm ran normally (`Prob100` onward),
  on the same long-lived `ollama serve` process the job started. A crashed server would have taken
  the rest of the arm with it.
- **Not prompt size.** `Prob089_ece241_2014_q5a_prompt.txt` is **755 bytes** — one of the *smallest*
  in the benchmark; the largest is 2,965. Peak observed `input_tokens` across the sweep was 2,487.
- **Not general slowness.** Across **926 successful model calls** in the sweep, the slowest was
  **10.46 s**. The timeout is 300 s — roughly 29× the slowest call that ever completed.

## What the evidence supports

A call that takes 300 s when nothing else exceeds 11 s is not a slow call; it is a call that was not
going to finish. The request payload sets `temperature` and `seed` but **no `num_predict`**, so
generation is bounded only by the model's context window. The standard failure mode this produces is
**runaway generation**: the model fails to emit an end-of-sequence token and continues until the
context fills, which for a 7B at this context length comfortably exceeds 300 s.

This also explains the one property a random stall would not: **it recurred in exactly the same place
three times**. At temperature 0.0 with a seed derived deterministically from the problem id, all three
arms issue a byte-identical first request for Prob089 and get the same degenerate continuation.
Prob089 asks for a serial 2's-complement Moore FSM — an arbitrary-length sequential circuit, the kind
of spec that invites an unterminated state enumeration.

Two caveats, stated plainly:

1. The `ollama serve` log (`ollama_serve_<jobid>.log` on the cluster) was **not** retrieved with the
   results and has not been inspected. It would show whether the request was received and how long
   the server spent on it. **Retrieving that log is the first step of confirming this diagnosis.**
2. No direct reproduction has been attempted. The hypothesis predicts a specific, cheap test (below).

## Confirming it

On the login node, with the model served, issue the same request with a generous cap and observe the
stop reason:

```bash
curl -s http://127.0.0.1:11434/api/generate -d '{
  "model":"qwen2.5-coder:7b","stream":false,
  "options":{"temperature":0,"seed":<the derived seed>,"num_predict":2048},
  "prompt":"<the exact Prob089 generation prompt>"
}' | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["done_reason"], d["eval_count"])'
```

`done_reason: "length"` with `eval_count` at the cap confirms runaway generation.
`done_reason: "stop"` with a small count refutes it, and the diagnosis moves to the server log.

## The smallest safe repair

**Set an explicit `num_predict` cap in `ask_model()`'s options, and record `done_reason` in
telemetry.** Nothing else.

```python
options = {"temperature": temperature, "num_predict": MAX_OUTPUT_TOKENS}   # new
...
"done_reason": data.get("done_reason"),                                    # new, telemetry only
```

with `MAX_OUTPUT_TOKENS = 2048`.

Why 2048, and why this is safe: across all 926 successful calls in the sweep the **maximum
`output_tokens` was 1,349**, p99 was 1,225, and the median was 142. A cap at 2,048 sits 52% above the
largest completion ever observed. `num_predict` is a stop condition on length only — at a fixed
temperature and seed the token sequence is generated identically until the cap bites — so **no call
that succeeded in the sweep would produce different output under this change**. The cap converts an
infinite generation into a truncated one; truncated code fails to compile, which is a first-class
outcome the harness already handles, and the repair ladder then does its job.

`done_reason` is pure telemetry: it makes a truncation visible in the trajectory instead of being
silently indistinguishable from a short answer.

**Rejected alternatives:**

- *Retry on timeout.* Useless here. At temperature 0 with the same derived seed the retry reissues an
  identical request and hangs identically. It would cost another 300 s and change nothing. (A retry
  with a *different* seed would work — and would violate the frozen seed scheme.)
- *Lower the timeout.* Saves ~15 minutes of wall-clock per sweep but still discards the problem.
  Worth doing as a companion to the cap, not instead of it.
- *Raise the timeout.* Trades a lost problem for a lost hour.
- *Special-casing Prob089.* Hides a general failure mode behind one problem id.

## Does applying it require rerunning anything?

**Only Prob089, across all three calibration arms — not the full sweep.**

The argument: the cap cannot alter any call whose completion was shorter than the cap, and every
completion in the sweep was. The other 29 problems would therefore reproduce their existing
trajectories, and rerunning them buys nothing.

The honest qualifier: per **D-34**, inference is not bit-deterministic at temperature 0, so "would
reproduce" is a strong expectation, not a guarantee. This is exactly what the reliability audit
measures. Sequencing follows from that:

1. Run the repeatability audit first (it uses the *current, unpatched* code, so Prob089 fails there
   too — expected, and it gives a third observation of the failure).
2. Apply the cap.
3. Rerun **Prob089 only**, on all three thresholds, into its own results tree.
4. Amend `docs/calibration_results.md` with a footnote giving the recovered outcome per arm. The
   frozen decision (D-33) does not move: Prob089 failed identically in all three arms, so recovering
   it cannot change their *relative* ranking — only the absolute solve counts, by at most one.

If the amended counts ever *would* change the ranking, the sweep gets rerun in full rather than
patched in place. That is not the expected case, and it must be checked rather than assumed.

## Recovery confirmed (local run, 2026-09-15)

The cap (D-44) was applied, and Prob089 was rerun on all three thresholds. **NSCC was unavailable**
at the time, so this ran on a local machine (laptop Ollama) instead of the originally-planned NSCC
job, using the same configured model name (`qwen2.5-coder:7b`), seed, temperature, and code path —
same problem, same thresholds.

**Confirmed:** every one of 81 model calls across the three thresholds returned `done_reason: "stop"`
(a normal, self-chosen end of generation), the largest single completion was 977 tokens — well under
the 2048 cap — and each threshold's run reached the external verifier repeatedly (iverilog compiled
the candidate and `vvp` compared it against the reference, giving concrete mismatch counts). Before
the patch this problem produced zero iterations and never reached the verifier once, in any arm.
With the cap-enabled code path, Prob089 completed normally and reached the verifier in all three
recovery runs; no new runaway occurred. The cap's request-level enforcement is covered by the D-44
unit tests, but this recovery did not observe the cap binding because every call ended naturally
with `done_reason='stop'` below 2,048 generated tokens.

**Not confirmed by this evidence:** the model still did not solve Prob089 under any threshold
(threshold 1: 12 iterations, `saturated`; thresholds 2 and 3: 9 iterations each, `saturated`). The
fix repairs the *infrastructure failure* (never getting a candidate); it does not make the model
better at this particular FSM problem. Because it stayed unsolved everywhere, its recovery cannot
change which threshold has the most solves — D-33's frozen ranking is unaffected. Full numbers:
`docs/calibration_results.md` §7.

**On the local-vs-NSCC substitution:** this run shows Prob089 completing normally and reaching the
verifier under the cap-enabled code path (see above) and supports "Prob089 does not overturn the
solve ranking." It is **not** a substitute for an official
NSCC A100 measurement, and its token counts are reported on their own, not folded into the NSCC
calibration totals.
