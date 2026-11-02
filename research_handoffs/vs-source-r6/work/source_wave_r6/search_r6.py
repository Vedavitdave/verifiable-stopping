"""r6 enumerator: identical rules to search_r5.py (A1-A7); only the repository root, the clone directory (argv[1]) and the output path (argv[2]) are parameters."""
import json, math, pathlib, re, subprocess, sys, hashlib
REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "verilog_eval_demo"))
import source_audit as SA
GH = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path.home() / "a3/gh5"
SKIP = {"tb", "tbs", "test", "tests", "testbench", "sim", "sims", "bench", "verif", "dv", "formal", "fv", "lint",
        "examples", "example", "doc", "docs", "scripts", "vendor", "third_party"}
KW = set("""module endmodule input output inout wire reg logic assign always always_comb if else case casez casex endcase
begin end function endfunction generate endgenerate for genvar localparam parameter integer typedef return default
unique priority signed unsigned bit int byte struct enum packed task endtask while repeat forever automatic const var
interface modport import export assert property""".split())
refs = SA.verilogeval_refs()

# r5 (proposal, not adopted in source_audit.py): also recognise short per-file statements such as
# "License:  MIT (see LICENSE file in OH! repository)". Rows accepted only by this pattern are tagged.
_LIC_EXTRA = re.compile(r"License:\s+(MIT|Apache|BSD|ISC|GPL|LGPL|Solderpad|CERN)", re.I)
def lic(t):
    h = SA.license_header(t)
    if h:
        return h
    m = _LIC_EXTRA.search(t[:3000])
    return ["short_statement:" + m.group(0)] if m else []


def evalw(expr, params):
    e = expr
    for _ in range(4):
        e = re.sub(r"\b([A-Za-z_]\w*)\b", lambda m: str(params[m.group(1)]) if m.group(1) in params else m.group(1), e)
    e = e.replace("$clog2", "clog2")
    e = re.sub(r"(\d+)?'[sS]?[dD](\d+)", r"\2", e)
    e = re.sub(r"(\d+)?'[sS]?[hH]([0-9a-fA-F_]+)", lambda m: str(int(m.group(2).replace("_", ""), 16)), e)
    e = re.sub(r"(\d+)?'[sS]?[bB]([01_]+)", lambda m: str(int(m.group(2).replace("_", ""), 2)), e)
    e = e.replace("/", "//")
    if re.search(r"[A-Za-z_]", e.replace("clog2", "")):
        return None
    try:
        return int(eval(e, {"clog2": lambda x: max(0, math.ceil(math.log2(x))) if x > 0 else 0}))
    except Exception:
        return None

def ports(code):
    params = {}
    for m in re.finditer(r"\b(?:parameter|localparam)\b([^;)]*?)(?=;|\)\s*\(|\)\s*;)", code):
        for part in re.split(r",(?![^\[\(\{]*[\]\)\}])", m.group(1)):
            mm = re.match(r"\s*(?:parameter|localparam)?\s*(?:int(?:eger)?|unsigned|logic|bit|\[[^\]]*\]|\s)*\s*([A-Za-z_]\w*)\s*=\s*(.+)", part, re.S)
            if mm:
                v = evalw(mm.group(2).strip(), params)
                if v is not None:
                    params[mm.group(1)] = v
    res, unknown = [], False
    for m in re.finditer(r"\b(input|output|inout)\b((?:\s*(?:wire|reg|logic|signed|unsigned|var|bit))*)\s*((?:\[[^\]]+\]\s*)*)([A-Za-z_][\w\s,]*?)(?=[;)]|,\s*(?:input|output|inout)\b|$)", code):
        d, dims, names = m.group(1), m.group(3), [n.strip() for n in m.group(4).split(",") if n.strip()]
        w = 1
        for dm in re.findall(r"\[([^\]]+)\]", dims):
            if ":" not in dm:
                unknown = True; w = None; break
            a, b = dm.split(":", 1)
            va, vb = evalw(a, params), evalw(b, params)
            if va is None or vb is None:
                unknown = True; w = None; break
            w *= abs(va - vb) + 1
        for n in names:
            if re.fullmatch(r"[A-Za-z_]\w*", n):
                res.append((n, d, w))
    return res, unknown, params

