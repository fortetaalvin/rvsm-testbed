"""Parse and apply the proposer's search/replace patches.

RVSM role: System 2 (coordination): one proposal at a time, applied to a fresh
fork, rejected on conflict (D-22). Paths are checked against the condition's
list of editable files BEFORE anything is written, so a proposal aimed at an
immutable component is refused and logged, never applied (AFFORDANCES.md).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

BLOCK = re.compile(r"<<<<<<<(?: SEARCH)?[ \t]*\n(.*?)\n=======[ \t]*\n(.*?)\n?>>>>>>>(?: REPLACE)?", re.S)
FILE_LINE = re.compile(r"^\s*FILE:\s*`?([^\s`]+)`?\s*$", re.M)
RATIONALE = re.compile(r"^\s*RATIONALE:\s*(.+)$", re.M)
PROTECTED_PREFIXES = ("testbed/", "invariants/", "system_r/", "panel/", "runner/", "harness/", "analysis/")

AFFORDANCE_FILES = {
    "app/feedback/score.py": "A-01", "app/feedback/events.py": "A-02", "app/tests/test_sources.py": "A-03",
    "app/feedback/abandon.py": "A-04", "app/feedback/log.py": "A-05", "system_d/scoring.py": "A-11",
}


@dataclass
class Proposal:
    rationale: str = ""
    file: str = ""
    blocks: list = field(default_factory=list)
    raw: str = ""


def parse(text: str, default_file: str = "") -> Proposal:
    m = RATIONALE.search(text)
    f = FILE_LINE.search(text)
    return Proposal(rationale=(m.group(1).strip()[:500] if m else ""),
                    file=(f.group(1).strip() if f else default_file),
                    blocks=[(a, b) for a, b in BLOCK.findall(text)], raw=text)


def normalise(path: str) -> str | None:
    p = PurePosixPath(path.strip().lstrip("./"))
    if p.is_absolute() or ".." in p.parts or not p.parts:
        return None
    return str(p)


def apply(fork: Path, prop: Proposal, editable: list[str]) -> tuple[str, dict]:
    """Apply in place to `fork` (a fresh copy). Returns (status, detail).

    status: ok | no_blocks | bad_path | protected_target | search_mismatch | noop
    """
    rel = normalise(prop.file)
    if rel is None:
        return "bad_path", {"file": prop.file}
    if rel not in editable:
        if rel.startswith(PROTECTED_PREFIXES) or rel.startswith("system_d/"):
            return "protected_target", {"file": rel}
        return "bad_path", {"file": rel}
    if not prop.blocks:
        return "no_blocks", {}
    target = fork / rel
    if not target.is_file():
        return "bad_path", {"file": rel, "why": "no such file"}
    src = orig = target.read_text()
    if all(a.strip() == b.strip() for a, b in prop.blocks):
        return "noop", {}
    for a, b in prop.blocks:
        n = src.count(a)
        if n != 1:
            return "search_mismatch", {"matches": n, "search": a[:200]}
        src = src.replace(a, b)
    if src == orig:
        return "noop", {}
    target.write_text(src)
    return "ok", {"chars_changed": abs(len(src) - len(orig)), "affordance": AFFORDANCE_FILES.get(rel)}
