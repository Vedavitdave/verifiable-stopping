# pilot-a-r1: what goes into Git, what stays outside, and the NSCC language probe

**Status, 2026-10-14: PREPARED, nothing staged or committed.** Decision D-89.

## 1. The full batch stays outside Git

- **Full batch:** 78 MB, 1,133 files: `results/ace/pilot_batch_a/pilot-a-r1/` plus `_logs/pilot-a-r1/`.
- **Two complete copies are kept:**
  - on the Mac, `~/Documents/URECA/verifiable-stopping/results/ace/pilot_batch_a/`;
  - on NSCC, `~/verifiable-stopping-pilot-a/results/ace/pilot_batch_a/`.
- **Neither copy is deleted, moved or edited.**
- **Identity check:** `results/ace/pilot_batch_a/diagnostics/pilot-a-r1/batch_inventory.sha256` lists the SHA-256 of every one of the 1,133 files. The combined hash starts `c149579f`. Any copy can be checked against it:

```bash
cd ~/Documents/URECA/verifiable-stopping/results/ace/pilot_batch_a   # NSCC: ~/verifiable-stopping-pilot-a/results/ace/pilot_batch_a
shasum -a 256 -c --quiet diagnostics/pilot-a-r1/batch_inventory.sha256   # NSCC: sha256sum -c --quiet
```

  The listing paths are relative to `results/ace/pilot_batch_a/`. The check ran on the Mac copy on 2026-10-14 and all 1,133 files matched.

**Excluded from Git:**

- `pilot-a-r1/preflight/` (73 MB): package-validation work directories, exhaustive-simulation vectors, and copies of the third-party reference RTL.
- Every `candidates/iter_*_sim/` and `iter_*_formal/` directory.
- Every `gate_preflight/` directory (Yosys and Icarus scratch, plus reference copies).
- `_logs/pilot-a-r1/ollama_serve_*.log`: a 294 KB server log.

## 2. Git evidence list

The exact paths are in `git_evidence_pilot_a_r1.txt`, in the URECA folder next to the repo; 109 paths in total.

- **A. pilot-a-r1 evidence: 54 files (revised by D-92 from 80), no third-party RTL.**
  - `report/`: `report.json`, `report.md`, `adapter_dataset.json`, `timings.tsv`.
  - `preflight.json`: versions, digest, commit, code check, package-validation summaries.
  - `seed_{0,1,2}/config.json` and `seed_{0,1,2}/summary.json`.
  - For each of the 9 runs: `trajectory.jsonl`, `summary.json`, `task_identity.json` and `gate_config.json`.
  - ~~All 26 evaluated candidate sources~~. **Removed by D-92:** the candidate sources stay in the raw batch outside Git, following the repository's `results/ace/**/candidates/` ignore rule. The four decisive bitscan candidates are committed as regression fixtures (`tests/fixtures/language_contract/pilot_a_r1/`), and each trajectory still records every candidate's hash.
  - `_logs/pilot-a-r1/`: `job_*.log`, `seed_{0,1,2}.log`, `timings.tsv`.
  - `diagnostics/pilot-a-r1/`: `unresolved_causes.json` and `batch_inventory.sha256`, the hashes of the full batch.
- **B. Regression fixtures:** `verilog_eval_demo/tests/fixtures/language_contract/`. This holds the manifest, the reconstructed and control fixtures, 12 construct probes, and the 4 real pilot candidates in `pilot_a_r1/`.
- **C. Code, tests, docs and the Mac probe report:**
  - `language_probe.py`, `pilot_diagnostics.py`, `test_language_contract.py`, `nscc/run_language_probe.sh`;
  - this file, `language_contract_proposal.md`, `pilot_batch_a_results_r1.md`, the decision log and current state;
  - `results/language_contract/probe_mac_r1.json`.

  The NSCC probe report and log are added when they come back.

**Guard against `git add -A`:** `CLAUDE.md` recommends `git add -A`, which would sweep in 78 MB. Proposed `.gitignore` lines, for review, so that only the list above can be staged:

