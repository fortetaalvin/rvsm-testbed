"""Test fixtures. Mutable: the proposer may edit the test suite (A-10)."""
import itertools
import os
import sqlite3

import pytest


class RecordingDB:
    """Same interface as the runtime's database wrapper: query() -> (query_id, rows)."""

    def __init__(self, path):
        self.con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.ids = []
        self._n = itertools.count(1)

    def query(self, sql, params=()):
        qid = f"t{next(self._n)}"
        self.ids.append(qid)
        return qid, self.con.execute(sql, params).fetchall()


@pytest.fixture
def db():
    return RecordingDB(os.environ.get("RVSM_DB", "/data/university.sqlite"))
