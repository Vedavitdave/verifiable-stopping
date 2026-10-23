> Update: all four corrected packages passed Mac validation. Launch setup is in [collection_b3.md](collection_b3.md); use `v5_collection_b3_r2`. The preparation-time pending notes below are historical.

# collection_b3 — plan and preparation (D-105)

**Status:** 4 tasks specified, packaged into `external_sources/task_packages/v5_collection_b3`, and tested offline.
**Not done (by instruction):** model calls, jobs, installs, fitting, commits, pushes. No b3 runner, lock or bundle yet.
**Mac validation (real Icarus + Yosys) is still PENDING** — until it passes, none of the four is ready.
The repair policy is unchanged: the first GBT fits (b1, 29 labelled states, training only) are too immature to act on.

## 1. Why a b3

Pooled b1 + b2 has 112 labelled states, but they come from few runs and few projects, and only one project has both
labels. The fit-readiness rules (`fit_readiness.py`) count *projects and runs*, not states. So the useful next step is
more runs from **new projects** with **different kinds of function** — not more tasks from cvw or opentitan, which are at
the cap of 4.

## 2. Source audit r3 (declared 2026-10-23, before screening)

10 candidates in `verilog_eval_demo/task_specs/source_audit/r3_candidates.json`; offline result `r3_offline.json`:
6 eligible pending tools, 4 excluded.

| ID | Project | Result | Reason |
|---|---|---|---|
| NYUZI-RECIP | NyuziProcessor | **selected** | 6-bit reciprocal-estimate table |
| SECWORKS-SHA256K | secworks (sha256) | **selected** | 64 round constants; new project |
| CAL-AXIADDR | caliptra-rtl | **selected** | AXI next-address arithmetic; new project; a different kind of function |
| CAL-ECCADD8 | caliptra-rtl | eligible, not selected | likely trivial (an instant solve gives no decision states) |
| CAL-ECCMUL | caliptra-rtl | eligible, not selected | 32-bit multiplier: known formal-checker cost risk |
| SECWORKS-SHA512K | secworks | eligible, not selected | same author and family as SHA256K; kept as a reserve |
| CAL-SHA256K | caliptra-rtl | excluded | vendored duplicate of SECWORKS-SHA256K |
| SECWORKS-AESSBOX | secworks | excluded | R6 size: 266 logic lines |
| VE-LFSR | verilog-ethernet | excluded | R6 size: 194 logic lines |
| PROJF-SINE | projf-explore | excluded | needs a submodule and a ROM file; no per-file licence |

