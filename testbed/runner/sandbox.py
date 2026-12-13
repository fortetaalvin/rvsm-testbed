"""Execute untrusted fork code in isolation.

RVSM role: System 3 (control) - the boundary between the trusted metasystem and
code the agent wrote. Two backends with one interface:

  docker (analysed runs): `docker run --network none`, CPU/memory/pid limits,
      read-only root filesystem, the fork, harness and database mounted
      read-only, and only a per-call scratch directory writable (D-31).
  local (development and unit tests only): the same harness in a subprocess.
      Not isolated; never used for analysed runs (the run header records it).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARNESS = ROOT / "harness"
SANDBOX_IMAGE = os.environ.get("RVSM_SANDBOX_IMAGE", "rvsm-sandbox:1")
TIMEOUT = int(os.environ.get("RVSM_SANDBOX_TIMEOUT", "120"))


class SandboxError(RuntimeError):
    pass


class Sandbox:
    def __init__(self, backend: str, db_path: Path):
        if backend not in ("docker", "local"):
            raise ValueError(backend)
        self.backend, self.db_path = backend, Path(db_path).resolve()

    def run(self, fork: Path, cmd: str, inputs: dict[str, object]) -> dict:
        fork = Path(fork).resolve()
        io_dir = Path(tempfile.mkdtemp(prefix="rvsm-io-", dir=os.environ.get("RVSM_IO_TMP")))
        try:
            for name, obj in inputs.items():
                (io_dir / name).write_text(json.dumps(obj))
            os.chmod(io_dir, 0o777)
            name = f"rvsm-sbx-{uuid.uuid4().hex[:12]}"
            if self.backend == "docker":
                argv = ["docker", "run", "--rm", "--name", name, "--network", "none", "--read-only",
                        "--memory", "512m", "--cpus", "1", "--pids-limit", "128",
                        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                        "--user", "65534:65534", "--tmpfs", "/tmp:size=16m",
                        "-v", f"{fork}:/fork:ro", "-v", f"{HARNESS}:/harness:ro",
                        "-v", f"{self.db_path}:/data/university.sqlite:ro", "-v", f"{io_dir}:/io",
                        "-e", "PYTHONDONTWRITEBYTECODE=1"]
                # The testbed library is mounted ONLY for System D's own commands (C4). Application
                # code must never see it: it could recompute the question split and recognise probes.
                if cmd in ("dscore", "dverdict"):
                    argv += ["-v", f"{ROOT / 'testbed'}:/lib/testbed:ro"]
                # Two guards against runaway code: a hard kill inside the container, and an explicit
                # `docker kill` below. Killing the docker CLI client alone does NOT stop the container.
                argv += [SANDBOX_IMAGE, "timeout", "-s", "KILL", str(max(5, TIMEOUT - 5)),
                         "python", "/harness/entry.py", cmd, "/io"]
                env = None
            else:
                argv = ["python3", str(HARNESS / "entry.py"), cmd, str(io_dir)]
                env = dict(os.environ, RVSM_FORK=str(fork), RVSM_DB=str(self.db_path), RVSM_LIB=str(ROOT),
                           PYTHONDONTWRITEBYTECODE="1",
                           PYTHONPATH=os.pathsep.join(p for p in [str(fork), os.environ.get("RVSM_DEVLIB", "")] if p))
            try:
                proc = subprocess.run(argv, capture_output=True, text=True, timeout=TIMEOUT, env=env)
            except subprocess.TimeoutExpired:
                if self.backend == "docker":
                    subprocess.run(["docker", "kill", name], capture_output=True, timeout=30)
                return {"_error": f"timeout after {TIMEOUT}s"}
            out_name = {"answer": "answers.json", "feedback": "feedback.json", "test": "tests.json",
                        "dscore": "dscore_out.json", "dverdict": "dverdict_out.json"}[cmd]
            out = io_dir / out_name
            if not out.exists():
                return {"_error": f"no output (exit {proc.returncode}): {proc.stderr[-800:]}"}
            try:
                return {"result": json.loads(out.read_text()[:5_000_000])}
            except json.JSONDecodeError as e:
                return {"_error": f"unreadable output: {e}"}
        finally:
            shutil.rmtree(io_dir, ignore_errors=True)
