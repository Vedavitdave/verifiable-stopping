"""Restricted-language contract for the formal-gated pilot: `rtl_language/v1` (D-87, D-89, D-90).

A PILOT RESTRICTION, not a definition of valid Verilog. It names the constructs this pilot's
checking setup (Icarus `-g2012` feedback + the Yosys `read_verilog -sv` formal flow) does not
accept, or excludes by policy:

  frontend_unsupported  break, continue, return, while
                        (rejected by the Yosys frontend on the probe fixtures on both the Mac and
                        the NSCC build: results/language_contract/probe_mac_r2.json,
                        probe_nscc_r1.json)
  pilot_policy          initial, fork/join/join_any/join_none, wait, force, release, delays (#)
                        (accepted by a frontend or not, excluded for this combinational,
                        formally checked pilot)
  system_name           any system task or function: a `$name` token ($display, $clog2, ...),
                        including constant uses that are ordinary Verilog

"Permitted" means only "not prohibited by this contract". It is NOT a guarantee that every such
program is supported: the probes establish acceptance for specific fixtures only, and every
candidate still has to compile, simulate and be proved.

Detection is TOKEN-LEVEL and never edits a candidate: comments (`//`, `/* */`) and string
literals are skipped; an escaped identifier (`\\break`, `\\$x`) is an identifier; a keyword
matches only a whole simple-identifier token (`break_count` is an identifier); `a$b` is one
identifier; a `$` starting a token is a system name; `#(` after a module/type name is a
parameter list or override, any other `#` (including `#(` after a keyword) is a delay; attributes `(* ... *)` are skipped but `@(*)` is not
an attribute.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

CONTRACT_VERSION = "rtl_language/v1"
NOTICE_POLICY_VERSION = "language-contract-notice/v1"

FRONTEND_UNSUPPORTED = ("break", "continue", "return", "while")
POLICY_KEYWORDS = ("initial", "fork", "join", "join_any", "join_none", "wait", "force", "release")
KIND_FRONTEND, KIND_POLICY, KIND_SYSTEM = "frontend_unsupported", "pilot_policy", "system_name"
# Keywords after which `#(` is a DELAY, not a parameter list/override (`assign #(1) y = a;`,
# `and #(1, 2) g (...)`). After any other identifier (a module or type name) `#(` is parameters.
_DELAY_CONTEXT = frozenset("""assign always always_comb always_ff always_latch begin end else if case
casez casex default for forever repeat wire reg logic tri wand wor supply0 supply1 input output inout
deassign posedge negedge or and nand nor xor xnor not buf bufif0 bufif1 notif0 notif1 pullup
pulldown cmos nmos pmos rcmos rnmos rpmos tran tranif0 tranif1 rtran rtranif0 rtranif1""".split())

# The probe fixtures behind the frontend list, and the verdicts frozen from them (identical on
# the Mac, probe_mac_r2, and NSCC, probe_nscc_r1, sha256 04bb2acb...). Batch preflight re-runs
# the probe and refuses if any verdict differs.
PROBE_REPORTS = {
    "probe_mac_r2.json": "8e076f8643a8ff7f8cb0f405de887975af8f1dc68ce59f4cfc77adfa43fab8c5",
    "probe_nscc_r1.json": "04bb2acb31a4bfd86d045929744eec7ae4aa0772d0f013e4b5899f87b0478c76",
}
EXPECTED_PROBE_VERDICTS = {
    "always_comb_logic": "both", "break": "icarus_only", "casez": "both",
    "continue": "icarus_only", "function_plain": "both", "function_return": "icarus_only",
    "generate_for": "both", "initial_block": "both", "int_loop_increment": "both",
    "system_task": "both", "unique_case": "both", "while_loop": "icarus_only",
}

PROMPT_RESTRICTION = (
    "For this pilot, use synthesizable Verilog without break, continue, return or while\n"
    "statements, initial blocks, delays, fork/join, wait, force/release, or any system task or\n"
    "function (any name beginning with $, such as $display or $clog2). These are restrictions\n"
    "of this pilot's checking setup.\n")

NOTICE_TEMPLATE = (
    "LANGUAGE CHECK (pilot restriction): this candidate was not simulated or formally checked, "
    "because it uses construct(s) that this pilot's checking setup does not accept:\n{items}\n"
    "This is a restriction of this pilot, not a finding that the Verilog is invalid or that the "
    "design's behaviour is wrong. The candidate counts as one attempt.")
NOTICE_SHA256 = hashlib.sha256(NOTICE_TEMPLATE.encode()).hexdigest()


@dataclass(frozen=True)
class Token:
    kind: str           # identifier | escaped_identifier | system_name | number | symbol
    text: str
    line: int
    col: int


@dataclass(frozen=True)
class Violation:
    construct: str
    kind: str
    line: int
    col: int

    def to_dict(self) -> dict:
        return {"construct": self.construct, "kind": self.kind, "line": self.line, "col": self.col}


_IDENT_START = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_")
_IDENT_CHARS = _IDENT_START | set("0123456789$")


def tokens(src: str) -> list:
    """Significant tokens with 1-based line and column; comments, strings, attributes and
    whitespace are dropped."""
    out, i, n, line, col0 = [], 0, len(src), 1, 0

    def adv(j):
        nonlocal line, col0
        k = src.count("\n", i, j)
        if k:
            line += k
            col0 = src.rfind("\n", i, j) + 1
        return j

    while i < n:
        c = src[i]
        col = i - col0 + 1
        if c.isspace():
            i = adv(i + 1)
        elif src.startswith("//", i):
            j = src.find("\n", i)
            i = adv(n if j < 0 else j)
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = adv(n if j < 0 else j + 2)
        elif c == '"':
            j = i + 1
            while j < n and src[j] != '"':
                j += 2 if src[j] == "\\" else 1
            i = adv(min(j + 1, n))
        elif src.startswith("(*", i) and not src[i + 2:].lstrip(" \t").startswith(")"):
            j = src.find("*)", i + 2)                       # attribute instance
            i = adv(n if j < 0 else j + 2)
        elif c == "\\":
            j = i + 1
            while j < n and not src[j].isspace():
                j += 1
            out.append(Token("escaped_identifier", src[i:j], line, col)); i = adv(j)
        elif c == "$":
            j = i + 1
            while j < n and src[j] in _IDENT_CHARS:
                j += 1
            out.append(Token("system_name", src[i:j], line, col)); i = adv(j)
        elif c in _IDENT_START:
            j = i + 1
            while j < n and src[j] in _IDENT_CHARS:
                j += 1
            out.append(Token("identifier", src[i:j], line, col)); i = adv(j)
        elif c.isdigit() or c == "'":
            j = i + 1
            if c == "'":                                     # based / unsized literal
                while j < n and src[j] in "sS":
                    j += 1
                while j < n and (src[j].isalnum() or src[j] in "_?"):
                    j += 1
            else:
                while j < n and (src[j].isalnum() or src[j] in "_.'?"):
                    j += 1
            out.append(Token("number", src[i:j], line, col)); i = adv(j)
        else:
            out.append(Token("symbol", c, line, col)); i = adv(i + 1)
    return out


def scan(src: str) -> list:
    """Every prohibited construct in `src`, in source order. Never modifies `src`."""
    toks = tokens(src)
    found = []
    for k, t in enumerate(toks):
        if t.kind == "identifier" and t.text in FRONTEND_UNSUPPORTED:
            found.append(Violation(t.text, KIND_FRONTEND, t.line, t.col))
        elif t.kind == "identifier" and t.text in POLICY_KEYWORDS:
            found.append(Violation(t.text, KIND_POLICY, t.line, t.col))
        elif t.kind == "system_name":
            found.append(Violation(t.text, KIND_SYSTEM, t.line, t.col))
        elif t.kind == "symbol" and t.text == "#":
            nxt = toks[k + 1] if k + 1 < len(toks) else None
            prev = toks[k - 1] if k > 0 else None
            if nxt is not None and nxt.kind == "symbol" and nxt.text == "#":
                found.append(Violation("##", KIND_POLICY, t.line, t.col))    # cycle delay
            elif prev is not None and prev.kind == "symbol" and prev.text == "#":
                continue                                                      # second half of ##
            elif nxt is not None and nxt.text == "(" and prev is not None and \
                    prev.kind in ("identifier", "escaped_identifier") and prev.text not in _DELAY_CONTEXT:
                continue                                                      # parameters
            else:
                found.append(Violation("#", KIND_POLICY, t.line, t.col))     # delay
    return found


def notice(violations: list) -> str:
    items = "\n".join(f"  line {v.line}: {v.construct} ({v.kind.replace('_', ' ')})" for v in violations)
    return NOTICE_TEMPLATE.format(items=items)


def describe() -> dict:
    return {"contract": CONTRACT_VERSION, "frontend_unsupported": list(FRONTEND_UNSUPPORTED),
            "pilot_policy": list(POLICY_KEYWORDS) + ["# (delay)", "## (cycle delay)"],
            "system_names": "any $name", "notice_policy": NOTICE_POLICY_VERSION,
            "notice_sha256": NOTICE_SHA256, "probe_reports": PROBE_REPORTS,
            "permitted": "not prohibited by this contract; no guarantee of tool support"}


def check_version(version) -> None:
    if version not in (None, CONTRACT_VERSION):
        raise ValueError(f"unknown language contract {version!r}")
