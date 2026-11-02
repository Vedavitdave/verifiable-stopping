"""OpenRTLSet full lead scan (for the NEXT wave; not run in r6). Standard library only, no installation.

Run on a machine whose network reaches huggingface.co (the Mac did on 2026-10-28; the cloud workspace and the
linked VM did not). Pages through the datasets-server rows API at revision-independent offsets and writes ONE
line per row with lead metadata only -- never the code itself:
  index, Repo_url, lic_name, module name, code length, sha256(full_code),
  edge (posedge/negedge/always_ff present), include/package use, number of `module` keywords.
Then a per-repository summary sorted by the number of rows that look combinational and single-module.

These are LEADS. A dataset licence label is a repository-level claim; every promising lead must still be traced to an
upstream file at a pinned commit and pass the r6 rules (see declaration_r6.json).

  python3 openrtlset_full_scan.py --out openrtlset_leads.jsonl            # about 1,314 requests
  python3 openrtlset_full_scan.py --summarise openrtlset_leads.jsonl      # writes openrtlset_repo_summary.json
"""
import argparse, hashlib, json, pathlib, re, sys, time, urllib.request

API = "https://datasets-server.huggingface.co/rows?dataset=ESCAD/OpenRTLSet&config=default&split=train&offset={o}&length=100"
GENERATORS = ("github.com/lac-dcc/chimera", "github.com/masc-ucsc/livehd_regression")

def fetch(offset, tries=5):
    for k in range(tries):
        try:
            with urllib.request.urlopen(API.format(o=offset), timeout=60) as r:
                return json.loads(r.read().decode())
        except Exception as e:                     # network hiccup or rate limit: back off and retry
            if k == tries - 1:
                raise
            time.sleep(5 * (k + 1))

def lead(row):
    code = row.get("full_code") or ""
    m = re.search(r"\bmodule\s+(\w+)", code)
    return {"index": row.get("index"), "repo": row.get("Repo_url"), "licence_claim": row.get("lic_name"),
            "module": m.group(1) if m else None, "chars": len(code),
            "sha256": hashlib.sha256(code.encode()).hexdigest(),
            "edge": bool(re.search(r"posedge|negedge|always_ff|always_latch", code)),
            "include_or_package": bool(re.search(r"`include|::", code)),
            "modules": len(re.findall(r"\bmodule\b", code))}

def scan(out):
    out = pathlib.Path(out)
    done = sum(1 for _ in out.open()) if out.exists() else 0
    first = fetch(0)
    total = first["num_rows_total"]
    with out.open("a") as f:
        for off in range(done - done % 100, total, 100):
            page = first if off == 0 else fetch(off)
            for i, r in enumerate(page["rows"]):
                if off + i < done:
                    continue
                f.write(json.dumps(lead(r["row"])) + "\n")
            print(f"{min(off + 100, total)}/{total}", file=sys.stderr)
            time.sleep(0.5)

def summarise(path):
    repos = {}
    for line in open(path):
        x = json.loads(line)
        if not x["repo"] or any(g in x["repo"] for g in GENERATORS):
            continue
        s = repos.setdefault(x["repo"], {"rows": 0, "comb_single_module": 0, "licence_claims": set()})
        s["rows"] += 1
        s["licence_claims"].add(x["licence_claim"])
        if not x["edge"] and x["modules"] == 1 and 300 <= x["chars"] <= 8000:
            s["comb_single_module"] += 1
    ranked = sorted(repos.items(), key=lambda kv: -kv[1]["comb_single_module"])
    res = [{"repo": k, "rows": v["rows"], "comb_single_module": v["comb_single_module"],
            "licence_claims": sorted(str(c) for c in v["licence_claims"])} for k, v in ranked]
    pathlib.Path(path).with_name("openrtlset_repo_summary.json").write_text(json.dumps(res, indent=1) + "\n")
    print(f"{len(res)} repositories; top 20 by combinational single-module rows:")
    for r in res[:20]:
        print(r["comb_single_module"], r["rows"], r["repo"])

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--summarise")
    a = ap.parse_args()
    if a.out:
        scan(a.out)
    if a.summarise:
        summarise(a.summarise)
