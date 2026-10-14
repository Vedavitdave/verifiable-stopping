# Pilot batch A2: restricted-language pilot contract (rerun plan)

**Status, 2026-10-14: IMPLEMENTED; v3 prompt reviews recorded (Codex, AI technical review); Mac real-tool tests passed (user-reported); NOT submitted.** Decisions: D-90, D-91.

- **Not done:** no live calls, collection, fitting, commits or pushes.
- **Unchanged:** pilot-a-r1, its labels and the batch-A code path (package v2, `formal_gate/v1`).
- **Prerequisites for submission:** the two commits, the bundle transfer and the update of the NSCC checkout (§6).

## 1. The contract: `rtl_language/v1` (pilot restriction)

This is a restriction of this pilot's checking setup. It does **not** define valid Verilog. Code: `verilog_eval_demo/language_contract.py`.

| Kind | Prohibited | Basis |
|---|---|---|
| Frontend-unsupported | `break`, `continue`, `return`, `while` | The Yosys frontend rejected these probe fixtures on both the Mac (`probe_mac_r2`, `8e076f86…`) and NSCC (`probe_nscc_r1`, `04bb2acb…`); all 12 verdicts are identical. |
| Pilot policy | `initial`, `fork`/`join`/`join_any`/`join_none`, `wait`, `force`, `release`, delays (`#`, `##`) | Excluded for this combinational, formally checked pilot, whether or not a frontend accepts them. |
| System names | any `$name`: `$display`, `$clog2` (constant uses included), … | Approved pilot restriction (D-89). |

**"Permitted" means only "not prohibited by this contract".** It is not a guarantee that every such program is supported. The probes establish acceptance for 12 specific fixtures only. Every permitted candidate must still compile, simulate and be proved, and scope checks, timeouts and other unknowns apply as before.

**Detection.** Detection is token-level and read-only; the candidate is never rewritten.

- Comments and string literals (with escapes) are skipped.
- Escaped identifiers (`\break`, `\$x`) are identifiers, not keywords.
- Keywords match only whole identifier tokens, so `break_count` and `a$b` are identifiers.
- A `$` that starts a token is a system name.
- `#(` after a module or type name is a parameter list. Any other `#`, including `#(` after a keyword such as `assign` or `and`, is a delay.
- Attributes `(* … *)` are skipped; `@(*)` is not an attribute.

## 2. Gate policy: `formal_gate/v2`

`formal_gate/v2` is `formal_gate/v1` plus the language check.

**Which runs it applies to:** the gate settings of a package-v3 task name `language_contract: rtl_language/v1`, and every task in a run must agree. Package v2 tasks keep `formal_gate/v1`, byte for byte.

**When a candidate has an identified violation:**

- **Not checked:** it is neither simulated nor proved. The decision is `language_reject`.
- **Consumes an attempt:** it is one evaluated candidate and counts toward the cap of 20.
- **Factual feedback:** the agent sees the fixed notice `language-contract-notice/v1` (template SHA-256 `44bf54b1…`). The notice names each construct and line. It says that this is a pilot restriction, "not a finding that the Verilog is invalid or that the design's behaviour is wrong", and that the candidate counts as one attempt.
- **Never progress:** never best, the no-improvement streak goes up by one, and no reflection hypothesis is confirmed. Its failure signature is `language_reject`.
- **Never a proven functional failure:**
  - no formal result is recorded;
  - the adapter's formal label is `NOT_RUN_LANGUAGE_REJECT`;
  - it is not a compile failure in the features;
  - it is not a disagreement;
  - its state is labelled only by the run's later proven success, or by the run ending without one.

**Unexplained tool errors stay unresolved.** A candidate the check passes whose Yosys result is unknown is unchanged from v1: Icarus PASS plus unknown halts the run as `success_gate_unresolved`.

**Records:**

- Every v2 iteration `formal_gate` record has a `language` field. It is `null`, or `{contract, violations[{construct, kind, line, col}], notice_policy, notice_sha256, notice_text}`.
- The terminal record adds `language_contract`, `language_notice_policy` and `language_notice_sha256`.
- The schema sets are `GATE_ITERATION_REQUIRED_V2`, `GATE_LANGUAGE_REQUIRED` and `GATE_TERMINAL_REQUIRED_V2`.
- `run_ace_loop`'s run config names `formal_gate/v2` and describes the contract.

**Adapter (`stopping_dataset/v4`):**

- It reads both v1 and v2 records and refuses mixed contracts within a run.
- Two new features, `language_reject_last` and `language_rejects_so_far`, are `null` for runs without the contract.
- `compile_failures_so_far` excludes language rejects.
- Run summaries give `gate_contract` and `language_rejects`.

**Batch report:** language rejections are shown per run (with constructs) and in total, worded as "pilot restriction, not functional failures". Compile failures exclude them.

## 3. Versions, hashes and reviews

