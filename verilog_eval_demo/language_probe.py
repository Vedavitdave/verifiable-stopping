"""Which Verilog/SystemVerilog constructs do BOTH checkers of the formal-gated pilot accept?

Read-only probe for the pilot language contract (D-86/D-87/D-89, proposed). For each construct
module in tests/fixtures/language_contract/probe/ (exactly the files the fixture manifest lists
with role `construct_probe`, hashes checked first) it runs:

  icarus   iverilog with the ACE verifier's language flags, elaborating TopModule alone
  yosys    the formal verifier's own single-side frontend steps (formal_equivalence.elaborate):
           read_verilog -sv; hierarchy -check -top TopModule; proc; flatten; opt_clean

and reports accepted / rejected with the first error line. It never edits a fixture, calls no
model and makes no semantic claim: "accepted by both" is necessary for the contract, not
sufficient (policy exclusions such as initial blocks and system tasks/functions apply anyway).

The report records the host, tool paths and versions, the conda environment, the probe script's
and every fixture's SHA-256, and the exact command lines, so reports from different machines can
be compared verdict by verdict.

    python3 verilog_eval_demo/language_probe.py --out results/language_contract/probe_<machine>_r1.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import platform
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
FIX = HERE / "tests" / "fixtures" / "language_contract"
PROBE_DIR = FIX / "probe"
PROBE_SCHEMA = "language_probe/v2"
ICARUS_FLAGS = ["-g2012", "-Wall", "-Winfloop", "-Wno-timescale"]   # verilog_pipeline.IVERILOG minus "-s tb"
YOSYS_STEPS = "read_verilog -sv {src}\nhierarchy -check -top TopModule\nproc\nflatten\nopt_clean\n"


def sha256(p) -> str:
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def probe_files(fix=FIX) -> dict:
    """name -> path for exactly the manifest's construct probes; refuses any hash mismatch,
    missing file or unlisted extra file."""
    manifest = json.loads((fix / "manifest.json").read_text())
    want = {rel: m["sha256"] for rel, m in manifest["files"].items() if m["role"] == "construct_probe"}
    have = {str(p.relative_to(fix)) for p in (fix / "probe").glob("*.v")}
    if have != set(want):
        raise SystemExit(f"probe set differs from the manifest: missing {sorted(set(want) - have)}, "
                         f"extra {sorted(have - set(want))}")
    bad = [rel for rel, h in want.items() if sha256(fix / rel) != h]
    if bad:
        raise SystemExit(f"probe fixtures differ from the manifest: {bad}")
    return {pathlib.Path(rel).stem: fix / rel for rel in sorted(want)}


def _first_error(text: str):
    for line in text.splitlines():
        low = line.lower()
        if "error" in low or "unsupported" in low or "sorry" in low:
            return line.strip()[:300]
    return text.strip().splitlines()[-1][:300] if text.strip() else None


def icarus_cmd(src, out) -> list:
    return ["iverilog", *ICARUS_FLAGS, "-s", "TopModule", "-o", str(out), str(src)]


def icarus(src: pathlib.Path, work: pathlib.Path) -> dict:
    r = subprocess.run(icarus_cmd(src, work / "a.vvp"), capture_output=True, text=True, timeout=60)
    return {"accepted": r.returncode == 0, "exit": r.returncode,
            "error": None if r.returncode == 0 else _first_error(r.stderr + r.stdout),
            "warnings": [l for l in r.stderr.splitlines() if "warning" in l.lower()][:5]}


def yosys(src: pathlib.Path, work: pathlib.Path) -> dict:
    ys = work / "probe.ys"
    ys.write_text(YOSYS_STEPS.format(src=src))
    r = subprocess.run(["yosys", "-q", "-s", str(ys)], capture_output=True, text=True, timeout=120)
    return {"accepted": r.returncode == 0, "exit": r.returncode,
            "error": None if r.returncode == 0 else _first_error(r.stderr + r.stdout)}


def environment() -> dict:
    def first(cmd):
        r = subprocess.run(cmd, capture_output=True, text=True)
        out = ((r.stdout or "") + (r.stderr or "")).strip()
        return out.splitlines()[0] if out else None
    return {"host": socket.gethostname(), "platform": platform.platform(),
            "python": platform.python_version(), "python_executable": sys.executable,
            "conda_env": os.environ.get("CONDA_DEFAULT_ENV"),
            "paths": {t: shutil.which(t) for t in ("iverilog", "vvp", "yosys")},
            "versions": {"iverilog": first(["iverilog", "-V"]), "yosys": first(["yosys", "-V"])}}


def probe(fix=FIX) -> dict:
    if not all(shutil.which(t) for t in ("iverilog", "yosys")):
        raise SystemExit("needs iverilog and yosys on PATH")
    files = probe_files(fix)
    rows = {}
    for name, src in files.items():
        with tempfile.TemporaryDirectory() as d:
            ic, yo = icarus(src, pathlib.Path(d)), yosys(src, pathlib.Path(d))
        rows[name] = {"sha256": sha256(src), "icarus": ic, "yosys": yo,
                      "verdict": ("both" if ic["accepted"] and yo["accepted"] else
                                  "icarus_only" if ic["accepted"] else
                                  "yosys_only" if yo["accepted"] else "neither")}
    return {"schema": PROBE_SCHEMA, "environment": environment(),
            "probe_script_sha256": sha256(__file__),
            "fixture_manifest_sha256": sha256(fix / "manifest.json"),
            "commands": {"icarus": " ".join(shlex.quote(a) for a in icarus_cmd("<fixture.v>", "<tmp>/a.vvp")),
                         "yosys": "yosys -q -s <tmp>/probe.ys",
                         "yosys_script": YOSYS_STEPS.format(src="<fixture.v>")},
            "constructs": rows}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=pathlib.Path, default=None)
    a = ap.parse_args(argv)
    rep = probe()
    env = rep["environment"]
    print(f"{env['host']} | {env['versions']['iverilog']} | {env['versions']['yosys']}")
    for name, r in rep["constructs"].items():
        print(f"{name:22s} {r['verdict']:12s} {r['yosys']['error'] or r['icarus']['error'] or ''}")
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        with a.out.open("x") as fh:                      # never overwrites a report
            json.dump(rep, fh, indent=2, sort_keys=True)
            fh.write("\n")
        print(f"report: {a.out}  sha256 {sha256(a.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
