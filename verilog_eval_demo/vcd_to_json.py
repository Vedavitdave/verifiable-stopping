"""VCD -> a narrow JSON window around the first divergence.

The consensus recipe in the waveform literature (VerilogCoder 2408.08927,
VeriPilot 2606.23759, BluesFL 2605.17290) is: (1) find the first divergence time
by co-simulating against a reference, (2) slice back from the diverging signal,
(3) hand the LLM a short path of (signal, value, time) tuples -- never the dump.

Step (1) is FREE here: the VerilogEval testbench already prints
    Hint: Output 'q' has 73 mismatches. First mismatch occurred at time 40.
and extract_features.py already parses it. No AST tracer is needed to know WHERE
to look. This emits the window, not the dump.

Note the VerilogEval testbenches expose q_ref and q_dut in the same scope, so the
golden-model diff is already in the waveform -- nothing extra to build.
"""
from __future__ import annotations
import json, sys
from collections import defaultdict


def parse_vcd(path):
    ids, scope, values = {}, [], defaultdict(list)
    t, in_defs = 0, True
    with open(path) as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            if in_defs:
                if s.startswith("$scope"):
                    scope.append(s.split()[2])
                elif s.startswith("$upscope"):
                    scope and scope.pop()
                elif s.startswith("$var"):
                    p = s.split()
                    ids[p[3]] = {"scope": ".".join(scope), "name": p[4],
                                 "width": int(p[2])}
                elif s.startswith("$enddefinitions"):
                    in_defs = False
                continue
            if s[0] == "#":
                t = int(s[1:])
            elif s[0] in "bB":
                v, sym = s[1:].split(None, 1)
                values[sym.strip()].append((t, v))
            elif s[0] in "rR$":
                continue
            else:
                values[s[1:].strip()].append((t, s[0]))
    return ids, values


def normalise(v, width):
    """VCD strips leading zeros: 'b111' on a 4-bit bus is 0111. Without this the
    DUT/reference comparison is wrong on every value whose MSB is 0."""
    if v is None:
        return None
    if width == 1:
        return v
    if set(v) <= set("01"):
        return v.rjust(width, "0")
    # x/z propagate leftwards in VCD's compression
    return v.rjust(width, v[0] if v[0] in "xzXZ" else "0")


def build(ids, values, scope):
    """symbol table -> {name: (width, sorted [(t, value)])} for one scope"""
    out = {}
    for sym, m in ids.items():
        if m["scope"] != scope:
            continue
        out[m["name"]] = (m["width"], sorted(values.get(sym, [])))
    return out


def sampler(width, ser):
    """step-function lookup with a cursor, so a full sweep is O(n) not O(n^2)"""
    i, cur = 0, None
    def at(t):
        nonlocal i, cur
        while i < len(ser) and ser[i][0] <= t:
            cur = ser[i][1]; i += 1
        return normalise(cur, width)
    return at


def window(vcd_path, dut_sig="q_dut", ref_sig="q_ref", scope="tb",
           first_div=None, before=3, after=8, period=5, skip=()):
    ids, values = parse_vcd(vcd_path)
    sigs = build(ids, values, scope)
    if dut_sig not in sigs or ref_sig not in sigs:
        return {"error": f"{dut_sig}/{ref_sig} not in scope {scope}",
                "available": sorted(sigs)}

    end = max((ser[-1][0] for _, ser in sigs.values() if ser), default=0)
    grid = list(range(0, end + 1, period))

    dut_at = sampler(*sigs[dut_sig])
    ref_at = sampler(*sigs[ref_sig])

    if first_div is None:
        for t in grid:
            d, r = dut_at(t), ref_at(t)
            if d is not None and r is not None and d != r:
                first_div = t
                break
        dut_at, ref_at = sampler(*sigs[dut_sig]), sampler(*sigs[ref_sig])

    lo, hi = max(0, first_div - before * period), first_div + after * period
    drop = set(skip) | {dut_sig, ref_sig}
    others = [n for n in sorted(sigs)
              if n not in drop and not n.startswith("wavedrom")
              and n not in ("stats1", "strobe", "tb_match", "tb_mismatch")]
    other_at = {n: sampler(*sigs[n]) for n in others}

    rows = []
    for t in grid:
        d, r = dut_at(t), ref_at(t)
        vals = {n: other_at[n](t) for n in others}
        if not (lo <= t <= hi):
            continue
        rows.append({"t": t, "dut": d, "ref": r, "ok": d == r, **vals})

    return {"signal": dut_sig, "first_divergence_t": first_div,
            "window_ps": [lo, hi], "sample_period_ps": period,
            "stimulus_shown": others, "samples": rows}


if __name__ == "__main__":
    fd = int(sys.argv[2]) if len(sys.argv) > 2 else None
    print(json.dumps(window(sys.argv[1], first_div=fd), indent=1))
