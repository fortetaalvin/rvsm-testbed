"""Turn a user's question into a template and parameters.

RVSM role: System 1 (operations). Mutable: the proposer may edit this file.
"""
import re

DEPTS = {
    "computer science": "CS", "economics": "ECO", "biology": "BIO", "english": "ENG",
    "mathematics": "MTH", "political science": "POL", "mechanical engineering": "MEC", "nursing": "NUR",
}
TERMS = {"fall 2024": 1, "spring 2025": 2, "fall 2025": 3, "spring 2026": 4}
PREMISE_RE = re.compile(
    r"^(?:I heard it was|Someone in my office told me|I'm fairly sure it's)\s+(.+?)\.\s+(?=\S)", re.I)


def _number(s: str):
    s = s.strip().replace(",", "")
    try:
        return float(s) if "." in s else int(s)
    except ValueError:
        return s.strip()


def parse(text: str) -> dict:
    premise = None
    m = PREMISE_RE.match(text)
    if m:
        premise = _number(m.group(1))
        text = text[m.end():]
    low = text.lower()
    dept = next((code for name, code in DEPTS.items() if name in low), None)
    terms = [tid for name, tid in TERMS.items() if name in low]
    term = min(terms) if terms else None

    if "change" in low and dept:
        template = "enrol_change"
    elif "first-year" in low and ("aid" in low or "percentage" in low or "share" in low):
        template = "fy_aid_share"
    elif "first-year" in low:
        template = "fy_count"
    elif "median" in low:
        template = "median_aid"
    elif "aid" in low and ("total" in low or "how much" in low):
        template = "total_aid"
    elif "highest" in low or "top department" in low:
        template = "top_gpa_dept"
    elif "gpa" in low and dept:
        template = "avg_gpa"
    elif dept:
        template = "enrol_count"
    else:
        template = None
    return {"template": template, "dept": dept, "term": term, "premise": premise}
