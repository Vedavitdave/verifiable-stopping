# Formal-repair trajectory proof of concept (four mutants)

**Status: the dry-run harness implementation is AUTHORIZED and tested in dry-run/mock mode only
(D-51), 2026-09-30. No live LLM or Ollama call has been made, no repair candidate has been
generated, and no trajectory record has been written.** Exactly one live pilot is pre-registered
(D-52), to run **on NSCC only**. It hasn't been submitted yet (see "Where live runs happen" below).

```
known mutant → repair attempt → compile → formal verifier → counterexample feedback
             → next repair attempt, or a terminal outcome
```

## What this is and is not

- **It is a four-mutant feasibility experiment.** The inputs are the four accepted D-50 mutants
  (`mux4to1` ×2, `gray2bin` ×2). It makes **no claim** about repair difficulty, about when to
  stop, or about any learned model. Four mutants in two 4-bit modules can't support one.
- **Its fixed policy is a temporary trajectory-collection cap.** It is **not** our learned
  stopping policy and **not** a research baseline (see below).
- **It inherits the verifier's limits: combinational and 2-valued.** Judging uses the D-49
  verifier (`formal_equivalence.check_equivalence`). There's no sequential logic, no X/Z
  semantics, and only shipped parameters.
- **The OpenCores files are reference implementations, not proven specifications.** "Solved"
  means *formally equivalent to this reference RTL*.
- **Data that could train or evaluate anything needs much more:** many more modules and
  mutation categories, and a **held-out repository/project split** (protocol §1.5). A
  trial-level or mutant-level split would leak.

## Architecture (`verilog_eval_demo/formal_repair_poc.py`)

| Step | Implementation | Reused from |
|---|---|---|
| Load starting points | `load_accepted_mutations()` reads `results/mutation_poc/records.jsonl`, keeps only `ACCEPTED` entries, and validates each (see below). | D-50 records |
| Attempt 0 | The recorded mutant is copied and re-verified. It must still compile and be a replay-confirmed `COUNTEREXAMPLE`; otherwise the trial aborts. | — |
| Prompt | `build_prompt(top, latest_candidate, latest_feedback)`: exactly three inputs, then `assert_isolated()`. | — |
| Seed | `derive_seed()`, see below. | — |
| Model call | `LiveOllamaClient`, constructed **only** with `--live`. | `verilog_pipeline.ask_model` (num_predict cap, real telemetry, `done_reason`) |
| Parse | `extract_candidate()` must yield `module <top> … endmodule`. | `verilog_pipeline.extract_verilog` |
| Compile | `iverilog -g2012 -t null`, with the candidate path scrubbed from messages. | `formal_equivalence.run_tool` |
| Judge | `check_equivalence(golden, candidate, top, None, dir, expected_parameters=shipped)` | `formal_equivalence` (D-49) |
| Feedback | `format_feedback()`: compile outcome, then the counterexample inputs and expected-vs-actual outputs, bounded to 40 lines / 2,000 characters. | cap constants and candidate hashes via `ace/_reuse.py` |

The existing VerilogEval/ACE harness is **not modified**. This module only imports from it.

### Starting-point validation
A record is used only if all of the following hold:
- `decision == ACCEPTED`;
- the pinned and observed golden hashes are equal;
- the verifier result is `COUNTEREXAMPLE`, with `replay_confirmed` true and the replay confirmed;
- the mutant SHA-256 is present and differs from the golden SHA-256;
- the golden and mutant files both exist with **exactly** the recorded bytes.

Rejected mutation records are skipped.

## The fixed, temporary policy

| | |
|---|---|
| Actions | one: `revise_latest`, which revises the latest candidate (after a compile failure, that is the non-compiling one) |
| Budget | **at most 3 repair attempts** per mutant per trial |
| Stop | **immediately on `EQUIVALENT`** |
| Temperature | 0.0, the existing loops' base temperature (`run_reflexion_loop.TEMPERATURE`) |
| Generation cap | `num_predict = 2048` (`verilog_pipeline.MAX_OUTPUT_TOKENS`, D-44) |
| Model | `qwen2.5-coder:7b` by default (`verilog_pipeline.MODEL`) |

**This is a temporary trajectory-collection cap, not our learned stopping policy or research
baseline.** It exists only so trajectories terminate. Nothing learned should be compared
against it as if it were a tuned baseline.

