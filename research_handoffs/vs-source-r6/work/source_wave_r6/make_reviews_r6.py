"""Writes description_reviews_r6.json (AI technical review records, honestly attributed) from the built specs/packages."""
import json, hashlib, pathlib
HERE = pathlib.Path(__file__).resolve().parent
mc = json.loads((HERE / "model_checks_r6.json").read_text())
revs = []
for sp in sorted((HERE / "specs").glob("*.json")):
    s = json.loads(sp.read_text()); t = s["task_id"]; m = mc[t]
    pr = (HERE / "packages_v5" / f"{t}_prompt.txt").read_bytes()
    revs.append({"task_id": t, "package_version": "v5", "prompt_sha256": hashlib.sha256(pr).hexdigest(),
                 "kind": "ai_technical_review", "reviewer": "Claude (AI model)", "requested_by": "user", "date": "2026-10-28",
                 "scope": "v5 prompt against its pinned reference: interface, completeness for every binary input, agreement with "
                          "the reference transcription, signedness, overflow/truncation, defaults and unusual inputs",
                 "method": (f"description-only Python model vs Python transcription of the pinned source on {m['inputs_checked']} inputs "
                            f"({'every input' if m['exhaustive'] else 'seeded random plus targeted boundary cases'}): "
                            f"{m['description_vs_reference_disagreements']} disagreements; automated description audit passed. "
                            "Real-tool package validation PENDING on the Mac"),
                 "limitations": "NOT independent: the same AI wrote the descriptions, the source transcriptions and the controls. NOT human "
                                "certification. The transcription is only confirmed when the Mac validation proves P1 equivalent to the real "
                                "reference. Not appended to verilog_eval_demo/task_specs/description_reviews.json.",
                 "verdict": "approved_pending_tools", "approved_for": ["source_wave_r6 (not yet a collection batch)"]})
(HERE / "description_reviews_r6.json").write_text(json.dumps({"schema": "description_reviews/v1", "reviews": revs}, indent=2) + "\n")
print(len(revs))
