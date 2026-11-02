import fs from 'node:fs/promises';
import {existsSync} from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {PresentationFile,FileBlob} from '@oai/artifact-tool';
const U='/Users/vedavitdaveicloud.com/Documents/URECA';
const ROOT=U+'/verifiable-stopping';
const workspaceDir=U+'/updates/2026-11-02';
const build=workspaceDir+'/private';
const SKILL_DIR='/Users/vedavitdaveicloud.com/.codex/plugins/cache/openai-primary-runtime/presentations/26.1026.10807/skills/presentations';
const PY='/Users/vedavitdaveicloud.com/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3';
const source=U+'/updates/2026-10-29/send/URECA_progress_YanRui_2026-10-29.pptx';
const read=async p=>JSON.parse(await fs.readFile(p,'utf8'));
const fit=await read(ROOT+'/results/gbt/late-recovery-refit-mac-2026-11-02-r1/summary.json');
const replay=await read(ROOT+'/results/gbt/late-recovery-dev-replay-mac-2026-11-02-r1/replay.json');
const cost=await read(ROOT+'/results/gbt/late-recovery-dev-replay-mac-2026-11-02-r1/cost_native_mac.json');
const probe=await read(ROOT+'/work/late_recovery_b_review/combined_audit.json');
const oldTrade=await read(ROOT+'/results/gbt/development-threshold-tradeoff-2026-10-28-r1/tradeoff.json');
const p=await PresentationFile.importPptx(await FileBlob.load(source));
const s=[...p.slides.items];
const app=[];
for(let i=0;i<3;i++){const q=s[6].duplicate();q.moveTo(p.slides.items.length-1);app.push(q);}
const navy='#123047',teal='#166B70',muted='#40596B',bg='#F5F8FA',light='#EAF1F5';
function edit(slide,id,text,opts={}){
 const sh=slide.shapes.items.find(x=>x.id===String(id));if(!sh)throw Error('missing '+id);
 sh.text=text;
 if(opts.position)sh.position={...sh.position,...opts.position};
 sh.text.style={typeface:'Aptos',fontSize:opts.size??27,color:opts.color??navy,bold:opts.bold??false,wrap:true,verticalAlignment:'top',...opts.style};
 return sh;
}
function title(slide,text){return edit(slide,2,text,{size:44,bold:true});}
function table(slide,values,pos,widths){
 const t=slide.tables.add({rows:values.length,columns:values[0].length,left:pos.left,top:pos.top,width:pos.width,height:pos.height,columnWidths:widths,values});
 t.borders.assign({fill:'#D8E3EA',width:0.7,style:'solid'});
 for(let r=0;r<values.length;r++)for(let c=0;c<values[0].length;c++){
  const cell=t.getCell(r,c);cell.fill=r===0?navy:(r%2===0?light:'#FFFFFF');
  cell.text.style={typeface:'Aptos',fontSize:24,color:r===0?'#FFFFFF':navy,bold:r===0,verticalAlignment:'middle'};
 }
 return t;
}
function setTable(t,values){for(let r=0;r<values.length;r++)for(let c=0;c<values[r].length;c++)t.cells.set(r,c,String(values[r][c]));}
function notes(slide,body,sources){const resolved=sources.map(x=>{if(x.startsWith('User-supplied'))return x;const candidates=[ROOT+'/'+x,U+'/vs-live-gbt-review/'+x,U+'/vs-launch-b6-retry/'+x];const found=candidates.find(existsSync);if(!found)throw Error('Missing source '+x);return found;});slide.speakerNotes.text=body+'\n\nEvidence and provenance:\n'+resolved.join('\n');}
// 1. Preserve the original cover composition.
edit(s[0],2,'Verifier-calibrated stopping\nfor LLM repair agents',{size:62,bold:true});
edit(s[0],3,'Progress update for Prof Anupam and Yan Rui\nVedavit Dave · NTU URECA · 2 November 2026',{size:27,color:muted});
edit(s[0],4,'GBTs retrained on 545 decision examples.\nLive-controller test submitted. Results pending.',{size:24,color:teal});
notes(s[0],'Opening: We now have an end-to-end collection, fitting and replay pipeline. The next step is checking the actual controller on NSCC. The central finding is mixed: prediction improves modestly, while the stopping tradeoff changes little. This deck separates development replay, scripted checks and real live results. The live smoke result is not available in this update.',[
 'results/gbt/late-recovery-refit-mac-2026-11-02-r1/README_MAC_REVIEW.md',
 'docs/live_gbt_native_review.md','User-supplied NSCC status: job 26090534.pbs101 queued; scheduler comment says starting would exceed queue ngpus limit. Latest status supplied before deck preparation.']);
