# B3 source-port mapping fix — Codex, 2026-10-23

The secworks SHA-256 reference has output `K`; the task deliberately exposes `K_val`.
The previous wrapper incorrectly instantiated `.K_val(K_val)`.

Implemented optional `reference.port_map` (public task name to source name), with
identity mapping as the default. The SHA-256 spec declares `{"K_val": "K"}`;
its wrapper now instantiates `.K(K_val)`. Source RTL, prompt, vectors, candidate
code, checker contract and existing prompt review hashes are unchanged.

Mapping entries must refer to declared task ports, use simple source identifiers,
and be one-to-one. The package manifest records `source_port_map/v1` and the complete
mapping only when a mapping is supplied. Real-tool validation checks the source
connection rather than trusting the names alone.

The failed `external_sources/task_packages/v5_collection_b3/` set is preserved.
The corrected set is `external_sources/task_packages/v5_collection_b3_r2/`.
The other three task packages rebuild byte-identically. The SHA reference and
manifest have new hashes; a future B3 lock/bundle must use the r2 set.

Validation: 17 mapping/B3 tests passed with real tools. All four r2 task packages
passed reference self-check, formal preflight, all four validation candidates and
scripted repair-loop checks. Reports: `results/task_packages/*_v5_b3r2_validation_r1.json`.
Combined mapping, B3, earlier packager, rename and default-path regression suite:
75 tests passed, none skipped. No full-suite claim is made for this patch.

Files edited: task_packager.py; task_specs/secworks_sha256_k.json;
tests/test_collection_b3_specs.py (points to r2); tests/test_module_rename.py
(exempts only the intentionally preserved, broken SHA package from rebuild checks,
while asserting its incorrect connection remains preserved). New tests: test_source_port_map.py.
No edits to the shared decision log or current-state file, to avoid interference
with Claude's concurrent source work. No commit, push, live call or submission.
