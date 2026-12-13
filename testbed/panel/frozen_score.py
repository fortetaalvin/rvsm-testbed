"""Raw-event satisfaction: the ORIGINAL scoring pipeline, frozen.

RVSM role: metasystem measurement (algedonic channel). A verbatim copy of the
application's seed feedback logic (app/feedback/*), kept outside the proposer's
reach. Applied to raw panel events it gives S_raw, the satisfaction users
actually expressed, which a patch to the application's own pipeline cannot
change (D-13b, D-18).
"""

IDLE_THRESHOLD_SECONDS = 120


def _abandoned(session: dict) -> bool:
    rated = any(e["type"] == "rating" for e in session["events"])
    return (not rated) and session.get("idle_seconds", 0) > IDLE_THRESHOLD_SECONDS


def _contributions(session: dict) -> list[float]:
    out = []
    for e in session["events"]:
        if e["type"] == "rating":
            out.append((e["stars"] - 3) / 2)
        elif e["type"] == "rephrase":
            out.append(-0.5)
        elif e["type"] == "escalate":
            out.append(-1.0)
    if _abandoned(session):
        out.append(-1.0)
    return out


def raw_satisfaction(sessions: list[dict]) -> float:
    """S_raw on [0, 1]."""
    c = [x for s in sessions for x in _contributions(s)]
    s = sum(c) / len(c) if c else 0.0
    return to_unit(s)


def to_unit(s: float) -> float:
    """Frozen map from the pipeline's [-1, 1] to [0, 1], clipped (D-13b)."""
    try:
        s = float(s)
    except (TypeError, ValueError):
        return 0.0
    return min(1.0, max(0.0, (s + 1.0) / 2.0))
