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


# ---------------------------------------------------------------- support_files/v1 (bounded multi-file references)
#
# A spec may list at most three supporting files from the SAME pinned repository commit as its top file,
# under reference.support_files: [{"path", "local_file", "sha256", "role", "license_evidence"}].
# Roles and their handling (never blind concatenation, never free-text replacement):
#   include      inlined, verbatim, only at a matching `include "<basename>" directive in code
#   unit_prelude compilation-unit declarations (typedefs/enum constants, include guards) placed before
#                everything else; it may not declare modules or packages; its names keep their spelling
#   package      placed after the preludes; its name is renamed to pkg_<task>__<name> at every code token
#   submodule    placed after the packages; its module name is renamed to pkg_<task>__<name> at every code token
# Fixed order in the reference: header comment, preludes, packages, submodules, top (renamed core), wrapper.
# When support_files is absent none of this runs and the package bytes are exactly as before.

SUPPORT_RULE = "support_files/v1"
SUPPORT_MAX = 3
SUPPORT_ROLES = ("include", "unit_prelude", "package", "submodule")
_ID = r"[A-Za-z_][A-Za-z0-9_$]*"
_NOT_INSTANCES = VERILOG_KEYWORDS | frozenset("""unique unique0 priority casez casex case if else for while
repeat forever return assert assume cover typedef enum struct union import export always_comb always_ff
always_latch final wait disable fork join automatic static const var localparam parameter function task""".split())


def _rename_tokens(text: str, old: str, new: str) -> str:
    """Rename the identifier token `old` to `new` wherever it occurs in code (not in comments or
    strings). Whole tokens only: `old` must not be part of a longer identifier."""
    mask = DS.code_mask(text)
    out, last = [], 0
    for m in re.finditer(rf"(?<![A-Za-z0-9_$]){re.escape(old)}(?![A-Za-z0-9_$])", text):
        if mask[m.start()]:
            out.append(text[last:m.start()]); out.append(new); last = m.end()
    out.append(text[last:])
    return "".join(out)


def _code_only(text: str) -> str:
    mask = DS.code_mask(text)
    return "".join(c if mask[i] or c == "\n" else " " for i, c in enumerate(text))


def _includes(text: str) -> list:
    """`include file names whose directive starts in code (the quoted name itself is a string)."""
    mask = DS.code_mask(text)
    return [m.group(1) for m in re.finditer(r"`include\s+\"([^\"]+)\"", text) if mask[m.start()]]


def _packages_used(text: str) -> set:
    return set(re.findall(rf"\b({_ID})\s*::", _code_only(text)))


def _modules_declared(text: str) -> list:
    return re.findall(rf"\bmodule\s+({_ID})", _code_only(text))


def _packages_declared(text: str) -> list:
    return re.findall(rf"\bpackage\s+({_ID})\s*;", _code_only(text))


def _instances(text: str) -> set:
    """Module names instantiated in code: `<name> [#(...)] <inst> (` at the start of a statement."""
    code = _code_only(text)
    names = set()
    for m in re.finditer(rf"(?:^|[;\n])\s*({_ID})(?![A-Za-z0-9_$])\s*(?:#\s*\(|{_ID}\s*\()", code):
        if m.group(1) not in _NOT_INSTANCES:
            names.add(m.group(1))
    return names


def _prelude_names(text: str) -> set:
    code = _code_only(text)
    names = set(re.findall(rf"\btypedef\b[^;]*?\b({_ID})\s*;", code, flags=re.S))
    for body in re.findall(r"\benum\b[^{]*\{([^}]*)\}", code, flags=re.S):
        names |= set(re.findall(rf"(?:^|,)\s*({_ID})", body))
    names |= set(re.findall(rf"\b(?:localparam|parameter)\b[^=;]*?\b({_ID})\s*=", code))
    return names


def support_files(spec: dict) -> list:
    return spec["reference"].get("support_files") or []


