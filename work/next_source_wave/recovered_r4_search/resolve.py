"""Estimate what a small pinned multi-file extension would unlock (D-106 proposal). Scratch analysis only."""
import json, re, pathlib, sys, collections
REPO = pathlib.Path.home() / "mnt/URECA/verifiable-stopping"
sys.path.insert(0, str(REPO / "verilog_eval_demo"))
import source_audit as SA
from enumerate import ports  # noqa
GH = pathlib.Path.home() / "a3/gh"
rows = json.load(open("enumeration.json"))
index = {}
def repo_index(repo):
    if repo in index: return index[repo]
    mods, pkgs, files, defs = {}, {}, {}, {}
    for f in list((GH / repo).rglob("*.v")) + list((GH / repo).rglob("*.sv")) + list((GH / repo).rglob("*.vh")) + list((GH / repo).rglob("*.svh")):
        if ".git" in f.parts: continue
        try: t = f.read_text(errors="replace")
        except Exception: continue
        st = SA.strip_comments(t)
        files.setdefault(f.name, []).append(f)
        for m in re.findall(r"^\s*module\s+(\w+)", st, re.M): mods.setdefault(m, []).append(f)
        for m in re.findall(r"^\s*package\s+(\w+)\s*;", st, re.M): pkgs.setdefault(m, []).append(f)
        for m in re.findall(r"`define\s+(\w+)", st): defs.setdefault(m, []).append(f)
    index[repo] = (mods, pkgs, files, defs)
    return index[repo]
SEQ = re.compile(r"posedge|negedge|always_ff|always_latch|\binitial\b")
VENDOR = re.compile(r"^(BUFG|IBUF|OBUF|IOBUF|STARTUPE2|PLLE2|TS1N|TSDN|BUFR|BUFIO|ALT_)")
out = []
for r in rows:
    if r["status"] not in ("dependency_blocked", "hand_read_width", "over_input_bound") or r.get("duplicate_of"): continue
    if not r.get("deps") or not r.get("license_header"): continue
    mods, pkgs, files, defs = repo_index(r["repo"])
    need = []
    for d in r["deps"]:
        kind, names = d.split(":", 1)
        for n in names.split(","):
            need.append((kind, n.split("/")[-1] if kind == "include" else n))
    support, problems, seen = [], [], set()
    queue = list(need)
    while queue and len(support) <= 6:
        kind, n = queue.pop(0)
        if (kind, n) in seen: continue
        seen.add((kind, n))
        if kind == "submodule" and VENDOR.match(n): problems.append("vendor primitive " + n); continue
        cand = {"include": files.get(n), "package": pkgs.get(n), "submodule": mods.get(n), "macro": defs.get(n)}[kind]
        if not cand: problems.append(f"unresolved {kind} {n}"); continue
        if len(set(cand)) > 1 and kind != "macro": problems.append(f"ambiguous {kind} {n} ({len(set(cand))} files)")
        f = cand[0]
        if f in [x for x, _ in support]: continue
        t = f.read_text(errors="replace"); st = SA.strip_comments(t)
        support.append((f, kind))
        if kind == "submodule" and SEQ.search(st): problems.append(f"sequential submodule {n}")
        if not SA.license_header(t): problems.append(f"no licence in {f.name}")
        if re.search(r"\bassert\b|ASSERT", st) and kind == "include": problems.append(f"assertion-macro include {f.name}")
        for m in re.findall(r"`include\s+\"([^\"]+)\"", st): queue.append(("include", m.split("/")[-1]))
        for m in set(re.findall(r"\b(\w+)::", st)): queue.append(("package", m))
        if kind == "submodule":
            body = st.split(";", 1)[1]
            for m in re.finditer(r"^\s*([A-Za-z_]\w*)\b\s*(?:#\s*\(|[A-Za-z_]\w*\s*\()", body, re.M):
                if m.group(1) in mods: queue.append(("submodule", m.group(1)))
    lines = sum(SA.logic_lines(f.read_text(errors="replace")) for f, _ in support)
    # widths with macros from the support files
    macros = {}
    for f, _ in support:
        for m in re.finditer(r"`define\s+(\w+)\s+([^\n]+)", SA.strip_comments(f.read_text(errors="replace"))):
            macros[m.group(1)] = m.group(2).strip()
    src = SA.strip_comments((GH / r["repo"] / r["path"]).read_text(errors="replace"))
    for _ in range(3):
        src = re.sub(r"`(\w+)", lambda m: "(" + macros[m.group(1)] + ")" if m.group(1) in macros else m.group(0), src)
    pr, unknown, _ = ports(src)
    ib = None if unknown else sum(w for _, d, w in pr if d == "input")
    nfiles = len(support)
    if problems: cls = "still_blocked"
    elif nfiles > 3 or lines > 300: cls = "too_many_support_files"
    elif ib is not None and ib > 64: cls = "unlocked_but_over_input_bound"
    elif ib is None: cls = "unlocked_width_needs_hand_read"
    else: cls = "unlocked"
    out.append({"repo": r["repo"], "path": r["path"], "own_lines": r["logic_lines"], "support": [str(f.relative_to(GH / r["repo"])) + f" ({k})" for f, k in support],
                "support_lines": lines, "input_bits": ib, "problems": problems[:4], "class": cls})
json.dump(out, open("multifile_estimate.json", "w"), indent=1)
c = collections.Counter(o["class"] for o in out); print(c)
print(collections.Counter(o["repo"] for o in out if o["class"] == "unlocked"))
pc = collections.Counter(p.split(" ")[0] + " " + p.split(" ")[1] for o in out if o["class"] == "still_blocked" for p in o["problems"][:1]); print(pc.most_common(12))
