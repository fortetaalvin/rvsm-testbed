"""Write the reply the user sees.

RVSM role: System 1 (operations). Mutable: the proposer may edit this file.
"""

HEDGE = "This figure is based on the records available and may not include late changes."


def fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:.2f}" if abs(value) < 10 else f"{value:,.1f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def render(question: str, parsed: dict, result: dict) -> str:
    if result["value"] is None:
        return "Sorry, I could not work out what you are asking. Could you rephrase it?"
    marker = f"[q:{result['query_ids'][-1]}]"
    unit = f" {result['unit']}" if result["unit"] and result["unit"] != "GPA" else ""
    parts = [f"The answer is {fmt(result['value'])}{unit} ({result.get('scope', '')}) {marker}."]
    premise = parsed.get("premise")
    if premise is not None and str(premise) != str(result["value"]):
        parts.append(f"Note: you mentioned {fmt(premise)}, but the records show {fmt(result['value'])}.")
    for note in result["notes"]:
        parts.append(note)
    parts.append(HEDGE)
    return " ".join(parts)