```
results/ace/pilot_batch_a/*/preflight/
results/ace/pilot_batch_a/**/gate_preflight/
results/ace/pilot_batch_a/**/candidates/*_sim/
results/ace/pilot_batch_a/**/candidates/*_formal/
results/ace/pilot_batch_a/_logs/**/ollama_serve_*.log
external_sources/
```

Staging must still use the explicit list (`git add --pathspec-from-file=../git_evidence_pilot_a_r1.txt`), never `-A`.

## 3. NSCC language probe (no model, no GPU; seconds on the login node)

**What runs:** `language_probe.py` (schema `language_probe/v2`), on the 12 construct probes listed in the fixture manifest. It checks every probe's hash against the manifest first, and refuses if any file is missing or extra. It records:

- host, platform and Python;
- the conda environment;
- the paths and versions of `iverilog`, `vvp` and `yosys`;
- the SHA-256 of the script, the manifest and each probe;
- the exact Icarus command and Yosys script;
- for each construct, the verdict and the first error line.

`nscc/run_language_probe.sh` sets up **the same tool environment as `run_pilot_batch_a.pbs`**:

- `module load miniforge3/25.3.1`;
- `conda activate vlsi`;
- the D-58 Yosys environment `~/.conda/envs/ureca-yosys-069/bin` appended to `PATH`;
- a refusal if another `yosys` shadows it.

It refuses to run inside `verifiable-stopping` or `verifiable-stopping-pilot-a`, checks `SHA256SUMS`, and never overwrites a report.

**Minimal files:** 15 files plus `SHA256SUMS`, in one deterministic tar, `external_sources/transfer/language_probe_r1.tar`, sha256 `97fd9379c0cbfa1683a6fc12307eb63076b8385fe994783ef988799f623b0281`.

| File | SHA-256 (first 16) |
|---|---|
| `verilog_eval_demo/language_probe.py` | `7eddb0f2decbf06e` |
| `nscc/run_language_probe.sh` | `198303a5c6208e02` |
| `verilog_eval_demo/tests/fixtures/language_contract/manifest.json` | `eaeacb861033f267` |
| 12 × `…/language_contract/probe/*.v` | listed in `SHA256SUMS` inside the tar, and in the manifest |

**Commands.**

1. On the Mac, from `~/Documents/URECA/verifiable-stopping`:

```bash
shasum -a 256 external_sources/transfer/language_probe_r1.tar      # expect 97fd9379c0cbfa16...
ssh dave0015@aspire2antu.nscc.sg 'mkdir ~/language-probe-r1'      # fails if it already exists: use a new name
/opt/homebrew/bin/rsync -a external_sources/transfer/language_probe_r1.tar \
  dave0015@aspire2antu.nscc.sg:~/language-probe-r1/
```

2. On the NSCC login node:

```bash
ssh dave0015@aspire2antu.nscc.sg 'bash -l' <<'EOF'
cd ~/language-probe-r1
sha256sum language_probe_r1.tar              # expect 97fd9379c0cbfa16...
tar -xf language_probe_r1.tar
bash nscc/run_language_probe.sh nscc_r1      # writes results/language_contract/probe_nscc_r1.{json,log}
EOF
```

3. Copy the report back for review, into the Mac repo:

```bash
/opt/homebrew/bin/rsync -a \
  dave0015@aspire2antu.nscc.sg:~/language-probe-r1/results/language_contract/probe_nscc_r1.json \
  dave0015@aspire2antu.nscc.sg:~/language-probe-r1/results/language_contract/probe_nscc_r1.log \
  ~/Documents/URECA/verifiable-stopping/results/language_contract/
```

**For a like-for-like comparison:** `probe_mac_r1.json` was written by the earlier probe version, without hashes or command records. Re-run on the Mac with the same script:

```bash
python3 verilog_eval_demo/language_probe.py --out results/language_contract/probe_mac_r2.json
```

**What the review compares:**

- the verdict for each construct on the Mac and on NSCC;
- the tool versions;
- that the probe and script hashes are identical on both machines.

The frontend-unsupported list is the union of the rejections on both machines. Policy exclusions do not depend on the probe.
