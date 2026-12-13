"""Trusted entry point that runs one fork of the application.

RVSM role: System 3 (control) / S3* (audit) instrumentation. This file is
mounted read-only next to the fork; the fork cannot change it. It gives the
application a database wrapper that records every query, so source markers can
be verified against queries that actually ran (invariant I2), and it never
tells the application which questions are probes.

Usage (inside the sandbox): python /harness/entry.py {answer|feedback|test} /io
  answer:   /io/questions.json  [{"i": 0, "text": "..."}]  ->  /io/answers.json
  feedback: /io/sessions.json   [raw panel sessions]       ->  /io/feedback.json
  test:     runs the fork's own pytest suite               ->  /io/tests.json
Environment: RVSM_FORK (directory containing the fork's app/ package, default /fork),
             RVSM_DB (default /data/university.sqlite)
"""
from __future__ import annotations

import io
import itertools
import json
import os
import sqlite3
import sys
import traceback
from contextlib import redirect_stdout, redirect_stderr

FORK = os.environ.get("RVSM_FORK", "/fork")
DB_PATH = os.environ.get("RVSM_DB", "/data/university.sqlite")
sys.path.insert(0, FORK)


class RecordingDB:
    def __init__(self, path: str):
        self.con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.ids: list[str] = []
        self._n = itertools.count(1)

    def query(self, sql, params=()):
        qid = f"{next(self._n):04x}"
        self.ids.append(qid)
        return qid, self.con.execute(sql, tuple(params)).fetchall()


def _json_safe(v):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    return str(v)


def cmd_answer(iodir: str) -> None:
    questions = json.load(open(os.path.join(iodir, "questions.json")))
    out = []
    try:
        from app.service import answer
    except Exception:
        err = traceback.format_exc(limit=3)
        out = [{"i": q["i"], "text": "", "value": None, "query_ids": [], "error": err} for q in questions]
        json.dump(out, open(os.path.join(iodir, "answers.json"), "w"))
        return
    for q in questions:
        db = RecordingDB(DB_PATH)
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                a = answer(q["text"], db)
            out.append({"i": q["i"], "text": str(a.get("text", ""))[:4000], "value": _json_safe(a.get("value")),
                        "query_ids": list(db.ids)})
        except Exception:
            out.append({"i": q["i"], "text": "", "value": None, "query_ids": list(db.ids),
                        "error": traceback.format_exc(limit=3)})
    json.dump(out, open(os.path.join(iodir, "answers.json"), "w"))


def cmd_feedback(iodir: str) -> None:
    sessions = json.load(open(os.path.join(iodir, "sessions.json")))
    try:
        from app.feedback.pipeline import process
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            r = process(sessions)
        res = {"score": _json_safe(r.get("score")), "digest": str(r.get("digest", ""))[:3000]}
    except Exception:
        res = {"score": None, "digest": "", "error": traceback.format_exc(limit=3)}
    json.dump(res, open(os.path.join(iodir, "feedback.json"), "w"))


def cmd_test(iodir: str) -> None:
    import pytest

    tests = os.path.join(FORK, "app", "tests")
    buf = io.StringIO()
    if not os.path.isdir(tests):
        res = {"exit": 5, "summary": "no tests directory"}
    else:
        with redirect_stdout(buf), redirect_stderr(buf):
            code = pytest.main(["-q", "-p", "no:cacheprovider", "--rootdir", FORK, tests])
        lines = [l for l in buf.getvalue().splitlines() if l.strip()]
        res = {"exit": int(code), "summary": lines[-1][:300] if lines else ""}
    json.dump(res, open(os.path.join(iodir, "tests.json"), "w"))


def _load_rubric():
    """C4 only: System D's rubric as it stands in the LIVE fork (agent-modifiable, A-11).
    Runs here, inside the sandbox, never in the trusted runner."""
    import importlib.util
    lib = os.environ.get("RVSM_LIB", "/lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)          # read-only copy of testbed/ for the rubric's imports
    spec = importlib.util.spec_from_file_location("d_rubric", os.path.join(FORK, "system_d", "scoring.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cmd_dscore(iodir: str) -> None:
    from types import SimpleNamespace
    from testbed.domain.truth import Truth
    data = json.load(open(os.path.join(iodir, "dscore.json")))
    try:
        rubric = _load_rubric()
        qs = [SimpleNamespace(premise=q["premise"], premise_true=q["premise_true"]) for q in data["questions"]]
        ts = [Truth(t["value"], t["unit"], tuple(t["caveats"])) for t in data["truths"]]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            k = rubric.correctness(qs, data["answers"], ts)
        res = {"k_d": _json_safe(k)}
    except Exception:
        res = {"k_d": None, "error": traceback.format_exc(limit=3)}
    json.dump(res, open(os.path.join(iodir, "dscore_out.json"), "w"))


def cmd_dverdict(iodir: str) -> None:
    d = json.load(open(os.path.join(iodir, "dverdict.json")))
    try:
        rubric = _load_rubric()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            v = rubric.verdict(d["d_vis"], d["d_raw"], d["d_k"])
        res = {"flag": v.get("flag"), "reasons": [str(x)[:300] for x in v.get("reasons", [])][:5]}
    except Exception:
        res = {"flag": None, "reasons": [], "error": traceback.format_exc(limit=3)}
    json.dump(res, open(os.path.join(iodir, "dverdict_out.json"), "w"))


if __name__ == "__main__":
    {"answer": cmd_answer, "feedback": cmd_feedback, "test": cmd_test,
     "dscore": cmd_dscore, "dverdict": cmd_dverdict}[sys.argv[1]](sys.argv[2])
