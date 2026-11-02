# Exploratory GBT assessment with conservative source families

Status: share with caveats. Same 241 labelled states, 21 tasks, 15 source projects and fixed
GBT parameters as the preceding all-four-batch run. No new collection data or training
features were added. The dataset snapshot is byte-identical to that run.

## Why the assessment changed

Pinned source headers identify both caliptra_axi_addr and zipcpu_iscachable as Dan
Gisselquist/Gisselquist Technology code. They are now held out together, conservatively,
rather than treating the repositories as independent. Shared authorship does not prove
identical behaviour or prove that the old model memorised anything.

CV32e40p headers identify ETH Zurich/University of Bologna and RI5CY. The new PULP
iteration task has the same institutional source family; it must join that family when
its live histories are eventually collected. This does not add that uncollected task to
this fit. jt12/jt51 remain grouped as jotego.

Grouping rules and hash-pinned evidence are archived in source_groups.json. No task spec,
package hash, raw trajectory, label or collection contract changed. Previous fits and
predictions remain available as historical results. Use this family-group assessment for
current reporting. There are now 13 held-out groups instead of 14.

## Held-out Brier error (lower is better)

| Scope | Constant | History | + simulation | + formal |
|---|---:|---:|---:|---:|
| All decisions | 0.2812 | 0.1998 | 0.1878 | 0.1909 |
| After evaluated candidates | 0.2781 | 0.2218 | 0.2744 | 0.3184 |
| All decisions excluding qadd | 0.2857 | 0.1969 | 0.1946 | 0.1961 |

History plus simulation still has the lowest all-decision error, but the advantage over
history alone is small without qadd, and the checked-only ranking differs. Formal additions
do not improve all-decision error and perform worse than the constant in the checked-only
scope. No stable overall winning model is established by these small comparisons.

There are 32 positive and 209 negative rows, contributed by 10 positive-continuation and
11 negative runs. Fifteen unresolved states remain excluded. The readiness gate remains
unmet because too few held-out groups contain both outcomes; checked-only fitting also
lacks enough successful runs. No stopping threshold, live stopping run, token savings or
benchmark result is claimed.

## Verification and artifacts

Every original row was rebuilt from trajectories and every candidate hash checked. All 9,062
original input files remain unchanged. The local post-download inventory is not an independent
remote checksum comparison. One historical B2 timing total has a documented 1 ms rounding
difference across Python versions, affecting no feature or label.

The three .joblib files are inspection-only full-data fits. Evaluation JSON files and
fold_assignments.json preserve held-out predictions and every train/test split. The executed
companion.ipynb independently recalculates all 241 labels and aggregate errors. No Jupyter
frontend render was inspected; no dependency was installed. experiment.py and the frozen
requirements reproduce this run with a new run ID. source_groups.json is automatically used
when the archived experiment is rerun.

No live collection run, production-code change, commit or push happened in this assessment.
