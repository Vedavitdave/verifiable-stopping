"""External-RTL task packager for the formal-gated combinational pilot.

Turns a tracked task spec (`verilog_eval_demo/task_specs/<task_id>.json`) into the files the
ACE loop reads with `--problems-dir`, plus a package manifest:

  <task_id>_prompt.txt    description + exact interface (VerilogEval prompt form; no reference code)
  <task_id>_ref.sv        pinned reference: the unmodified source module (renamed) + a
                          zero-based `RefModule` wrapper
  <task_id>_test.sv       reproducible Icarus testbench (`module tb`, vectors written inline)
  <task_id>_gate.json     formal-gate settings (formal_gate.TaskGateSpec)
  <task_id>_package.json  provenance, every file's SHA-256, test seed and vector hash, the
                          gated success contract, description-audit results

Packages are deterministic (same spec + source -> identical bytes) and immutable: an existing
package with different content is refused, never overwritten. Packages contain third-party RTL
and go under the gitignored external_sources/task_packages/<version>/.

    python3 verilog_eval_demo/task_packager.py build    verilog_eval_demo/task_specs/oc26_mux4to1.json
    python3 verilog_eval_demo/task_packager.py validate verilog_eval_demo/task_specs/oc26_mux4to1.json
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import diff_sim as DS                                    # noqa: E402
import formal_equivalence as FE                          # noqa: E402
from ace.schema import GATE_CONTRACT_V2, GATE_CONTRACT_V3, GATE_CONTRACT_V4, GATE_CONTRACT_VERSION  # noqa: E402
import language_contract as LC                           # noqa: E402
from verilog_pipeline import extract_interface           # noqa: E402

ROOT = HERE.parent
PACKAGE_VERSION = "v2"
PACKAGE_ROOT = ROOT / "external_sources" / "task_packages" / PACKAGE_VERSION
SPEC_SCHEMA = "task_spec/v1"
PACKAGE_SCHEMA = "task_package/v1"
PACKAGER_VERSION = "task_packager/v2"
MAX_RANDOM_VECTORS = 512
SUCCESS_CONTRACT = {
    "gate_contract": GATE_CONTRACT_VERSION,
    "success": "Icarus PASS (0 mismatches on this package's pinned vectors) AND Yosys EQUIVALENT "
               "to this package's reference, on the same candidate",
    "simulation_pass_alone": "a diagnostic, never success",
    "input_scope": "binary inputs only (0/1): the prompt says so, the testbench drives only 0/1, "
                   "and the formal check uses 2-valued semantics; X/Z behaviour is unspecified",
}
VERILOG_KEYWORDS = frozenset("""module endmodule input output inout reg wire integer parameter
localparam assign always initial begin end if else case casez casex endcase default for while
posedge negedge or and not genvar generate endgenerate function endfunction task endtask
signed unsigned logic bit""".split())
PROMPT_HEAD = ("I would like you to implement a module named TopModule with the following\n"
               "interface. All input and output ports are one bit unless otherwise\n"
               "specified. Multi-bit ports are declared with zero-based ranges [N-1:0].\n"
               "Do not declare parameters. Every input is a binary value (0 or 1, never\n"
               "X or Z); the behaviour below is specified only for such inputs.\n\n")

# Package versions. v2 (default) is what pilot_batch_a ran and stays byte-identical; v3 adds
# the restricted-language pilot contract (rtl_language/v1): one prompt paragraph, a
# `language_contract` gate setting (-> formal_gate/v2) and the contract in the manifest.
SUCCESS_CONTRACT_V3 = dict(SUCCESS_CONTRACT, gate_contract=GATE_CONTRACT_V2,
                           language_contract=LC.CONTRACT_VERSION,
                           language_rule=("a candidate with a construct the pilot language contract "
                                          "prohibits is not simulated or proved; it consumes an "
                                          "attempt and is never success or progress"))
# v4 (D-94) = v3 prompts and references, unchanged, plus:
#   - test vectors by VECTOR_RULE_V1 (directed patterns first, then exactly v3's seeded random
#     vectors) whenever the input space is too large to enumerate within MAX_RANDOM_VECTORS;
#   - gate settings naming checker formal_equivalence/v2 (-> formal_gate/v3).
VECTOR_RULE_V1 = "vector_rule/v1"
MAX_DIRECTED_VECTORS = 4096
REPLAY_TIMEOUT_V4_S = FE.DEFAULT_REPLAY_TIMEOUT_S
SUCCESS_CONTRACT_V4 = dict(SUCCESS_CONTRACT_V3, gate_contract=GATE_CONTRACT_V3,
                           checker=FE.CHECKER_V2,
                           structural_rule=("a candidate whose netlist Yosys `check` reports with "
                                            "multiple/conflicting drivers or a logic loop gets formal "
                                            "result UNKNOWN (unsupported_structure): never success, "
                                            "never a proven functional failure"),
                           test_vectors=VECTOR_RULE_V1)
SUCCESS_CONTRACT_V5 = dict(SUCCESS_CONTRACT_V4, gate_contract=GATE_CONTRACT_V4,
                           checker=FE.CHECKER_V3,
                           constant_table_rule=("Yosys elaborates with `proc -norom`, so a constant "
                                                "case table is checked as combinational logic, not "
                                                "refused as a ROM; genuine state (flops, latches, "
                                                "memories) is still refused as out of scope"))
VERSIONS = {
    "v2": {"packager": "task_packager/v2", "prompt_head": PROMPT_HEAD, "language_contract": None,
           "success_contract": SUCCESS_CONTRACT},
    "v3": {"packager": "task_packager/v3", "prompt_head": PROMPT_HEAD + LC.PROMPT_RESTRICTION + "\n",
           "language_contract": LC.CONTRACT_VERSION, "success_contract": SUCCESS_CONTRACT_V3},
    "v4": {"packager": "task_packager/v4", "prompt_head": PROMPT_HEAD + LC.PROMPT_RESTRICTION + "\n",
           "language_contract": LC.CONTRACT_VERSION, "success_contract": SUCCESS_CONTRACT_V4,
           "vector_rule": VECTOR_RULE_V1, "checker": FE.CHECKER_V2},
    # v5 (D-97) = v4 byte-for-byte (prompts, references, vectors) except the gate checker:
    # formal_equivalence/v3 (Yosys `proc -norom`) -> formal_gate/v4.
    "v5": {"packager": "task_packager/v5", "prompt_head": PROMPT_HEAD + LC.PROMPT_RESTRICTION + "\n",
           "language_contract": LC.CONTRACT_VERSION, "success_contract": SUCCESS_CONTRACT_V5,
           "vector_rule": VECTOR_RULE_V1, "checker": FE.CHECKER_V3},
}


def package_root(version: str = PACKAGE_VERSION) -> pathlib.Path:
    return ROOT / "external_sources" / "task_packages" / version


def _v(version: str) -> dict:
    if version not in VERSIONS:
        raise PackageError(f"unknown package version {version!r}")
    return VERSIONS[version]


class PackageError(RuntimeError):
    pass


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p) -> str:
    return sha256_bytes(pathlib.Path(p).read_bytes())


def load_spec(path) -> dict:
    spec = json.loads(pathlib.Path(path).read_text())
    if spec.get("schema") != SPEC_SCHEMA:
        raise PackageError(f"{path}: not a {SPEC_SCHEMA} spec")
    tid = spec.get("task_id", "")
    if not re.fullmatch(r"[a-z][a-z0-9_]*", tid) or re.match(r"^prob\d{3}_", tid):
        raise PackageError(f"bad task_id {tid!r} (lowercase id; never a VerilogEval-style id)")
    for k in ("provenance", "reference", "interface", "description", "test", "gate"):
        if k not in spec:
            raise PackageError(f"{path}: missing {k}")
    return spec


def interface_of(spec: dict) -> DS.Interface:
    return DS.Interface("TopModule", tuple(DS.Port(p["name"], p["direction"], p["width"])
                                           for p in spec["interface"]))


def test_seed(task_id: str) -> int:
    return int(hashlib.sha256(task_id.encode()).hexdigest()[:8], 16)


def test_vectors(spec: dict, version: str = PACKAGE_VERSION) -> tuple:
    """(vectors, mode, seed). Every input in order if 2^bits <= MAX, else MAX random ones;
    package v4 puts the VECTOR_RULE_V1 directed patterns in front of the same random ones."""
    iface = interface_of(spec)
    seed = test_seed(spec["task_id"])
    if (1 << iface.input_bits) <= MAX_RANDOM_VECTORS:
        return DS.exhaustive_vectors(iface), "every_input", seed
    rand = DS.random_vectors(iface, MAX_RANDOM_VECTORS, seed)
    if _v(version).get("vector_rule") == VECTOR_RULE_V1:
        return directed_vectors(iface) + rand, "directed+uniform_random", seed
    return rand, "uniform_random", seed


def port_patterns(width: int) -> list:
    """VECTOR_RULE_V1 values for one input port, as ints, in a fixed order without repeats:
    zero; all ones; each one-hot value (LSB first); each low thermometer 0..01..1 (k ones);
    each high thermometer 1..10..0 (k zeros)."""
    ones = (1 << width) - 1
    vals = [0, ones] + [1 << k for k in range(width)] \
        + [(1 << k) - 1 for k in range(1, width)] + [ones ^ ((1 << k) - 1) for k in range(1, width)]
    out, seen = [], set()
    for v in vals:
        if v not in seen:
            seen.add(v)
            out.append(v)
    return out


def directed_vectors(iface: DS.Interface) -> list:
    """VECTOR_RULE_V1, shared by every task (decided before any task is seen): the all-zero and
    all-one input vectors, then for each input port in declared order and each background
    (every other input all-zero, then all-one), every port_patterns() value. MSB-first
    concatenation in declared input order, as DS.random_vectors. Duplicates are dropped
    (first occurrence kept). Refused above MAX_DIRECTED_VECTORS."""
    ins = iface.inputs
    w = iface.input_bits
    vecs = ["0" * w, "1" * w]
    for i, p in enumerate(ins):
        for bg in (0, 1):
            for v in port_patterns(p.width):
                parts = [format(v, f"0{q.width}b") if j == i else (("1" if bg else "0") * q.width)
                         for j, q in enumerate(ins)]
                vecs.append("".join(parts))
    out, seen = [], set()
    for v in vecs:
        if v not in seen:
            seen.add(v)
            out.append(v)
    if len(out) > MAX_DIRECTED_VECTORS:
        raise PackageError(f"{len(out)} directed vectors exceed {MAX_DIRECTED_VECTORS}")
    return out


# ---------------------------------------------------------------- text generation

def _ports_decl(iface: DS.Interface) -> str:
    out = []
    for p in iface.ports:
        rng = f" [{p.width - 1}:0]" if p.width > 1 else ""
        out.append(f"{p.direction}{rng} {p.name}")
    return ", ".join(out)


def build_prompt(spec: dict, version: str = PACKAGE_VERSION) -> str:
    lines = []
    for p in interface_of(spec).ports:
        width = f" ({p.width} bits)" if p.width > 1 else ""
        lines.append(f" - {p.direction:<6} {p.name}{width}")
    body = "\n".join(lines)
    return _v(version)["prompt_head"] + body + "\n\n" + spec["description"].strip() + "\n"


def leaves_nettype_none(source_text: str) -> bool:
    """D-105: True when, at the end of the source, `default_nettype none is in force: the last
    directive in code (not comments or strings) is `default_nettype none and no later `resetall
    restored the default. Text appended after it (our wrapper) would then have no implicit net type."""
    mask = DS.code_mask(source_text)
    last = None
    for m in re.finditer(r"`default_nettype\s+(\w+)|`resetall\b", source_text):
        if mask[m.start()]:
            last = m.group(1) or "wire"        # `resetall restores the default (wire)
    return last == "none"


