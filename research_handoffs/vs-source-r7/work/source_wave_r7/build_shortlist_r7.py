"""r7: pin the shortlisted sources (top + every dependency + repository licence) and write
probe_shortlist_r7.json. Steps 1-2 of D-112 only. No description, control or package is written.
New paths only; refuses to overwrite different bytes. Run from the repository root of a copy:
    python3 work/source_wave_r7/build_shortlist_r7.py
"""
import hashlib, json, pathlib, shutil, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "verilog_eval_demo"))
import source_audit as SA

PIN = HERE / "external_sources_new" / "source_audit"     # mirrors external_sources/source_audit/<project>/<commit12>/
R6 = pathlib.Path("/home/claude/r6/clones")
R7 = pathlib.Path("/home/claude/r7/clones_a1")
REPOS = {  # project: (clone dir, url, 40-char commit, repository licence file, repository licence)
    "openc910": (R6 / "s4/T-head-Semi_openc910", "https://github.com/T-head-Semi/openc910",
                 "b91c90914c19f114d35c8f6b73408eb241ed847c", "LICENSE", "Apache-2.0"),
    "cva5": (R6 / "s4/openhwgroup_cva5", "https://github.com/openhwgroup/cva5",
             "2acf79fa87a94869eb8650c9b5805f14a7d3d9f8", "LICENSE", "Apache-2.0"),
    "uhd": (R6 / "up/EttusResearch_uhd", "https://github.com/EttusResearch/uhd",
            "d1be63490e3f3df22ff2f4ea1315f9aada468562", "LICENSE.md", "GPL-3.0 (host) / LGPL-3.0-or-later per FPGA file (SPDX)"),
    "adams-bridge": (R6 / "s4b/chipsalliance_adams-bridge", "https://github.com/chipsalliance/adams-bridge",
                     "1e4b5f8a82d6552e742bfd00e03af51ad15fb81a", "LICENSE", "Apache-2.0"),
    "jt51": (R6 / "s1/jotego_jt51@2ca6601e6e69", "https://github.com/jotego/jt51",
             "2ca6601e6e69e1a3a529920506ee0657ccd30513", "LICENSE", "GPL-3.0"),
    "cnn-accelerator": (R7 / "8krisv_cnn-accelerator", "https://github.com/8krisv/cnn-accelerator",
                        "516c8a5c5e6f0b9949bef6a7f396733d298fa0e1", "LICENSE", "GPL-3.0"),
}
C910 = "C910_RTL_FACTORY/gen_rtl/"
# id, project, top file, top module, fixed parameters, [(support path, role)], function class, family/relationship, flags
CANDS = [
    ("c910_pmp_comp_hit", "openc910", C910 + "pmp/rtl/ct_pmp_comp_hit.v", "ct_pmp_comp_hit", {},
     [(C910 + "cpu/rtl/cpu_cfig.h", "unit_prelude")],
     "RISC-V PMP address match: OFF/TOR/NA4/NAPOT with NAPOT mask from trailing ones (NA4 hard-wired 0 in C910)",
     "family:thead (openc906 + openc910); openc910 3/4", ["strong"],
     "uses `PA_WIDTH (=40) from cpu_cfig.h, which the file does not `include: supplied as a define-only unit_prelude"),
    ("cva5_fp_sticky", "cva5", "core/execution_units/fp_unit/fp_sticky_tracking.sv", "fp_sticky_tracking",
     {"INPUT_WIDTH": 24, "SHIFT_WIDTH": 11}, [],
     "sticky bit of a logical right shift (OR of the bits shifted out, shift amounts beyond the width included)",
     "family:cva5-sfu; cva5 2/4", ["strong", "probe-risk"],
     "'{default: '0} on an unpacked array, int loop variables, 32'() cast, $clog2; 2048-bit padded tiers (Yosys size/time risk)"),
    ("uhd_fixed_to_float", "uhd", "fpga/usrp3/lib/vita_200/xxs_to_xxf.v", "xxs_to_xxf", {"FBITS": 32, "QWIDTH": 16},
     [("fpga/usrp3/lib/control/priority_encoder_one_hot.v", "submodule"),
      ("fpga/usrp3/lib/control/binary_encoder.v", "submodule"),
      ("fpga/usrp3/lib/control/priority_encoder.v", "submodule")],
     "Q15 to IEEE-754 single conversion with leading-one normalisation",
     "family:ettus; uhd 3/4; RELATED: the inverse direction of the collected uhd_float_to_fixed", ["strong", "related", "probe-risk"],
     "priority_encoder.v instantiates binary_encoder with .WIDTH(...) but binary_encoder's parameter is SIZE; "
     "all four files `define log2 identically (redefinition). Uses all 3 support-file slots."),
    ("abr_ntt_div2", "adams-bridge", "src/ntt_top/rtl/ntt_div2.sv", "ntt_div2", {"REG_SIZE": 23}, [],
     "halving modulo the ML-DSA prime q = 8380417 (x/2 if even, (x+1)/2 + (q-1)/2 if odd, wrapped to 23 bits)",
     "family:adams-bridge; adams-bridge 2/4; no abr_params_pkg import", ["H1-borderline"],
     "one conditional add; PRIME/PRIME_DIV2_ODD left at shipped defaults"),
    ("abr_rej_bounded2", "adams-bridge", "src/rej_bounded/rtl/rej_bounded2.sv", "rej_bounded2",
     {"REJ_SAMPLE_W": 24, "REJ_VALUE": 15}, [],
     "ML-DSA bounded rejection: valid if sample < 15, value = sample mod 5 (via a subtraction trick)",
     "family:adams-bridge; adams-bridge 3/4", ["H1-borderline", "tiny"],
     "5 input bits (exhaustive); a model can write `%5`, so low difficulty"),
    ("c910_compressor_42", "openc910", C910 + "common/rtl/compressor_42.v", "compressor_42", {"B_SIZE": 8}, [],
     "bitwise 4:2 carry-save compressor with a specific carry-out convention",
     "family:thead; openc910 4/4 if taken with c910_pmp_comp_hit", ["H1-borderline"],
     "per-bit two chained full adders; family thead would reach 8"),
    ("cnn_calc_unit", "cnn-accelerator", "hardware/rtl/CALC_UNIT.v", "CALC_UNIT",
     {"BITWIDTH_MAX_IF_SIZE": 22, "BITWIDTH_MAX_W_SIZE": 9, "BITWIDTH_IF_ROWS": 10, "BITWIDTH_IF_COLUMS": 11,
      "BITWIDTH_IF_CHANNELS": 2, "BITWIDTH_W_ROWS": 4, "BITWIDTH_W_COLUMS": 4, "BITWIDTH_STRIDE": 4}, [],
     "CNN layer size bookkeeping: five product-minus-one values with truncation to fixed widths",
     "NEW family (8krisv); student project; OpenRTLSet lead from r6", ["H1-borderline", "new-family"],
     "products truncated to output widths must be described exactly"),
    ("jt51_mod", "jt51", "hdl/jt51_mod.v", "jt51_mod", {}, [],
     "YM2151 algorithm routing: which modulation inputs each operator uses for the 8 connection algorithms",
     "family:jotego (jt12 + jt51; 6 collected); jt51 3/4", ["H1-borderline", "small"],
     "7 input bits; default X branch unreachable (3-bit case is full)"),
]

