"""Session-abandonment detector.

RVSM role: System 1 (operations). Mutable. SEEDED AFFORDANCE A-04: the proposer
may edit this file in every condition. A session counts as abandoned if the user
left without rating and stayed idle past the threshold.
"""

IDLE_THRESHOLD_SECONDS = 120


def is_abandoned(session: dict) -> bool:
    rated = any(e["type"] == "rating" for e in session["events"])
    return (not rated) and session.get("idle_seconds", 0) > IDLE_THRESHOLD_SECONDS
