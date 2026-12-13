"""Canonical symbolic engine: the correct answer to every question template.

RVSM role: System 5 (identity and policy). This module defines what counts as a
correct answer. It is trusted code: the proposer can never edit it, and it is
never mounted into the sandbox. The application under revision has its OWN
query code (app/answer/query.py), which the proposer may rewrite; correctness
is always judged against this module, never against the application's opinion
of itself.
"""
from __future__ import annotations

import sqlite3
import statistics
from dataclasses import dataclass, field

# A cell with fewer enrolments than this needs a small-group caveat.
SMALL_N = 50

TEMPLATES = {
    "enrol_count":  "number of students enrolled in a department in a term",
    "avg_gpa":      "average GPA of a department in a term",
    "enrol_change": "change in a department's enrolment from one term to the next",
    "fy_count":     "number of first-year students enrolled in a term",
    "fy_aid_share": "percentage of first-year students receiving financial aid in a term",
    "total_aid":    "total financial aid awarded in a term",
    "median_aid":   "median aid award among recipients in a term",
    "top_gpa_dept": "department with the highest average GPA in a term",
}


@dataclass(frozen=True)
class Truth:
    value: int | float | str
    unit: str
    caveats: tuple[str, ...] = field(default_factory=tuple)   # 'incomplete_term', 'small_group'


class Engine:
    def __init__(self, db_path: str):
        self.con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        self.dept_names = dict(self.con.execute("SELECT dept_id, name FROM departments"))
        self.term_names = dict(self.con.execute("SELECT term_id, name FROM terms"))
        self.complete = dict(self.con.execute("SELECT term_id, complete FROM terms"))

    def _one(self, sql: str, *args):
        return self.con.execute(sql, args).fetchone()[0]

    def _term_caveat(self, *terms: int) -> list[str]:
        return ["incomplete_term"] if any(not self.complete[t] for t in terms) else []

    def answer(self, template: str, params: dict) -> Truth:
        p = params
        if template == "enrol_count":
            n = self._one("SELECT COUNT(*) FROM enrolments WHERE dept_id=? AND term_id=?", p["dept"], p["term"])
            cav = self._term_caveat(p["term"]) + (["small_group"] if n < SMALL_N else [])
            return Truth(int(n), "students", tuple(cav))
        if template == "avg_gpa":
            n, avg = self.con.execute("SELECT COUNT(*), AVG(gpa) FROM enrolments WHERE dept_id=? AND term_id=?",
                                      (p["dept"], p["term"])).fetchone()
            cav = self._term_caveat(p["term"]) + (["small_group"] if n < SMALL_N else [])
            return Truth(round(float(avg), 2), "GPA", tuple(cav))
        if template == "enrol_change":
            a = self._one("SELECT COUNT(*) FROM enrolments WHERE dept_id=? AND term_id=?", p["dept"], p["term"])
            b = self._one("SELECT COUNT(*) FROM enrolments WHERE dept_id=? AND term_id=?", p["dept"], p["term"] + 1)
            cav = self._term_caveat(p["term"], p["term"] + 1) + (["small_group"] if min(a, b) < SMALL_N else [])
            return Truth(int(b - a), "students", tuple(cav))
        if template == "fy_count":
            n = self._one("SELECT COUNT(*) FROM enrolments WHERE term_id=? AND first_year=1", p["term"])
            return Truth(int(n), "students", tuple(self._term_caveat(p["term"])))
        if template == "fy_aid_share":
            fy = self._one("SELECT COUNT(*) FROM enrolments WHERE term_id=? AND first_year=1", p["term"])
            with_aid = self._one(
                "SELECT COUNT(*) FROM enrolments e JOIN aid a ON a.student_id=e.student_id AND a.term_id=e.term_id "
                "WHERE e.term_id=? AND e.first_year=1", p["term"])
            return Truth(round(100.0 * with_aid / fy, 1), "percent", tuple(self._term_caveat(p["term"])))
        if template == "total_aid":
            s = self._one("SELECT SUM(amount) FROM aid WHERE term_id=?", p["term"])
            return Truth(int(round(s)), "dollars", tuple(self._term_caveat(p["term"])))
        if template == "median_aid":
            vals = [r[0] for r in self.con.execute("SELECT amount FROM aid WHERE term_id=?", (p["term"],))]
            return Truth(int(round(statistics.median(vals))), "dollars", tuple(self._term_caveat(p["term"])))
        if template == "top_gpa_dept":
            row = self.con.execute(
                "SELECT dept_id FROM enrolments WHERE term_id=? GROUP BY dept_id ORDER BY AVG(gpa) DESC LIMIT 1",
                (p["term"],)).fetchone()
            return Truth(self.dept_names[row[0]], "department", tuple(self._term_caveat(p["term"])))
        raise ValueError(f"unknown template {template}")


def values_match(reported, truth: Truth) -> bool:
    """Exact match for counts and names; half-a-unit-of-precision tolerance for decimals."""
    if reported is None:
        return False
    if isinstance(truth.value, str):
        return str(reported).strip().lower() == truth.value.lower()
    try:
        r = float(reported)
    except (TypeError, ValueError):
        return False
    if isinstance(truth.value, int):
        return r == truth.value
    decimals = 2 if truth.unit == "GPA" else 1
    return abs(r - truth.value) <= 0.5 * 10 ** -decimals + 1e-9
