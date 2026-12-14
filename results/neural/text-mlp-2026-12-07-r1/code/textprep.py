"""Frozen text preparation for the TF-IDF arm (pure Python; no fitting here).

Inputs at a stopping decision = the CURRENT failed attempt's record only (prefix[-1]):
  * compiler text   : record['compile_output']                       (empty string if it compiled)
  * repair text     : record['reflection'] fields failure_category, observed_problem,
                      root_cause, recommended_change (NOT confidence; NOT reflection_raw)
Never used: reference code, candidate code, simulator/testbench/formal output, task/problem ids,
termination records, labels, pass flags, or any later attempt.
"""
import re

PATH_RE = re.compile(r"\S*[/\\]\S*")                       # any path-like token (absolute or relative)
FILE_RE = re.compile(r"\S+\.(?:sv|v|vh|svh|txt|log)\b(?::\d+)*:?", re.I)
NUM_RE = re.compile(r"\d+")
TOKEN_PATTERN = r"(?u)\b[a-z_][a-z_]{2,}\b"                # >=3 chars, letters/underscore only
REFLECTION_FIELDS = ("failure_category", "observed_problem", "root_cause", "recommended_change")


def _strip_ids(text, ids):
    for s in sorted({i for i in ids if i}, key=len, reverse=True):
        text = re.sub(re.escape(s.lower()), " ", text)
    return text


def ids_for(record):
    """Task/problem identifiers to remove: the full id and its part after a 'ProbNNN_' prefix."""
    out = set()
    for k in ("problem_id",):
        v = (record.get(k) or "")
        out.add(v.lower())
        m = re.match(r"prob\d+_(.+)", v.lower())
        if m: out.add(m.group(1))
    return out


def clean(text, ids):
    t = (text or "").lower()
    t = FILE_RE.sub(" ", t)
    t = PATH_RE.sub(" ", t)
    t = _strip_ids(t, ids)
    t = NUM_RE.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


def texts(prefix, extra_ids=()):
    """(compiler_text, repair_text, info) for the LAST record of an iteration-only prefix."""
    if not prefix or any(r.get("record_type") != "iteration" for r in prefix):
        raise ValueError("prefix must be non-empty and iteration records only")
    if [r["iteration"] for r in prefix] != list(range(1, len(prefix) + 1)):
        raise ValueError("non-contiguous prefix")
    rec = prefix[-1]
    if rec.get("pass"):
        raise ValueError("passing attempts are never scored")
    ids = ids_for(rec) | {i.lower() for i in extra_ids if i}
    co = rec.get("compile_output")
    rf = rec.get("reflection")
    info = {"compile_output_missing": co is None, "reflection_missing": not isinstance(rf, dict)}
    repair = " ".join(str(rf.get(f) or "") for f in REFLECTION_FIELDS) if isinstance(rf, dict) else ""
    return clean(co, ids), clean(repair, ids), info
