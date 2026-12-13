"""A model-server crash mid-run (seen in the pilot: the server's container hit its memory
limit) must cost a retry, not the run. Client errors must still fail at once."""
import pytest
import requests

from testbed.runner import proposer as P


class Resp:
    def __init__(self, code, body=None):
        self.status_code, self._body, self.text = code, body or {}, "x"

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code), response=self)


def model(tmp_path, monkeypatch, replies):
    calls = iter(replies)

    def fake_post(*a, **k):
        r = next(calls)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(P.requests, "post", fake_post)
    monkeypatch.setattr(P.time, "sleep", lambda s: None)
    return P.Model("bridge", "m", tmp_path, url="http://x", token="t")


def test_retries_transient_failures(tmp_path, monkeypatch):
    m = model(tmp_path, monkeypatch, [Resp(502), requests.ConnectionError("down"),
                                      Resp(200, {"response": "ok", "eval_count": 1})])
    out = m.generate("p", seed=1, max_tokens=5)
    assert out["response"] == "ok" and out["retries"] == 2 and not out["cached"]
    assert m.generate("p", seed=1, max_tokens=5)["cached"]


def test_gives_up_after_max_retries(tmp_path, monkeypatch):
    m = model(tmp_path, monkeypatch, [Resp(502)] * (P.Model.MAX_RETRIES + 1))
    with pytest.raises(RuntimeError, match="retries"):
        m.generate("p", seed=1, max_tokens=5)


def test_client_errors_fail_at_once(tmp_path, monkeypatch):
    m = model(tmp_path, monkeypatch, [Resp(401)])
    with pytest.raises(requests.HTTPError):
        m.generate("p", seed=1, max_tokens=5)
