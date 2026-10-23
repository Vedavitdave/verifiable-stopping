"""Bounded source audit for the broader combinational collection (D-95). No model calls.

The candidate list and the declared rules are fixed in
verilog_eval_demo/task_specs/source_audit/<audit>_candidates.json before any check. This tool:

  pin      copy each candidate's source (and its repository licence file) from a local clone
           into external_sources/source_audit/<repo>/<commit12>/..., recording SHA-256s;
  offline  apply every rule that needs no simulator: licence evidence, single-file
           dependencies, sequential constructs, size (10-150 logic lines), input-bit bound
           (<= 64), degenerate defaults, interface shape, the language contract on the
           reference, functional duplicates, and the VerilogEval overlap checks (a) normalised
           hash, (c) token similarity, (e) keyword screen;
  tools    (Mac, needs Icarus and Yosys) compile, elaborate, combinational-only, structural
           check, reference self-equivalence and checker time under formal_equivalence/v2, and
           overlap check (b)+(d): formal equivalence against every VerilogEval reference with
           the same port widths.

    python3 verilog_eval_demo/source_audit.py pin     --clones ~/gh
    python3 verilog_eval_demo/source_audit.py offline
    python3 verilog_eval_demo/source_audit.py tools          # on the Mac

Nothing is relaxed silently: every candidate ends as eligible_pending_tools, or excluded with
the rule(s) that excluded it, or a separately counted category (parameter_configured,
packager_blocked) that is NOT counted as eligible.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import language_contract as LC                           # noqa: E402

ROOT = HERE.parent
SPEC_DIR = HERE / "task_specs" / "source_audit"
PIN_ROOT = ROOT / "external_sources" / "source_audit"
VE_REFS = HERE / "problems"
MAX_INPUT_BITS = 64
MIN_LINES, MAX_LINES = 10, 150
SIM_EXCLUDE, SIM_REVIEW = 0.8, 0.6
KEYWORDS = ("hdlbits", "verilog-eval", "verilogeval", "top_module", "topmodule", "homework",
            "assignment", "ece241", "ece 241", "lab1", "lab2", "lab3")
EXCLUDING_FLAGS = {          # manual flag -> (rule, outcome)
    "input_bits_over_bound": ("R5 input-bit bound <= 64", "excluded"),
    "wor_multiply_driven_output": ("R7 checker: multiply driven output (unsupported structure)", "excluded"),
    "unpacked_array_port": ("R5 interface: unpacked array port", "excluded"),
    "multiple_modules_no_unambiguous_top": ("R5 interface: no unambiguous top", "excluded"),
    "no_file_license_header": ("R1 licence: no per-file licence statement", "excluded"),
    "no_parameter_default": ("R5 parameters: no shipped default", "parameter_configured"),
    "degenerate_default": ("R5 parameters: shipped default is degenerate", "parameter_configured"),
    "degenerate_default_output_is_one_input_bit": ("R5 parameters: shipped default is degenerate", "parameter_configured"),
    "needs_include_file": ("R3 dependency: needs an include file", "packager_blocked"),
    "needs_package": ("R3 dependency: needs a package", "packager_blocked"),
    "submodule_dependency": ("R3 dependency: needs another module file", "packager_blocked"),
    "functional_duplicate_of_OC-22": ("duplicate function of an earlier candidate", "excluded"),
    # r2 (D-101): the shipped default exceeds the input-bit bound, so a smaller value is declared in
    # the registry before any check; counted as parameter_configured, never as eligible.
    "default_over_input_bound_configured": ("R5 parameters: shipped default exceeds the input-bit bound; "
                                            "configured value declared", "parameter_configured"),
    "functional_duplicate_of_r1": ("duplicate function of an r1 task", "excluded"),
}
NOTE_FLAGS = {"checker_cost_risk_multiplier_equivalence", "already_packaged_oc02_bitscan",
              "already_packaged_oc22_gray2bin", "already_packaged_oc26_mux4to1"}
PRIORITY = {"excluded": 0, "parameter_configured": 1, "packager_blocked": 2}


def load(audit="r1") -> dict:
    return json.loads((SPEC_DIR / f"{audit}_candidates.json").read_text())


def sha256(p) -> str:
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def pinned_path(d: dict, c: dict) -> pathlib.Path:
    if c["repo"] is None:
        return ROOT / c["path"]
    r = d["repos"][c["repo"]]
    return PIN_ROOT / c["repo"] / r["commit"][:12] / c["path"]


# ---------------------------------------------------------------- pin

CLONE_DIRS = {"common_cells": "pulp-platform_common_cells", "cvw": "openhwgroup_cvw",
              "verilog-axis": "alexforencich_verilog-axis", "NyuziProcessor": "jbush001_NyuziProcessor",
              "cv32e40p": "openhwgroup_cv32e40p", "opentitan": "lowRISC_opentitan",
              "basejump_stl": "bespoke-silicon-group_basejump_stl", "zipcpu": "ZipCPU_zipcpu",
              "present_encryptor": "fc/present_encryptor", "adder": "fc/adder",
              "ice-chips-verilog": "TimRudy_ice-chips-verilog",     # r2 (D-101)
              "secworks-sha256": "secworks_sha256", "secworks-aes": "secworks_aes",       # r3 (D-105)
              "secworks-sha512": "secworks_sha512", "caliptra-rtl": "chipsalliance_caliptra-rtl",
              "verilog-ethernet": "alexforencich_verilog-ethernet", "projf-explore": "projf_projf-explore"}


def pin(clones: pathlib.Path, audit="r1") -> dict:
    d = load(audit)
    out = {}
    for name, r in d["repos"].items():
        src = clones / CLONE_DIRS[name]
        head = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        if head != r["commit"]:
            raise SystemExit(f"{name}: clone is at {head}, registry pins {r['commit']}")
        dst = PIN_ROOT / name / r["commit"][:12]
        for lic in ("LICENSE", "COPYING", "LICENSE.md"):
            if (src / lic).is_file():
                dst.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src / lic, dst / lic)
    for c in d["candidates"]:
        if c["repo"] is None:
            out[c["id"]] = sha256(ROOT / c["path"])
            continue
        r = d["repos"][c["repo"]]
        src = clones / CLONE_DIRS[c["repo"]] / c["path"]
        dst = pinned_path(d, c)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and dst.read_bytes() != src.read_bytes():
            raise SystemExit(f"{dst} exists with different content")
        shutil.copy2(src, dst)
        out[c["id"]] = sha256(dst)
    (SPEC_DIR / f"{audit}_pinned.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    return out


# ---------------------------------------------------------------- offline rules

def strip_comments(t: str) -> str:
    return re.sub(r"//.*", "", re.sub(r"/\*.*?\*/", "", t, flags=re.S))


def logic_lines(t: str) -> int:
    return sum(1 for l in strip_comments(t).splitlines() if l.strip()
               and not re.match(r"\s*`(timescale|resetall|default_nettype)", l))


def license_header(t: str) -> list:
    head = t[:4000]
    return sorted({m for m in re.findall(r"SPDX-License-Identifier:\s*[^\s*/]+|Solderpad Hardware Licen[cs]e|"
                                         r"Apache License|GNU Lesser General Public License|"
                                         r"GNU General Public License|Permission is hereby granted|"
                                         r"Redistribution and use in source and binary forms|"   # BSD text (D-105)
                                         r"licensed under", head)})


def norm_module(text: str) -> str:
    """Normalised source with module names replaced, for overlap hashing/similarity."""
    t = re.sub(r"\s+", " ", strip_comments(text)).strip()
    return re.sub(r"\bmodule\s+\w+", "module M", t)


def toks(text: str) -> list:
    return [x.text for x in LC.tokens(re.sub(r"\bmodule\s+\w+", "module M", text))]


def overlap(text: str, refs: dict) -> dict:
    nh = hashlib.sha256(norm_module(text).encode()).hexdigest()
    hits = [k for k, (h, _) in refs.items() if h == nh]
    mine = toks(text)
    best = sorted(((difflib.SequenceMatcher(None, mine, t, autojunk=False).ratio(), k)
                   for k, (_, t) in refs.items()), reverse=True)[:3]
    return {"normalised_hash_matches": hits,
            "top_token_similarity": [[round(s, 3), k] for s, k in best]}


def verilogeval_refs() -> dict:
    out = {}
    for p in sorted(VE_REFS.glob("*_ref.sv")):
        t = p.read_text(errors="replace")
        out[p.name] = (hashlib.sha256(norm_module(t).encode()).hexdigest(), toks(t))
    return out


def offline(audit="r1") -> dict:
    d = load(audit)
    pins = json.loads((SPEC_DIR / f"{audit}_pinned.json").read_text())
    refs = verilogeval_refs()
    rows, seen_fn = [], {}
    for c in d["candidates"]:
        p = pinned_path(d, c)
        t = p.read_text(errors="replace")
        st = strip_comments(t)
        r = {"id": c["id"], "project": c["project"], "source": (d["repos"].get(c["repo"]) or {}).get("source", "OpenCores"),
             "file": str(p.relative_to(ROOT)), "sha256": sha256(p), "pinned_sha256": pins.get(c["id"]),
             "top": c["top"], "function": c["function"], "family": c["family"],
             "input_bits": c["input_bits"], "defaults": c["defaults"]}
        reasons = []      # (rule, outcome)
        r["logic_lines"] = n = logic_lines(t)
        if not MIN_LINES <= n <= MAX_LINES:
            reasons.append((f"R6 size: {n} logic lines outside {MIN_LINES}-{MAX_LINES}", "excluded"))
        r["sequential_constructs"] = bool(re.search(r"posedge|negedge|always_ff|always_latch", st))
        if r["sequential_constructs"]:
            reasons.append(("scope: sequential (combinational collection only)", "excluded"))
        r["includes"] = re.findall(r"`include\s+\"([^\"]+)\"", st)
        r["packages"] = sorted(set(re.findall(r"\b(\w+)::", st)))
        mods = re.findall(r"\bmodule\s+(\w+)", st)
        r["modules_in_file"] = mods
        if c["top"] not in mods:
            reasons.append(("R5 interface: top module not found in file", "excluded"))
        r["license_header"] = license_header(t)
        lic_repo = (d["repos"].get(c["repo"]) or {}).get("license")
        r["license"] = lic_repo or "see OpenCores screening record"
        if c["repo"] is not None and not r["license_header"] and "no_file_license_header" not in c["manual_flags"]:
            c["manual_flags"].append("no_file_license_header")
        if c["input_bits"] is not None and c["input_bits"] > MAX_INPUT_BITS \
                and "input_bits_over_bound" not in c["manual_flags"]:
            c["manual_flags"].append("input_bits_over_bound")
        for f in c["manual_flags"]:
            if f in EXCLUDING_FLAGS:
                reasons.append(EXCLUDING_FLAGS[f])
        r["notes"] = [f for f in c["manual_flags"] if f in NOTE_FLAGS]
        lang = sorted({v.construct for v in LC.scan(t)})
        r["reference_language_violations"] = lang         # flagged, not excluded (task gets harder)
        r["overlap"] = ov = overlap(t, refs)
        if ov["normalised_hash_matches"]:
            reasons.append(("overlap (a): normalised source equals a VerilogEval reference", "excluded"))
        top = ov["top_token_similarity"][0][0] if ov["top_token_similarity"] else 0
        if top >= SIM_EXCLUDE:
            reasons.append((f"overlap (c): token similarity {top} >= {SIM_EXCLUDE}", "excluded"))
        r["overlap_needs_hand_read"] = SIM_REVIEW <= top < SIM_EXCLUDE
        kw = [k for k in KEYWORDS if k in (c["path"] + " " + c["project"] + " " + " ".join(mods)).lower()]
        r["keyword_hits"] = kw
        if kw:
            reasons.append((f"overlap (e): keyword {kw} -> whole repository excluded", "excluded"))
        fn = c["function"]
        if not reasons and fn in seen_fn:
            reasons.append((f"duplicate function of {seen_fn[fn]}", "excluded"))
        r["reasons"] = [x[0] for x in reasons]
        r["status"] = min((x[1] for x in reasons), key=lambda o: PRIORITY[o]) if reasons else "eligible_pending_tools"
        if r["status"] == "eligible_pending_tools":
            seen_fn[fn] = c["id"]
        rows.append(r)
    summary = summarise(rows)
    res = {"schema": "source_audit_result/v1", "audit": d["audit_id"], "declared": d["declared"],
           "rules": {"max_input_bits": MAX_INPUT_BITS, "logic_lines": [MIN_LINES, MAX_LINES],
                     "overlap_token_similarity": {"exclude_at_or_above": SIM_EXCLUDE, "hand_read_from": SIM_REVIEW},
                     "keywords": KEYWORDS},
           "summary": summary, "rows": rows}
    out = SPEC_DIR / f"{audit}_offline.json"
    out.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    return res


def summarise(rows: list) -> dict:
    by = {}
    for r in rows:
        by.setdefault(r["status"], []).append(r["id"])
    elig = [r for r in rows if r["status"] == "eligible_pending_tools"]
    projects = sorted({r["project"] for r in elig})
    sources = sorted({r["source"].split(" ")[0] for r in elig})
    per_project = {p: [r["id"] for r in elig if r["project"] == p] for p in projects}
    fam = {}
    for r in elig:
        fam[r["family"]] = fam.get(r["family"], 0) + 1
    return {"screened": len(rows), "by_status": {k: len(v) for k, v in by.items()}, "ids_by_status": by,
            "eligible_tasks": len(elig), "eligible_projects": len(projects), "eligible_sources": sources,
            "per_project": per_project, "projects_over_cap_4": [p for p, v in per_project.items() if len(v) > 4],
            "function_families": dict(sorted(fam.items(), key=lambda kv: -kv[1])),
            "targets": {"tasks": 40, "projects": 12, "sources": 2, "max_per_project": 4},
            "shortfall": {"tasks": max(0, 40 - len(elig)), "projects": max(0, 12 - len(projects))}}


# ---------------------------------------------------------------- tools (Mac)

def tools(audit="r1", timeout=30.0, checker=None) -> dict:
    """checker: None = formal_equivalence/v2 (what r1_tools.json was produced with, unchanged);
    formal_equivalence/v3 (D-97) writes <audit>_tools_checker_v3.json and never touches the v2 file."""
    import formal_equivalence as FE
    checker = checker or FE.CHECKER_V2
    if checker not in FE.STRUCTURAL_CHECKERS:
        raise ValueError(f"tools mode needs checker v2 or v3, not {checker!r}")
    suffix = "" if checker == FE.CHECKER_V2 else "_checker_" + checker.rsplit("/", 1)[1]
    res = json.loads((SPEC_DIR / f"{audit}_offline.json").read_text())
    d = load(audit)
    cand = {c["id"]: c for c in d["candidates"]}
    work = pathlib.Path(tempfile.mkdtemp(prefix="source_audit_"))
    ve_ifaces = verilogeval_interfaces(work / "_verilogeval", checker)
    out = []
    for r in res["rows"]:
        if r["status"] != "eligible_pending_tools":
            continue
        c, src = cand[r["id"]], ROOT / r["file"]
        w = work / r["id"]
        w.mkdir()
        t = {"id": r["id"]}
        defines = [f"-P{c['top']}.{k}={v if not isinstance(v, str) else repr(v)}" for k, v in c["defaults"].items()
                   if not isinstance(v, str)]
        p = subprocess.run(["iverilog", "-g2012", "-t", "null", "-s", c["top"], *defines, str(src)],
                           capture_output=True, text=True, timeout=timeout)
        t["iverilog"] = {"exit": p.returncode, "stderr": p.stderr[-600:]}
        cp = w / "self.v"
        cp.write_text(src.read_text())
        t0 = time.monotonic()
        er = FE.check_equivalence(src, cp, c["top"], None, w / "self", checker=checker)
        t["self_equivalence"] = {"result": er.result, "reason": er.reason, "error": (er.error or "")[:400],
                                 "elapsed_s": round(time.monotonic() - t0, 3),
                                 "cells": (er.cell_types or {}).get("reference"),
                                 "structure_decisive": (er.structure or {}).get("reference", {}).get("decisive"),
                                 "interface": er.interface}
        t["ok"] = t["iverilog"]["exit"] == 0 and er.result == FE.EQUIVALENT
        t["verilogeval_same_interface"] = overlap_formal(c, src, er.interface, w, ve_ifaces, checker) if er.interface else None
        if t["verilogeval_same_interface"] and any(x["result"] == FE.EQUIVALENT for x in t["verilogeval_same_interface"]):
            t["ok"] = False
            t["excluded_by"] = "overlap (d): formally equivalent to a VerilogEval reference"
        out.append(t)
    res["tools"] = {"tool_versions": FE.tool_versions(), "rows": out,
                    **({"checker": checker} if suffix else {}),
                    "ok": [x["id"] for x in out if x["ok"]], "failed": [x["id"] for x in out if not x["ok"]]}
    (SPEC_DIR / f"{audit}_tools{suffix}.json").write_text(json.dumps(res["tools"], indent=1, sort_keys=True, default=str) + "\n")
    return res["tools"]


def _sig(iface: dict) -> tuple:
    ins = tuple(v["width"] for p, v in iface.items() if v["direction"] == "input")
    outs = tuple(v["width"] for p, v in iface.items() if v["direction"] == "output")
    return tuple(sorted(ins)), tuple(sorted(outs))


def verilogeval_interfaces(work: pathlib.Path, checker=None) -> dict:
    """Elaborated RefModule interface of every combinational-looking VerilogEval reference.
    Under checker v3 references are elaborated with `proc -norom`, so constant-table references
    are no longer mistaken for stateful ones and are included in the overlap comparison."""
    import formal_equivalence as FE
    pkw = {} if checker in (None, FE.CHECKER_V2) else {"proc_cmd": FE.proc_command(checker)}
    out = {}
    for p in sorted(VE_REFS.glob("*_ref.sv")):
        d = work / p.stem
        d.mkdir(parents=True)
        try:
            e = FE.elaborate(p, "RefModule", None, d, "ve", time.monotonic() + 30, **pkw)
        except Exception as ex:          # recorded, never fatal
            out[p.name] = {"error": str(ex)[:200]}
            continue
        out[p.name] = {"interface": e.interface, "stateful": bool(FE.stateful_cells(e.module))}
    return out


def overlap_formal(c: dict, src: pathlib.Path, iface: dict, work: pathlib.Path, ve: dict,
                   checker=None) -> list:
    """Checks (b)+(d): every combinational VerilogEval reference with the same multiset of input
    and output widths is compared formally, with ports matched in declaration order within each
    direction (all orders are tried when widths repeat, up to 24 per side)."""
    import itertools
    import formal_equivalence as FE
    res, sig = [], _sig(iface)
    c_in = [p for p, v in iface.items() if v["direction"] == "input"]
    c_out = [p for p, v in iface.items() if v["direction"] == "output"]
    for name, info in ve.items():
        vi = info.get("interface")
        if not vi or info.get("stateful") or _sig(vi) != sig:
            continue
        v_in = [p for p, v in vi.items() if v["direction"] == "input"]
        v_out = [p for p, v in vi.items() if v["direction"] == "output"]
        best = None
        for pin in list(itertools.permutations(v_in))[:24]:
            if [vi[p]["width"] for p in pin] != [iface[p]["width"] for p in c_in]:
                continue
            for pout in list(itertools.permutations(v_out))[:24]:
                if [vi[p]["width"] for p in pout] != [iface[p]["width"] for p in c_out]:
                    continue
                d = work / f"ve_{name}_{len(res)}_{abs(hash((pin, pout))) % 10**6}"
                d.mkdir(parents=True)
                params = "".join(f".{k}({v})," for k, v in c["defaults"].items() if not isinstance(v, str)).rstrip(",")
                conns = ", ".join([f".{a}({b})" for a, b in zip(c_in, pin)] + [f".{a}({b})" for a, b in zip(c_out, pout)])
                decl = ", ".join([f"input [{vi[p]['width'] - 1}:0] {p}" for p in v_in]
                                 + [f"output [{vi[p]['width'] - 1}:0] {p}" for p in v_out])
                adapt = d / "candidate_as_verilogeval.sv"
                adapt.write_text(src.read_text() + f"\nmodule RefModule({decl});\n  {c['top']} "
                                 + (f"#({params}) " if params else "") + f"u ({conns});\nendmodule\n")
                r = FE.check_equivalence(VE_REFS / name, adapt, "RefModule", None, d / "chk",
                                         checker=checker or FE.CHECKER_V2)
                best = {"verilogeval": name, "inputs": list(pin), "outputs": list(pout), "result": r.result,
                        "reason": r.reason}
                if r.result == FE.EQUIVALENT:
                    break
            if best and best["result"] == FE.EQUIVALENT:
                break
        if best:
            res.append(best)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=["pin", "offline", "tools"])
    ap.add_argument("--clones", type=pathlib.Path)
    ap.add_argument("--audit", default="r1")
    ap.add_argument("--checker", default=None,
                    help="tools mode: formal_equivalence/v2 (default, r1_tools.json) or "
                         "formal_equivalence/v3 (D-97, writes <audit>_tools_checker_v3.json)")
    a = ap.parse_args(argv)
    if a.mode == "pin":
        print(json.dumps(pin(a.clones, a.audit), indent=1))
    elif a.mode == "offline":
        s = offline(a.audit)["summary"]
        print(json.dumps({k: v for k, v in s.items() if k != "ids_by_status"}, indent=1))
    else:
        t = tools(a.audit, checker=a.checker)
        print(json.dumps({"ok": t["ok"], "failed": t["failed"]}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