// 2. Training and evaluation distinctions are explicit.
title(s[1],'The repair and stopping pipeline');
edit(s[1],3,'Goal: save repair tokens while retaining solutions the full budget finds.',{size:30,bold:true,color:teal});
const steps=[
 '1   A fixed LLM generates Verilog from a description and interface.',
 '2   Check the candidate and reflect on a failed attempt.',
 '3   The GBT estimates whether continuing will succeed within the budget.',
 '4   Stop below a fixed cutoff, or continue the existing repair ladder.'
];steps.forEach((x,i)=>edit(s[1],i+4,x,{size:28}));
edit(s[1],8,'Training: Icarus tests AND Yosys equivalence.\nDefault VerilogEval evaluation: its supplied Icarus testbench.',{size:24,color:muted,position:{top:596,height:79}});
notes(s[1],'A GBT is a gradient-boosted decision-tree model. It uses numeric summaries of what is known after a failed attempt. A positive training label means that the recorded continuation succeeds before the remaining 20-attempt budget ends. The label is about the particular run, not permanent task solvability. Reflection has already been generated and paid for when stopping is decided. Passing candidates and the hard cap take priority. The controller changes stopping only, not the action policy or generating LLM. External tasks start from descriptions, not injected bugs. Deliberately wrong candidates are checker-validation controls only.',['work/late_recovery_plan/PLAN.md','verilog_eval_demo/stopping_dataset.py','work/retention_target_95_2026_11_02/candidate.json']);
// 3. Reuse the original seven-row collection table.
title(s[2],'Collection B1–B7 plus repeat runs');
const collection=[['Batch','Runs','Solved','Cap','Unresolved','Labelled states'],['B1–B5',34,18,15,1,328],['B6',7,3,4,0,82],['B7',2,1,1,0,24],['Repeat seed 1',4,2,2,0,48],['Repeat seed 2',4,1,3,0,63],['Total',51,25,25,1,545]];
setTable(s[2].tables.items[0],collection);
edit(s[2],4,'43 unique problems. 35 problems supply 545 labelled decisions.',{size:26,bold:true,color:teal});
edit(s[2],5,'Extra seeds add histories, not new problems. 15 states remain censored.\nStates within a repair history are correlated.',{size:23,color:muted});
notes(s[2],'We collected 43 unique external problems across B1–B7, plus eight additional runs of four existing problems. There are 51 runs, 25 successes, 25 caps, one unresolved. Seven immediate successes provide no failed-attempt stopping examples; the unresolved history provides censored states. Thus 43 histories of 35 tasks supply 545 labelled states: 70 positive and 475 negative. The unresolved 15 states are not failures. B6 used the seven-task retry after a proof-budget failure in preflight of the original eight-task batch; the failed preflight generated no training histories. Each task has total weight one across all its seeds.',['results/gbt/checker-information-b1-b7-2026-11-02-r2/summary.json','work/late_recovery_b_review/combined_audit.json','work/late_recovery_b_review/pooled_dataset_unfitted.json']);
// 4. Compare on identical scoring examples.
title(s[3],'Comparing the GBT inputs');
edit(s[3],3,'Same 434 scoring examples and weights. Lower Brier error is better.',{size:27,color:teal});
const arms=['history','history_text','history_sim_formal','history_sim_formal_text'];
const armNames=['History (15 inputs)','History + text (23)','History + checks (22)','History + checks + text (30)'];
const comp=[['Predictor','Before extra runs','After extra runs'],...arms.map((a,i)=>{const x=fit.same_population_comparison_original_434.all_decisions[a];return [armNames[i],x.old_brier.toFixed(4),x.new_brier.toFixed(4)];})];
setTable(s[3].tables.items[0],comp);
edit(s[3],5,'Text reduces prediction error here. Stopping needs a separate test.',{size:27,bold:true,color:navy});
edit(s[3],6,'Checks = simulation and formal information. Each source family is held out.\nThe new fit uses 545 states; the previous fit used 434.',{size:23,color:muted});
notes(s[3],'Brier error is the mean squared error of a probability forecast: zero would be perfect. These before/after values use the original 434 held-out examples with their original scoring weights, not two different populations. The old model was trained on B1–B7 and the new model adds the 111 seed-1/seed-2 states. Testing leaves one of 16 related-source groups out at a time. Hyperparameters are fixed: 100 trees, learning rate 0.05, depth 2, minimum leaf 10, random state 0. Duplicate groups are computed from each variant’s own inputs. Three groups have identical inputs and conflicting future outcomes; both outcomes remain and copies share weight. Text improves 12 groups and worsens four; history improves 10 and worsens six. These small exploratory differences are not evidence of safer stopping. Formal inputs are not supplied to default VerilogEval.',['results/gbt/late-recovery-refit-mac-2026-11-02-r1/summary.json','results/gbt/late-recovery-refit-mac-2026-11-02-r1/MAC_CHECKS.json']);
// 5. Retention is visible beside every editable bar.
title(s[4],'Development stopping tradeoff');
edit(s[4],6,'Rule N: non-improving attempts. Text: history + text. Savings versus full budget.',{size:21,color:muted});
const at=(arm,t)=>replay.gbt[arm].find(x=>x.cutoff===t);
const sat8=oldTrade.simple_rules.find(x=>x.policy==='saturation(8)');
const chartSourceValues=[replay['saturation(5)'].tokens_saved_percent,sat8.tokens_saved_percent,at('new_history',.2).tokens_saved_percent,at('new_history_text',.2).tokens_saved_percent,at('new_history_text',.01).tokens_saved_percent];
// Display one decimal, with exact source values retained in notes/evidence.
const chartValues=chartSourceValues.map(x=>Number(x.toFixed(1)));
const categories=['Rule N=5\n71/80 kept','Rule N=8\n76/80 kept','History 0.2\n76/80 kept','Text 0.2\n76/80 kept','Text 0.01\n80/80 kept'];
const ch=s[4].charts.items[0];ch.categories=categories;const series=ch.series.getItemAt(0);series.categories=categories;series.values=chartValues;series.name='Tokens saved (%)';

