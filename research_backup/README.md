# Research backup — 2 November 2026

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

## Live controller follow-up

The controller fixes and the complete pinned smoke setup are now committed on live-gbt-controller-review-2026-11-02 (launch commit 4621f7d3fa335ccd21ecc840b53ab4b52cf85f69). 99 targeted native tests pass. The user supplied a successful NSCC isolated-runtime check: Python 3.13.18 and all seven exact GBT package versions match, with vlsi unchanged and no job submitted by the setup. The transfer rehearsal evidence is archived under research_handoffs/vs-live-gbt. It uses stubbed scheduler/environment commands locally, not an actual NSCC job. The original unapplied Claude patch remains here as provenance; the live-controller branch contains the reviewed implementation and later fixes.
