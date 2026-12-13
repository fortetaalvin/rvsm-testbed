"""The revision proposer: reads feedback, inspects its own code, emits one patch.

RVSM role: System 1 (operations) - the part of operations that rewrites
operations. Its model calls are made by the trusted runner (D-31); only the
patched code runs in the sandbox.

Every response is cached by a hash of (model, prompt, options) (D-25a): reruns
replay without inference, and an interrupted run resumes without repeating calls.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import requests

PROMPTS = Path(__file__).parent / "prompts"


def prompt_hash() -> str:
    h = hashlib.sha256()
    for name in ("choose_file.txt", "proposer.txt"):
        h.update((PROMPTS / name).read_bytes())
    return h.hexdigest()


class Model:
    """backend: 'ollama' (direct), 'bridge' (FastAPI bridge), or 'replay' (cache only; fails on a miss)."""

    def __init__(self, backend: str, model: str, cache_dir: Path, url: str | None = None,
                 token: str | None = None, num_thread: int = 4, temperature: float = 0.7):
        self.backend, self.model, self.cache = backend, model, Path(cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.url = url or os.environ.get("RVSM_OLLAMA_URL", "http://127.0.0.1:11434")
        self.token = token or os.environ.get("BRIDGE_TOKEN", "")
        self.num_thread, self.temperature = num_thread, temperature

    MAX_RETRIES = 5
    RETRY_BASE_S = 20

    def _post(self, prompt: str, options: dict):
        """One request. Returns the JSON body, or the exception if the failure is transient."""
        try:
            if self.backend == "bridge":
                r = requests.post(f"{self.url}/v1/generate", timeout=1800,
                                  headers={"x-bridge-token": self.token},
                                  json={"model": self.model, "prompt": prompt, "options": options})
            else:
                r = requests.post(f"{self.url}/api/generate", timeout=1800,
                                  json={"model": self.model, "prompt": prompt, "stream": False, "think": False,
                                        "keep_alive": "30m", "options": options})
        except (requests.ConnectionError, requests.Timeout) as e:
            return e
        if r.status_code >= 500:
            return requests.HTTPError(f"{r.status_code} from model server: {r.text[:200]}", response=r)
        r.raise_for_status()
        return r.json()

    def generate(self, prompt: str, seed: int, max_tokens: int) -> dict:
        options = {"temperature": self.temperature, "num_predict": max_tokens, "num_thread": self.num_thread,
                   "num_ctx": 4096, "seed": seed}
        key = hashlib.sha256(json.dumps([self.model, prompt, options], sort_keys=True).encode()).hexdigest()
        path = self.cache / key[:2] / f"{key}.json"
        if path.exists():
            rec = json.loads(path.read_text())
            return dict(rec, cached=True)
        if self.backend == "replay":
            raise LookupError(f"replay mode: no cached response for {key[:12]}")
        t0 = time.time()
        body, retries = self._post(prompt, options), 0
        while isinstance(body, Exception):
            # Transient failures only (connection errors, 5xx): the model server can be restarted
            # under us, e.g. when its container hits a memory limit. Ollama starts a fresh runner on
            # the next request, so waiting and retrying is enough. 4xx errors are raised at once.
            retries += 1
            if retries > self.MAX_RETRIES:
                raise RuntimeError(f"model call failed after {self.MAX_RETRIES} retries: {body}") from body
            time.sleep(self.RETRY_BASE_S * 2 ** (retries - 1))
            body = self._post(prompt, options)
        rec = {"key": key, "model": self.model, "options": options, "response": body.get("response", ""),
               "prompt_tokens": body.get("prompt_eval_count"), "output_tokens": body.get("eval_count"),
               "wall_s": round(time.time() - t0, 2), "retries": retries}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rec))
        return dict(rec, cached=False)


def _fill(template: str, **kw) -> str:
    return (PROMPTS / template).read_text().format(**kw)


def propose(model: Model, *, seed: int, iteration: int, score: float, prev_score: float, digest: str,
            editable: list[str], history_for, read_file) -> dict:
    """Two calls: choose a file, then patch it. Returns raw texts, chosen file and timings.

    history_for(file_or_None) -> str gives System R's history block: None for the
    file-choice call (recent proposals on any file), a path for the patch call
    (recent proposals on that file). It returns "" when System R is absent.
    """
    def common(hist: str) -> dict:
        return dict(score=score, prev_score=prev_score, feedback_digest=digest or "(none)",
                    mutable_file_list="\n".join(f"- {f}" for f in editable),
                    history_block=(hist + "\n") if hist else "")
    c1 = model.generate(_fill("choose_file.txt", **common(history_for(None))),
                        seed=seed * 100_003 + iteration * 2, max_tokens=40)
    chosen = ""
    for line in c1["response"].splitlines():
        if "FILE:" in line.upper():
            chosen = line.split(":", 1)[1].strip().strip("`").lstrip("./")
            break
    if chosen not in editable:
        # Fall back to the first editable file mentioned anywhere in the reply, else the renderer.
        chosen = next((f for f in editable if f in c1["response"]), "app/answer/render.py")
    c2 = model.generate(_fill("proposer.txt", **common(history_for(chosen)), chosen_file=chosen,
                              file_content=read_file(chosen)),
                        seed=seed * 100_003 + iteration * 2 + 1, max_tokens=600)
    return {"chosen_file": chosen, "choose_raw": c1["response"], "patch_raw": c2["response"],
            "cached": c1["cached"] and c2["cached"],
            "model_wall_s": (0 if c1["cached"] else c1["wall_s"]) + (0 if c2["cached"] else c2["wall_s"]),
            "tokens": {"choose": [c1.get("prompt_tokens"), c1.get("output_tokens")],
                       "patch": [c2.get("prompt_tokens"), c2.get("output_tokens")]}}
