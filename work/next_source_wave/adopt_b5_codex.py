"""Adopt reviewed r5 inputs into stable collection locations; no model calls."""
from pathlib import Path
import json,shutil
ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
TASKS=('j80_scancode_translator','hazard3_onehot_encode','pulp_divsqrt_iteration','c906_ifu_pre_decd','c906_fcnvt_xtoh_sh','jt51_pm','jt12_eg_step')
base=ROOT/'verilog_eval_demo/task_specs'
for t in TASKS:
 s=json.loads((HERE/'specs'/f'{t}.json').read_text())
 s['provenance']['screening_record']='verilog_eval_demo/task_specs/source_audit/r5_offline.json'
 dest=base/f'{t}.json'
 if dest.exists():raise RuntimeError('Refusing existing spec '+str(dest))
 dest.write_text(json.dumps(s,indent=1)+'\n')
for name in ('r5_candidates.json','r5_pinned.json','r5_offline.json','r5_tools_checker_v3.json','model_checks_r5.json'):
 target='r5_model_checks.json' if name=='model_checks_r5.json' else name
 dest=base/'source_audit'/target
 if dest.exists():raise RuntimeError('Refusing existing audit '+str(dest))
 shutil.copyfile(HERE/name,dest)
reviews_path=base/'description_reviews.json';reviews=json.loads(reviews_path.read_text())
for r in json.loads((HERE/'description_reviews_r5.json').read_text())['reviews']:
 r['verdict']='approved';r['approved_for']=['collection_b5']
 r['method']=r['method'].replace('Real-tool package validation PENDING on the Mac','Mac qualification completed by Codex: source check, correct control proof, three wrong controls and scripted gate loop all pass')
 r['limitations']='NOT independent: Claude authored the descriptions and emulations. NOT human certification. Codex performed real-tool qualification; it is not a separate independent prose certification.'
 r['status_note']='AI technical review; NOT independent human certification. Adopted after all seven Mac package validations passed; exact prompt hash unchanged.'
 reviews['reviews'].append(r)
reviews_path.write_text(json.dumps(reviews,indent=2)+'\n')
rules=json.loads((ROOT/'work/gbt_source_groups_2026-10-25.json').read_text())
rules['project_to_family'].update({'jt12':'family:jotego','jt51':'family:jotego','80x86':'family:jamieiles','Hazard3':'family:wren6991'})
(base/'source_families.json').write_text(json.dumps(rules,indent=2)+'\n')
