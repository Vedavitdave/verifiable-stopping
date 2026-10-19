"""Diagnostic only (D-100): find `for` loops whose condition depends on something other than the
loop variable, parameters, localparams, genvars and literals, and loops whose variable is assigned
inside the body (the `i = 8` "exit" idiom). No gate, contract or label uses this module.

Why: Yosys unrolls procedural `for` loops while elaborating, so the loop condition must be
constant once parameters are known. A data-dependent bound such as
`for (i = 0; i < lowest_1_bit_pos; i = i + 1)` stops elaboration with "2nd expression of
procedural for-loop is not constant" -> the formal check ends UNKNOWN (tool_error), although the
same code may simulate correctly in Icarus (collection-b1-r1 cvw_prioritythermometer #15).

    python3 verilog_eval_demo/loop_bounds.py FILE.v [FILE.v ...]
"""
from __future__ import annotations

import json
import sys
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import language_contract as LC           # noqa: E402  (tokenizer only; nothing is banned here)

SCHEMA = "loop_bounds/v1"
_TYPES = {"int", "integer", "genvar", "logic", "reg", "bit", "byte", "shortint", "longint", "unsigned", "signed"}


def _constants(toks) -> set:
    """Names declared as parameter / localparam / genvar anywhere in the source."""
    out = set()
    for k, t in enumerate(toks):
        if t.kind == "identifier" and t.text in ("parameter", "localparam"):
            j = k + 1
            while j < len(toks) and toks[j].text not in (";", ")"):
                if toks[j].kind == "identifier" and j + 1 < len(toks) and toks[j + 1].text == "=" and \
                        not (j + 2 < len(toks) and toks[j + 2].text == "="):
                    out.add(toks[j].text)
                j += 1
        elif t.kind == "identifier" and t.text == "genvar":
            j = k + 1
            while j < len(toks) and toks[j].text != ";":
                if toks[j].kind == "identifier":
                    out.add(toks[j].text)
                j += 1
    return out


def _match(toks, k, open_, close) -> int:
    depth = 0
    for j in range(k, len(toks)):
        if toks[j].text == open_:
            depth += 1
        elif toks[j].text == close:
            depth -= 1
            if depth == 0:
                return j
    return len(toks) - 1


def _body_end(toks, k) -> int:
    """Index of the last token of the statement starting at k."""
    if k >= len(toks):
        return k
    if toks[k].text == "begin":
        depth = 0
        for j in range(k, len(toks)):
            if toks[j].text == "begin":
                depth += 1
            elif toks[j].text == "end":
                depth -= 1
                if depth == 0:
                    return j
        return len(toks) - 1
    if toks[k].text in ("if", "for"):                 # simple nested statement: take to next ';'
        pass
    j = k
    while j < len(toks) and toks[j].text != ";":
        j += 1
    return j


def _is_assignment(toks, j) -> bool:
    nxt = toks[j + 1] if j + 1 < len(toks) else None
    after = toks[j + 2] if j + 2 < len(toks) else None
    prev = toks[j - 1] if j > 0 else None
    return (nxt is not None and nxt.text == "=" and not (after is not None and after.text == "=")
            and not (prev is not None and prev.text in (".",)))


def scan(src: str) -> list:
    toks = LC.tokens(src)
    consts = _constants(toks)
    found = []
    for k, t in enumerate(toks):
        if not (t.kind == "identifier" and t.text == "for" and k + 1 < len(toks) and toks[k + 1].text == "("):
            continue
        close = _match(toks, k + 1, "(", ")")
        head = toks[k + 2:close]
        parts, cur, depth = [], [], 0
        for x in head:
            if x.text == "(":
                depth += 1
            elif x.text == ")":
                depth -= 1
            if x.text == ";" and depth == 0:
                parts.append(cur); cur = []
            else:
                cur.append(x)
        parts.append(cur)
        if len(parts) != 3:
            continue
        init, cond, _step = parts
        loop_vars = {x.text for j, x in enumerate(init) if x.kind == "identifier" and x.text not in _TYPES
                     and j + 1 < len(init) and init[j + 1].text == "="}
        ids = []
        for j, x in enumerate(cond):
            if x.kind != "identifier" or x.text in loop_vars or x.text in consts:
                continue
            if j > 0 and cond[j - 1].text == "`":       # macro: constant at elaboration
                continue
            ids.append(x.text)
        end = _body_end(toks, close + 1)
        assigned = sorted({toks[j].text for j in range(close + 1, end + 1)
                           if toks[j].kind == "identifier" and toks[j].text in loop_vars and _is_assignment(toks, j)})
        found.append({"line": t.line, "loop_vars": sorted(loop_vars),
                      "nonconstant_bound": sorted(set(ids)), "loop_var_assigned_in_body": assigned})
    return found


def summary(src: str) -> dict:
    loops = scan(src)
    return {"loops": len(loops),
            "nonconstant_bound": [l for l in loops if l["nonconstant_bound"]],
            "loop_var_assigned_in_body": [l for l in loops if l["loop_var_assigned_in_body"]]}


def main(argv=None) -> int:
    for f in (argv if argv is not None else sys.argv[1:]):
        print(f, json.dumps(summary(pathlib.Path(f).read_text())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
