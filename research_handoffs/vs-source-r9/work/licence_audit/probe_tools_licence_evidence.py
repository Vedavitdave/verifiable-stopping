"""Licence-audit EVIDENCE-ONLY minimal real-tool compatibility probe (D-112 step 2). Needs Icarus Verilog + Yosys (Mac or NSCC).

    python3 probe_tools_licence_evidence.py --repo ~/Documents/URECA/vs-launch-b6-retry

--repo is only READ (its verilog_eval_demo/formal_equivalence.py supplies the pinned checker v3 flow).
Writes probe_results_licence_evidence.json beside this script (refuses to overwrite) and keeps every log under
probe_work_licence_evidence/<candidate>/. No model calls, no packaging, no edits anywhere else.

Per candidate, using the pinned files listed in probe_shortlist_licence_evidence.json:
  0. every file's SHA-256 matches the shortlist (top + every dependency)
  1. assemble ONE reference file in support_files/v1 order (unit_prelude, submodules, top), raw text
  2. iverilog -g2012 -t null -s <top> -P<top>.k=v on that file
  3. checker formal_equivalence/v3 self-equivalence of that file (Yosys read -sv, chparam, hierarchy -check,
     proc -norom, flatten, structural checks, SAT proof), solver 60 s / wall 120 s as in the packages
  4. Icarus X/Z screen: all inputs if <= 16 input bits, else 4,096 seeded random vectors (+ all-0/all-1);
     any x/z output is reported (H3 evidence from the real simulator)
PASS = stages 0-4 all clean. PASS means only "both real tools accept and self-prove this source with these
parameters"; it is NOT task qualification (no description, controls or package exist yet).
"""
import argparse, hashlib, json, pathlib, random, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True, help="checkout providing verilog_eval_demo/formal_equivalence.py (read only)")
ap.add_argument("--only", nargs="*", help="candidate ids (default: all)")
a = ap.parse_args()
sys.path.insert(0, str(pathlib.Path(a.repo).expanduser().resolve() / "verilog_eval_demo"))
import formal_equivalence as FE
import shutil
missing = [t for t in ("iverilog", "vvp", "yosys") if not shutil.which(t)]
if missing:
    raise SystemExit(f"real tools missing: {missing}; this probe must run where Icarus and Yosys are installed")

out = HERE / "probe_results_licence_evidence.json"
if out.exists():
    raise SystemExit(f"{out} exists; not overwritten (move it aside to rerun)")
shortlist = json.loads((HERE / "probe_shortlist_licence_evidence.json").read_text())
work = HERE / "probe_work_licence_evidence"
work.mkdir(exist_ok=True)
ORDER = {"unit_prelude": 0, "include": 0, "package": 1, "submodule": 2, "top": 3}


def xz_screen(src, top, iface, params, wdir):
    ins = [(p, v["width"]) for p, v in iface.items() if v["direction"] == "input"]
    outs = [p for p, v in iface.items() if v["direction"] == "output"]
    n = sum(w for _, w in ins)
    if n <= 16:
        vecs = list(range(1 << n)); mode = "exhaustive"
    else:
        rng = random.Random(7)
        vecs = [0, (1 << n) - 1] + [rng.getrandbits(n) for _ in range(4096)]; mode = "random-4096+corners"
    decl, inst = FE._tb_declarations(iface, top, params or None)
    (wdir / "vectors.txt").write_text("".join(format(v, f"0{n}b") + "\n" for v in vecs))
    tb = wdir / "xz_tb.v"
    tb.write_text("module tb;\n" + "\n".join(decl) + f"\n  reg [{n-1}:0] vec; integer fd, r;\n{inst}\n"
                  "  initial begin\n"
                  f'    fd = $fopen("{wdir / "vectors.txt"}", "r");\n'
                  "    while (!$feof(fd)) begin\n"
                  '      r = $fscanf(fd, "%b\\n", vec);\n'
                  f"      if (r == 1) begin {{{', '.join(p for p, _ in ins)}}} = vec;\n"
                  f'        #1 $display("V %b", {{{", ".join(outs)}}}); end\n'
                  "    end\n    $finish;\n  end\nendmodule\n")
    sim = wdir / "xz.vvp"
    p = subprocess.run(["iverilog", "-g2012", "-o", str(sim), str(tb), str(src)], capture_output=True, text=True, timeout=300)
    if p.returncode:
        return {"ok": False, "stage": "xz_compile", "stderr": p.stderr[-800:]}
    p = subprocess.run(["vvp", "-n", str(sim)], capture_output=True, text=True, timeout=900)
    lines = [l[2:] for l in p.stdout.splitlines() if l.startswith("V ")]
    bad = sum(1 for l in lines if set(l) - {"0", "1"})
    return {"ok": p.returncode == 0 and len(lines) == len(vecs) and bad == 0, "mode": mode, "input_bits": n,
            "vectors": len(lines), "expected_vectors": len(vecs), "vectors_with_x_or_z": bad}


