# Rolling pool r4: first recovered wave

Eight tasks from five new projects, recovered from `URECA/Claude outputs/gen_r4.py`.
The reported 52-project/3,620-file search and overflow shortlist are not reproduced:
`rolling_pool_r4_plan.md` and `crcchk.py` were not found. This audit covers these eight only.
The archived draft models are `task_specs/source_audit/r4_models.py`; they do not generate specs.
All eight source files were downloaded from the exact 40-character commits in that draft.
Sources and repository licence files stay in gitignored `external_sources/source_audit`.
No source revision, checking contract, test-vector rule or repair policy was changed.

## Qualified tasks

| Task | Project | Held-out group |
|---|---|---|
| jt12_pg_detune | jt12 | jotego |
| jt12_eg_final | jt12 | jotego |
| jt12_pg_inc | jt12 | jotego |
| jt51_lin2exp | jt51 | jotego |
| usbh_crc16 | core_usb_host | core_usb_host |
| c906_booth_code33 | openc906 | openc906 |
| c906_plic_arb4 | openc906 | openc906 |
| serv_rf_if | serv | serv |

The four jotego tasks must stay together in GBT held-out testing. Their provenance records
`relationship_group`; the existing project-only training splitter does NOT apply this field
automatically. Future pooled training must construct groups from it explicitly. No fit on
these tasks has happened. The project cap of four also holds for the combined b1–b4 task pool.

All eight pass offline screening and real Icarus/Yosys source self-equivalence.
Packages are in `external_sources/task_packages/v5_collection_b4_r1`.
All eight full package validations pass: correct control proved equivalent, three wrong
controls caught, reference self-check and scripted loop passed. Reports are
`results/task_packages/<task>_v5_b4_validation_r1.json`. These are local checker tests with
a scripted model, NOT live generated repair histories or GBT evidence.

Draft Python description models matched draft source emulations on the saved input sample;
see `r4_model_checks.json`. These models were authored together and are not independent.
Actual RTL equivalence of the correct control supplies separate machine-checked evidence.
The CRC correct control uses the eight-step algorithm and was proved against upstream XOR
expressions, replacing the missing standalone crcchk.py as the local RTL cross-check.

Two prose issues were fixed before packaging: SERV's internal temporary names were replaced
by descriptive temporary names, and a natural-language 'always' was removed to satisfy the
existing code-word filter. Semantics, test settings and fixed candidate controls are unchanged.
Codex AI reviews are bound to the exact prompt hashes for collection_b4 only; no human
certification is claimed. Comparator, arbiter idle outputs, modulo wrapping and sign handling
remain defined for every binary input.

SERV explicitly fixes shipped defaults WITH_CSR=1, W=1, B=0. Booth fixes SRC_WIDTH=33;
PLIC fixes ID_NUM=7, PRIO_BIT=6. No smaller or easier configuration was selected.

B3 job 25934993.pbs101 is separate and unchanged. B4 now has a batch configuration,
runner, lock and 48-file input bundle (eight tasks, seed 0, unchanged 20-attempt cap).
Bundle SHA-256: `8cba3b6f1044d8d5e98a857cfc20227b250a3481037b0bdf01a052014d5e172b`.
Six batch integration tests pass, including eight scripted runs (24 candidates,
eight language rejections, eight accepted controls) through the real loop/report/adapter
with fake model and checkers. Five provenance/package tests also pass.
No B4 job or live model call has happened. The qualified code is prepared for commit and deployment (D-108).

## Deployment plan

Use a new sibling NSCC checkout, `~/verifiable-stopping-b4`, rather than update the checkout
B3 uses. Updating that directory while B3 is queued would invalidate its expected commit;
updating it while B3 runs could also affect its code checks. Clone the existing launch checkout
locally on NSCC (tracked files only; old raw result directories are not copied), apply the
code-only B4 Git bundle by fast-forward, and unbundle B4 inputs there. All source and package
files arrive in the pinned 48-file tar. The job keeps the same model digest and tool checks.
The clone must refuse an existing destination. No reset, clean or mutation of B3 is needed.
A launch commit/bundle must be made from collection-b3-launch; do not deploy main's evidence.

The eight tasks add inputs for future repair histories, not training rows yet. GBT predictions
do not control collection. New fitting waits for the actual B4 histories; the earlier B1+B2
exploratory models remain unchanged.
The proposed multi-file extension remains unbuilt and was unnecessary for this wave.

Final Mac regression run (2026-10-24): 737 tests, no failures, one skip. The first run exposed a missing explicit human-certification disclaimer in the new review status notes; those notes were corrected and the complete rerun passed.

## D-108: separate-folder deployment

`nscc/prepare_collection_checkout.sh` creates a new checkout from the B3 launch base,
checks the code bundle's exact branch and commit, and fast-forwards only the new checkout.
It refuses an existing destination, a dirty source or a wrong source/tip. It copies no raw
results. Five throwaway-repository tests cover success and refusals. All five pass, and the
11 B4 batch/provenance tests pass alongside them (16 targeted tests in total). The previously
completed full suite remains 737 tests, one skip; it predates the five new deployment tests.

The transfer's `RUN_NSCC.sh` verifies checksums, prepares `~/verifiable-stopping-b4`, unpacks
48 pinned files, and submits `collection-b4-r1`. Both reviewed commit and model digest are
required by the PBS preflight. A saved submission ID prevents a repeated submission through
this script. Submission still requires running the transfer from the user's NSCC login.
