# Golden-RTL source audit — VerilogDB vs. OpenCores

**Status: read-only research audit. No corpus collected, no tools installed, no
code changed, nothing committed.** This resolves part of the citation gap flagged
in `docs/learned_stopping_evaluation_protocol.md` (VerilogDB/OpenCores marked
**provisional** per D-06) and in `docs/decision_log.md` D-46. It does **not**
itself update those documents' provisional-source markers — that is a follow-up
edit, not part of this audit, and is left to the "Exact next action" at the end.

**Labeling convention used throughout:**
- **[CONFIRMED]** — verified directly against a primary or official source
  (fetched and read during this audit; URL given).
- **[INFERENCE]** — a reasonable conclusion from confirmed facts, not itself
  directly stated by a primary source.
- **[UNRESOLVED]** — genuinely unknown from available sources; requires a
  hands-on check (downloading a sample, contacting maintainers/authors, or
  inspecting actual project files) before it can be relied on.

---

## 1. OpenCores

**Official URL:** `https://opencores.org/` — **[CONFIRMED]** reachable; fetched
directly during this audit (project listing, FAQ, and an example project page
all loaded successfully).

### Accessibility
- **[CONFIRMED]** Per-project download via the website's Project-list download
  button, or full-history access via SVN (instructions on-site). No bulk
  download or API is advertised. (Source: [opencores.org FAQ](https://opencores.org/howto/faq))
- **[CONFIRMED]** Site ownership transferred to Oliscience in 2017; hosted on
  TransIP servers in Amsterdam. (Source: FAQ, as above.)
- **[INFERENCE]** Given the example project below shows its last code commit in
  2009 and the FAQ gives no bulk-export path, OpenCores is best treated as a
  **manually browsed, per-project archive**, not a corpus with a clean automated
  ingestion path.
- **[CONFIRMED]** Third-party GitHub mirrors exist that scrape the whole site
  into git branches — e.g. [fabriziotappero/ip-cores](https://github.com/fabriziotappero/ip-cores)
  (~860 cores, one git branch per project) and the similarly-scoped
  [klyone/opencores-ip](https://github.com/klyone/opencores-ip). These give a
  git-native, scriptable alternative to SVN, **but are unofficial** — the
  maintainer's own README disclaims legal review ("distributed WITHOUT ANY
  WARRANTY... necessary to examine the project files to determine the specific
  terms") and offers no guarantee the mirror is complete or current.

### Licence / reuse conditions
- **[CONFIRMED]** Licensing is **per-project, not site-wide**. The FAQ states
  projects must not be "stolen work" and must contain "valuable information,"
  but does not itself set one license for all cores. (Source: FAQ.)
- **[CONFIRMED, via secondary characterisation]** The most common per-project
  license is GNU LGPL, with some projects under 3-clause BSD and some software
  components (models, firmware) under GPL. This is stated by
  [Wikipedia's OpenCores article](https://en.wikipedia.org/wiki/OpenCores),
  a secondary source — treated here as reasonably reliable background, not as a
  substitute for checking each candidate project's actual license file.
- **[UNRESOLVED]** Whether the LGPL/BSD/GPL mix is compatible with reuse in an
  NTU research corpus (attribution, redistribution of mutated derivatives,
  publishing trajectory data derived from the RTL) needs a **per-project license
  read**, not a blanket assumption. LGPL in particular has share-alike
  obligations on modifications that a mutation-and-training pipeline should
  check against before use.

### What it actually contains
- **[CONFIRMED, via example]** `uart16550` (a representative, well-known core):
  a **full IP-core project**, not a single isolated module — multi-file RTL,
  a datasheet, a WISHBONE bus dependency, and a testbench explicitly described
  by its own developers as "very basic," with community contributions
  requested to expand it. 15 bugs logged, 1 resolved. Last SVN code update
  March 2009; project page last edited March 2018. (Source:
  [opencores.org/projects/uart16550](https://opencores.org/projects/uart16550))
- **[INFERENCE]** Because OpenCores organizes by *project* rather than by
  *module*, most entries will look like `uart16550`: a directory of RTL files
  plus documentation and an often-minimal testbench, not a single
  self-contained `.v` file. Extracting an individual "golden module" therefore
  requires picking one file within a project and confirming it doesn't pull in
  the rest of the project's files as dependencies — this is a per-project
  judgment call, not something the site does for you.
- **[UNRESOLVED]** Aggregate statistics (how many of OpenCores' full project
  catalog are single-module vs. multi-file, how many have any testbench at all
  beyond `uart16550`'s "very basic" one, how many are stale/abandoned like this
  example vs. actively maintained) were not established by this audit and
  need a hands-on scan of a sample of the catalog.

### Likely suitability for the first training corpus
- **[INFERENCE]** Moderate. Real, human-authored RTL with real bugs' worth of
  complexity is exactly the target profile, but the project-not-module
  granularity means every candidate needs manual triage before it is "one
  clean golden module," which does not scale past a small pilot without
  tooling this project does not yet have.

### Likely barriers to automated formal-equivalence checking
- **[INFERENCE]** Age and dialect risk: an early-2000s-era core (`uart16550`
  was created September 2001) is more likely to use older Verilog-95/2001-style
  constructs, and some cores in the wider catalog may embed FPGA-vendor
  primitives (a known general risk for site-scraped HDL collections — see the
  `ip-cores` mirror's disclaimer above). Vendor primitives are unsynthesizable
  outside their target toolchain and would abort a formal-equivalence run.
- **[UNRESOLVED]** Whether any *specific* candidate module used in the pilot
  actually hits this — needs the §5 feasibility-audit checklist run per module,
  as already specified in `docs/learned_stopping_evaluation_protocol.md`.

### Top-module / interface identification
- **[INFERENCE]** Feasible, but **manual, not automatic**: `uart16550`'s
  datasheet and file layout make its top module identifiable by a human reader,
  but nothing in OpenCores' site structure programmatically labels "this file
  is the top module" the way a benchmark harness (VerilogEval's `_prompt.txt`)
  does. Each candidate project needs its top file confirmed by inspection.

### Dependency / provenance risk
- **[CONFIRMED]** `uart16550` itself depends on WISHBONE bus compliance — a
  real multi-file dependency, present in a project widely regarded as one of
  OpenCores' cleaner, more standard cores. (Source: project page, as above.)
- **[INFERENCE]** Bus-interconnect dependencies (WISHBONE, AXI-lite clones,
  etc.) are common across OpenCores SoC-peripheral cores generally, since the
  site's original design ethos centered on WISHBONE-based reusable IP. This
  raises real risk of "bounded dependencies" (per the inclusion rule, §4 below)
  failing for many candidates, not just `uart16550`.
- **[UNRESOLVED]** Provenance beyond "hosted on OpenCores, licensed as stated
  in the project" — no further chain-of-custody claim is verifiable from the
  site itself; this is typical for a 20+ year old community archive and is
  flagged, not treated as disqualifying on its own.

### Suitability for the first 20-module pilot
- **[INFERENCE]** **Usable now**, with the caveat that assembling 20 eligible
  modules will likely require screening substantially more than 20 candidate
  projects, given the project-not-module granularity and the dependency and
  staleness risks above.

---

## 2. VerilogDB

**Official/primary source:** the arXiv paper — `https://arxiv.org/abs/2507.13369`,
"VerilogDB: The Largest, Highest-Quality Dataset with a Preprocessing Framework
for LLM-based RTL Generation," Calzada, Ibnat, Rahman, Kandula, Lu, Saha,
Farahmandi, Tehranipoor (University of Florida), 2025 — **[CONFIRMED]** fetched
directly (abstract and full HTML, `arxiv.org/html/2507.13369v1`) during this
audit. Note this is **not a browsable database site** the way "VerilogDB" as a
name might suggest — it is the name of a dataset and pipeline described in one
academic paper.

### Accessibility
- **[UNRESOLVED — decision-relevant]** No public download URL (GitHub,
  HuggingFace, institutional mirror, or otherwise) was found for the dataset
  itself, either in the paper's own text or via a targeted web search
  (`"VerilogDB dataset huggingface github download 2507.13369"`) and a check of
  a University of Florida research-coverage article
  ([semiengineering.com](https://semiengineering.com/largest-high-quality-verilog-dataset-for-llm-fine-tuning-univ-of-florida/),
  a secondary source, consulted only for a release-status statement, not as a
  technical citation). **This is the single largest open question in this
  audit**: as of this check, VerilogDB cannot be confirmed to be something we
  can actually obtain. Resolving it requires either finding a release the paper
  itself doesn't advertise, or contacting the authors directly.
- **[CONFIRMED]** The paper's own text is released under CC-BY 4.0 (arXiv's
  standard license badge) — but this covers the *paper*, not the dataset.

### Licence / reuse conditions
- **[UNRESOLVED]** No dataset-specific license was found in the fetched
  content. Since accessibility itself is unresolved (above), license terms are
  moot until a release is located.
- **[INFERENCE]** Because ~95% of VerilogDB's volume is drawn from a filtered
  GitHub scrape (see composition below), any eventual release likely inherits
  a **mixed, per-original-repository license landscape** rather than one
  uniform corpus license — the same per-item verification burden as OpenCores,
  compounded by the scrape having gone through an additional filtering/
  aggregation step that this audit did not find documentation of preserving
  per-file license metadata. This is an inference from the source composition,
  not a confirmed statement in the paper.

### What it actually contains
- **[CONFIRMED]** 20,392 Verilog samples, 751 MB total. Source composition, by
  the paper's own reported raw volumes: GitHub ~30 GB pre-filtered / ~2 GB
  post-filter; OpenCores ~165 MB raw; academic course materials ~500 KB
  manually verified. By raw volume this is roughly **95% GitHub, ~5%
  OpenCores, ~0.01% course material** — i.e. VerilogDB is substantially a
  filtered GitHub corpus with OpenCores folded in as a minor component, not an
  independent source distinct from OpenCores.
- **[CONFIRMED]** Samples are **isolated modules, not full projects** — the
  opposite granularity from OpenCores. The paper states it is "the first...to
  include hierarchical designs in the dataset," and captures per-module
  metadata: module name, I/O definitions, inline comments, token counts, and a
  short natural-language description.
- **[CONFIRMED]** **Testbenches are explicitly excluded by design** — the
  collection script filters out any file matching `tb`/`TB`-style testbench
  naming. For this project this is largely neutral: §1.4 of
  `docs/learned_stopping_evaluation_protocol.md` already commits to formal
  equivalence rather than a provided-testbench simulation flow for external
  golden RTL, so a source with no testbenches is not a disqualifying gap here
  the way it would be for a simulation-first pipeline.
- **[CONFIRMED]** The pipeline runs a **Yosys synthesis check** on every sample
  as part of cleaning ("the first...to include explicit logic synthesis checks
  in Verilog data cleaning"), which the paper says "took days to complete" —
  a strong positive signal *if* the released data actually retains that
  synthesizability information per sample.
- **[UNRESOLVED]** Whether the "hierarchical designs" the paper highlights
  include their full dependency closure (all referenced submodules) inside a
  single releasable sample, or only the top module with a *reference* to
  dependencies that may not travel with it. This directly determines whether
  VerilogDB modules would actually be "standalone" in the sense this project
  needs, and was not resolved by the fetched abstract/HTML content.

### Likely suitability for the first training corpus
- **[INFERENCE]** Potentially strong **in design** — module-level granularity
  with captured metadata and a synthesis pre-check is close to what §1.1 and
  §1.6 of the protocol ask for — but this is moot while accessibility (above)
  is unresolved. A source that cannot be confirmed obtainable is not usable for
  planning purposes beyond "revisit later."

### Likely barriers to automated formal-equivalence checking
- **[INFERENCE]** Lower than OpenCores' *if* obtained, precisely because of the
  Yosys pre-check — modules that already passed a synthesis check are less
  likely to trip a formal tool on basic parse/synthesis failures. This is
  conditional on that check surviving into whatever release format exists.
- **[UNRESOLVED]** Whether the released metadata (if/when accessible) includes
  enough to reconstruct which specific EDA/Yosys version and settings were used
  for the synthesis check, which matters for reproducing it.

### Top-module / interface identification
- **[CONFIRMED]** Directly supported by design — module name and I/O
  definitions are captured metadata fields, per the paper's own description.
  This is the clearest advantage VerilogDB has over OpenCores on this specific
  criterion, contingent on actually obtaining the data.

### Dependency / provenance risk
- **[UNRESOLVED]** As above: hierarchical-design handling and per-sample
  dependency closure are not confirmed from the fetched content.
- **[INFERENCE]** Provenance risk is likely **higher**, not lower, than
  OpenCores per sample, precisely because ~95% of the corpus is an automated
  GitHub scrape rather than a maintained, named project — an OpenCores project
  page carries an identifiable maintainer and project history; a scraped
  GitHub file's provenance is whatever metadata the scrape preserved, which
  this audit could not confirm includes per-file license or original-repo
  attribution.

### Suitability for the first 20-module pilot
- **[UNRESOLVED, gated on accessibility]** Cannot be assessed until the
  dataset (or a representative sample of it) is actually obtained. Not ruled
  out on technical grounds — ruled out **for now** on access grounds.

---

## 3. Comparison table

| Criterion | OpenCores | VerilogDB |
|---|---|---|
| Official URL reachable now | **Yes** [CONFIRMED] | Paper reachable; dataset URL **not found** [UNRESOLVED] |
| Bulk/automated access | No bulk API; per-project SVN/download, or unofficial GitHub mirrors [CONFIRMED] | Unknown — no release located [UNRESOLVED] |
| License clarity | Per-project, must be checked individually; LGPL-majority [CONFIRMED/INFERENCE] | Unknown; likely mixed-provenance if released [UNRESOLVED/INFERENCE] |
| Granularity | Full projects, multi-file [CONFIRMED] | Isolated modules, incl. hierarchical [CONFIRMED] |
| Testbenches included | Present but "very basic" in the checked example [CONFIRMED, one example] | Explicitly excluded by design [CONFIRMED] — neutral for our formal-equivalence-first plan |
| Metadata (top module/ports) captured for us | Not provided; manual inspection needed [INFERENCE] | Captured directly by design [CONFIRMED] |
| Synthesis/formal-readiness signal | None provided; age/dialect risk [INFERENCE] | Yosys synthesis pre-check reported [CONFIRMED], benefit contingent on release format [UNRESOLVED] |
| Dependency risk | Real and demonstrated (WISHBONE bus in the checked example) [CONFIRMED] | Unclear whether hierarchy travels with a sample [UNRESOLVED] |
| Usable for a 20-module pilot **today** | **Yes** [INFERENCE] | **No — blocked on accessibility** [UNRESOLVED] |

---

## 4. Recommendation

- **Preferred primary source for the 20-module pilot: OpenCores.** The
  deciding factor is not technical quality — VerilogDB's module-level metadata
  and synthesis pre-check are, on paper, a better fit for this project's needs
  — it is that **OpenCores is the only one of the two confirmed accessible
  right now**. A source audit cannot recommend building a pilot on a dataset
  whose download location is unconfirmed.
- **Fallback / revisit source: VerilogDB**, contingent on resolving the
  accessibility question above (locating an actual release, or obtaining data
  directly from the University of Florida authors). If resolved favorably, its
  module-level granularity and built-in metadata make it worth re-evaluating
  as a *primary* source for a larger corpus beyond the pilot, not just a
  fallback.
- **Proposed inclusion rule for the initial pilot** (operationalizes §5 of
  `docs/learned_stopping_evaluation_protocol.md`): a candidate module qualifies
  only if it is
  1. **standalone Verilog** — compiles without requiring files outside a
     small, explicitly declared dependency set (bus-interconnect dependencies
     like `uart16550`'s WISHBONE requirement disqualify a module unless the
     full dependency set is itself included and bounded);
  2. **clear top module** — a single, unambiguous top-level module,
     identified by inspection since neither source labels this automatically
     for OpenCores, and VerilogDB's labeling is unverified pending access;
  3. **no vendor IP** — no FPGA-vendor-specific primitives or proprietary IP
     blocks;
  4. **bounded dependencies** — a pre-declared maximum submodule/include count
     (per §5 of the protocol, the bound is stated before auditing, not after);
  5. **declared license** — a specific, checked license file or statement
     covering this exact module, permitting reuse in an NTU research corpus —
     not inferred from the source's general reputation;
  6. **synthesizable under the intended open-source toolchain** — passes the
     project's iverilog compile step and, once a formal-equivalence tool is
     chosen (§1.4 of the protocol), that tool's parse stage, without relying on
     unsupported constructs.

---

## Exact next action

**Obtain only 20 eligible modules and run a compilation/interface feasibility
audit before building mutation or formal-equivalence tooling.**
