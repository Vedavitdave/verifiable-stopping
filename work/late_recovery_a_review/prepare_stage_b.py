from pathlib import Path
import json,shutil,sys
R=Path(__file__).resolve().parents[2];A=R.parent/'vs-launch-late-recovery-a';B=R.parent/'vs-launch-late-recovery-b'
audit=json.loads(Path(__file__).with_name('audit.json').read_text());assert audit['verified'] and audit['stage_b_operational_gate_passed']
lock=json.loads((A/'verilog_eval_demo/task_specs/late_recovery_a.lock.json').read_text())
for rel in lock['inputs']:
 p=B/rel;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(A/rel,p)
p=B/'verilog_eval_demo/pilot_batch.py';s=p.read_text();needle='CFG = BATCHES["pilot_batch_a"]';addition='''# Stage B follows the completed seed-1 operational/diversity audit (no outcome-based selection).
BATCHES["late_recovery_b"] = BatchConfig(
    "late_recovery_b", "v5", "formal_gate/v4", "rtl_language/v1", BATCHES["late_recovery_a"].policy["policy_id"],
    "nscc/run_late_recovery_b.pbs", "late-recovery-b-r",
    tasks=BATCHES["late_recovery_a"].tasks, seeds=(2,), package_dir=BATCHES["late_recovery_a"].package_dir,
    checker="formal_equivalence/v3",
    scope="Late-recovery probe stage B: same four previously capped external tasks, seed 2 only. Stage A operational/diversity audit passed. No task substitution, policy changes or learned stopping; not benchmark evaluation.")
''';assert s.count(needle)==1;p.write_text(s.replace(needle,addition+needle))
p=B/'nscc/run_late_recovery_b.pbs';s=(A/'nscc/run_late_recovery_a.pbs').read_text().replace('late_recovery_a','late_recovery_b').replace('late-recovery-a','late-recovery-b').replace('for SEED in 1; do','for SEED in 2; do').replace('Stage A:','Stage B:').replace('seed 1','seed 2').replace('stage B is never automatically submitted.','no further stage is automatically submitted.');p.write_text(s)
p=B/'verilog_eval_demo/task_specs/description_reviews.json';rev=json.loads(p.read_text())
for task in lock['tasks']:
 record=next(r for r in rev['reviews'] if r['task_id']==task and 'late_recovery_a' in r['approved_for'] and r['verdict']=='approved').copy();record['approved_for']=['late_recovery_b'];record['scope']='Reuse exact unchanged package for predeclared seed-2 stage after seed-1 operational/diversity audit passed.';rev['reviews'].append(record)
p.write_text(json.dumps(rev,indent=2)+'\n')
d=B/'deploy/late_recovery_b';d.mkdir(parents=True)
for name in ('RUN_NSCC.sh.template','UPLOAD_AND_RUN.sh','make_transfer.sh'):
 s=(A/'deploy/late_recovery_a'/name).read_text().replace('late_recovery_a','late_recovery_b').replace('late-recovery-a','late-recovery-b').replace('5beffcc5c4a84274ac3185deae17c40743995118','8d302f772ef2e2ccf76150a59a92c1c96e2f9dce').replace('verifiable-stopping-b7','verifiable-stopping-late-recovery-a').replace('stage A','stage B').replace('Stage A','Stage B').replace('seed 1','seed 2').replace('B7 checkout','stage-A checkout');(d/name).write_text(s)
# Stage A remains available with its original policy and seed.
p=B/'verilog_eval_demo/tests/test_late_recovery_a.py';s=p.read_text().replace("        self.assertNotIn('late_recovery_b', PB.BATCHES)","        self.assertEqual(PB.BATCHES['late_recovery_b'].seeds, (2,))");p.write_text(s)
s=s.replace('late_recovery_a','late_recovery_b').replace('late-recovery-a','late-recovery-b').replace('LateRecoveryTest','LateRecoveryBTest').replace('seed_1','seed_2').replace('seeds, (1,)','seeds, (2,)').replace('for SEED in 1; do','for SEED in 2; do').replace('run_argv(self.tmp / "b", 1)','run_argv(self.tmp / "b", 2)').replace('PB.run_seed(batch, 1','PB.run_seed(batch, 2').replace('[1]))','[2]))').replace("r['base_seed']==1","r['base_seed']==2").replace("x['base_seed']==1","x['base_seed']==2")
# Source of stage B is A; target is B.
s=s.replace("'SOURCE=\"$HOME/verifiable-stopping-b7\"'","'SOURCE=\"$HOME/verifiable-stopping-late-recovery-a\"'")
s=s.replace('"Late-recovery probe stage A"','"Late-recovery probe stage B"')
(B/'verilog_eval_demo/tests/test_late_recovery_b.py').write_text(s)
# Pin the audit summary in the launch documentation, not the raw prior results.
(B/'docs/late_recovery_stage_b.md').write_text('''# Late-recovery stage B — 2 November 2026

Stage A completed on NSCC job 26089406.pbs101 at reviewed commit 8d302f772ef2e2ccf76150a59a92c1c96e2f9dce. All 52 candidates match their raw and normalized hashes, and all 91 generation seed-provenance entries recompute correctly for base seed 1. The 48 adapter rows rebuild identically. No truncations, unknown halts, missing runs, configuration or identity errors occurred. All four tasks have candidate divergence from seed 0, exceeding the predeclared threshold of two. The audit decision did not depend on success outcomes.

Outcomes: uhd_float_to_fixed solved at 5; ot_hamming_enc22 solved at 7; c906_booth_code33 and cvw_comparator16 capped at 20. Total 204,400 tokens. No new late success yet. This is four selected histories, not a population estimate.

Stage B now runs the exact same four tasks at seed 2, using the unchanged stage-A package files, prompts, test vectors, success gate, model digest, temperatures, action ladder, 2048-token output limit and 20-attempt cap. The only new batch configuration is late_recovery_b. Its lock lists the same 24 input paths and hashes as A; its bundle filename differs but the archive bytes are identical. Renewed AI reviews bind the same prompt hashes. Stage A config, lock, script and reviews remain valid.

Deployment creates a fresh verifiable-stopping-late-recovery-b checkout from the completed stage-A checkout and transfers code using a one-commit Git bundle. It does not update any earlier checkout or copy its results. Real NSCC preflight rechecks all four packages before any model call. Duplicate submission claims are refused. No further stage is submitted automatically.

Four new runs, at most 80 candidates. Historical seed-0 token projection is 340,705; stage A used 204,400. Neither is a guaranteed bound. Keep every run and label, including duplicates and unknowns. Inspect late successes at attempts 9–20 and seeds/candidate diversity before pooling. Extra runs add repair histories, not distinct tasks. No VerilogEval examples enter training.

After downloading, verify the records and rebuild their dataset separately. Do not overwrite earlier labels or fitted models; pool across repeat runs only with task-balanced weighting and source-family separation.
''')
sys.path.insert(0,str(B/'verilog_eval_demo'));import pilot_batch as P
P.use('late_recovery_b');new=P.make_lock();assert new['inputs']==lock['inputs'] and new['bundle']['sha256']==lock['bundle']['sha256'];P.CFG.lock_path.write_text(P._dump(new));P.CFG.bundle_path.parent.mkdir(parents=True,exist_ok=True);P.CFG.bundle_path.write_bytes(P.bundle_bytes(P.input_files()))
print(P.check_inputs(new));print(P.check_rebuild(new,B/'work/late_recovery_b/rebuild'));print(P.check_reviews(new))
