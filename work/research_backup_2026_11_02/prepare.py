from pathlib import Path
import hashlib,json,shutil,subprocess
R=Path(__file__).resolve().parents[2];U=R.parent;W=U/'vs-research-backup-2026-11-02';O=Path(__file__).parent
files={}
def add(p,rel=None):
 p=Path(p)
 if p.is_file() and not p.is_symlink() and '__pycache__' not in p.parts and p.name!='.DS_Store':files[str(rel or p.relative_to(R))]=p
# Analysis scripts, development bridges and plans. No downloaded source/package folders.
analysis=('b6_review_2026_11_01','b6_training_update','b7_training_update','benchmark_bridge','benchmark_bridge_text','checker_comparison','decision_audit','late_recovery_a_review','late_recovery_b_review','late_recovery_plan','late_recovery_refit','meeting_restart_2026_10_28','retention_target_95_2026_11_02','text_input_comparison','transfer_training')
for name in analysis:
 for p in (R/'work'/name).rglob('*'):add(p)
for p in (R/'work').iterdir():
 if p.is_file() and p.suffix in ('.py','.json'):add(p)
# All compact GBT artifacts, including explicit records of failed/incomplete experiments.
for p in (R/'results/gbt').rglob('*'):add(p)
# Previously committed result evidence lives on main; bring missing files into this code-based snapshot.
tracked=subprocess.check_output(['git','ls-files','results'],cwd=R,text=True).splitlines()
conflicts=[]
for rel in tracked:
 p=R/rel;dest=W/rel
 if not dest.exists():add(p)
 elif p.is_file() and dest.is_file() and p.read_bytes()!=dest.read_bytes():conflicts.append(rel)
assert not conflicts,conflicts
# New raw run records and reports only. Scratch/reference copies and generated candidate RTL stay out.
names=[f'collection_b{i}' for i in range(1,8)]+['late_recovery_a','late_recovery_b','longrun']
for name in names:
 root=R/'results/ace'/name
 for traj in root.rglob('trajectory.jsonl'):
  if any(part in ('preflight','gate_preflight','diagnostics','work') for part in traj.relative_to(root).parts):continue
  for n in ('trajectory.jsonl','summary.json','task_identity.json','gate_config.json'):add(traj.parent/n)
  for n in ('config.json','summary.json'):add(traj.parent.parent/n)
 for pre in root.glob('*/preflight.json'):add(pre)
 for report in root.glob('*/report/*'):
  if report.suffix in ('.json','.md','.tsv','.txt'):add(report)
 for p in (root/'_logs').glob('*/*'):
  if p.is_file() and (p.name.startswith(('job_','seed_')) or p.name=='timings.tsv'):add(p)
for p in (R/'results/task_packages').glob('*.json'):add(p)
for p in (R/'docs').glob('*.md'):
 if not (W/'docs'/p.name).exists():add(p)
# Claude deliverables are proposals/diagnoses; the controller patch remains unapplied.
for name in ('vs-live-gbt','vs-early-stop-diagnosis','vs-text-features'):
 for p in (U/name).rglob('*'):
  if '_inputs' in p.parts or '__pycache__' in p.parts:continue
  if p.is_file():add(p,Path('research_handoffs')/name/p.relative_to(U/name))
# Keep sourcing/audit handoffs without cloned third-party sources or generated RTL packages.
for name in ('vs-source-r6','vs-source-r7','vs-source-r8','vs-source-r9'):
 for p in (U/name).rglob('*'):
  rel=p.relative_to(U/name)
  if p.is_file() and p.suffix in ('.md','.json','.py','.txt','.csv','.sha256') and not any(x in ('external_sources_new','external_sources','packages_v5','__pycache__','.git') for x in rel.parts):
   add(p,Path('research_handoffs')/name/rel)
# No secrets/config caches, system environments or third-party RTL can enter this snapshot.
for rel,p in files.items():
 assert not any(x in ('.git','.venv-gbt','external_sources','__pycache__') for x in Path(rel).parts),rel
 assert p.stat().st_size<20_000_000,(rel,p.stat().st_size)
# Copy only into a new backup worktree, refusing tracked conflicts.
inv={}
for rel,p in sorted(files.items()):
 dest=W/rel;dest.parent.mkdir(parents=True,exist_ok=True)
 if dest.exists():assert dest.read_bytes()==p.read_bytes(),rel
 else:shutil.copyfile(p,dest)
 inv[rel]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size}
manifest=W/'research_backup';manifest.mkdir(exist_ok=True)
(manifest/'INVENTORY_2026-11-02.json').write_text(json.dumps(inv,indent=2)+'\n')
readme='''# Research backup — 2 November 2026

This branch preserves reviewed launch code through late-recovery stage B (49caac0), research scripts, trained models, prediction/replay outputs, compact run records and Claude handoffs. Main was last updated through B5; this branch does not merge or rewrite main. Historical main-only result evidence is also copied where absent.

## Current state

The latest native Mac models are in results/gbt/late-recovery-refit-mac-2026-11-02-r1. They were trained on 545 labelled decision states from 43 histories of 35 distinct problems (70 positive, 475 negative; 15 other states censored). Their native development replay is in results/gbt/late-recovery-dev-replay-mac-2026-11-02-r1. No controller is deployed. Model files are locally generated trusted pickle/joblib artifacts; do not load arbitrary replacements.

The provisional 95%-retention development candidate and model hash are in work/retention_target_95_2026_11_02/candidate.json. Its selection used already exposed VerilogEval development histories. The README in that folder records limits; this is not an independently validated retention guarantee.

research_handoffs/vs-live-gbt contains Claude's proposed controller patch and tests, not applied to the active code. Its cloud test claim is retained as a handoff, not a native validation claim. See that folder's README for dependencies and draft smoke plan.

## What is backed up

INVENTORY_2026-11-02.json hashes copied artifacts. Launch code also has individually pushed collection-b6-launch, collection-b6-retry-launch, collection-b7-launch, late-recovery-a-launch and late-recovery-b-launch branches. Existing main and B1–B5 branches are unchanged. Snapshot artifacts are evidence, not automatically runnable production files. Original incomplete fit folders retain their failure notes.

## What stays outside Git

No virtual environments, third-party source checkouts or packaged reference RTL, candidate RTL under results/ace/**/candidates, simulation/formal work directories, huge model-server logs, or personal cache files are included. Full raw collection folders remain on the Mac and NSCC; this Git branch is not a byte-for-byte backup of those raw folders. The pinned source manifests, task specs, candidate hashes and experiment code are retained, but exact raw replay reproduction may require fetching the excluded candidate files from NSCC. Third-party sources still travel in pinned input bundles.

Sourcing handoffs under research_handoffs retain their original inventory references; some inventories refer to excluded source/package files. They are archived reports, not claims that the entire source delivery is embedded here.

For future work: push reviewed code branches and compact evidence regularly. Keep unreviewed controller changes separate from deployed launch code. Do not use git add -A on the working research checkout: its untracked tree contains scratch/reference copies.
'''
(manifest/'README.md').write_text(readme)
paths=list(inv)+['research_backup/INVENTORY_2026-11-02.json','research_backup/README.md']
(O/'snapshot_paths.txt').write_text('\n'.join(paths)+'\n');(O/'snapshot_summary.json').write_text(json.dumps({'paths':len(paths),'copied_bytes':sum(v['bytes'] for v in inv.values()),'worktree':str(W)},indent=2)+'\n')
print((O/'snapshot_summary.json').read_text())