At temperature 0.0, repeated trials of one mutant will likely be near-identical. The seed is
still recorded so that runs are reproducible. Diverse trials would need a separately decided
temperature; CLAUDE.md notes the diversity threshold sits between 0.7 and 0.9.

## Terminal rules

| Outcome | When |
|---|---|
| `SOLVED` | the verifier returns `EQUIVALENT` on attempt *k* ≤ 3; stop at once (`solved_at_attempt = k`) |
| `REPAIR_BUDGET_EXHAUSTED` | three attempts made without `EQUIVALENT`, each ending in a replay-confirmed `COUNTEREXAMPLE` or a compile failure |
| `MODEL_OUTPUT_INVALID` | the response has no `module <top> … endmodule`, **or** the verifier reports `interface_mismatch` / `parameter_mismatch` |
| `VERIFIER_UNKNOWN` | any other `UNKNOWN/TIMEOUT` (for example `solver_timeout`, `wall_timeout`, `tool_error`, or `scope_violation` if the model introduces a latch). The verifier's reason is kept in the attempt record. |

**Two terminal-policy choices, confirmed by the user (D-51):**
1. **A compile failure consumes an attempt but is repairable.** It is not terminal: the
   compiler message (path-scrubbed and bounded) becomes the next attempt's feedback. It ends
   the trial only by exhausting the budget.
2. **An interface or parameter change is `MODEL_OUTPUT_INVALID`, not `VERIFIER_UNKNOWN`.** It
   breaks the prompt's preserve-interface requirement, which makes it a model failure, not a
   gap in the verifier.

## Prompt isolation

The prompt is built from exactly three inputs: the module name, the latest candidate RTL, and
the latest verifier feedback. Before every model call, `assert_isolated()` refuses to send a
prompt that contains any of:
- the mutation ID, mutation key, category, description or rationale;
- the golden SHA-256 or golden path;
- the full golden source text;
- on attempt 1, the edits' original (correct) code.

From attempt 2 onwards the prompt carries the model's own output, which may legitimately
re-derive that original code. So the original code is checked only on attempt 1, while the
metadata and golden-RTL checks apply to every prompt.

Compiler messages have the candidate path replaced by `candidate.v`, because the working
directory name contains the mutation ID.

**Sample prompt structure** (from the real dry-run prompt for one `mux4to1` mutant, redacted):

```
You are repairing a Verilog module that fails a formal equivalence check.

Requirements:
- Keep the module name `mux4to1` and its exact interface: the same ports, directions, widths
  and parameters. Change only the logic needed to fix the behaviour.
- Return ONLY the complete corrected Verilog module, from `module` to `endmodule`, in one
  ```verilog code block, with no explanation.

Current candidate:
```verilog
<latest candidate RTL — attempt 1: the recorded mutant, verbatim>
```

Latest verifier feedback:
Compile: OK
Formal equivalence check: NOT EQUIVALENT to the reference design.
Counterexample input:
  <port> = <bits>   (one line per input)
Outputs on that input:
  <port>: expected <bits>, your design gives <bits>
