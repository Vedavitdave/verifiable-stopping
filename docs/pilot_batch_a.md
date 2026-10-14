# Pilot batch A: pipeline validation on three packaged tasks

**Status, 2026-10-13: PREPARED, NOT SUBMITTED.** Decisions: D-83, plus the D-84 readiness fixes (task identity, code pin, model-digest pin).

- Nothing has been collected, no model has been called, nothing has been fitted, and nothing has been committed.
- The batch is three tasks × seeds 0, 1, 2, so **nine formal-gated ACE runs**.
- It validates the pipeline. It is **not** a GBT dataset and **not** an evaluation result.
  - At temperature 0 the seeds share early candidates until the first reset, so they are not independent samples.

## What runs

| | |
|---|---|
| Tasks | `oc26_mux4to1`, `oc22_gray2bin`, `oc02_bitscan` (package v2, `task_packager/v2`) |
| Success | `formal_gate/v1`: Icarus PASS **and** Yosys EQUIVALENT on the same candidate. Yosys runs on every compiled candidate. Fixed notice after a formal reject. An unresolved check or a checker disagreement halts the run. |
| Policy | baseline-v1 ladder, `reset_after_no_improvement=2`, give-up rule off (`fixed 20`), hard cap 20 |
| Model | `qwen2.5-coder:7b`, temperature 0.0, `num_predict` 2048, seed scheme v2, trajectory schema v3 |
| Code | `verilog_eval_demo/pilot_batch.py` (the policy is fixed in `POLICY`), `nscc/run_pilot_batch_a.pbs`. The reviewed commit is pinned with `EXPECTED_COMMIT`. |
| Model | The digest is pinned with `EXPECT_MODEL_DIGEST`. It is required, and the job refuses without it. |
| Records | Every external-task record is labelled `external:OpenCores/<project>/<task_id>` and carries a `task_identity` (package manifest, spec, source and prompt hashes). VerilogEval records are unchanged. |
| Inputs | Tracked: `task_specs/pilot_batch_a.lock.json` (every gitignored input and the bundle, by SHA-256) and `task_specs/description_reviews.json` |

### Description reviews

- **Codex** reviewed the three v2 prompts against their references at the user's request and approved them for this batch.
- They are recorded as **AI technical reviews bound to the exact prompt SHA-256**, attributed to Codex at the user's request. They are not described as human certification.
- For this authorised pipeline pilot, that review is the required review. **Independent human certification is not a requirement for it.**
- Preflight refuses any task whose prompt bytes have no approving review for `pilot_batch_a`.

### Real-tool validation before this batch (laptop, user-reported, run by Codex)

- All 39 package tests ran, with no skips.
- All three v2 packages passed `validate` with real Icarus/Yosys (`results/task_packages/*_v2_validation_r1.json`).
- The 11 pilot-batch tests of D-83 passed on the Mac. This was before the D-84 changes, which bring the suite to 20 tests.
- On bitscan, W2 and W3 passed the sampled simulation and Yosys caught both.

## Transfer procedure (reproducible)

Git doesn't carry the gitignored inputs. They travel as one deterministic tar whose SHA-256 is in the tracked lock.

On the laptop (after review, commit and push; repository root):

```bash
python3 -m unittest discover -s verilog_eval_demo/tests -p 'test_*.py'          # expect OK, no failures
python3 verilog_eval_demo/pilot_batch.py bundle                                  # refuses unless it matches the lock
shasum -a 256 external_sources/transfer/pilot_batch_a_inputs.tar                 # bc3a68e3bd5e3914...
/opt/homebrew/bin/rsync -a external_sources/transfer/pilot_batch_a_inputs.tar \
  dave0015@aspire2antu.nscc.sg:~/verifiable-stopping/external_sources/transfer/
```

On the NSCC login node:

```bash
ssh dave0015@aspire2antu.nscc.sg 'bash -l' <<'EOF'
cd ~/verifiable-stopping
module load git/2.39.2 && git pull --ff-only && git rev-parse HEAD     # must equal the pushed commit
# NOTE (D-91): the pilot-a-r1 checkout ~/verifiable-stopping-pilot-a was actually cloned from
# ~/ureca-pilot-a.bundle; later updates use a Git bundle (docs/pilot_batch_a2.md section 6), not git pull.
module load miniforge3/25.3.1 && source "$(conda info --base)/etc/profile.d/conda.sh" && conda activate vlsi
python3 verilog_eval_demo/pilot_batch.py unbundle                       # checks tar + every file vs the lock
git status --porcelain --untracked-files=no                             # must print nothing
ls results/ace/pilot_batch_a/pilot-a-r1 2>/dev/null && echo "BATCH ID USED" || echo "batch id free"
EOF
```

