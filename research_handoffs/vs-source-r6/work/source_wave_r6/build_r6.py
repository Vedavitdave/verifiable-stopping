"""Builds the r6 wave from gen_r6.py: pins sources (top + support files + repository licence), writes the r6 registry
and offline screen, task specs and v5 packages. New paths only (refuses to overwrite different content).
No model calls, no tool runs. Needs the support_files/v1 packager (vs-multifile patch) for the four multi-file tasks."""
import json, pathlib, shutil, sys
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "verilog_eval_demo"))
from verilog_eval_demo import task_packager as TP
from verilog_eval_demo import source_audit as SA

PKG_DIR = HERE / "packages_v5"
SPEC_OUT = HERE / "specs"

def write_new(path, text):
    path = pathlib.Path(path)
    if path.exists():
        if path.read_text() != text:
            raise SystemExit(f"refusing to overwrite different content: {path}")
        return "unchanged"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return "written"

def pin(g, tid, path):
    repo = g.SRC[tid][0]
    dst = SA.PIN_ROOT / repo[2] / repo[1][:12] / path
    src = None
    for c in g.CLONES:
        if (c / repo[0] / path).is_file():
            src = c / repo[0] / path
            break
    if dst.exists():
        if src is not None and dst.read_bytes() != src.read_bytes():
            raise SystemExit(f"pinned file differs from the clone: {dst}")
    else:
        if src is None:
            raise SystemExit(f"no clone holds {repo[0]}/{path}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    base = dst.parents[len(pathlib.PurePosixPath(path).parts) - 1]
    if src is not None:
        cbase = src.parents[len(pathlib.PurePosixPath(path).parts) - 1]
        for licf in ("LICENSE", "COPYING", "LICENSE.md", "LICENSE.txt"):
            if (cbase / licf).is_file() and not (base / licf).exists():
                shutil.copy2(cbase / licf, base / licf)
    return dst

def main(g, checks):
    reg = {"schema": "source_audit/v1", "audit_id": "source-audit-r6",
           "declared": "2026-10-28: declared in work/source_wave_r6/declaration_r6.json (with amendments A1-A3) before "
                       "screening; candidates chosen from the S1-S4 enumerations (enum_*.json) and hand reads (hand_reads_r6.json)",
           "repos": {}, "candidates": []}
    pins, out = {}, {}
    for tid, (repo, path, top, params, support) in g.SRC.items():
        dst = pin(g, tid, path)
        sup = []
        for spath, role in support:
            sp = pin(g, tid, spath)
            hdr = SA.license_header(sp.read_text())
            sup.append({"path": spath, "local_file": str(sp.relative_to(ROOT)), "sha256": TP.sha256_file(sp), "role": role,
                        "license_evidence": f"per-file header ({', '.join(hdr)}); repository licence {repo[4]}"})
        aid = tid.upper().replace("_", "-")
        reg["repos"][repo[2]] = {"source": "GitHub", "url": repo[3], "commit": repo[1], "license": repo[4], "license_evidence": repo[5]}
        reg["candidates"].append({"id": aid, "project": "github:" + repo[2], "repo": repo[2], "path": path, "top": top,
                                  "defaults": params, "input_bits": sum(w for _, d, w in g.IFACE[tid] if d == "input"),
                                  "function": tid.replace("_", " "), "family": g.FAMILY_FN[tid], "manual_flags": [],
                                  "relationship_group": repo[6], "note": repo[7],
                                  "support_files": [s["path"] for s in sup]})
        pins[aid] = TP.sha256_file(dst)
        out[tid] = {"aid": aid, "local_file": str(dst.relative_to(ROOT)), "sha256": pins[aid], "support": sup}
    for tid, (repo, path, top, params, support) in g.SRC.items():
        for lp in getattr(g, "EXTRA_LICENCE_FILES", {}).get(repo[2], []):
            pin(g, tid, lp)
    write_new(HERE / "r6_candidates.json", json.dumps(reg, indent=1) + "\n")
    write_new(HERE / "r6_pinned.json", json.dumps(pins, indent=1, sort_keys=True) + "\n")
    with mock.patch.object(SA, "SPEC_DIR", HERE):
        res = SA.offline("r6")
    status = {r["id"]: (r["status"], r["reasons"], r["reference_language_violations"]) for r in res["rows"]}
    report = {"offline": status, "specs": {}, "packages": {}}
    for tid, (repo, path, top, params, support) in g.SRC.items():
        o = out[tid]
        ref = {"top": top, "parameters": params, "core_module_name": "pkg_" + tid + "_core",
               "wrapper_note": ("Unmodified upstream files (support_files/v1), renamed top, zero-based wrapper; shipped "
                                "parameter defaults fixed explicitly." if o["support"] else
                                "Unmodified upstream source, renamed top, zero-based wrapper; shipped parameter defaults fixed explicitly.")}
        if o["support"]:
            ref["support_files"] = o["support"]
        spec = {"schema": "task_spec/v1", "task_id": tid,
                "provenance": {"source": "GitHub", "project": repo[2], "project_url": repo[3], "commit": repo[1], "audit_id": o["aid"],
                               "upstream_file": path, "local_file": o["local_file"], "source_sha256": o["sha256"], "license": repo[4],
                               "license_evidence": repo[5], "screening_record": "work/source_wave_r6/r6_offline.json",
                               "relationship_group": repo[6], "relationship_note": repo[7]},
                "reference": ref,
                "interface": [{"name": n, "direction": d, "width": w} for n, d, w in g.IFACE[tid]],
                "description": g.D[tid],
                "test": {"max_random_vectors": 512, "rule": "vector_rule/v1 directed patterns then 512 seeded random inputs",
                         "seed_rule": "int(sha256(task_id).hexdigest()[:8], 16)"},
                "gate": {"solver_timeout_s": 60, "wall_timeout_s": 120, "expected_parameters": {}},
                "formal_available_at_evaluation": True, "validation_candidates": [],
                "description_audit": {"ai_reviews": [], "human_review": {"status": "pending", "reviewer": None, "date": None},
                                      "scope": "binary inputs only", "scope_check": g.SCOPE[tid], "draft_model_check": checks[tid]},
                "validation_note": "Candidates and Python-model predictions fixed before any tool run (r6). Injected bugs are "
                                   "validation controls only; live collection starts from descriptions."}
        vectors, _, _ = TP.test_vectors(spec, "v5")
        ws = [w for _, d, w in g.IFACE[tid] if d == "input"]
        def vals(v):
            x = int(v, 2); r = []; s = sum(ws)
            for w in ws:
                s -= w; r.append((x >> s) & ((1 << w) - 1))
            return r
        V = [vals(v) for v in vectors]
        for cid, exp, kind, desc, code, model in g.CAND[tid]:
            c = {"id": cid, "expect": exp, "kind": kind, "description": desc, "code": code}
            n = sum(tuple(model(*v)) != tuple(g.REF[tid](*v)) for v in V)
            if exp == "wrong":
                c["predicted_exposure"] = {"v5_vectors_distinguishing": n, "basis": "Python models, not tool evidence"}
                if n == 0:
                    c["predicted_exposure"]["expected_outcome"] = "passes the pinned vectors; only the formal check should reject it"
            else:
                assert n == 0, (tid, cid, n)
            spec["validation_candidates"].append(c)
        texts = [(ROOT / o["local_file"]).read_text()] + [(ROOT / s["local_file"]).read_text() for s in o["support"]]
        audit = TP.audit_description(spec, "\n".join(texts))
        sp = SPEC_OUT / f"{tid}.json"
        report["specs"][tid] = {"spec": str(sp.relative_to(ROOT)), "vectors": len(vectors), "description_audit": audit,
                                "wrong_vectors": {c["id"]: c.get("predicted_exposure", {}).get("v5_vectors_distinguishing")
                                                  for c in spec["validation_candidates"]}}
        write_new(sp, json.dumps(spec, indent=1) + "\n")
        if audit["passed"]:
            m = TP.build(sp, PKG_DIR, version="v5")
            report["packages"][tid] = {"files": sorted(m["files"]), "wrapper_rule": m.get("wrapper_rule", {}).get("rule"),
                                       "support_files": bool(m.get("support_files")), "manifest_files": m["files"]}
        else:
            report["packages"][tid] = "NOT BUILT (description audit failed)"
    (HERE / "build_r6_report.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({"offline": {k: v[0] for k, v in status.items()},
                      "audit": {t: s["description_audit"]["passed"] for t, s in report["specs"].items()},
                      "wrong_vectors": {t: s["wrong_vectors"] for t, s in report["specs"].items()}}, indent=1))
