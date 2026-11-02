"""Write the experiment plan BEFORE any fitting. Refuses to overwrite."""
from pathlib import Path
import json,hashlib,sys
R=Path(__file__).resolve().parents[2]
import os
OUT=Path(os.environ.get('VS_REFIT_OUT',R/'results/gbt/late-recovery-refit-2026-11-02-r1'))
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
sys.path.insert(0,str(R/'verilog_eval_demo'));import gbt_stopping as G
import importlib.util
spec=importlib.util.spec_from_file_location('tic',R/'work/text_input_comparison/run.py');T=importlib.util.module_from_spec(spec);spec.loader.exec_module(T)
VARIANTS=('history','history_text','history_sim_formal','history_sim_formal_text')
plan={
 'question':'With 111 extra verified late-recovery states (same 35 tasks, seeds 1-2), do the four fixed GBT variants predict better on held-out source families, and does the replayed stopping on the existing VerilogEval development histories change (especially Prob079)?',
 'data':{'pooled_dataset':'work/late_recovery_b_review/pooled_dataset_unfitted.json','sha256':sha(R/'work/late_recovery_b_review/pooled_dataset_unfitted.json'),'labelled':545,'positive':70,'negative':475,'censored_excluded':15,
         'verification':'Rebuild with stopping_dataset.build from the original 9 run roots and require exact equality; hash every source file against existing inventories before and after; old 434 rows must equal the earlier snapshot (features, labels).',
         'no_verilogeval_in_training':True},
 'variants':{v:list(T.ARMS[v]) for v in VARIANTS},'parameters':G.PARAMS,
 'text_inputs':'Frozen extractor work/text_input_comparison/frozen_text_inputs.py via run.py (sha a82c6f28...), keyed by (run_id, state_index); prefix and outcome-flip checks on every state; old rows must reproduce stored text values.',
 'missing_values':'Unchanged: SimpleImputer(constant 0, add_indicator=True, keep_empty_features=True); None -> NaN.',
 'groups':'Leave-one-related-source-group-out using checker-information-b1-b7-2026-11-02-r2/grouping.json (all seeds of a task and all tasks of a family in one group).',
 'weights':'Each row starts at 1/(labelled states of its task across ALL seeds). Within each variant, rows of the same task with identical values in that variant\'s own input columns form a duplicate group and share one row\'s weight equally; conflicting labels are kept (not deleted). Then each task is normalised to total weight 1 within the scope.',
 'scopes':['all_decisions','checked_only','without_qadd','without_near_duplicate'],
 'metrics':'Task-weighted Brier on held-out groups; per-group Brier; fit time. Primary population for attributing change: the original 434 rows with their original weights, old saved held-out predictions vs new held-out predictions. Expanded population (545 rows) reported separately; old-procedure fold models are refit only to score the new rows held-out, and must reproduce the saved old predictions exactly.',
 'final_models':'One per variant on all 545 labelled rows (all_decisions scope); contract text_input_comparison/v1; reload must reproduce predictions.',
 'replay':'New history and history_text models vs old ones on the same four fixed-20 development runs with work/benchmark_bridge_text/text_adapter.py (unchanged), frozen 14-point grid from development-threshold-tradeoff-2026-10-28-r1. No cutoff selected.',
 'not_done':'No feature, extractor, hyperparameter or grid change; no cutoff selection; no VerilogEval data in training; formal inputs unavailable in default replay; training success = simulation AND formal, replay success = VerilogEval testbench.'}
OUT.mkdir(parents=True,exist_ok=False)
(OUT/'plan.json').write_text(json.dumps(plan,indent=2)+'\n');print('plan frozen',sha(OUT/'plan.json'))