ch.dataLabels={showValue:true,position:'outEnd',numberFormatCode:'0.0"%"',textStyle:{typeface:'Aptos',fontSize:24,bold:true,color:navy}};
ch.yAxis={minimumScale:0,maximumScale:100,majorUnit:25,numberFormatCode:'0"%"'};
edit(s[4],4,'History at 0.2 saves 57.9% and retains 76/80 recorded successes.',{size:26,bold:true,color:teal,position:{top:579,height:57}});
edit(s[4],5,'The 95% retention target and cutoff are development-selected, not a guarantee.\nFour repeats of 30 tasks: the 80 successes come from 20 solved tasks.',{size:22,color:muted,position:{top:642,height:59}});
notes(s[4],'The same full-budget reference uses 3,238,237 tokens and finds 80 successful problem-runs. The latest history-only and history-plus-text models have identical aggregate tokens and retained successes at cutoff 0.2: 1,364,751 tokens, 57.855% saved, 76/80 retained. History only is the provisional candidate because it uses fewer inputs. Saturation(5) saves 56.839% and retains 71/80; saturation(8) saves 31.181% and retains 76/80. At cutoff 0.01 the latest text model saves 6.535% and retains 80/80, but the older B1–B5 history model had a stronger conservative point: 23.571% saving at zero observed losses on these same development histories. More training did not consistently improve the tradeoff. All cutoffs came from the earlier 14-point grid; selecting 0.2 for the provisional 95% target is explicitly development tuning. No independent test validates this retention level. All four losses at 0.2 are repeats of Prob079.',['results/gbt/late-recovery-dev-replay-mac-2026-11-02-r1/replay.json','results/gbt/development-threshold-tradeoff-2026-10-28-r1/tradeoff.json','work/retention_target_95_2026_11_02/comparison.json']);
// 6. Cost measurements remain scoped to a warm local process.
title(s[5],'GBT prediction and preparation cost');
edit(s[5],3,'Native Mac timing across 2,913 decision evaluations per measurement',{size:27,color:teal});
const C=cost.per_failed_decision_ms;
const costRows=[['Measurement','Median','95th percentile'],['History input preparation',C.history_inputs.median_ms.toFixed(2)+' ms',C.history_inputs.p95_ms.toFixed(2)+' ms'],['History GBT prediction',C.predict_new_history.median_ms.toFixed(2)+' ms',C.predict_new_history.p95_ms.toFixed(2)+' ms'],['Text extraction, if used',C.text_extraction.median_ms.toFixed(2)+' ms',C.text_extraction.p95_ms.toFixed(2)+' ms']];
setTable(s[5].tables.items[0],costRows);
edit(s[5],5,'Input preparation costs more than the GBT prediction itself.',{size:28,bold:true});
edit(s[5],6,'Final fits took 47–69 ms. Timings exclude startup, disk reads and LLM calls.\nLive NSCC controller overhead remains unmeasured.',{size:23,color:muted});
notes(s[5],'Timings use the native Mac and the new 545-state models. Each measured component has 2,913 samples: three warm passes across 971 failed development decisions. Records and candidate code are already in memory. History preparation includes code-similarity work. The component medians are not an end-to-end sum. History prediction is 0.5737 ms median, 0.5858 ms p95. History preparation is 2.1148 ms median, 19.0889 ms p95. Text extraction is 0.4442 ms median, 1.2408 ms p95. The four final fits take 47.3, 61.7, 58.9 and 69.3 ms in one already-running native process. These measurements exclude imports, startup, disk reads, hashing and LLM reflection generation. They are not live NSCC cost and are not compared with a neural model because none has been trained.',['results/gbt/late-recovery-dev-replay-mac-2026-11-02-r1/cost_native_mac.json','results/gbt/late-recovery-refit-mac-2026-11-02-r1/fit_costs.json']);
// 7. Reuse the reference text elements around a new native evidence table.
title(s[6],'Late-recovery probe: no success after attempt 8');
edit(s[6],3,'Eight new runs on four previously capped tasks',{size:29,bold:true,color:teal,position:{top:143,height:48}});
table(s[6],[['Task','Seed 0','Seed 1','Seed 2'],['Booth selector','Cap 20','Cap 20','Cap 20'],['Float conversion','Cap 20','Solved at 5','Cap 20'],['Hamming encoder','Cap 20','Solved at 7','Solved at 7'],['16-bit comparator','Cap 20','Cap 20','Cap 20']],{left:72,top:218,width:1136,height:254},[470,222,222,222]);
edit(s[6],4,'3/8 new runs succeeded, all by attempt 7.',{size:27,bold:true,color:teal,position:{top:505,height:48}});
edit(s[6],5,'Training successes still end by attempt 8.',{size:26,bold:false,color:navy,position:{top:562,height:40}});
edit(s[6],6,'Prob079 succeeds at 18–19. The GBT still abandons it early.',{size:25,position:{top:608,height:43}});
edit(s[6],7,'Five probe runs reached attempt 9. This small sample does not establish safety.',{size:21,color:muted,position:{top:661,height:37}});
notes(s[6],'This was a bounded diagnostic probe, not a new random sample. The same four tasks originally capped at 20 in seed 0 were rerun at seeds 1 and 2, keeping packages, model, checker and repair policy fixed. All four tasks produced different candidate histories across seeds. Three of eight new runs solved at attempts 5, 7 and 7; five reached attempt 9 and none then solved. The probe cost 453,152 tokens and 795.5 seconds of model time across both stages, with zero unknown halts or truncated calls. It adds 111 labelled states: 16 positive and 95 negative. It does not add late-positive states or new task/source-family diversity. The pooled fitting set has 275 negative decision states after attempt 8 (220 previously plus 55 new), correlated within histories. Prob079 is a combinational next-state/output problem in VerilogEval, not a clocked sequential design; it succeeds at 18/18/19/18 in the four development repeats. At cutoff 0.1, new history stops at 8/9/8/9. At cutoffs >=0.03 both new models lose all four repeats. Missing late examples are a supported explanation, not proof of a sole cause. Four full Prob079 sequences are distinct, though heavily overlapping; do not call them two independent runs.',['work/late_recovery_b_review/combined_audit.json','work/late_recovery_b_review/seed_comparison.json','work/late_recovery_plan/verified_counts.json','results/gbt/late-recovery-dev-replay-mac-2026-11-02-r1/prob079.json']);
// 8. Live status is current only to the last user-supplied scheduler report.
title(s[7],'Live controller: smoke-test results pending');
setTable(s[7].tables.items[0],[['Check','Status'],['Native controller and harness tests','99 passed'],['Controller, model and adapter files','Tracked and pinned'],['Separate NSCC Python runtime','Verified'],['Comparison arms','Reference and GBT'],['Declared development tasks','4 tasks, seed 0'],['NSCC job 26090534.pbs101','Results pending']]);
edit(s[7],4,'Last reported state: queued at the NSCC GPU allocation limit.',{size:27,bold:true,color:teal});
edit(s[7],5,'This run checks live/offline agreement on the same trajectory.\nIt cannot validate benchmark performance or the stopping cutoff.',{size:24,color:muted});
notes(s[7],'The optional --termination gbt path is implemented and native tests pass. A verifier pass and the hard cap precede GBT scoring; reflection tokens are already charged. The job compares a fixed-20 reference and the live history-only controller at cutoff 0.2 on Prob005_notgate, Prob131_mt2015_q4, Prob079_fsm3onehot and Prob147_circuit10. The exact controller artifact, adapter, reviewed code and generator digest are pinned. The NSCC runtime uses Python 3.13.18 and the seven matching GBT packages in a new environment, leaving vlsi unchanged. Smoke checking rejects missing tasks, duplicate decisions, inconsistent logs and model/hash drift. No live result is available here: the latest supplied qstat says Q and would exceed queue ngpus limit. That is a scheduling limit, not a model failure. Report exact live decisions, model cost, tokens and paired outcomes after completion. The smoke test is one seed and four previously exposed tasks, not the three-seed prospective comparison. Source code and research evidence are pushed to GitHub on dedicated branches; main remains separate.',['docs/live_gbt_native_review.md','work/live_gbt_controller/SMOKE_PLAN.md','User-supplied scheduler output for job 26090534.pbs101, 2 November 2026: job_state Q, queue gdev, ngpus queue-limit comment.']);
// 9. Main deck closes with concrete research decisions.
title(s[8],'Next experiment and decisions');
edit(s[8],3,'Success-retention target',{size:30,bold:true,color:teal});
edit(s[8],4,'Is retaining at least 95% acceptable, or should we prioritise zero losses?\nThe current 95% target is provisional and development-selected.',{size:27});
edit(s[8],5,'Prospective comparison after the smoke test',{size:30,bold:true,color:teal});
edit(s[8],6,'Same tasks and three matched seeds: full budget, saturation(5),\nsaturation(8), and the frozen GBT. Report cost and paired losses.',{size:27});
edit(s[8],7,'Evidence beyond exposed VerilogEval',{size:30,bold:true,color:teal});
edit(s[8],8,'All 156 tasks have earlier run folders. Audit a separate evaluation source\nfor unseen-task claims, and agree whether the success targets should match.',{size:26});
notes(s[8],'Discussion for Prof Anupam and Yan Rui: first confirm the acceptable success-retention versus token-saving tradeoff. The 95% target was proposed in our development discussion, not established as a research-team requirement. Second, decide whether to align the training success target to benchmark testbench success or retain formal-gated training and quantify the transfer limitation. Third, agree a source for genuinely unexposed evaluation tasks. D-43 requires three matched base seeds per arm for a reported method comparison; the old four development repeats all used seed 0. Freeze the task list, model, cutoff and cost accounting before seeing prospective results. A new VerilogEval run is a prospective comparison after prior benchmark exposure, not an unseen-task validation. Keep RNN/LSTM/Transformer work as future architecture research, rather than assume a neural layer resolves the missing late-positive data.',['work/retention_target_95_2026_11_02/README.md','docs/decision_log.md','work/retention_target_95_2026_11_02/exposure_audit.json']);
// Appendix slides duplicate the source's plain two-section layout.
const appendixBodies=[
 ['Appendix: what the text inputs measure','Compiler feedback (5 inputs)','Three error-type flags and two repetition flags.\nThey summarise the current message and earlier compiler failures.','Repair explanations (3 inputs)','Similarity to earlier explanations, repeated diagnosis category,\nand whether the explanation names the compiler’s signal.','No genuine clarification request appeared in the inspected sample.\nThe constrained reflection format limits what we can observe.'],
 ['Appendix: scope and evaluation limits','Training target and task mix','Training uses combinational RTL, simulation and formal equivalence.\nVerilogEval uses its supplied testbench and includes sequential tasks.','Benchmark exposure','All 156 VerilogEval tasks have older run folders.\nThe four replay repeats use the same 30 development tasks and seed 0.','Family-held-out training checks do not create an untouched benchmark.\nThe provisional 95% retention target is not an independently validated guarantee.'],
 ['Appendix: sourcing and remaining data gaps','Source audits','OpenRTLSet supplied two Ettus-derived leads used in collection.\nDeepCircuitX archive access remained blocked during sourcing.','Diminishing returns under the current rules','Latest TinyTapeout wave: 26 repositories, 85 files, no accepted tasks.\nLicensing, state, dependencies and duplication limit eligibility.','More seeds add histories, not new tasks or author families.\nCurrent fits cover 35 labelled tasks. No neural model has been trained.']
];
for(let i=0;i<3;i++){
 const a=app[i],v=appendixBodies[i];title(a,v[0]);
 edit(a,3,v[1],{size:30,bold:true,color:teal});edit(a,4,v[2],{size:27});edit(a,5,v[3],{size:30,bold:true,color:teal});edit(a,6,v[4],{size:27});edit(a,7,v[5],{size:23,color:muted});
}
notes(app[0],'The eight text inputs are frozen numeric summaries, not an RNN/LSTM/Transformer. Error categories group driver/declaration/interface, constant-expression/index and syntax errors. Repeat flags compare normalized compiler-message fingerprints. Explanation repetition uses token Jaccard similarity and category streak. Identifier citation is defined only when compiler output provides a relevant identifier and reflection exists. Confidence and hedging were near constant; we did not add them. The hand-reviewed sample has 11 runs from nine families; keyword hits about ambiguous wires are not requests for user information. Generator prose is not logged, and reflection has no question field, so clarification requests cannot be reconstructed as a reliable feature. Current reflection is available after its token cost; using only the previous reflection is a distinct timing sensitivity.',['work/text_input_comparison/frozen_text_inputs.py','work/text_input_comparison/run.py','results/gbt/text-inputs-b1-b7-2026-11-02-r1/README.md']);
notes(app[1],'The benchmark exposure check read directory names only; older folders for all 156 tasks prevent certifying an untouched subset. A run folder shows earlier use, not that each outcome influenced tuning. VerilogEval/CVDP/ResBench remain excluded from training. Training/data family splits are by related source authors, including T-Head, PULP, jotego, Gisselquist, and known Hazard3/Nyuzi near-duplicate grouping. Related task families must not be split across train/test even if their projects differ. There are only 16 held-out source groups and 35 labelled tasks; repeated states and seed repeats do not supply independent task samples. Numeric probabilities are not calibrated to default VerilogEval merely because its available features match. No formal-reject events were observed in the real B1–B7 collection; this does not establish that the target mismatch is irrelevant.',['work/retention_target_95_2026_11_02/exposure_audit.json','results/gbt/checker-information-b1-b7-2026-11-02-r2/grouping.json','results/gbt/late-recovery-refit-mac-2026-11-02-r1/README_MAC_REVIEW.md']);
notes(app[2],'The two OpenRTLSet-derived tasks traced to byte-identical upstream Ettus files and were grouped with Ettus for source-held-out testing. DeepCircuitX access was blocked by 403 responses in the sourcing environments; we have not audited its archive, so no claim about its task quality follows. The latest r9 TinyTapeout audit screened 26 repositories and 85 files with zero qualified candidates under current rules. The earlier 68 licence-only files yield two possible posit tasks from one family before unresolved provenance/licence questions; neither is admitted. We do not relax rules to meet a quota. The classifier is still a GBT over engineered numeric inputs. Neural architecture comparison and cost measurement remain future work.',['docs/collection_b6.md','work/retention_target_95_2026_11_02/README.md']);
for(let col=1;col<6;col++){if(collection.slice(1,-1).reduce((a,r)=>a+Number(r[col]),0)!==collection.at(-1)[col])throw Error('Collection total mismatch');}
// Private slide notes and data evidence can be inspected independently of the PPTX.
await fs.writeFile(build+'/facts.json',JSON.stringify({collection,predictionTable:comp,chart:{categories,values:chartValues,unroundedSourceValues:chartSourceValues},costTable:costRows,probe,liveStatus:{job:'26090534.pbs101',state:'queued in last user report',resultAvailable:false},reference:source},null,2));
await fs.writeFile(build+'/speaker_notes.json',JSON.stringify(p.slides.items.map((x,i)=>({slide:i+1,notes:x.speakerNotes.text})),null,2));
await fs.mkdir(workspaceDir+'/.codex-finalizer',{recursive:true});
const draft=workspaceDir+'/.codex-finalizer/candidate.pptx';
await (await PresentationFile.exportPptx(p)).save(draft);
console.log('Draft exported; rendering',p.slides.items.length,'slides');
for(let i=0;i<p.slides.items.length;i++){
 const slide=p.slides.items[i];
 const png=await p.export({slide,format:'png',scale:1});
 await fs.writeFile(build+`/slide-${i+1}.png`,new Uint8Array(await png.arrayBuffer()));
 const layout=await slide.export({format:'layout'});await fs.writeFile(build+`/slide-${i+1}.layout.json`,await layout.text());
 console.log('Rendered',i+1);
}
const {finalizePresentation}=await import(pathToFileURL(SKILL_DIR+'/container_tools/artifact_tool_utils.mjs').href);
const final=workspaceDir+'/send/URECA_progress_Prof_YanRui_2026-11-02.pptx';
const referenceSha256=crypto.createHash('sha256').update(await fs.readFile(source)).digest('hex');
const result=await finalizePresentation({workspaceDir,candidatePath:draft,finalPath:final,pythonExecutable:PY,integrityValidatorPath:SKILL_DIR+'/container_tools/inspect_presentation_package_integrity.py',layoutValidatorPath:SKILL_DIR+'/container_tools/inspect_presentation_layout_geometry.py',layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry','--validate-heading-fit',...[3,4,6,7,8].flatMap(x=>['--require-native-table-slide',String(x)])],explicitTotalSlideCount:12,requiredNativeTableOwnerSlides:[3,4,6,7,8],requiredNativeChartOwnerSlides:[5],materializeLiteralChartWorkbooks:true,fontPolicy:{basis:'reference',families:['Aptos'],referencePath:source,referenceSha256},verifyArtifactToolImport:true,receiptPath:workspaceDir+'/.codex-finalizer/validation.json'});
console.log(JSON.stringify(result));