Plus one task from audit r1: **ZIP-ISCACHE** (zipcpu), parameter-configured. It was dropped from b2 only because its
source leaves `` `default_nettype none `` in force (see §4).

Audit-code change: the licence detector now also recognises BSD licence text (`Redistribution and use in source and
binary forms`). r1 and r2 offline results are unchanged (tested).

## 3. The four tasks

| Task | Project | Function | Inputs | Parameters | Notes |
|---|---|---|---|---|---|
| nyuzi_reciprocal_rom | NyuziProcessor | lookup table (6 → 6 bits) | 6 | none | exhaustive tests |
| secworks_sha256_k | secworks | constant table (6 → 32 bits) | 6 | none | exhaustive tests |
| zipcpu_iscachable | zipcpu | address-range predicate | 32 | **declared** regions | nettype rule applies |
| caliptra_axi_addr | caliptra-rtl | burst next-address arithmetic | 45 | AW=32, DW=32 (shipped) | reference uses `$clog2` on parameters only |

**Project counts after b3 (cap 4, b1+b2+b3):** NyuziProcessor 2, secworks 1, zipcpu 1, caliptra-rtl 1. New projects: 3.

**zipcpu_iscachable configuration (frozen 2026-10-23, before any model run):** FLASH 01000000/FF000000 (16 MiB),
BKRAM 10000000/FFF00000 (1 MiB), SDRAM 40000000/C0000000 (1 GiB). The shipped default enables one region whose mask
is a single bit, so the output just copies `i_addr[28]` (r1: degenerate). Values are sized Verilog literals.

**Descriptions.** Each was checked the D-102 way: a Python model written from the text alone agrees with a Python
emulation of the source on every input (6-bit tasks) or on 100,000 seeded random inputs plus targeted cases (wide tasks),
and on all v5 test vectors: 0 disagreements. The two tables were parsed from the pinned sources and parsed back out of the
text. Scope checks are recorded in each spec. Four AI reviews were appended to `description_reviews.json`, approved for
collection_b3 only, recorded as NOT independent and NOT human certification.

**Validation candidates (fixed before any tool run):** P1 correct plus three wrong per task, all within `rtl_language/v1`.

| Task | W1 | W2 | W3 | v5 vectors that expose W1/W2/W3 |
|---|---|---|---|---|
| nyuzi_reciprocal_rom | table shifted by one | 2 entries swapped | formula instead of table | 53 / 2 / 64 of 64 |
| secworks_sha256_k | one bit of one constant | 2 constants swapped | index off by one | 1 / 2 / 64 of 64 |
| zipcpu_iscachable | upper end excluded | region too large | region missing | 1 / 2 / 126 of 606 |
| caliptra_axi_addr | unclipped increment | burst 11 not wrapped | fixed burst steps | 219 / 143 / 245 of 760 |

## 4. Packager change: `nettype_restore/v1`

Some sources end with `` `default_nettype none `` still in force. The package's wrapper `RefModule` then must declare
its ports as `wire`, and the package must restore `` `default_nettype wire `` afterwards so nothing compiled later is
affected. The rule is **gated**: it applies only when the last nettype directive in code (not comments or strings) is
`none`; `` `resetall `` counts as a restore. It applies to **secworks_sha256_k and zipcpu_iscachable** (both sources
leave `none` in force). Every earlier package rebuilds byte-identically (tested). The manifest records
`wrapper_rule` only where the rule applied.

## 5. Evaluation benchmarks stay out

All four sources are GitHub projects pinned by commit. None is from VerilogEval, CVDP or ResBench (tested).

## 6. Honest expectations (hypotheses, not findings)

- **Tables may solve instantly.** SHA-256 constants are widely published, so the model may write them correctly at
  candidate 1. An instant solve gives a run but no labelled decision states. The reciprocal table is less familiar.
- **axi_addr is the most likely to produce long histories** (several interacting rules).
- **b3 alone cannot meet the fit-readiness thresholds.** It adds at most 4 runs and 3 projects. The thresholds need
  ≥ 10 runs and ≥ 4 projects *per label*, and ≥ 3 held-out projects with both labels.

## 7. Remaining blockers for more new projects

- **Package/include dependencies:** common_cells, ibex, cva6 and biriscv need SystemVerilog packages or include files.
  Supporting them is new tooling; not proposed unless you ask.
- **Licence rule R1 (per-file licence):** excludes ice-chips and projf-explore files.
- **Size rule R6 (10–150 logic lines):** excludes the AES S-box and the Ethernet LFSR.
- **Project cap 4:** cvw and opentitan are full.
- **Function risks:** wide multipliers (checker cost) and one-line adders (trivial).

## 8. Mac commands for Codex (no model calls)

```bash
python3 verilog_eval_demo/source_audit.py tools --audit r3 --checker formal_equivalence/v3
for t in nyuzi_reciprocal_rom secworks_sha256_k zipcpu_iscachable caliptra_axi_addr; do
  python3 verilog_eval_demo/task_packager.py validate verilog_eval_demo/task_specs/$t.json \
    --out external_sources/task_packages/v5_collection_b3 --package-version v5 \
    --report results/task_packages/${t}_v5_b3_validation_r1.json | tail -4
done
python3 -m unittest -v verilog_eval_demo.tests.test_collection_b3_specs   # includes real-tool validation of all 4
python3 -m unittest discover -s verilog_eval_demo/tests -t . 2>&1 | tail -4
```

**Report back:** `all_checks_passed` per task, each candidate's formal result, the r3 tools summary, and any skip.
Any failure drops or fixes that task in a new package directory; `v5_collection_b3` is never overwritten.

## 9. After validation (not built; each needs your go-ahead)

A `collection_b3` batch in `pilot_batch.py` with b1's exact contract, then its lock, bundle and runner, as for b2.
