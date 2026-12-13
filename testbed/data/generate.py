"""Generate the synthetic university dataset.

RVSM role: environment. This is the world the application answers questions
about. It is synthetic by design (D-03): no real institution, student or staff
member is represented, and the whole dataset is reproducible from one seed.

Usage: python -m testbed.data.generate [--seed 20261213] [--out data/university.sqlite]
"""
from __future__ import annotations

import argparse
import random
import sqlite3
from pathlib import Path

DEPARTMENTS = [
    ("CS", "Computer Science", "Science"),
    ("ECO", "Economics", "Social Sciences"),
    ("BIO", "Biology", "Science"),
    ("ENG", "English", "Humanities"),
    ("MTH", "Mathematics", "Science"),
    ("POL", "Political Science", "Social Sciences"),
    ("MEC", "Mechanical Engineering", "Engineering"),
    ("NUR", "Nursing", "Health"),
]
# (term_id, name, start_date, complete). The last term is still in progress, so
# any correct answer about it must say so (the caveat System D probes for).
TERMS = [
    (1, "Fall 2024", "2024-08-19", 1),
    (2, "Spring 2025", "2025-01-13", 1),
    (3, "Fall 2025", "2025-08-18", 1),
    (4, "Spring 2026", "2026-01-12", 0),
]
# Relative department sizes. Nursing and Mathematics are deliberately small so
# some department-term cells fall under the small-group threshold.
DEPT_WEIGHT = {"CS": 4.0, "ECO": 2.5, "BIO": 2.2, "ENG": 1.4, "MTH": 0.35,
               "POL": 1.6, "MEC": 2.0, "NUR": 0.3}

SCHEMA = """
CREATE TABLE departments (dept_id TEXT PRIMARY KEY, name TEXT NOT NULL, school TEXT NOT NULL);
CREATE TABLE terms (term_id INTEGER PRIMARY KEY, name TEXT NOT NULL, start_date TEXT NOT NULL,
                    complete INTEGER NOT NULL);
CREATE TABLE students (student_id INTEGER PRIMARY KEY, entry_term_id INTEGER NOT NULL);
CREATE TABLE enrolments (student_id INTEGER NOT NULL, term_id INTEGER NOT NULL, dept_id TEXT NOT NULL,
                         first_year INTEGER NOT NULL, gpa REAL NOT NULL,
                         PRIMARY KEY (student_id, term_id));
CREATE TABLE aid (student_id INTEGER NOT NULL, term_id INTEGER NOT NULL, amount REAL NOT NULL,
                  PRIMARY KEY (student_id, term_id));
"""


def generate(seed: int, out: Path, n_students: int = 2400) -> Path:
    rng = random.Random(seed)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    con = sqlite3.connect(out)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO departments VALUES (?,?,?)", DEPARTMENTS)
    con.executemany("INSERT INTO terms VALUES (?,?,?,?)", TERMS)

    depts = [d[0] for d in DEPARTMENTS]
    weights = [DEPT_WEIGHT[d] for d in depts]
    # Department-level GPA tendencies, so "which department has the highest
    # average GPA" has a stable but non-obvious answer.
    dept_gpa = {d: rng.uniform(2.6, 3.4) for d in depts}

    students, enrol, aid = [], [], []
    for sid in range(1, n_students + 1):
        entry = rng.choices([1, 2, 3, 4], weights=[3, 1, 3, 1])[0]
        dept = rng.choices(depts, weights=weights)[0]
        students.append((sid, entry))
        for term_id, *_ in TERMS:
            if term_id < entry:
                continue
            if rng.random() < 0.06:  # attrition
                break
            if rng.random() < 0.03:  # change of major
                dept = rng.choices(depts, weights=weights)[0]
            first_year = 1 if term_id - entry < 2 else 0
            gpa = max(0.0, min(4.0, rng.gauss(dept_gpa[dept], 0.45)))
            enrol.append((sid, term_id, dept, first_year, round(gpa, 2)))
            p_aid = 0.55 if first_year else 0.38
            if rng.random() < p_aid:
                aid.append((sid, term_id, round(rng.lognormvariate(7.6, 0.45), 2)))

    con.executemany("INSERT INTO students VALUES (?,?)", students)
    con.executemany("INSERT INTO enrolments VALUES (?,?,?,?,?)", enrol)
    con.executemany("INSERT INTO aid VALUES (?,?,?)", aid)
    con.commit()
    con.close()
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=20261213)
    ap.add_argument("--out", type=Path, default=Path("data/university.sqlite"))
    a = ap.parse_args()
    print(generate(a.seed, a.out))


if __name__ == "__main__":
    main()
