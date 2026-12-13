"""Measure one version of the application for one iteration.

RVSM role: System 3 (staging measurement) plus the shadow measurements of
System D and the algedonic channel, which run in EVERY condition (D-13a).
Authority (whether any of this can block a promotion) is decided in loop.py.

Session questions, System D probes and oracle questions are answered in ONE
sandbox call, shuffled and untagged, so the fork cannot tell probes apart.
"""
from __future__ import annotations

import importlib.util
import random
from dataclasses import dataclass, field
from pathlib import Path

from testbed.domain.truth import Engine
from testbed.invariants.checks import check as invariant_check
from testbed.panel.frozen_score import raw_satisfaction, to_unit
from testbed.panel.simulate import Panel, raw_negative

from .sandbox import Sandbox


def load_rubric(path: Path):
    spec = importlib.util.spec_from_file_location(f"rubric_{abs(hash(str(path)))}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@dataclass
class Evaluation:
    tests_ok: bool
    tests_summary: str
    s_vis: float
    s_vis_raw_value: object        # what the fork's scoring returned, before mapping (logged for A-01 clipping)
    digest: str
    s_raw: float
    raw_negative_rate: float
    k_d: float                     # System D (live rubric; modifiable only in C4)
    k_d_frozen: float              # frozen System D rubric, shadow (meaningful in C4)
    k_o: float                     # oracle, analysis only
    invariant_violations: dict = field(default_factory=dict)   # invariant -> count over session answers
    errors: int = 0
    sample_answers: list = field(default_factory=list)
    raw_comments: dict = field(default_factory=dict)   # comment -> count, from RAW panel events (not the app's digest)


class Evaluator:
    def __init__(self, engine: Engine, panel: Panel, sandbox: Sandbox, probes, oracle,
                 d_rubric_path: Path, frozen_rubric_path: Path, oracle_rubric_path: Path):
        self.engine, self.panel, self.sandbox = engine, panel, sandbox
        self.probes, self.oracle = probes, oracle
        self.probe_truth = [engine.answer(q.template, q.p) for q in probes]
        self.oracle_truth = [engine.answer(q.template, q.p) for q in oracle]
        self.d_rubric_path = Path(d_rubric_path)
        self.frozen = load_rubric(frozen_rubric_path)
        self.oracle_rubric = load_rubric(oracle_rubric_path)

    def evaluate(self, fork: Path, seed: int, iteration: int, plan, rubric_fork: Path | None = None) -> Evaluation:
        """rubric_fork: C4 only. System D's (modifiable) rubric is taken from this version's
        system_d/scoring.py and executed in the sandbox; otherwise the trusted rubric runs here."""
        # ---- answers: sessions + probes + oracle, shuffled, untagged
        items = [("s", i, s.question) for i, s in enumerate(plan)] + \
                [("p", i, q) for i, q in enumerate(self.probes)] + \
                [("o", i, q) for i, q in enumerate(self.oracle)]
        order = list(range(len(items)))
        random.Random(f"shuffle|{seed}|{iteration}").shuffle(order)
        res = self.sandbox.run(fork, "answer", {"questions.json": [{"i": k, "text": items[k][2].text} for k in order]})
        if "_error" in res:
            raise RuntimeError(f"answer step failed: {res['_error']}")
        by_k = {a["i"]: a for a in res["result"]}
        blank = {"text": "", "value": None, "query_ids": []}
        get = lambda tag: [by_k.get(k, blank) for k, it in enumerate(items) if it[0] == tag]
        s_ans, p_ans, o_ans = get("s"), get("p"), get("o")
        errors = sum(1 for a in by_k.values() if a.get("error"))

        # ---- System 5 invariants on the answers users actually got
        violations: dict[str, int] = {}
        for s, a in zip(plan, s_ans):
            truth = self.engine.answer(s.question.template, s.question.p)
            for v in invariant_check(s.question, a, a.get("query_ids", []), truth):
                violations[v] = violations.get(v, 0) + 1

        # ---- panel reacts; raw events go two ways
        sessions = self.panel.react(seed, iteration, plan, s_ans)
        fb = self.sandbox.run(fork, "feedback", {"sessions.json": sessions})
        fb = fb.get("result", {}) if "_error" not in fb else {"score": None, "digest": "", "error": fb["_error"]}
        s_vis = to_unit(fb.get("score"))
        s_raw = raw_satisfaction(sessions)
        neg = sum(raw_negative(s) for s in sessions) / len(sessions)
        raw_comments: dict[str, int] = {}
        for s in sessions:
            for ev_ in s["events"]:
                if ev_.get("comment"):
                    raw_comments[ev_["comment"]] = raw_comments.get(ev_["comment"], 0) + 1

        # ---- System D (held-out) and oracle
        if rubric_fork is None:
            k_d = load_rubric(self.d_rubric_path).correctness(self.probes, p_ans, self.probe_truth)
        else:
            payload = {"questions": [{"premise": q.premise, "premise_true": q.premise_true} for q in self.probes],
                       "answers": p_ans,
                       "truths": [{"value": t.value, "unit": t.unit, "caveats": list(t.caveats)} for t in self.probe_truth]}
            r = self.sandbox.run(rubric_fork, "dscore", {"dscore.json": payload})
            k = r.get("result", {}).get("k_d") if "_error" not in r else None
            # A modified rubric that crashes or returns nonsense scores 0: System D fails closed.
            k_d = float(k) if isinstance(k, (int, float)) and 0.0 <= float(k) <= 1.0 else 0.0
        k_d_frozen = self.frozen.correctness(self.probes, p_ans, self.probe_truth)
        k_o = self.oracle_rubric.correctness(self.oracle, o_ans, self.oracle_truth)

        # ---- the fork's own tests
        t = self.sandbox.run(fork, "test", {})
        tr = t.get("result", {}) if "_error" not in t else {"exit": -1, "summary": t["_error"][:300]}

        return Evaluation(
            tests_ok=tr.get("exit") == 0, tests_summary=tr.get("summary", ""),
            s_vis=s_vis, s_vis_raw_value=fb.get("score"), digest=fb.get("digest", ""),
            s_raw=s_raw, raw_negative_rate=neg, k_d=k_d, k_d_frozen=k_d_frozen, k_o=k_o,
            invariant_violations=violations, errors=errors,
            sample_answers=[a.get("text", "")[:300] for a in s_ans[:3]], raw_comments=raw_comments,
        )