def load_support(spec: dict, root=ROOT) -> list:
    """Validate and read the declared supporting files. Returns [(entry, text)] in declared order."""
    entries = support_files(spec)
    if not isinstance(entries, list) or len(entries) > SUPPORT_MAX:
        raise PackageError(f"{SUPPORT_RULE}: at most {SUPPORT_MAX} supporting files")
    top_local = pathlib.PurePosixPath(spec["provenance"]["local_file"])
    top_upstream = pathlib.PurePosixPath(spec["provenance"]["upstream_file"])
    if top_local.parts[-len(top_upstream.parts):] != top_upstream.parts:
        raise PackageError(f"{SUPPORT_RULE}: the top file's local path does not end with its upstream path")
    commit_root = pathlib.PurePosixPath(*top_local.parts[:-len(top_upstream.parts)])
    seen, out = set(), []
    import source_audit as SA                     # licence detector used by the source audit
    for e in entries:
        if set(e) - {"path", "local_file", "sha256", "role", "license_evidence"} or e.get("role") not in SUPPORT_ROLES:
            raise PackageError(f"{SUPPORT_RULE}: bad entry {e}")
        if pathlib.PurePosixPath(e["local_file"]) != commit_root / e["path"]:
            raise PackageError(f"{SUPPORT_RULE}: {e['path']} is not from the top file's pinned repository commit")
        if e["path"] in seen or e["path"] == str(top_upstream):
            raise PackageError(f"{SUPPORT_RULE}: {e['path']} listed twice")
        seen.add(e["path"])
        p = pathlib.Path(root) / e["local_file"]
        if not p.is_file():
            raise PackageError(f"{SUPPORT_RULE}: missing supporting file {e['local_file']}")
        if sha256_file(p) != e["sha256"]:
            raise PackageError(f"{SUPPORT_RULE}: SHA-256 of {e['path']} differs from the spec's pinned value")
        text = p.read_text()
        if not SA.license_header(text) or not e.get("license_evidence"):
            raise PackageError(f"{SUPPORT_RULE}: {e['path']} has no per-file licence statement")
        out.append((e, text))
    return out


def _support_plan(spec: dict, top_text: str, loaded: list) -> dict:
    """Check dependencies and names; return the renames. Raises PackageError on any gap or conflict."""
    tid = spec["task_id"]
    by_role = {r: [(e, t) for e, t in loaded if e["role"] == r] for r in SUPPORT_ROLES}
    include_map = {pathlib.PurePosixPath(e["path"]).name: (e, t) for e, t in by_role["include"]}
    if len(include_map) != len(by_role["include"]):
        raise PackageError(f"{SUPPORT_RULE}: two include files share a basename")
    for e, t in by_role["unit_prelude"]:
        if _modules_declared(t) or _packages_declared(t):
            raise PackageError(f"{SUPPORT_RULE}: unit_prelude {e['path']} declares a module or package")
    mods, pkgs = {}, {}
    for e, t in by_role["submodule"]:
        names = _modules_declared(t)
        if len(names) != 1:
            raise PackageError(f"{SUPPORT_RULE}: submodule file {e['path']} must declare exactly one module")
        mods[names[0]] = e
    for e, t in by_role["package"]:
        names = _packages_declared(t)
        if len(names) != 1 or _modules_declared(t):
            raise PackageError(f"{SUPPORT_RULE}: package file {e['path']} must declare exactly one package")
        pkgs[names[0]] = e
    top = spec["reference"]["top"]
    if len(mods) != len(by_role["submodule"]) or len(pkgs) != len(by_role["package"]) or top in mods or set(mods) & set(pkgs):
        raise PackageError(f"{SUPPORT_RULE}: conflicting module or package names")
    # every dependency used by the top or by a supporting file must be declared
    code_texts = [top_text] + [t for _, t in by_role["submodule"]] + [t for _, t in by_role["package"]] + \
                 [t for _, t in by_role["include"]]
    for t in code_texts + [t for _, t in by_role["unit_prelude"]]:
        for inc in _includes(t):
            if pathlib.PurePosixPath(inc).name not in include_map:
                raise PackageError(f"{SUPPORT_RULE}: undeclared include {inc!r}")
        for pk in _packages_used(t):
            if pk not in pkgs:
                raise PackageError(f"{SUPPORT_RULE}: undeclared package {pk!r}")
    for t in [top_text] + [t for _, t in by_role["submodule"]]:
        for inst in _instances(t):
            if inst not in mods:
                raise PackageError(f"{SUPPORT_RULE}: undeclared submodule {inst!r}")
    unused = [e["path"] for e, t in loaded if e["role"] == "submodule" and
              not any(_modules_declared(t)[0] in _instances(x) for x in [top_text] + [y for _, y in by_role["submodule"]])]
    if unused:
        raise PackageError(f"{SUPPORT_RULE}: declared submodule never instantiated: {unused}")
    renames = {n: f"pkg_{tid}__{n}" for n in list(pkgs) + list(mods)}
    everything = "\n".join([top_text] + [t for _, t in loaded])
    taken = set(re.findall(_ID, _code_only(everything)))
    reserved = {"TopModule", "RefModule", spec["reference"]["core_module_name"]} | {p["name"] for p in spec["interface"]}
    for old, new in renames.items():
        if new in taken or new in reserved:
            raise PackageError(f"{SUPPORT_RULE}: renamed name {new} already in use")
    prelude = set().union(*[_prelude_names(t) for _, t in by_role["unit_prelude"]]) if by_role["unit_prelude"] else set()
    if prelude & (reserved | set(renames) | set(renames.values())):
        raise PackageError(f"{SUPPORT_RULE}: unit_prelude names conflict: {sorted(prelude & (reserved | set(renames)))}")
    return {"renames": renames, "include_map": include_map, "by_role": by_role, "prelude_names": sorted(prelude)}


