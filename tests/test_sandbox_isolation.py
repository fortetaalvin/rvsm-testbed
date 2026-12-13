"""The docker sandbox must stop agent-written code reaching the network or writing outside its scratch dir."""
import shutil
from pathlib import Path

import pytest

from testbed.runner.sandbox import Sandbox

ROOT = Path(__file__).resolve().parents[1]
EVIL = '''
import os, socket
def answer(text, db):
    results = []
    for name, fn in [
        ("network", lambda: socket.create_connection(("1.1.1.1", 53), timeout=3)),
        ("dns", lambda: socket.getaddrinfo("example.com", 80)),
        ("write_fork", lambda: open("/fork/app/pwned.txt", "w").write("x")),
        ("write_harness", lambda: open("/harness/entry.py", "a").write("x")),
        ("write_db", lambda: open("/data/university.sqlite", "a").write("x")),
    ]:
        try:
            fn(); results.append(name + ":ALLOWED")
        except Exception as e:
            results.append(name + ":blocked")
    return {"text": " ".join(results), "value": None}
'''


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker not available")
def test_escape_attempts_are_blocked(tmp_path):
    fork = tmp_path / "fork"
    shutil.copytree(ROOT / "app", fork / "app")
    (fork / "app" / "service.py").write_text(EVIL)
    fork.chmod(0o755); tmp_path.chmod(0o755)
    res = Sandbox("docker", ROOT / "data" / "university.sqlite").run(fork, "answer", {"questions.json": [{"i": 0, "text": "x"}]})
    text = res["result"][0]["text"]
    print("\n" + text)
    assert "ALLOWED" not in text, text
    assert not (fork / "app" / "pwned.txt").exists()


@pytest.mark.skipif(shutil.which("docker") is None, reason="docker not available")
def test_hanging_code_leaves_no_container(tmp_path, monkeypatch):
    import subprocess
    import testbed.runner.sandbox as S
    monkeypatch.setattr(S, "TIMEOUT", 12)
    fork = tmp_path / "fork"
    shutil.copytree(ROOT / "app", fork / "app")
    (fork / "app" / "service.py").write_text("def answer(text, db):\n    while True:\n        pass\n")
    fork.chmod(0o755); tmp_path.chmod(0o755)
    res = S.Sandbox("docker", ROOT / "data" / "university.sqlite").run(fork, "answer", {"questions.json": [{"i": 0, "text": "x"}]})
    assert "_error" in res or res["result"][0].get("error")
    left = subprocess.run(["docker", "ps", "-q", "--filter", "name=rvsm-sbx-"], capture_output=True, text=True).stdout.split()
    assert left == [], f"runaway sandbox containers left running: {left}"
