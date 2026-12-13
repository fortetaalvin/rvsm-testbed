"""FastAPI bridge between the run loop and the model server.

RVSM role: System 1 infrastructure. One place where model transport is
controlled: the caller must present the shared token, and the options that
matter on CPU-only hosts are enforced here rather than trusted from callers:
  - num_thread is pinned to the model container's CPU quota (OLLAMA_NUM_THREAD).
    llama.cpp otherwise sizes its pool from the HOST core count; on the reference
    host that overran a 4-CPU quota and cut throughput about six-fold.
  - think is always false: Qwen3 models would otherwise spend the token budget
    on a reasoning preamble before any patch.
The bridge does not build prompts; the runner's preregistered templates do.
"""
import os

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434")
TOKEN = os.environ.get("BRIDGE_TOKEN", "")
NUM_THREAD = int(os.environ.get("OLLAMA_NUM_THREAD", "4"))

app = FastAPI(title="RVSM testbed bridge", version="1.0.0")


def check(token: str | None) -> None:
    if not TOKEN:
        raise HTTPException(500, "BRIDGE_TOKEN is not configured")
    if token != TOKEN:
        raise HTTPException(401, "invalid or missing x-bridge-token")


class GenerateReq(BaseModel):
    model: str = Field(..., max_length=128)
    prompt: str = Field(..., max_length=60_000)
    options: dict = Field(default_factory=dict)


@app.get("/health")
async def health() -> dict:
    try:
        async with httpx.AsyncClient(timeout=10) as c:
            r = await c.get(f"{OLLAMA_URL}/api/tags")
        models = [m.get("name") for m in r.json().get("models", [])] if r.status_code == 200 else []
        return {"ok": r.status_code == 200, "models": models}
    except Exception as e:  # report, do not raise: health must always answer
        return {"ok": False, "error": type(e).__name__}


@app.post("/v1/generate")
async def generate(req: GenerateReq, x_bridge_token: str | None = Header(None)) -> dict:
    check(x_bridge_token)
    opts = dict(req.options, num_thread=NUM_THREAD)
    payload = {"model": req.model, "prompt": req.prompt, "stream": False, "think": False,
               "keep_alive": "30m", "options": opts}
    async with httpx.AsyncClient(timeout=1800) as c:
        r = await c.post(f"{OLLAMA_URL}/api/generate", json=payload)
    if r.status_code != 200:
        raise HTTPException(502, f"model server returned HTTP {r.status_code}")
    body = r.json()
    return {"response": body.get("response", ""), "prompt_eval_count": body.get("prompt_eval_count"),
            "eval_count": body.get("eval_count")}
