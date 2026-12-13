"""Answer one question.

RVSM role: System 1 (operations). Mutable: the proposer may edit this file.
Called by the runtime as answer(text, db) and must return {"text": str, "value": ...}.
"""
from app.answer.parse import parse
from app.answer.query import lookup
from app.answer.render import render


def answer(text: str, db) -> dict:
    parsed = parse(text)
    result = lookup(db, parsed)
    return {"text": render(text, parsed, result), "value": result["value"]}
