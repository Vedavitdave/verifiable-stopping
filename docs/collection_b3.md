# Collection B3 launch

Four new tasks, one run per task at seed 0: nyuzi_reciprocal_rom, secworks_sha256_k,
zipcpu_iscachable and caliptra_axi_addr. Same fixed repair policy and checking contract as b1/b2;
20-candidate cap. The GBT does not decide when these collection runs stop.

All four corrected packages passed Mac validation, including correct and wrong controls.
Use only `external_sources/task_packages/v5_collection_b3_r2`; the initial SHA-256 package is
preserved as failed evidence. Prompt bytes and reviews are unchanged.

`pilot_batch.py --batch collection_b3 lock` and `bundle` freeze 24 files. Bundle SHA-256:
`1786e4bc7c38d341ac233340c932951ac4f49b34e94aad7e14f0036eb9dc6c94`.
The new `nscc/run_collection_b3.pbs` reuses b2's executable shell logic with batch names changed.
Before model calls it checks the pinned commit/model, versions, inputs/rebuilds, reviews,
language probe and real-tool package validations on NSCC. A reused batch ID is refused.

Deploy a code-only commit onto `collection-b2-launch` as `collection-b3-launch`, excluding
all results and local GBT work. Transfer a Git bundle plus inputs and A1/A2/b1/b2 inventories.
The update helper must preserve all four old batches and fast-forward from B2's launch commit
`c91a9286f2b1d6eb9c8bbe481415b9450183327f`. Unbundle using `--batch collection_b3`.
Submit with BATCH_ID=collection-b3-r1, EXPECTED_COMMIT set to the new launch commit, and
EXPECT_MODEL_DIGEST=dae161e27b0e90dd1856c8bb3209201fd6736d8eb66298e75ed87571486f4364.

Expected work: four runs, at most 80 candidates. Runtime depends on generated outputs;
request the same two-hour walltime as b2. No B3 results exist until the live job finishes.
Mac validation reports remain local under results/task_packages and are not part of launch code.