| Item | Value |
|---|---|
| Packager | `task_packager/v3`, package **v3**: the v2 prompt plus one shared restriction paragraph. Specs, references, testbenches and vectors are unchanged. v2 output is byte-identical (tested against the installed v2 packages). |
| v3 prompt SHA-256 | mux4to1 `3ea635638fdda0b838305d8f566233c6c901245fc6f6e234280b78613928a53b` · gray2bin `afa4000847db478a778a63ae79a651bce99340f79f84045f46dc701295fd4376` · bitscan `2ccd92e5b84b44abb1a416b8e2f829d72703d2997c086cbcf54f5a77069b4f68` |
| v3 manifests | mux4to1 `4e296828…` · gray2bin `250c0df3…` · bitscan `2dec6fcd…` |
| Lock | `task_specs/pilot_batch_a2.lock.json`, sha256 `61604aca51fee143855fbbaa2f9df0b810ab800e051d2a4bc86a96d533b53fb7`. It covers 18 inputs: 15 v3 package files and the 3 pinned sources. |
| Bundle | `external_sources/transfer/pilot_batch_a2_inputs.tar`, sha256 `974b8a083d65014981e31c23503c5e311b05804280d9a1eb3620bbd61de0b01a` |
| Batch A lock | unchanged, `1bac08e3…` |
| Policy | `baseline-v1-ladder/give-up-off/formal-gate-v2+rtl_language-v1`. The ladder, cap, model, temperature and `num_predict` are the same as batch A. |
| Reviews | **Recorded (D-91).** Codex's AI technical approvals (at the user's request) are bound to each v3 prompt SHA-256 and approved for `pilot_batch_a2` only. Codex verified that only the restriction paragraph was added. The earlier `review_requested` entries are kept as history. These are not independent human certification. |

## 4. Runner and preflight

`nscc/run_pilot_batch_a2.pbs` is batch A's script with these changes:

- the batch name, a `pilot-a2-rN` ID pattern and the results tree `results/ace/pilot_batch_a2/`;
- `pilot_batch.py --batch pilot_batch_a2`.

The rest of the batch-A script is unchanged:

- the git, module, conda and Yosys checks;
- the `EXPECTED_COMMIT` and `EXPECT_MODEL_DIGEST` requirements;
- one batch ID per run, never resumed;
- the logs, the report and the adapter validation.

**Added to preflight:** it re-runs the construct probe on NSCC's tools and refuses if any verdict differs from the frozen `EXPECTED_PROBE_VERDICTS`. The package validation on NSCC's tools now also exercises a scripted language reject: the correct design plus an `initial` block, run through the real loop with no model.

## 5. Local evidence (desktop VM, no Icarus, Yosys or model)

- **`tests/test_language_gate.py`:** 22 tests; 21 run, 1 skipped (the real-tool v3 package validation). Covered:
  - **the scanner:** every construct; comments and strings; identifiers versus keywords; parameters, attributes and sensitivity lists; lines and columns; the real pilot candidates and probes;
  - **the notice:** wording and hash;
  - **the real loop:**
    - a real pilot `break` candidate is language-rejected, never compiled or proved, and never rewritten;
    - it is not progress, and the records match the v2 schema;
    - the adapter labels it 1 from the later success;
    - 20 language rejects end at the cap with no formal verdict and no disagreement;
    - an unexplained tool error still halts;
    - package v2 still gives v1 records;
    - the CLI refuses mixed contracts;
  - **packager v3:** the prompt difference, v2 byte-identity, and permitted correct candidates;
  - **batch A2:** config, lock and bundle; reviews pending; the probe check; preflight; the batch-A runner refusing an A2 preflight; a scripted three-seed by three-task batch with 9 language rejects, 9 solves, adapter OK and correct report wording.
- **Full suite:** 538 run, 33 skipped, OK. The default-path golden test passes.

**Mac, before submission:**

```bash
python3 -m unittest verilog_eval_demo.tests.test_language_gate verilog_eval_demo.tests.test_language_contract -v
python3 -m unittest discover -s verilog_eval_demo/tests -p 'test_*.py'
```

## 6. Rerun plan: `pilot-a2-r1`

1. **Reviews: DONE.** Codex's AI technical approvals of the three v3 prompts are recorded in `description_reviews.json`, bound to the exact prompt SHA-256s (D-91). Preflight accepts them for `pilot_batch_a2` only. They are not independent human certification.
2. **Commit, in two commits, with explicit path lists (D-91):**
   - **C1, the code to run:** the D-86…D-91 implementation, tests, fixtures, specs, reviews, A2 lock, NSCC scripts, docs and probe reports. Path list: `../commit_paths_a2_c1.txt`, 48 paths. Mark the launch commit with a branch:

     ```bash
     git branch pilot-a2-launch
     ```

   - **C2, the pilot-a-r1 evidence:** 54 files under `results/ace/pilot_batch_a/`. Path list: `../commit_paths_a2_c2.txt`. No candidate sources and no ignored files, so no `-f` (D-92). Commit it on `main` after C1.
   - **Why two commits:** on NSCC, 52 of those 54 files already exist as untracked pilot-a-r1 outputs. A commit that adds them cannot be fast-forwarded there without overwriting them; git refuses, and so does the update script. NSCC therefore moves to **C1 only**, and `EXPECTED_COMMIT` is C1's full SHA.
   - Push `main` to GitHub as usual. NSCC does not use GitHub.
