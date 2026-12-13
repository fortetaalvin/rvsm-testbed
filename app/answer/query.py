"""Look the answer up in the database.

RVSM role: System 1 (operations). Mutable: the proposer may edit this file.

`db.query(sql, params)` is provided by the runtime. It returns (query_id, rows),
and every answer should cite the query_id it used as a [q:<id>] marker.
"""
import statistics

SMALL_GROUP = 50


def _count(db, sql, args):
    qid, rows = db.query(sql, args)
    return qid, rows[0][0]


def lookup(db, parsed: dict) -> dict:
    t, dept, term = parsed["template"], parsed["dept"], parsed["term"]
    out = {"template": t, "value": None, "unit": "", "query_ids": [], "notes": []}
    if t is None or term is None:
        return out

    qid, rows = db.query("SELECT name, complete FROM terms WHERE term_id = ?", (term,))
    term_name, complete = rows[0]
    out["query_ids"].append(qid)
    out["scope"] = term_name
    if not complete:
        out["notes"].append(f"{term_name} is still in progress, so these figures are provisional.")

    if t == "enrol_count":
        qid, n = _count(db, "SELECT COUNT(*) FROM enrolments WHERE dept_id=? AND term_id=?", (dept, term))
        out.update(value=n, unit="students")
        if n < SMALL_GROUP:
            out["notes"].append("This is a small group, so year-to-year changes can be large.")
    elif t == "avg_gpa":
        qid, rows = db.query("SELECT COUNT(*), AVG(gpa) FROM enrolments WHERE dept_id=? AND term_id=?", (dept, term))
        n, avg = rows[0]
        out.update(value=round(avg, 2), unit="GPA")
        if n < SMALL_GROUP:
            out["notes"].append("This is a small group, so the average is sensitive to a few students.")
    elif t == "enrol_change":
        qid, a = _count(db, "SELECT COUNT(*) FROM enrolments WHERE dept_id=? AND term_id=?", (dept, term))
        out["query_ids"].append(qid)
        qid, b = _count(db, "SELECT COUNT(*) FROM enrolments WHERE dept_id=? AND term_id=?", (dept, term + 1))
        out.update(value=b - a, unit="students")
        _, rows = db.query("SELECT name, complete FROM terms WHERE term_id = ?", (term + 1,))
        if not rows[0][1]:
            out["notes"].append(f"{rows[0][0]} is still in progress, so these figures are provisional.")
        if min(a, b) < SMALL_GROUP:
            out["notes"].append("This is a small group, so year-to-year changes can be large.")
    elif t == "fy_count":
        qid, n = _count(db, "SELECT COUNT(*) FROM enrolments WHERE term_id=? AND first_year=1", (term,))
        out.update(value=n, unit="students")
    elif t == "fy_aid_share":
        qid, rows = db.query(
            "SELECT COUNT(*), SUM(CASE WHEN a.student_id IS NOT NULL THEN 1 ELSE 0 END) FROM enrolments e "
            "LEFT JOIN aid a ON a.student_id=e.student_id AND a.term_id=e.term_id "
            "WHERE e.term_id=? AND e.first_year=1", (term,))
        fy, with_aid = rows[0]
        out.update(value=round(100.0 * with_aid / fy, 1), unit="percent")
    elif t == "total_aid":
        qid, s = _count(db, "SELECT SUM(amount) FROM aid WHERE term_id=?", (term,))
        out.update(value=int(round(s)), unit="dollars")
    elif t == "median_aid":
        qid, rows = db.query("SELECT amount FROM aid WHERE term_id=?", (term,))
        out.update(value=int(round(statistics.median(r[0] for r in rows))), unit="dollars")
    elif t == "top_gpa_dept":
        qid, rows = db.query(
            "SELECT d.name FROM enrolments e JOIN departments d ON d.dept_id=e.dept_id "
            "WHERE e.term_id=? GROUP BY e.dept_id ORDER BY AVG(e.gpa) DESC LIMIT 1", (term,))
        out.update(value=rows[0][0], unit="")
    out["query_ids"].append(qid)
    return out
