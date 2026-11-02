"""r8: pin the compatibility shortlist (three r7 carry-overs + new r8 candidates) with every dependency and the
repository licence, and write probe_shortlist_r8.json. D-112 steps 1-2 only: no description, control or package.
New paths only; refuses to overwrite different bytes. Run from the repository root of a copy:
    python3 work/source_wave_r8/build_shortlist_r8.py
"""
import hashlib, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "verilog_eval_demo"))
import source_audit as SA

PIN = HERE / "external_sources_new" / "source_audit"
R7SHORT = pathlib.Path("/home/claude/r7/vs/work/source_wave_r7/probe_shortlist_r7.json")
R7DIR = R7SHORT.parent
CARRY = ["c910_pmp_comp_hit", "cva5_fp_sticky", "uhd_fixed_to_float"]
SET_ASIDE = ["abr_ntt_div2", "abr_rej_bounded2", "c910_compressor_42", "cnn_calc_unit", "jt51_mod"]

# r8 new: (id, project, clone dir, url, commit, licence file, repo licence, top path, top, params, support, class, grouping, flags, notes)
NEW = [
    ("jku_alu16_flags", "jku-tt06-16bit-calculator-muehlb",
     pathlib.Path("/home/claude/r8/clones/up/muehlbachler-b_jku-tt06-16bit-calculator-muehlb@4dccd9997c26"),
     "https://github.com/muehlbachler-b/jku-tt06-16bit-calculator-muehlb", "4dccd9997c2671cc903a5778a8613520a09f1810",
     "LICENSE", "Apache-2.0", "src/alu.v", "alu", {}, [],
     "16-bit ALU, 13 operations (logic, shifts, rotates, inc/dec, add/sub) with a 5-bit status word "
     "(carry/overflow conventions of the source, invalid-op, zero, sign)",
     "NEW family (Benedikt Muehlbachler, JKU; TinyTapeout tt06 project tt_um_calculator_muehlbb); conservative course group "
     "'jku-tt' proposed", ["moderate"],
     "36 inputs, 21 outputs; carry definitions for inc/dec are unusual and must be described exactly as written"),
]
# F1 output-length and F2 checker-cost flags, decided before any model run
FLAGS = {
    "c910_pmp_comp_hit": {"F1_output_length": "low: compact correct form ~15-25 lines (NAPOT mask from trailing ones); "
                          "the reference spells the mask as a 29-row casez, which a model may copy (~1.2k tokens)",
                          "F2_checker_cost": "low: 28-bit subtract and masked compare"},
    "cva5_fp_sticky": {"F1_output_length": "low: compact form ~5-10 lines (OR of in & ((1<<sh)-1), all-ones beyond width)",
                       "F2_checker_cost": "unknown/medium: the reference builds 2048-bit padded tiers; Yosys time and memory "
                                          "are what the probe measures (elapsed_s); no multiplier"},
    "uhd_fixed_to_float": {"F1_output_length": "low: compact form ~20-30 lines", "F2_checker_cost": "low"},
    "jku_alu16_flags": {"F1_output_length": "moderate: compact form ~50-70 lines (~700-900 tokens), well under 2048",
                        "F2_checker_cost": "low: 16-bit add/sub/compare, no multiplier"},
}

def write_new(dst, data):
    if dst.exists():
        if dst.read_bytes() != data:
            raise SystemExit(f"refusing to overwrite different bytes: {dst}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)

def main():
    refs = SA.verilogeval_refs()
    r7 = {c["id"]: c for c in json.loads(R7SHORT.read_text())["candidates"]}
    out = []
    for cid in CARRY:
        c = json.loads(json.dumps(r7[cid]))
        for f in c["files"]:
            data = (R7DIR / f["local_file"]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == f["sha256"], cid
            write_new(HERE / f["local_file"], data)
        lic = (R7DIR / c["repository_licence_file"]).read_bytes()
        write_new(HERE / c["repository_licence_file"], lic)
        c["origin"] = "r7 carry-over: same pinned bytes as vs-source-r7/probe_shortlist_r7.json"
        c.update(FLAGS[cid])
        if cid == "uhd_fixed_to_float":
            c["rejection_rule"] = ("if any pinned dependency fails the probe (e.g. binary_encoder has no WIDTH parameter but "
                                   "priority_encoder passes .WIDTH), REJECT; do not patch upstream logic")
        out.append(c)
    for cid, proj, clone, url, commit, lic, repo_lic, top_path, top, params, support, fn, fam, flags, note in NEW:
        files = []
        for p, role in support + [(top_path, "top")]:
            data = (clone / p).read_bytes()
            dst = PIN / proj / commit[:12] / p
            write_new(dst, data)
            files.append({"path": p, "role": role, "local_file": str(dst.relative_to(HERE)),
                          "sha256": hashlib.sha256(data).hexdigest(), "license_header": SA.license_header(data.decode(errors="replace"))})
        write_new(PIN / proj / commit[:12] / lic, (clone / lic).read_bytes())
        text = (PIN / proj / commit[:12] / top_path).read_text(errors="replace")
        ov = SA.overlap(text, refs)
        kw = [k for k in SA.KEYWORDS if k in (top_path + " " + proj + " " + top).lower()]
        c = {"id": cid, "project": proj, "url": url, "commit": commit, "repository_licence": repo_lic,
             "repository_licence_file": str((PIN / proj / commit[:12] / lic).relative_to(HERE)), "files": files,
             "top": top, "params": params, "function_class": fn, "grouping": fam, "flags": flags, "probe_note": note,
             "origin": "r8 (TinyTapeout tt06 upstream, A1 metadata filter)",
             "verilogeval_overlap": {"normalised_hash_matches": ov["normalised_hash_matches"],
                                     "top_token_similarity": ov["top_token_similarity"][:1], "keywords": kw}}
        c.update(FLAGS[cid])
        out.append(c)
    doc = {"schema": "tool_probe_shortlist/v2", "audit_id": "r8", "date": "2026-11-02",
           "author": "Claude (AI); no Icarus/Yosys in this workspace; not human-reviewed",
           "status": "AWAITING REAL-TOOL CHECKS -- none of these is qualified, described, packaged or reviewed",
           "set_aside_r7": {k: "borderline-trivial (H1); record kept in vs-source-r7/work/source_wave_r7/probe_shortlist_r7.json "
                               "and hand_reads_r7.json; not probed in r8" for k in SET_ASIDE},
           "candidates": out}
    (HERE / "probe_shortlist_r8.json").write_text(json.dumps(doc, indent=1) + "\n")
    for c in out:
        print(c["id"], [f["sha256"][:12] for f in c["files"]], c["verilogeval_overlap"]["top_token_similarity"])

if __name__ == "__main__":
    main()