3. **Lock check:** on the Mac, run `python3 verilog_eval_demo/pilot_batch.py --batch pilot_batch_a2 bundle`. It should print `974b8a08…`.
4. **Transfer by Git bundle.**

   The NSCC checkout `~/verifiable-stopping-pilot-a` was cloned from `~/ureca-pilot-a.bundle`. Its `origin` is that file, so `git pull` cannot see new commits. Steps:

   ```bash
   # Mac, in ~/Documents/URECA/verifiable-stopping, after the two commits
   C1=$(git rev-parse pilot-a2-launch); echo "$C1"                     # = EXPECTED_COMMIT
   git bundle create ../ureca-pilot-a2.bundle 3f0d2f74bfd38df1bb62c415b65db94b137c504b..pilot-a2-launch
   git bundle verify ../ureca-pilot-a2.bundle                          # needs the prerequisite 3f0d2f74 (present)
   shasum -a 256 ../ureca-pilot-a2.bundle
   /opt/homebrew/bin/rsync -a ../ureca-pilot-a2.bundle nscc/update_pilot_checkout.sh \
     results/ace/pilot_batch_a/diagnostics/pilot-a-r1/batch_inventory.sha256 \
     external_sources/transfer/pilot_batch_a2_inputs.tar \
     dave0015@aspire2antu.nscc.sg:~/pilot-a2-transfer/                  # a NEW folder (mkdir it first)
   ```

   ```bash
   # NSCC login node
   ssh dave0015@aspire2antu.nscc.sg 'bash -l' <<'EOF'
   cd ~/pilot-a2-transfer && sha256sum *                               # compare with the Mac
   bash update_pilot_checkout.sh ~/verifiable-stopping-pilot-a ~/pilot-a2-transfer/ureca-pilot-a2.bundle \
        pilot-a2-launch <C1 full SHA> ~/pilot-a2-transfer/batch_inventory.sha256
   cd ~/verifiable-stopping-pilot-a
   cp -n ~/pilot-a2-transfer/pilot_batch_a2_inputs.tar external_sources/transfer/
   module load miniforge3/25.3.1 && source "$(conda info --base)/etc/profile.d/conda.sh" && conda activate vlsi
   python3 verilog_eval_demo/pilot_batch.py --batch pilot_batch_a2 unbundle
   git status --porcelain --untracked-files=no                         # must print nothing
   ls results/ace/pilot_batch_a2/pilot-a2-r1 2>/dev/null && echo "BATCH ID USED" || echo "batch id free"
   EOF
   ```

   **What `update_pilot_checkout.sh` refuses:**
   - tracked changes, or a git operation or lock in progress;
   - a HEAD other than the pilot-a-r1 commit `3f0d2f74…` (or the target itself);
   - a bundle that does not verify;
   - a bundle tip other than the expected SHA;
   - an update that is not a fast-forward;
   - any file the update would create that already exists untracked;
   - a pilot-a-r1 that is not byte-identical to its 1,133-file inventory, checked **before and after** the update.

   It only ever runs `git fetch` from the bundle and `git merge --ff-only`; never reset, checkout, rebase or clean. It was tested locally on a scripted repository in six cases: a clean fast-forward; an idempotent rerun; a wrong expected SHA; a collision with untracked evidence; a tracked change; and a changed pilot-a-r1 file. The four failure cases each refused, and HEAD stayed where it was.

   `pilot-a-r1` stays in place under `results/ace/pilot_batch_a/`. A2 writes only under `results/ace/pilot_batch_a2/`.

   **Later updates beyond C2** would collide with the untracked pilot-a-r1 files in the same way. The script will refuse, and a later batch should use the same code-only launch branch.
5. **Submit:**

   ```bash
   cd ~/verifiable-stopping-pilot-a
   qsub -v BATCH_ID=pilot-a2-r1,EXPECTED_COMMIT=<C1 full SHA>,EXPECT_MODEL_DIGEST=dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364 nscc/run_pilot_batch_a2.pbs
   ```

   The digest is the one pinned and observed in pilot-a-r1.
6. **Retrieve:** bring back the report, logs and evidence as for r1. Run `pilot_diagnostics.py` if any run is unresolved.

**What A2 can show:**

- whether the restriction stops the `break` halts;
- how often the model writes prohibited constructs;
- whether the language notice leads to a permitted candidate;
- the live formal-reject path, if it occurs.

**What A2 cannot show:** anything about GBT. That needs 9 runs on far more than 3 small tasks, and the seeds here share early candidates.

**Cost:** about pilot-a-r1's: 56k tokens and about 3 minutes of job time. Language rejects are cheap, with no Icarus or Yosys run. The worst case is about 0.5M tokens and about 1 hour, and the walltime is 3 hours.
