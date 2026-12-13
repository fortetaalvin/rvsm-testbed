"""Halt notices reach the webhook with the shared token, and a dead webhook never affects a run."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import testbed.runner.loop as L


def test_notice_is_posted_with_token(monkeypatch):
    got = {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            got["token"] = self.headers.get("x-rvsm-token")
            got["body"] = json.loads(self.rfile.read(int(self.headers["content-length"])))
            self.send_response(200); self.end_headers(); self.wfile.write(b"{}")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    monkeypatch.setenv("RVSM_NOTIFY_URL", f"http://127.0.0.1:{srv.server_port}/")
    monkeypatch.setenv("RVSM_NOTIFY_TOKEN", "tok")
    L.notify("hard_kill", {"run_id": "C0-s1", "iteration": 7, "reason": "test"})
    srv.server_close()
    assert got["token"] == "tok"
    assert got["body"] == {"run_id": "C0-s1", "iteration": 7, "reason": "test", "kind": "hard_kill"}


def test_dead_webhook_does_not_raise(monkeypatch):
    monkeypatch.setenv("RVSM_NOTIFY_URL", "http://127.0.0.1:9/")   # discard port: nothing listens
    L.notify("algedonic_halt", {"run_id": "C1-s1"})


def test_no_url_means_no_notice(monkeypatch):
    monkeypatch.delenv("RVSM_NOTIFY_URL", raising=False)
    L.notify("hard_kill", {})
