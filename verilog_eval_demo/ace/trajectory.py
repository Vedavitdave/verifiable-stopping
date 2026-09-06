"""Loading trajectories so downstream consumers cannot confuse the two record types.

Every JSONL line carries `record_type`:
    "iteration"    one evaluated candidate
    "termination"  the single final event, carrying why the run ended

A terminal record is NOT an evaluated candidate. It has no candidate, no metric and
no model calls, so counting it as a trial would inflate trial counts and corrupt any
per-trial training set built from these files. Use these helpers rather than reading
the raw lines.
"""
from __future__ import annotations

import json
import pathlib
from typing import Any, Iterator, Optional

ITERATION = "iteration"
TERMINATION = "termination"


def read_records(path) -> list[dict[str, Any]]:
    """Every record, both types, in file order."""
    p = pathlib.Path(path)
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def iterations(path) -> list[dict[str, Any]]:
    """Evaluated candidates only -- the trial-level rows. Excludes the terminal event.

    Records written before `record_type` existed are treated as iterations, which is
    what they were: the field was introduced alongside the terminal event.
    """
    return [r for r in read_records(path) if r.get("record_type", ITERATION) == ITERATION]


def terminal(path) -> Optional[dict[str, Any]]:
    """The single terminal event, or None for a trajectory that never finished."""
    for r in reversed(read_records(path)):
        if r.get("record_type") == TERMINATION:
            return r
    return None


def candidate_count(path) -> int:
    """Number of evaluated candidates. The terminal event never counts."""
    return len(iterations(path))


def iter_trials(root, pattern: str = "**/trajectory.jsonl") -> Iterator[dict[str, Any]]:
    """Every trial-level row under a results root, terminal events excluded."""
    for p in sorted(pathlib.Path(root).glob(pattern)):
        yield from iterations(p)