rows = []
for c in shortlist["candidates"]:
    if a.only and c["id"] not in a.only:
        continue
    r = {"id": c["id"], "top": c["top"], "params": c["params"], "flags": c["flags"]}
    wdir = work / c["id"]; wdir.mkdir(exist_ok=True)
    bad = [f["path"] for f in c["files"] if hashlib.sha256((HERE / f["local_file"]).read_bytes()).hexdigest() != f["sha256"]]
    if bad:
        r.update(ok=False, stage="sha256", detail=bad); rows.append(r); continue
    parts = []
    for f in sorted(c["files"], key=lambda f: ORDER[f["role"]]):     # stable: keeps listed submodule order
        parts.append(f"// ---- licence-evidence probe: {f['role']} {f['path']} sha256 {f['sha256']}\n" + (HERE / f["local_file"]).read_text())
    ref = wdir / "reference_assembled.sv"
    ref.write_text("\n".join(parts))
    r["assembled_sha256"] = hashlib.sha256(ref.read_bytes()).hexdigest()
    P = [f"-P{c['top']}.{k}={v}" for k, v in c["params"].items()]
    p = subprocess.run(["iverilog", "-g2012", "-t", "null", "-s", c["top"], *P, str(ref)], capture_output=True, text=True, timeout=300)
    r["iverilog"] = {"exit": p.returncode, "stderr": p.stderr[-1500:]}
    if p.returncode:
        r.update(ok=False, stage="iverilog"); rows.append(r); continue
    t0 = time.monotonic()
    er = FE.check_equivalence(ref, ref, c["top"], c["params"] or None, wdir / "fe", checker=FE.CHECKER_V3)
    r["self_equivalence"] = {"result": er.result, "reason": er.reason, "error": (er.error or "")[:1500],
                             "elapsed_s": round(time.monotonic() - t0, 3), "interface": er.interface}
    if er.result != FE.EQUIVALENT or not er.interface:
        r.update(ok=False, stage="yosys_self_equivalence"); rows.append(r); continue
    r["xz_screen"] = xz_screen(ref, c["top"], er.interface, c["params"], wdir)
    r["ok"] = r["xz_screen"]["ok"]
    r["stage"] = "done" if r["ok"] else "xz_screen"
    rows.append(r)
    print(c["id"], r["stage"], flush=True)

res = {"schema": "tool_probe_results/v1", "audit_id": "r9-licence-audit-evidence", "tool_versions": FE.tool_versions(),
       "checker": FE.CHECKER_V3, "passed": [x["id"] for x in rows if x.get("ok")],
       "failed": {x["id"]: x["stage"] for x in rows if not x.get("ok")}, "rows": rows,
       "meaning": "PASS = both real tools accept and self-prove the pinned source with these parameters and the "
                  "simulator shows no x/z outputs on the screened vectors. NOT task qualification."}
out.write_text(json.dumps(res, indent=1, default=str) + "\n")
print(json.dumps({"passed": res["passed"], "failed": res["failed"]}, indent=1))
