"""Proposed text-derived stopping inputs (prototype, read-only). For each decision state (a failed candidate
in an iteration record), compute inputs from THAT record and EARLIER records of the same run only.
No labels, no later records, no model calls. Usage: python3 text_inputs.py <histories_dir> <out.json>"""
import json, glob, re, sys, collections

ERR = re.compile(r":\s*(?:error|syntax error)\b:?\s*(.*)")
CLASSES = [  # ordered; first match wins
    ("interface", r"is not a port of|port .* not found|Missing (input|output|port)|Unknown port"),
    ("driver_kind", r"not a valid l-value|Cannot perform procedural assignment|multiple drivers|cannot be driven"),
    ("constant_expr", r"not allowed in a constant expr|must be constant|Cannot evaluate genvar|Unable to elaborate"),
    ("index_select", r"cannot be indexed|needs an array index|select part of scalar|out of range|out of order|non-array identifier"),
    ("declaration", r"already been declared|Could not find|Unable to bind|No function named|Unknown module|not declared"),
    ("syntax", r"syntax error|Invalid module|Malformed|Incomprehensible|missing matching|Syntax error"),
]
ASK = re.compile(r"(need(s)? (more )?(information|clarification)|please (clarify|specify|provide)|the (spec|specification|description|prompt) (does not|doesn't) (specify|state|say|define)|not specified in the (spec|specification|description)|ambiguous (spec|specification|description|requirement)|missing (information|requirement|detail)s? (in|from) the)", re.I)
HEDGE = re.compile(r"\b(might|may|possibly|perhaps|probably|likely|unsure|not sure|seems|appears to)\b", re.I)
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

def norm_msgs(compile_output):
    msgs = []
    for ln in (compile_output or "").splitlines():
        m = ERR.search(ln)
        if m:
            msgs.append(re.sub(r"`[^`']*'|'[^']*'|\b\d+\b", "X", m.group(1)).strip()[:80] or "syntax error")
        elif re.search(r":\d+: syntax error", ln):
            msgs.append("syntax error")
    return msgs

def err_class(msgs):
    for name, pat in CLASSES:
        if any(re.search(pat, m, re.I) for m in msgs):
            return name
    return "other" if msgs else None

def toks(s):
    return {w.lower() for w in WORD.findall(s or "") if len(w) > 2}

def jacc(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0

def run_states(path):
    recs = [json.loads(l) for l in open(path)]
    its = [r for r in recs if r.get("record_type") == "iteration"]
    out, prev_fps, prev_refl, prev_cats = [], [], [], []
    for r in its:
        lang = (r.get("formal_gate") or {}).get("language")
        compiled = bool(r.get("compile_ok"))
        msgs = [] if (compiled or lang) else norm_msgs(r.get("compile_output"))
        fp = tuple(sorted(set(msgs))) if msgs else None
        rf = r.get("reflection") or {}
        rec_txt = rf.get("recommended_change") or ""
        cause_txt = " ".join(str(rf.get(k) or "") for k in ("observed_problem", "root_cause"))
        cur_t = toks(rec_txt + " " + cause_txt)
        first_err_ids = set(re.findall(r"'([A-Za-z_][A-Za-z0-9_]*)'", r.get("compile_output") or "")) if msgs else set()
        state = {
            "iteration": r["iteration"], "passed": bool(r.get("pass")),
            "phase": "language_reject" if lang else ("compile_failure" if not compiled else "evaluated"),
            # T1 compiler-error class of this candidate
            "ce_class": err_class(msgs), "ce_error_lines": len(msgs),
            # T2 repeated compiler error
            "ce_same_as_previous_failure": (int(fp == prev_fps[-1]) if (fp and prev_fps) else (0 if fp else None)),
            "ce_seen_before": int(fp in prev_fps) if fp else None,
            "ce_distinct_fingerprints_so_far": len(set(prev_fps + ([fp] if fp else []))),
            # T3 repeated repair explanation (reflection on THIS candidate vs earlier reflections)
            "refl_present": int(bool(rf)),
            "refl_max_similarity_to_earlier": round(max((jacc(cur_t, t) for t in prev_refl), default=0.0), 3) if rf else None,
            "refl_category": rf.get("failure_category"),
            "refl_same_category_streak": (1 + next((i for i, c in enumerate(reversed(prev_cats)) if c != rf.get("failure_category")), len(prev_cats))) if rf else None,
            "refl_cites_error_identifier": (int(bool(first_err_ids & cur_t | {i for i in first_err_ids if i.lower() in cur_t}))) if (rf and first_err_ids) else None,
            # T4 ordinary uncertainty vs T5 asking for information
            "refl_confidence": rf.get("confidence"),
            "refl_hedge_words": len(HEDGE.findall(rec_txt + " " + cause_txt)) if rf else None,
            "refl_info_request": int(bool(ASK.search(rec_txt + " " + cause_txt + " " + (r.get("reflection_raw") or "")))) if rf else None,
            "excerpt_compile": (msgs[0] if msgs else None),
            "excerpt_root_cause": (rf.get("root_cause") or "")[:160] if rf else None,
            "excerpt_recommended": rec_txt[:160] if rf else None,
        }
        out.append(state)
        if fp: prev_fps.append(fp)
        if rf:
            prev_refl.append(cur_t); prev_cats.append(rf.get("failure_category"))
    return out

def main(root, dst):
    res = {}
    for f in sorted(glob.glob(f"{root}/**/seed_0/*/trajectory.jsonl", recursive=True)):
        batch = f.split("/")[-5] if "collection_b" in f else "?"
        res[f"{batch}/{f.split('/')[-2]}"] = run_states(f)
    json.dump(res, open(dst, "w"), indent=1)
    return res

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
