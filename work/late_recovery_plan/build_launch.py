from pathlib import Path
import json,hashlib,shutil,sys
R=Path(__file__).resolve().parents[2];W=R.parent/'vs-launch-late-recovery-a'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
base=R/'results/gbt/checker-information-b1-b7-2026-11-02-r2';data=json.loads((base/'dataset_snapshot.json').read_text())
tasks=tuple(x['task'] for x in json.loads((Path(__file__).parent/'proposed_tasks.json').read_text()))
pkg=W/'external_sources/task_packages/v5_late_recovery_a';pkg.mkdir(parents=True,exist_ok=False)
roots=[R,R.parent/'vs-launch-b6-retry',R.parent/'vs-launch-b7-wt']
for task in tasks:
 run=next(r for r in data['runs'] if r['task_id']==task);h=run['manifest_sha256']
 matches=[p for root in roots for p in (root/'external_sources/task_packages').glob(f'*/{task}_package.json') if sha(p)==h]
 assert matches,(task,h)
 old=matches[0].parent
 for suffix in ['prompt.txt','ref.sv','test.sv','gate.json','package.json']:shutil.copyfile(old/f'{task}_{suffix}',pkg/f'{task}_{suffix}')
 spec=json.loads((W/'verilog_eval_demo/task_specs'/f'{task}.json').read_text());loc=spec['provenance']['local_file'];sh=spec['provenance']['source_sha256'];source=next(root/loc for root in roots if (root/loc).is_file() and sha(root/loc)==sh);dest=W/loc;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,dest)
 # No supporting files expected for these four tasks.
 assert not spec.get('support_files')
f=W/'verilog_eval_demo/pilot_batch.py';s=f.read_text();needle='CFG = BATCHES["pilot_batch_a"]'
addition='''# Bounded late-recovery probe: stage A only. Stage B needs its own audited setup.
BATCHES["late_recovery_a"] = BatchConfig(
    "late_recovery_a", "v5", "formal_gate/v4", "rtl_language/v1", POLICY["policy_id"],
    "nscc/run_late_recovery_a.pbs", "late-recovery-a-r",
    tasks=('c906_booth_code33', 'uhd_float_to_fixed', 'ot_hamming_enc22', 'cvw_comparator16'),
    seeds=(1,), package_dir=ROOT / "external_sources/task_packages/v5_late_recovery_a",
    checker="formal_equivalence/v3",
    scope="Late-recovery probe stage A: four previously capped external tasks, seed 1 only. Same policy and checker; no learned stopping. Stage B is not automatically submitted. Selected diagnostic sample, not new independent tasks or benchmark evaluation.")
'''
assert s.count(needle)==1;f.write_text(s.replace(needle,addition+needle))
# Clone runner mechanics unchanged; seed is explicit in the new config and loop.
s=(W/'nscc/run_collection_b7.pbs').read_text();s=s.replace('collection_b7','late_recovery_a').replace('collection-b7','late-recovery-a').replace('for SEED in 0; do','for SEED in 1; do')
# Replace inherited comment header, preserving PBS directives and executable body.
pos=s.index('set -euo pipefail');header='\n'.join(s.splitlines()[:8])+'\n\n# Stage A: four previously capped tasks, seed 1. Max 80 candidates.\n# Same model/checker/policy as B7; stage B is never automatically submitted.\n# Full input, code, tool, review and real-tool validation preflight before any model call.\n\n'
s=header+s[pos:];(W/'nscc/run_late_recovery_a.pbs').write_text(s)
# Record renewed technical reuse approval, without rewriting earlier reviews.
p=W/'verilog_eval_demo/task_specs/description_reviews.json';reviews=json.loads(p.read_text())
for task in tasks:
 m=json.loads((pkg/f'{task}_package.json').read_text());ph=m['files'][f'{task}_prompt.txt'];previous=[x for x in reviews['reviews'] if x['task_id']==task and x['prompt_sha256']==ph and x['verdict']=='approved'];assert previous,task
 reviews['reviews'].append({'task_id':task,'package_version':'v5','prompt_sha256':ph,'kind':'ai_technical_review','reviewer':'Codex (AI model)','requested_by':'user','date':'2026-11-02','scope':'Reuse exact previously validated and approved description/package in late-recovery stage A; no prompt edits.','finding':'Manifest hash equals the original collected run; semantics and interface unchanged. Only the new run seed changes.','verdict':'approved','approved_for':['late_recovery_a'],'limitations':'NOT independent human certification; existing task review reused, not a new independent description check.'})
p.write_text(json.dumps(reviews,indent=2)+'\n')
shutil.copyfile(Path(__file__).parent/'PLAN.md',W/'docs/late_recovery_probe.md')
# Check runtime package verification and lock without modifying old batches.
sys.path.insert(0,str(W/'verilog_eval_demo'));import pilot_batch as P
P.use('late_recovery_a');lock=P.make_lock();P.CFG.lock_path.write_text(P._dump(lock));P.CFG.bundle_path.parent.mkdir(parents=True,exist_ok=True);P.CFG.bundle_path.write_bytes(P.bundle_bytes(P.input_files()))
assert len(lock['inputs'])==24
print(P.check_inputs(lock));print(P.check_rebuild(lock,W/'work/late_recovery_a/rebuild'));print(P.check_reviews(lock));print('bundle',lock['bundle']['sha256'])