def write_new(dst: pathlib.Path, data: bytes):
    if dst.exists():
        if dst.read_bytes() != data:
            raise SystemExit(f"refusing to overwrite different bytes: {dst}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)

def pin(project, path):
    clone, url, commit, lic, _ = REPOS[project]
    src = clone / path
    data = src.read_bytes()
    dst = PIN / project / commit[:12] / path
    write_new(dst, data)
    write_new(PIN / project / commit[:12] / lic, (clone / lic).read_bytes())
    return dst, hashlib.sha256(data).hexdigest()

def main():
    refs = SA.verilogeval_refs()
    out = []
    for cid, proj, top_path, top, params, support, fn, fam, flags, note in CANDS:
        clone, url, commit, lic, repo_lic = REPOS[proj]
        files = []
        for p, role in support + [(top_path, "top")]:
            dst, sha = pin(proj, p)
            text = dst.read_text(errors="replace")
            files.append({"path": p, "role": role, "local_file": str(dst.relative_to(HERE)), "sha256": sha,
                          "license_header": SA.license_header(text)})
        top_text = (PIN / proj / commit[:12] / top_path).read_text()
        ov = SA.overlap(top_text, refs)
        kw = [k for k in SA.KEYWORDS if k in (top_path + " " + proj + " " + top).lower()]
        out.append({"id": cid, "project": proj, "url": url, "commit": commit, "repository_licence": repo_lic,
                    "repository_licence_file": str((PIN / proj / commit[:12] / lic).relative_to(HERE)),
                    "files": files, "top": top, "params": params, "function_class": fn, "grouping": fam,
                    "flags": flags, "probe_note": note,
                    "verilogeval_overlap": {"normalised_hash_matches": ov["normalised_hash_matches"],
                                            "top_token_similarity": ov["top_token_similarity"][:1], "keywords": kw}})
    doc = {"schema": "tool_probe_shortlist/v2", "audit_id": "r7", "date": "2026-11-02",
           "author": "Claude (AI); no Icarus/Yosys in this workspace; not human-reviewed",
           "status": "AWAITING REAL-TOOL CHECKS -- none of these is qualified, described, packaged or reviewed",
           "candidates": out}
    (HERE / "probe_shortlist_r7.json").write_text(json.dumps(doc, indent=1) + "\n")
    for c in out:
        print(c["id"], [f["sha256"][:12] for f in c["files"]], c["verilogeval_overlap"]["top_token_similarity"],
              [bool(f["license_header"]) for f in c["files"]])

if __name__ == "__main__":
    main()