`unbundle` extracts only the 18 locked paths: 15 package files and the 3 pinned sources. It refuses any extra or changed member, and it never overwrites a file that has different content.

## Pin the model digest (read-only; no download)

**The value to pin is the full `digest` field that Ollama's `/api/tags` returns for `qwen2.5-coder:7b`.**
That is exactly what preflight compares (`pilot_batch.ollama_state`). No other value is assumed to be
equivalent to it. Reading it starts the already-installed Ollama on a private port and queries it; nothing
is pulled, downloaded or installed.

```bash
ssh dave0015@aspire2antu.nscc.sg 'bash -l' <<'EOF'
export PATH=$HOME/ollama/bin:$PATH
export OLLAMA_HOST=127.0.0.1:11535          # private port: do not collide with anyone else's server
ollama serve > /tmp/ollama_digest_$$.log 2>&1 & PID=$!
for i in $(seq 1 24); do curl -fsS http://$OLLAMA_HOST/api/tags >/dev/null 2>&1 && break; sleep 5; done
curl -fsS http://$OLLAMA_HOST/api/tags | python3 -c '
import json, sys
m = [x for x in json.load(sys.stdin)["models"] if x["name"] == "qwen2.5-coder:7b"]
print(m[0]["digest"] if m else "MODEL NOT INSTALLED")'
kill $PID
EOF
```

Pass the printed digest, in full, as `EXPECT_MODEL_DIGEST`. Preflight accepts it with or without a
`sha256:` prefix. If it differs from the digest the job's own server reports, preflight refuses and the
model is never called. The job also records the reported digest in `preflight.json`.

Optional cross-check: `sha256sum ~/.ollama/models/manifests/registry.ollama.ai/library/qwen2.5-coder/7b`.
Use it only to confirm that it matches the `/api/tags` value. If the two differ, pin the `/api/tags` value
and note the difference in the review; the manifest hash is never the pinned value.

## Submission (after review only)

`EXPECTED_COMMIT` is the full 40-character SHA of the reviewed, pushed commit, and `EXPECT_MODEL_DIGEST` is the digest read above. Both are required.

```bash
ssh dave0015@aspire2antu.nscc.sg 'cd ~/verifiable-stopping && qsub -v BATCH_ID=pilot-a-r1,EXPECTED_COMMIT=<40-hex sha>,EXPECT_MODEL_DIGEST=<digest> nscc/run_pilot_batch_a.pbs && qstat -u $USER'
```

## What the job checks and writes

**Before the first model call (fail closed):**

- **Git:** module `git/2.39.2`, repository root, clean tracked checkout, and **HEAD equal to `EXPECTED_COMMIT`** (checked in the shell first, then again in Python).
- **Code pin (`code_integrity`):** this runs in preflight and again just before each seed's model calls.
  - Every project module loaded in the process, and the PBS script, must be **tracked and unmodified** at the reviewed commit.
  - There must be **no untracked or ignored code file** (`.py`, `.pyc`, `.so`, `.pbs`, `.sh`) in `verilog_eval_demo/` or `nscc/`. Such a file could shadow a module even when the tracked checkout is clean. `__pycache__` is the only exception.
  - The blob hashes of the checked files are recorded.
- **Environment:** conda `vlsi` plus the D-58 Yosys environment, with `URECA_MODEL` and `URECA_OLLAMA_URL` unset.
- **Ollama:** the server is up.
- **`pilot_batch.py preflight`:**
  - the batch ID is unused;
  - the lock matches;
  - all 18 inputs have the locked bytes;
  - each package rebuilt from its tracked spec and pinned source is identical;
  - every prompt has a review;
  - versions are pinned: Python 3.11.x, Icarus 13.0, Yosys 0.69, Ollama 0.33.1, **model digest equal to `EXPECT_MODEL_DIGEST`**, harness model, `num_predict` 2048, local Ollama URL;
  - **a full real-tool `validate` of every package on NSCC's tools**: reference self-check, gate preflight, known candidates with exhaustive comparison, and the scripted gated run.

**Run directories** (new, immutable; a batch ID is used once):

```
results/ace/pilot_batch_a/<BATCH_ID>/
  preflight.json, preflight/            versions, digests, checks, NSCC validation reports
  seed_0/ seed_1/ seed_2/               config.json, summary.json, <task>/trajectory.jsonl, candidates/, gate_preflight/
  report/report.json, report.md         per-run and total outcomes; adapter validation
  report/adapter_dataset.json           the adapter's rows (no model fitted)
  report/timings.tsv
results/ace/pilot_batch_a/_logs/<BATCH_ID>/
  job_<jobid>.log, seed_<s>.log, ollama_serve_<jobid>.log, timings.tsv
```