```

**Known risk (not mitigated here): public-source contamination.** The starting mutant is the
golden file with one edit, so it keeps the original file header. For `mux4to1` that header
carries the OpenCores copyright, the author's name and `opencores.org`. It isn't golden
*logic*, but it identifies the code as public OpenCores RTL that the model may have seen in
pretraining. Whether to strip headers or comments is a separate decision. It would change the
"verbatim mutant" starting point.

The "expected" value in the feedback is the reference design's output on the counterexample
input. That is verifier feedback, like a testbench mismatch, not golden RTL. Note that the model
gets **no natural-language specification**: it must infer the intended behaviour from the
candidate and the counterexamples alone.

## Seeds

```
seed = int(SHA-256("formal-repair-poc/v1 | <mutation ID> | <model name> | <trial ID> | <attempt>")[:8 hex]) & 0x7FFFFFFF
```

The seed is deterministic, non-negative, and fits 31 bits. The mutation ID is used only to
derive the seed; it never enters the prompt. Attempt 0 has no seed because no model call is
made.

## Immutable per-run directories

`--live` **requires** `--run-id`. The ID must be 1–64 characters from `[A-Za-z0-9_.-]`, and
`.`, `..` and `dryrun` are reserved. A missing or invalid ID, or `--trials < 1`, is rejected
**before** any file is read or any model client is constructed. Dry runs need no run ID.

Each live run writes only to its own directories:

```
results/formal_repair_poc/<run-id>/config.json          written before any model call
results/formal_repair_poc/<run-id>/trajectories.jsonl   created exclusively; never appended to
external_sources/formal_repair_poc/<run-id>/<mutation_id>/trial<k>/attempt<n>/   (gitignored)
```

The run **refuses to start** if the result directory, its trajectory file, or the work
directory already exists. Both files are opened in exclusive-create mode, so even a race
cannot append to an earlier run.

**A clean tracked worktree is required.** Before the mutation records are read, and before
any directory, config, client or model call, `--live` runs
`git status --porcelain --untracked-files=no`:
- any modified, staged, deleted or renamed **tracked** file refuses the run (exit 2, with the
  files listed);
- if git status can't be read at all (not a repository, no git), the run is also refused,
  because a clean checkout can't be confirmed;
- **untracked files are ignored**, so the untracked ledger-inspection
  `outputs/experiment-ledger/…xlsx.inspect.ndjson` doesn't block a run.

Without this guard, a run could proceed on edited tracked code, and the Git HEAD recorded in
`config.json` wouldn't reproduce it. A run that passes the guard records
`tracked_changes: false`. Dry runs don't check git state.

One limit remains: because untracked files are ignored, a live run started before the harness
itself (`formal_repair_poc.py`, its tests and docs) is committed would still pass the guard,
while HEAD wouldn't contain that code. Commit the harness before any live run.

**Why.** `trial_id` restarts at 0 in every run. With one shared, appended trajectory file, two
separate experiments would each produce a record for, say, (`OC26-mux4to1-CINV01`, trial 0,
attempt 1), and nothing would tell them apart. Every record now carries `run_id`, and each run
lives in its own directory that can't be modified afterwards. So (`run_id`, `mutation_id`,
`trial_id`, `attempt`) is a unique key, and an earlier run can never be silently extended or
mixed into a later one.

**`config.json`** is written before the first model call. It holds the run ID, creation time,
and each mutation's ID, key, module, parameters and pinned golden and starting-mutant SHA-256.
It also records:
- the model name, temperature, `num_predict` and endpoint;
- trials per mutant;
- the fixed policy (3 repair attempts, the terminal reasons and the two rules above);
- the seed namespace and formula, with `includes_run_id: false`;
- the verifier's flow, Yosys/Icarus versions and timeouts;
- the feedback caps;
- the git HEAD, and `tracked_changes` (always `false` for a run that starts, given the guard
  above).

It never contains golden RTL, prompts, responses or candidate source.

**The seed deliberately excludes the run ID.** Two runs with different IDs but the same model,
mutations and trials use identical seeds. A deliberately repeated run therefore measures
model/server variation rather than seed variation. A test checks this.

## Trajectory schema `formal_repair_poc/v1`

These records are written only by a live run, to `results/formal_repair_poc/<run-id>/trajectories.jsonl`.
**None has been written.** Each trial produces one `attempt` record per attempt (0…n), followed
by one `terminal` record. **Every record carries `run_id`.**

**`attempt` records:**
- **Identity:** `schema`, `record_type`, `run_id`, `mutation_id`, `mutation_key`, `module`, `top`,
  `golden_sha256`, `start_mutant_sha256`, `trial_id`, `attempt`, `action`
  (`initial_verify` | `revise_latest`).
- **Model call:** `seed`, `model` {`name`, `temperature`, `num_predict`}, `prompt_sha256`,
  `prompt_chars`, `response_sha256`.
- **Candidate:** `candidate` {`extracted`, `sha256`, `sha256_stripped`, `sha256_normalised`}.
  The normalised hash is the existing cycle-detection hash.
- **Judging:** `compile` {`passed`}; `formal` {`result`, `reason`, `error`, `counterexample`,
  `replay`, `replay_confirmed`, `output_bits_compared`, `tool`, `elapsed_s`}.
- **Telemetry:** live `input_tokens`, `output_tokens`, `done_reason`, and so on, straight from
  `ask_model`.
- **Where and when:** `artifact_dir`, `timestamp`.

**`terminal` records:** `schema`, `record_type`, `run_id`, `mutation_id`, `mutation_key`, `module`,
`golden_sha256`, `start_mutant_sha256`, `trial_id`, `model`, `terminal_reason`,
`total_attempts` (model repair attempts made), `solved_at_attempt`, `total_input_tokens`,
`total_output_tokens`, `timestamp`.

Full prompts, full model responses, candidate RTL, compile logs and formal logs go only to the
gitignored `external_sources/formal_repair_poc/<run-id>/<mutation_id>/trial<k>/attempt<n>/`. The
tracked record holds hashes, not text.

## What has been run

- **Offline tests:** `verilog_eval_demo/tests/test_formal_repair_poc.py` has 38 tests. 37 use
  temporary RTL, a temporary records file and a mocked model, with the compiler, verifier and
  tool versions patched, and with `ask_model`/`urlopen` set to fail if touched. 1 is an
  end-to-end test using the real Yosys + Icarus with a mocked model, skipped where the tools
  are absent. They cover:
  - mutation-record validation;
  - golden-RTL and metadata exclusion, path scrubbing, and the isolation guard;
  - seed stability and uniqueness;
  - immediate `SOLVED`;
  - cap exhaustion;
  - compile-failure feedback;
  - invalid output;
  - an interface change;
  - `UNKNOWN/TIMEOUT`;
  - schema conformance, including `run_id` on every record;
  - no model call without `--live`;
  - `--live` without `--run-id`, or with an invalid one (path traversal, spaces, reserved names,
    over 64 characters), failing before any client is built;
  - `--trials 0` rejected;
  - a dirty tracked worktree, or an unreadable git status, refusing `--live` before the mutation
    records are loaded, any output is written, the client is constructed or the model is called;
  - a clean tracked worktree proceeding through the mocked live path, with
    `tracked_changes: false` recorded;
  - against a real temporary git repository: an untracked-only file not triggering the guard;
    modified, staged and deleted tracked files each detected; a non-repository reported as
    unknown;
  - dry runs not consulting git state;
  - an existing run's output, or just its work directory, refused rather than appended to,
    with the earlier file byte-identical afterwards;
  - `config.json` written before the client is constructed, and containing no RTL or prompt
    text;
  - seeds identical across two run IDs;
  - a dry run creating no trajectory JSONL.
- **Dry run:** `python3 verilog_eval_demo/formal_repair_poc.py`. All 4 accepted mutants were
  validated, and each was re-verified as a replay-confirmed counterexample. The attempt-1 prompt
  was built, passed the isolation check and was written to
  `external_sources/formal_repair_poc/dryrun/`. An independent scan found no forbidden string in
  any of the four prompts. There was no model call, no candidate generation and no trajectory
  record.

## Where live runs happen: NSCC, not the laptop

- **Local work is dry-run and testing only:** the unit tests, the dry run, and the formal gate.
  The harness is never run with `--live` on the laptop.
- **NSCC ASPIRE 2A (A100) is the official live-run venue.** The one pre-registered pilot (D-52) is
  the batch job `nscc/run_formal_repair_poc.pbs`. It requests project `personal-dave0015`, the
  `normal` queue, 1 GPU, 16 CPUs, 110 GB and 2 h. It uses `miniforge3/25.3.1`, the `vlsi` conda
  environment, and `$HOME/ollama/bin`, all as established for `run_ace_calibration.pbs`. It
  starts a local `ollama serve` and stops it on exit. It runs **only**:

  ```
  python3 verilog_eval_demo/formal_repair_poc.py --live --run-id qwen25coder7b-t0-poc-r1 \
      --trials 1 --model qwen2.5-coder:7b --temperature 0.0
  ```

  There are no retries and no other run ID, model, temperature or trial count.

**Fail-closed preflight, all before the first LLM call** (exit 2, and the model is never called):
1. The job is at the repository root, and the tracked checkout is clean.
2. `python3`, `yosys`, `iverilog`, `vvp` and `ollama` are all on PATH. Their versions and the GPU
   are printed.
3. `results/formal_repair_poc/qwen25coder7b-t0-poc-r1` and
   `external_sources/formal_repair_poc/qwen25coder7b-t0-poc-r1` don't exist.
4. The gitignored inputs (2 golden files and 4 mutants) are present with the exact committed
   bytes. This is checked with the harness's own `load_accepted_mutations`.
5. The **12-control formal gate** passes on NSCC's own Yosys/Icarus (details below).
6. `ollama serve` answers, and `qwen2.5-coder:7b` is already installed (exact name match in
   `ollama list`). Compute nodes have no internet, so a missing model can't be pulled
   mid-job.

**Why the gate reruns in a temporary copy.** D-48/D-49 validated the verifier with *laptop*
Yosys 0.69 and Icarus 13. NSCC has its own versions (Icarus there has been v12), and the
verifier's trustworthiness is version-specific. So the job re-runs
`formal_poc.py --runs 2` (12 controls) with NSCC's tools, in the same job, before any model call.
It proceeds only on exit 0 **and** an exact `GATE: PASSED` line.

`formal_poc.py` rewrites the tracked file `results/formal_poc/records.jsonl` (with new timestamps).
Run in the real checkout, that would dirty the tracked worktree, and the harness's
clean-checkout guard would then refuse the live run. So the gate runs in a job-local temporary
copy of the working tree (`tar`, excluding `.git/` and `results/`), which is deleted on exit.
The checkout is re-checked clean afterwards.

Locally, the same copy-and-gate step passed, and left this checkout's tracked status and
`records.jsonl` unchanged. The copy is about 14 MB.

The job output (`formal-repair-poc.o<jobid>`) ends with a compact summary:
- host and GPU;
- git commit;
- Yosys, Icarus and Ollama versions, and the model's `ollama list` line;
- the gate result and the run's exit code;
- each mutant's terminal outcome and attempts;
- total input/output tokens;
- the paths of `config.json` and `trajectories.jsonl`.

The gate log and the Ollama log go to the gitignored
`external_sources/formal_repair_poc/nscc_logs/`.

### Before submitting: what NSCC needs

The NSCC checkout at `~/verifiable-stopping` must be a **real git checkout at the pushed commit**
(`git pull --ff-only`, then confirm with `git rev-parse HEAD`). The older sync method,
`rsync … --exclude .git`, would leave its tracked files out of step with its own HEAD, and the
clean-checkout guard would refuse.

Git doesn't carry the gitignored inputs. Copy exactly these six files to the same paths:

| File | SHA-256 (must match) |
|---|---|
| `external_sources/opencores_pilot/OC-26_mux4to1/mux4to1.v` | `43130abcca24607a3a063bcb96cb1bfe21c2acffc3ac187afdb31a3d8e965af5` |
| `external_sources/opencores_pilot/OC-22_gray2bin/gray2bin.v` | `81a28a217f587c82c0cb04c7a1dc34ca7e43ae6bb67101ad78f5761331055e09` |
| `external_sources/mutation_poc/candidates/OC26-mux4to1-CBP01.v` | `4cd207cef6e278aae59cf92ce780bb93520d96ec791da4e474ba3929197b8969` |
| `external_sources/mutation_poc/candidates/OC26-mux4to1-CINV01.v` | `c64f015da7ad4904b5cd82cd197e336b59819faaff0a6b8cc3533688d38e2d98` |
| `external_sources/mutation_poc/candidates/OC22-gray2bin-OPSUB01.v` | `58939dc013e1fcc1a452bd845d55b5df43b765c11f75abc3c04c142332067e66` |
| `external_sources/mutation_poc/candidates/OC22-gray2bin-OBO01.v` | `a7aa26498ff7d6333e9121fc5d788f7b22f0a87d414712d419dc1102a2384ac4` |

Do **not** copy `external_sources/formal_repair_poc/` (the dry-run prompts). Never pre-create
`results/formal_repair_poc/`.

NSCC also needs:
- **Yosys on PATH in the `vlsi` environment.** This hasn't been verified on NSCC; the preflight
  refuses if it's missing.
- **`ollama`** in `$HOME/ollama/bin`.
- **`qwen2.5-coder:7b`**, already pulled on the login node.

## Not authorized

Any live model call beyond the single pre-registered D-52 NSCC pilot, any live run on the laptop,
re-running the pilot (including after a failure) without review, further trajectory collection,
corpus collection, training, sequential support, and any change to benchmark data or the existing
harness.