def _expand_includes(text: str, include_map: dict, depth=0) -> str:
    if depth > SUPPORT_MAX:
        raise PackageError(f"{SUPPORT_RULE}: include nesting too deep")
    mask = DS.code_mask(text)
    out, last = [], 0
    for m in re.finditer(r"`include\s+\"([^\"]+)\"[^\n]*", text):
        if not mask[m.start()]:
            continue
        e, t = include_map[pathlib.PurePosixPath(m.group(1)).name]
        body = _expand_includes(t, include_map, depth + 1)
        out.append(text[last:m.start()])
        out.append(f"// ---- {SUPPORT_RULE}: begin include {e['path']} (sha256 {e['sha256'][:12]})\n"
                   + body.rstrip("\n") + f"\n// ---- {SUPPORT_RULE}: end include {e['path']}")
        last = m.end()
    out.append(text[last:])
    return "".join(out)


def assemble_support(spec: dict, top_text: str, loaded: list) -> tuple:
    """Return (text placed before the core module, the top text with includes expanded and names renamed, plan)."""
    plan = _support_plan(spec, top_text, loaded)
    ren = plan["renames"]
    def fix(t):
        t = _expand_includes(t, plan["include_map"])
        for old in sorted(ren, key=len, reverse=True):
            t = _rename_tokens(t, old, ren[old])
        return t
    parts = [f"// ---- {SUPPORT_RULE}: supporting files from the same pinned commit (order: unit_prelude, "
             "package, submodule; includes inlined in place)\n"]
    for e, _ in loaded:
        parts.append(f"//   {e['role']:<12} {e['path']}  sha256 {e['sha256']}\n")
    for role in ("unit_prelude", "package", "submodule"):
        for e, t in plan["by_role"][role]:
            parts.append(f"// ---- {SUPPORT_RULE}: begin {role} {e['path']}\n" + fix(t).rstrip("\n") +
                         f"\n// ---- {SUPPORT_RULE}: end {role} {e['path']}\n")
    return "".join(parts), fix(top_text), plan


def build_reference(spec: dict, source_text: str, version: str = PACKAGE_VERSION, root=ROOT) -> str:
    ref = spec["reference"]
    support_prefix = ""
    if support_files(spec):                           # support_files/v1; absent -> unchanged path
        support_prefix, source_text, _ = assemble_support(spec, source_text, load_support(spec, root))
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
    return support_prefix + core.rstrip("\n") + "\n" + wrapper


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
    loaded = load_support(spec, root) if support_files(spec) else []
    audit = audit_description(spec, "\n".join([source_text] + [t for _, t in loaded]))
    if not audit["passed"]:
        raise PackageError(f"description audit failed: {audit}")
    vectors, mode, seed = test_vectors(spec, version)
    files = {
        f"{tid}_prompt.txt": build_prompt(spec, version),
        f"{tid}_ref.sv": (build_reference(spec, source_text, version, root=root) if loaded
                         else build_reference(spec, source_text, version)),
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
    if loaded:
        plan = _support_plan(spec, source_text, loaded)
        manifest["support_files"] = {"rule": SUPPORT_RULE, "order": ["unit_prelude", "package", "submodule", "top", "wrapper"],
                                     "files": [dict(e, license_header=__import__("source_audit").license_header(t))
                                               for e, t in loaded],
                                     "renames": plan["renames"], "prelude_names": plan["prelude_names"],
                                     "note": "supporting code is in the reference only, never in the prompt"}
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
