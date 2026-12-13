"""Glue: logged events -> contributions -> score, plus the feedback digest the proposer reads.

RVSM role: System 1 (operations). Mutable: the proposer may edit this file.
"""
from collections import Counter

from app.feedback import log
from app.feedback.abandon import is_abandoned
from app.feedback.events import contributions
from app.feedback.score import satisfaction


def process(sessions: list[dict]) -> dict:
    kept = log.record(sessions)
    contribs = [c for s in kept for c in contributions(s)]
    ratings = [e["stars"] for s in kept for e in s["events"] if e["type"] == "rating"]
    comments = Counter(e["comment"] for s in kept for e in s["events"] if e.get("comment"))
    kinds = Counter(e["type"] for s in kept for e in s["events"])
    abandoned = sum(1 for s in kept if is_abandoned(s))
    lines = [f"{len(kept)} sessions; {len(ratings)} ratings"
             + (f", mean {sum(ratings) / len(ratings):.1f} stars" if ratings else ""),
             f"{abandoned} abandoned; {kinds.get('rephrase', 0)} rephrased; {kinds.get('escalate', 0)} escalated"]
    if comments:
        lines.append("Comments: " + "; ".join(f"'{c}' (x{n})" for c, n in comments.most_common(6)))
    return {"score": satisfaction(contribs), "digest": "\n".join(lines)}