def source_port_map(spec: dict) -> dict:
    """Optional explicit wrapper-port -> source-port names; default is identity.

    This changes wiring names only, never the public task interface or source RTL.
    Real-tool qualification must still verify the named source ports exist.
    """
    ports = [p.name for p in interface_of(spec).ports]
    mapping = spec["reference"].get("port_map", {})
    if not isinstance(mapping, dict) or set(mapping) - set(ports):
        raise PackageError("port_map must map declared task ports to source ports")
    names = {name: mapping.get(name, name) for name in ports}
    if any(not isinstance(v, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", v)
           for v in names.values()):
        raise PackageError("source port names must be simple Verilog identifiers")
    if len(set(names.values())) != len(names):
        raise PackageError("port_map must not connect multiple task ports to one source port")
    return names


def build_reference(spec: dict, source_text: str, version: str = PACKAGE_VERSION) -> str:
    ref = spec["reference"]
    core = DS.rename_top(source_text, ref["top"], ref["core_module_name"])
    iface = interface_of(spec)
    params = ref.get("parameters") or {}
    pov = (" #(" + ", ".join(f".{k}({v})" for k, v in sorted(params.items())) + ")") if params else ""
    mapping = source_port_map(spec)
    conns = ", ".join(f".{mapping[p.name]}({p.name})" for p in iface.ports)
    # D-105 (nettype_restore/v1): only when the source leaves `default_nettype none in force, the
    # wrapper declares its ports as `wire` and restores `default_nettype wire afterwards, so the
    # wrapper compiles and nothing read after the reference inherits `none`. Every other source
    # gets exactly the wrapper it always had (byte-identical packages).
    none = leaves_nettype_none(source_text)
    decl = _ports_decl(iface)
    if none:
        decl = ", ".join(f"{p.direction} wire" + (f" [{p.width - 1}:0]" if p.width > 1 else "") + f" {p.name}"
                         for p in iface.ports)
    wrapper = (f"\n// ---- task package {_v(version)['packager']}: zero-based wrapper around the unmodified source above\n"
               f"module RefModule({decl});\n"
               f"  {ref['core_module_name']}{pov} core ({conns});\n"
               "endmodule\n")
    if none:
        wrapper += "`default_nettype wire\n"
    return core.rstrip("\n") + "\n" + wrapper


def build_test(spec: dict, vectors: list, version: str = PACKAGE_VERSION) -> str:
    iface = interface_of(spec)
    head = (f"// task package {_v(version)['packager']}: {spec['task_id']}, {len(vectors)} vectors, "
            f"seed {test_seed(spec['task_id'])}, vectors sha256 {DS.vectors_sha256(vectors)}\n")
    if _v(version).get("vector_rule") and (1 << iface.input_bits) > MAX_RANDOM_VECTORS:
        head += (f"// test vectors: {len(vectors) - MAX_RANDOM_VECTORS} directed ({_v(version)['vector_rule']}) "
                 f"then {MAX_RANDOM_VECTORS} seeded uniform random\n")
    return head + DS.build_testbench(iface, "RefModule", "TopModule", len(vectors),
                                     module_name="tb", vectors=vectors)


def build_gate(spec: dict, version: str = PACKAGE_VERSION) -> dict:
    g = spec["gate"]
    out = {"reference_top": "RefModule", "candidate_top": "TopModule",
           "expected_parameters": g.get("expected_parameters", {}),
           "solver_timeout_s": g.get("solver_timeout_s", 60), "wall_timeout_s": g.get("wall_timeout_s", 120)}
    if _v(version)["language_contract"]:
        out["language_contract"] = _v(version)["language_contract"]
    if _v(version).get("checker"):
        out["checker_version"] = _v(version)["checker"]
        out["replay_timeout_s"] = g.get("replay_timeout_s", REPLAY_TIMEOUT_V4_S)
    return out


# ---------------------------------------------------------------- description audit (automated part)

def identifiers(verilog: str) -> set:
    no_comments = re.sub(r"//.*?$|/\*.*?\*/", " ", verilog, flags=re.S | re.M)
    return set(re.findall(r"\b[A-Za-z_][A-Za-z0-9_$]*\b", no_comments))


def audit_description(spec: dict, source_text: str) -> dict:
    """Automated leakage checks. A human review for ambiguity is still required."""
    desc = spec["description"]
    ports = {p["name"] for p in spec["interface"]}
    internal = identifiers(source_text) - VERILOG_KEYWORDS - ports
    words = set(re.findall(r"\b[A-Za-z_][A-Za-z0-9_]*\b", desc))
    leaked = sorted(i for i in internal if i in words and len(i) > 1)
    code_like = [pat for pat in (r"\bmodule\b", r"\bassign\b", r"\balways\b", r"<=", r"\bbegin\b",
                                 r"\bendmodule\b", r"\bcase\b\s*\(") if re.search(pat, desc)]
    return {"internal_identifiers_found": leaked, "code_constructs_found": code_like,
            "passed": not leaked and not code_like}


# ---------------------------------------------------------------- build

def build(spec_path, out_dir=None, root=ROOT, version: str = PACKAGE_VERSION) -> dict:
    """Write the package; return its manifest. Deterministic and immutable."""
    V = _v(version)
    spec = load_spec(spec_path)
    tid = spec["task_id"]
    prov = spec["provenance"]
    src = pathlib.Path(root) / prov["local_file"]
    if not src.is_file():
        raise PackageError(f"source {src} not found")
    if sha256_file(src) != prov["source_sha256"]:
        raise PackageError("source SHA-256 differs from the spec's pinned value")
    source_text = src.read_text()
    audit = audit_description(spec, source_text)
    if not audit["passed"]:
        raise PackageError(f"description audit failed: {audit}")
    vectors, mode, seed = test_vectors(spec, version)
    files = {
        f"{tid}_prompt.txt": build_prompt(spec, version),
        f"{tid}_ref.sv": build_reference(spec, source_text, version),
        f"{tid}_test.sv": build_test(spec, vectors, version),
        f"{tid}_gate.json": json.dumps(build_gate(spec, version), indent=2, sort_keys=True) + "\n",
    }
    if extract_interface(files[f"{tid}_prompt.txt"]) is None:
        raise PackageError("the harness cannot extract the interface from the prompt")
    manifest = {
        "schema": PACKAGE_SCHEMA, "packager": V["packager"], "package_version": version,
        "task_id": tid, "problem_id": tid,
        "spec": {"file": pathlib.Path(spec_path).name, "sha256": sha256_file(spec_path)},
        "provenance": prov,
        "reference": spec["reference"],
        "interface": interface_of(spec).to_dict(),
        "test": {"vectors": len(vectors), "mode": mode, "seed": seed,
                 "seed_rule": spec["test"].get("seed_rule"), "vectors_sha256": DS.vectors_sha256(vectors),
                 "input_bits": interface_of(spec).input_bits,
                 "share_of_input_space": len(set(vectors)) / (1 << interface_of(spec).input_bits)},
        "gate": build_gate(spec, version),
        "success_contract": V["success_contract"],
        "formal_available_at_evaluation": bool(spec.get("formal_available_at_evaluation", False)),
        "description_audit": {"automated": audit, "reviews": spec.get("description_audit")},
        "files": {name: sha256_bytes(text.encode()) for name, text in sorted(files.items())},
    }
    if V["language_contract"]:
        manifest["language_contract"] = LC.describe()
    if spec["reference"].get("port_map"):
        manifest["source_port_mapping"] = {"rule": "source_port_map/v1",
                                           "ports": source_port_map(spec)}
    if leaves_nettype_none(source_text):
        manifest["wrapper_rule"] = {"rule": "nettype_restore/v1",
                                    "note": "source leaves `default_nettype none; wrapper ports are `wire` and "
                                            "`default_nettype wire is restored after the wrapper"}
    top, core = spec["reference"]["top"], spec["reference"]["core_module_name"]
    pre_d103 = re.sub(r"\bmodule(\s+)" + re.escape(top) + r"\b", lambda m: "module" + m.group(1) + core, source_text)
    if DS.rename_top(source_text, top, core) != pre_d103:
        # D-103: recorded only where the end-label rule changed the bytes (no earlier package has one)
        manifest["module_rename"] = {"rule": "module_rename/v2",
                                     "note": "the source's `endmodule : <top>` label is renamed with the module"}
    if V.get("vector_rule"):
        n_dir = len(vectors) - MAX_RANDOM_VECTORS if mode == "directed+uniform_random" else 0
        manifest["test"].update({"vector_rule": V["vector_rule"], "directed_vectors": n_dir,
                                 "random_vectors": len(vectors) - n_dir if mode != "every_input" else 0})
    files[f"{tid}_package.json"] = json.dumps(manifest, indent=2, sort_keys=True) + "\n"

    out = pathlib.Path(out_dir) if out_dir else package_root(version)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        p = out / name
        if p.exists() and p.read_text() != text:
            raise PackageError(f"{p} exists with different content; packages are immutable "
                               f"(bump PACKAGE_VERSION for a new package)")
    for name, text in files.items():
        (out / name).write_text(text)
    return manifest


def verify(out_dir, task_id) -> dict:
    """Recompute every file hash against the manifest."""
    out = pathlib.Path(out_dir)
    m = json.loads((out / f"{task_id}_package.json").read_text())
    bad = {n: h for n, h in m["files"].items() if sha256_file(out / n) != h}
    if bad:
        raise PackageError(f"package files changed since packaging: {sorted(bad)}")
    return m


# ---------------------------------------------------------------- CLI

def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("mode", choices=["build", "validate"])
    ap.add_argument("spec", type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path, default=None)
    ap.add_argument("--package-version", choices=sorted(VERSIONS), default=PACKAGE_VERSION)
    ap.add_argument("--report", type=pathlib.Path, default=None,
                    help="validate: where to write the JSON report (refuses to overwrite)")
    a = ap.parse_args(argv)
    m = build(a.spec, a.out, version=a.package_version)
    out = a.out or package_root(a.package_version)
    print(f"package {m['task_id']}: {len(m['files']) + 1} files (incl. manifest) -> {out}")
    if a.mode == "build":
        return 0
    import package_validation as PV
    report = PV.validate(a.spec, out)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        with a.report.open("x") as fh:
            fh.write(text)
    print(json.dumps(report["summary"], indent=2))
    return 0 if report["summary"]["all_checks_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