def _main():
    rows = []
    if __name__ != "__main__": pass
    for repo in sorted(p for p in GH.iterdir() if p.is_dir() and (p / ".git").exists()):
        head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        if not head:
            continue
        for f in sorted(list(repo.rglob("*.v")) + list(repo.rglob("*.sv"))):
            rel = f.relative_to(repo)
            segs = {s.lower() for s in rel.parts[:-1]}
            nm = f.name.lower()
            if segs & SKIP or ".git" in rel.parts or re.search(r"(_tb|tb_|_test|test_)", nm):
                continue
            try:
                t = f.read_text(errors="replace")
            except Exception:
                continue
            st = SA.strip_comments(t)
            mods = re.findall(r"^\s*module\s+(\w+)", st, re.M)
            r = {"repo": repo.name, "commit": head, "path": str(rel), "modules": mods}
            reasons, deps = [], []
            if len(mods) != 1:
                reasons.append("A1 modules=%d" % len(mods))
            if re.search(r"posedge|negedge|always_ff|always_latch|\binitial\b", st):
                reasons.append("A2 sequential/initial")
            n = SA.logic_lines(t); r["logic_lines"] = n
            if not 10 <= n <= 150:
                reasons.append("A3 size %d" % n)
            if reasons:
                r["status"] = "auto_excluded"; r["reasons"] = reasons; rows.append(r); continue
            inc = re.findall(r"`include\s+\"([^\"]+)\"", st)
            pk = sorted(set(re.findall(r"\b(\w+)::", st)) | set(re.findall(r"\bimport\s+(\w+)\s*::", st)))
            body = st.split(";", 1)[1] if ";" in st else st
            sub = sorted({m.group(1) for m in re.finditer(r"^\s*([A-Za-z_]\w*)\b\s*(?:#\s*\(|[A-Za-z_]\w*\s*\()", body, re.M)
                          if m.group(1) not in KW and m.group(1) not in ("case", "casez", "casex", "if", "for", "while", "else")})
            local_macros = set(re.findall(r"`define\s+(\w+)", st))
            macros = sorted(set(re.findall(r"`(?!include|define|ifdef|ifndef|endif|else|elsif|timescale|default_nettype|resetall|undef)(\w+)", st)) - local_macros)
            if inc: deps.append("include:" + ",".join(inc))
            if pk: deps.append("package:" + ",".join(pk))
            if sub: deps.append("submodule:" + ",".join(sub))
            if macros: deps.append("macro:" + ",".join(macros))
            pr, unknown, params = ports(st)
            ib = None if unknown else sum(w for _, d, w in pr if d == "input")
            ob = None if unknown else sum(w for _, d, w in pr if d == "output")
            r.update({"input_bits": ib, "output_bits": ob, "ports": pr, "params": params, "deps": deps,
                      "license_header": lic(t)})
            ov = SA.overlap(t, refs)
            top = ov["top_token_similarity"][0][0] if ov["top_token_similarity"] else 0
            r["overlap_top"] = top
            kw = [k for k in SA.KEYWORDS if k in (str(rel) + " " + repo.name + " " + " ".join(mods)).lower()]
            r["norm_sha"] = hashlib.sha256(SA.norm_module(t).encode()).hexdigest()[:16]
            if ov["normalised_hash_matches"] or top >= SA.SIM_EXCLUDE or kw:
                r["status"] = "excluded_benchmark"; r["reasons"] = ["A6 overlap %s %s" % (top, kw)]
            elif not r["license_header"]:
                r["status"] = "excluded_licence"; r["reasons"] = ["A5 no per-file licence"]
            elif ib is None:
                r["status"] = "hand_read_width"; r["reasons"] = ["A4 width unknown"]
            elif ib > 64:
                r["status"] = "over_input_bound"; r["reasons"] = ["A4 %d input bits at defaults" % ib]
            elif ib == 0 or ob == 0:
                r["status"] = "auto_excluded"; r["reasons"] = ["no inputs or outputs parsed"]
            elif deps and any(not x.startswith("macro:") for x in deps) or (deps and any(x.startswith("macro:") for x in deps)):
                r["status"] = "dependency_blocked"; r["reasons"] = deps
            else:
                r["status"] = "shape_eligible"; r["reasons"] = []
            rows.append(r)
    # vendored duplicates: same normalised text in several repos
    by = {}
    for r in rows:
        if r.get("norm_sha") and r["status"] != "auto_excluded":
            by.setdefault(r["norm_sha"], []).append(r)
    for g in by.values():
        if len({x["repo"] for x in g}) > 1:
            for x in g[1:]:
                x["duplicate_of"] = g[0]["repo"] + "/" + g[0]["path"]
    out = pathlib.Path(sys.argv[2])
    out.write_text(json.dumps(rows, indent=1))
    from collections import Counter
    print(Counter(r["status"] for r in rows))
    print(Counter(r["repo"] for r in rows if r["status"] == "shape_eligible"))
    print(Counter(r["repo"] for r in rows if r["status"] == "dependency_blocked"))

if __name__ == "__main__":
    _main()