**Report contents:**

- **Per run:** status (solved / cap / action exhausted / unresolved gate halt / interrupted), candidates, success iteration, first Icarus pass, gate decisions, formal results, formal rejections, notices, compile failures, model calls, tokens (input, output, truncated calls), model wall time, Icarus time and Yosys time.
- **Totals.**
- **Batch problems:** missing runs, run errors, configuration deviations, and **task-identity problems**: each run must record `external:<source>/<project>/<task>` in its terminal identity and every context snapshot, with the locked package-manifest hash.
- **Adapter validation:**
  - `stopping_dataset` built with `success_definition = icarus_and_formal`;
  - labels consistent with run outcomes;
  - all three arms' features present and not NaN;
  - token totals agree with the trajectories;
  - Icarus-pass/formal-counterexample count equals the formal rejections;
  - censoring reasons listed.
- A partial batch is reported, never resumed in place. A re-run needs a new `BATCH_ID` and a review.

## Estimated cost

The basis is the development long runs: about 27,000 tokens and about 51 s per problem-run, pooled over VerilogEval problems, most of them harder than these.

| | Tokens | A100 time | Checker time |
|---|---|---|---|
| Likely (most runs solve within a few candidates) | 0.05-0.25M | 5-15 min | under 1 min (Yosys about 0.03-0.07 s per candidate on the laptop) |
| Worst case (all 9 runs hit the cap of 20) | about 0.5M | about 45-60 min | a few minutes |
| Preflight (no model) | 0 | under 2 min, plus Ollama start-up | NSCC validation of 3 packages, about 10 s on the laptop |

The walltime is set to 3 h. NSCC charges one GPU node-share for the job's actual duration.

## Offline evidence

The local checks were scripted, on the desktop VM without Icarus/Yosys.

- `tests/test_pilot_batch.py`: 20 tests, all passed. They cover:
  - the lock and bundle;
  - the rebuild check and the reviews;
  - the environment pins, including the digest with or without its prefix;
  - the policy and the PBS entry points;
  - **code pin** on a throwaway git repo: the right commit passes; a wrong or abbreviated commit, HEAD moved past the reviewed commit, modified tracked code, an untracked loaded module, an untracked shadowing file, an ignored `.py` and sourceless `.pyc` are all refused;
  - a real-repo preflight with a wrong commit and no digest, which fails before validation, after which `run` refuses;
  - the scripted nine-run batch, now also checking identity and refusing a commit that differs from preflight's.
- `tests/test_task_identity.py`: 7 tests, all passed.
  - **Default path:** every record keeps `verilog-eval-spec-to-rtl`, has no identity field and writes no identity file. The golden test still shows byte-identical records.
  - **External path:** every context snapshot and the terminal record carry the external identity and its hashes; the schema is valid; a tampered package is refused before any model call; an unpackaged directory gets an `external:unpackaged/...` label; the adapter rejects an identity that does not match its manifest.
- Full suite: 505 run, 26 skipped, OK.

## Remaining readiness issues (for review)

1. **Commit and push.** The runner refuses anything but the reviewed commit, with no untracked code. A large body of uncommitted work (D-76…D-84) has to be reviewed and committed first. Nothing has been committed.
2. **Model digest value.** It is now required, but the value is not yet known: no NSCC log on disk records it. Read the full `/api/tags` digest as described above, without downloading anything.
3. **NSCC tool versions.** These are pinned from D-59/D-62/D-74. If NSCC has changed Python, Icarus, Yosys or Ollama, preflight fails closed; it does not adapt.
4. **No real end-to-end gated run on NSCC yet.** The loop has never called the live model with `--success-gate formal`. The live notice text and the external-task prompts are therefore untested with the model. This batch is the first such run.
5. **Prior exposure.** mux4to1 and gray2bin were used in earlier prompt tuning and formal-repair runs, so their outcomes are not clean.
6. **Scope.** Three tasks from three projects, with seeds that are not independent, cannot support a GBT comparison. Batch B still needs many more tasks, sources and probably sequential support.

Two earlier items are now resolved:

- The dataset label is fixed (D-84).
- Independent human certification of the descriptions is **not** a requirement for this authorised pilot. The truthful attribution is kept: Codex, an AI, reviewed and approved the descriptions at the user's request.
