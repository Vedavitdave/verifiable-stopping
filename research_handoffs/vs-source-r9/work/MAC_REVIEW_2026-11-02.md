# R9 audit review — no new admissible collection task

All 17 delivered files retain their hashes. The audit JSON has 68 rows,
26 repositories and 23 recorded author-family labels. Its stage counts reconcile:
6 width-stage exclusions, 29 subsequent dependency exclusions, 31 subsequent
hand-rule exclusions, and two potentially useful source files from one family.
These are counts of delivered audit records, not an independent new source search.

Correction: the six width-stage exclusions are **two confirmed over-64-input
files plus four unknown-width files**, not six confirmed too-wide designs.

The optional evidence-only posit-adder probe passes Icarus compilation,
formal_equivalence/v3 self-equivalence and defined-output screening on 4,098
binary vectors. The formal self-check took 0.903 s. The encoder was not probed.
The top and its two dependencies were not modified. No description, controls or
package were made. This does not resolve the missing per-file/provenance evidence
or admit either task under current rules.

The FloPoCo derivation note is a provenance question recorded by the audit,
not independent proof of a different applicable licence. Likewise, a GitHub
handle differing from a human author name, or different team members committing,
is not by itself a demonstrated ownership conflict. Do not convert those
signals into categorical legal findings. No repository-level licence policy
was adopted; Claude's proposed human-review requirement is a proposal, not an
existing project instruction.

Only the delivered posit files and the provided audit records were inspected.
The report's assertions about all 26 repository LICENSE/README histories were
not independently rechecked against complete pinned clones. The zero R9 yield
applies to the declared filters and searched repositories, not all open hardware.

## Practical next step

Do not package these two candidates or count them as new data. Keep them blocked
pending any separately reviewed provenance-policy decision. Repeating the same
TinyTapeout search under unchanged filters has shown low yield. Prioritise
reviewing B7 and evaluating the already trained GBTs, while any future sourcing
uses a meaningfully different predeclared pool. Do not change rules merely to
reach a task quota.

Existing B7 inputs/checkouts, GBT artifacts and benchmark files were not changed.
No model calls, jobs, installs, training, commits, pushes or transfers occurred.
Evidence: licence_audit/probe_results_licence_evidence.json and
mac_review_summary.json, alongside the original delivered audit records.
