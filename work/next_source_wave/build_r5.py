"""Builds the r5 wave from gen_r5.py: pins sources, writes the r5 registry and offline screen, task specs and v5
packages. New paths only (refuses to overwrite different content). No model calls, no tool runs."""
import hashlib, json, pathlib, shutil, sys
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import source_audit as SA

PKG_DIR = HERE / "packages_v5"   # kept out of external_sources/task_packages: the existing rebuild test expects specs in task_specs
SPEC_OUT = HERE / "specs"
FAMILY = {"j80_scancode_translator": "table", "hazard3_onehot_encode": "encoder", "pulp_divsqrt_iteration": "arithmetic",
          "c906_ifu_pre_decd": "decoder", "c906_fcnvt_xtoh_sh": "shifter", "jt51_pm": "arithmetic", "jt12_eg_step": "control"}

def sha(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def write_new(path, text):
    path = pathlib.Path(path)
    if path.exists():
        if path.read_text() != text:
            raise SystemExit(f"refusing to overwrite different content: {path}")
        return "unchanged"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return "written"

def main(g, checks):
    reg = {"schema": "source_audit/v1", "audit_id": "source-audit-r5",
           "declared": "2026-10-25: declared in work/next_source_wave/declaration_r5.json before screening; candidates "
                       "chosen from the recovered r4 overflow and a new search of 20 clones (search_r5_enumeration.json)",
           "repos": {}, "candidates": []}
    pins, out = {}, {}
    for tid, (cdir, commit, path, top, project, url, lic, ev, group, note) in g.SRC.items():
        src = g.src_path(tid)
        dst = SA.PIN_ROOT / project / commit[:12] / path
        if dst.exists():
            if dst.read_bytes() != src.read_bytes():
                raise SystemExit(f"pinned file differs: {dst}")
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        for licf in ("LICENSE", "COPYING", "LICENSE.md"):
            lp = src.parents[len(pathlib.Path(path).parts) - 1] / licf
            if lp.is_file() and not (dst.parents[len(pathlib.Path(path).parts) - 1] / licf).exists():
                shutil.copy2(lp, dst.parents[len(pathlib.Path(path).parts) - 1] / licf)
        aid = tid.upper().replace("_", "-")
        reg["repos"][project] = {"source": "GitHub", "url": url, "commit": commit, "license": lic, "license_evidence": ev}
        reg["candidates"].append({"id": aid, "project": "github:" + project, "repo": project, "path": path, "top": top,
                                  "defaults": g.PARAMS.get(tid, {}), "input_bits": sum(w for _, d, w in g.IFACE[tid] if d == "input"),
                                  "function": tid.replace("_", " "), "family": FAMILY[tid], "manual_flags": [],
                                  "relationship_group": group, "note": note})
        pins[aid] = sha(dst)
        out[tid] = {"aid": aid, "local_file": str(dst.relative_to(ROOT)), "sha256": pins[aid]}
    write_new(HERE / "r5_candidates.json", json.dumps(reg, indent=1) + "\n")
    write_new(HERE / "r5_pinned.json", json.dumps(pins, indent=1, sort_keys=True) + "\n")
    with mock.patch.object(SA, "SPEC_DIR", HERE):
        res = SA.offline("r5")
    status = {r["id"]: (r["status"], r["reasons"], r["reference_language_violations"]) for r in res["rows"]}
    report = {"offline": status, "specs": {}, "packages": {}}
    for tid, (cdir, commit, path, top, project, url, lic, ev, group, note) in g.SRC.items():
        o = out[tid]
        spec = {"schema": "task_spec/v1", "task_id": tid,
                "provenance": {"source": "GitHub", "project": project, "project_url": url, "commit": commit, "audit_id": o["aid"],
                               "upstream_file": path, "local_file": o["local_file"], "source_sha256": o["sha256"], "license": lic,
                               "license_evidence": ev, "screening_record": "work/next_source_wave/r5_offline.json",
                               "relationship_group": group, "relationship_note": note},
                "reference": {"top": top, "parameters": g.PARAMS.get(tid, {}), "core_module_name": "pkg_" + tid + "_core",
                              "wrapper_note": "Unmodified upstream source, renamed top, zero-based wrapper; shipped parameter defaults fixed explicitly."},
                "interface": [{"name": n, "direction": d, "width": w} for n, d, w in g.IFACE[tid]],
                "description": g.D[tid],
                "test": {"max_random_vectors": 512, "rule": "vector_rule/v1 directed patterns then 512 seeded random inputs",
                         "seed_rule": "int(sha256(task_id).hexdigest()[:8], 16)"},
                "gate": {"solver_timeout_s": 60, "wall_timeout_s": 120, "expected_parameters": {}},
                "formal_available_at_evaluation": True, "validation_candidates": [],
                "description_audit": {"ai_reviews": [], "human_review": {"status": "pending", "reviewer": None, "date": None},
                                      "scope": "binary inputs only", "scope_check": g.SCOPE[tid], "draft_model_check": checks[tid]},
                "validation_note": "Candidates and Python-model predictions fixed before any tool run (r5). Injected bugs are validation "
                                   "controls only; live collection starts from descriptions."}
        vectors, _, _ = TP.test_vectors(spec, "v5")
        ws = [w for _, d, w in g.IFACE[tid] if d == "input"]
        def vals(v):
            x = int(v, 2); r = []; s = sum(ws)
            for w in ws:
                s -= w; r.append((x >> s) & ((1 << w) - 1))
            return r
        for cid, exp, kind, desc, code, model in g.CAND[tid]:
            c = {"id": cid, "expect": exp, "kind": kind, "description": desc, "code": code}
            n = sum(tuple(model(*vals(v))) != tuple(g.REF[tid](*vals(v))) for v in vectors)
            if exp == "wrong":
                c["predicted_exposure"] = {"v5_vectors_distinguishing": n, "basis": "Python models, not tool evidence"}
            else:
                assert n == 0, (tid, cid, n)
            spec["validation_candidates"].append(c)
        audit = TP.audit_description(spec, (ROOT / o["local_file"]).read_text())
        sp = SPEC_OUT / f"{tid}.json"
        report["specs"][tid] = {"spec": str(sp.relative_to(ROOT)), "vectors": len(vectors), "description_audit": audit,
                                "wrong_vectors": {c["id"]: c.get("predicted_exposure", {}).get("v5_vectors_distinguishing")
                                                  for c in spec["validation_candidates"]}}
        write_new(sp, json.dumps(spec, indent=1) + "\n")
        if audit["passed"] and all(c.get("predicted_exposure", {"v5_vectors_distinguishing": 1})["v5_vectors_distinguishing"] > 0
                                   for c in spec["validation_candidates"]):
            m = TP.build(sp, PKG_DIR, version="v5")
            report["packages"][tid] = {"files": sorted(m["files"]), "wrapper_rule": m.get("wrapper_rule", {}).get("rule")}
        else:
            report["packages"][tid] = "NOT BUILT (description audit or vector exposure failed)"
    (HERE / "build_r5_report.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({k: v if k != "specs" else {t: (s["description_audit"]["passed"], s["wrong_vectors"]) for t, s in v.items()}
                      for k, v in report.items()}, indent=1))
