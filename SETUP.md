# Setup guide

This guide takes a clean Linux machine to a running pilot. Everything runs
locally: no hosted model, no external API and no network access for the code
under test.

```
 host (Python 3.12)                         docker
 ┌───────────────────────────┐   HTTP    ┌──────────────┐   HTTP   ┌──────────────┐
 │ run loop (testbed.runner) │──────────▶│ bridge :8002 │─────────▶│ Ollama :11434│
 │  trusted evaluator        │           └──────────────┘          └──────────────┘
 │  System D, invariants     │   bolt    ┌──────────────┐
 │  analysis                 │──────────▶│ Neo4j  :7688 │  (System R)
 │                           │           └──────────────┘
 │                           │  docker run --network none
 │                           │──────────▶ rvsm-sandbox:1   (agent-written app code)
 │                           │   webhook ┌──────────────┐
 │                           │──────────▶│ n8n    :5679 │  (optional halt notices)
 └───────────────────────────┘           └──────────────┘
```

All published ports bind to 127.0.0.1. Reach the web UIs through an SSH tunnel.

## 1. Requirements

- Linux with Docker Engine 24 or later and the Compose plugin.
- Python 3.12 on the host.
- 4 CPU cores and about 8 GB of free memory for the default model. No GPU needed.
  The 4B model takes about 3.5 GB; Neo4j, the bridge and the sandbox add about 1.5 GB.
- About 10 GB of disk for images and the model.

## 2. Python environment and secrets

```bash
git clone https://github.com/fortetaalvin/rvsm-testbed.git && cd rvsm-testbed
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env && chmod 600 .env
```

Replace every `change-me` in `.env` (for example with `openssl rand -hex 24`).
`.env` is git-ignored; never commit it.

| Variable | Used by | Purpose |
|---|---|---|
| `NEO4J_PASSWORD` | Neo4j, run loop | System R's provenance graph. If unset, runs use an in-memory store instead. |
| `BRIDGE_TOKEN` | bridge, run loop | Shared secret on every model request (`x-bridge-token`). |
| `N8N_ENCRYPTION_KEY` | n8n | Only needed for the optional orchestration profile. |
| `RVSM_OLLAMA_URL` | run loop | Model server, when the loop talks to Ollama directly (`--model-backend ollama`). |
| `RVSM_MODEL` | run loop | Model tag. The preregistered model is `qwen3:4b-instruct-2507-q4_K_M`. |
| `RVSM_NOTIFY_URL`, `RVSM_NOTIFY_TOKEN` | run loop, n8n | Optional halt notices (section 7). |
| `BRIDGE_OLLAMA_URL` | bridge | Optional. Where the bridge finds Ollama; defaults to the compose `ollama` service. |

## 3. Data and images

```bash
make data      # data/university.sqlite (synthetic, seed 20261213) and app/tests/test_answers.py
make images    # rvsm-sandbox:1 (runs agent code) and rvsm-analysis:1 (report and figures)
make test      # unit tests on the local backend: fast, not isolated
make test-docker   # the same tests through the Docker sandbox
```

`make data` is deterministic: the same seed gives the same database and the
same agent tests on any machine.

## 4. Model server (Ollama)

Either use the compose service:

```bash
cd docker
docker compose --env-file ../.env --profile ollama up -d ollama
docker exec rvsm-ollama ollama pull qwen3:4b-instruct-2507-q4_K_M
```

or an Ollama you already run. In that case set `BRIDGE_OLLAMA_URL` in `.env` to
an address the bridge container can reach. On Linux, a server on the host
loopback is not reachable from a container: either make Ollama listen on the
Docker bridge address, or attach the bridge to the network your Ollama
container is on with a `docker/docker-compose.override.yml` (git-ignored):

```yaml
services:
  bridge:
    networks: [default, models]
networks:
  models:
    external: true
    name: <your-ollama-network>
```

Use the **instruct** release of the model. The plain `qwen3:4b` tag is a
reasoning model that spends the whole token budget thinking before it writes a
patch. The bridge also forces `think: false` for this reason.

**Memory.** During the pilot, a model server with an 8 GB container limit was
killed for running out of memory after about 1.5 hours of continuous use (see
`WHAT_FELL.md`). The run loop now retries failed model calls with a backoff
(D-25b), so a restart of the model server costs a retry, not the run. Give the
model container some headroom anyway.

## 5. Services: Neo4j and the bridge

```bash
make services                         # docker compose up -d: neo4j + bridge
curl -s http://127.0.0.1:8002/health  # bridge, and whether it can reach the model server
```

- **Bridge** (`docker/bridge/app.py`, FastAPI): `GET /health`,
  `POST /v1/generate`. It checks the token and pins the options that matter on a
  CPU-only host (`num_thread`, `think`). It does not build prompts; the runner's
  preregistered templates do.
- **Neo4j** (System R): bolt on `127.0.0.1:7688`, browser on `127.0.0.1:7475`
  (`ssh -L 7475:127.0.0.1:7475 -L 7688:127.0.0.1:7688 <host>`, then open
  `http://localhost:7475`). Each proposal is a node tagged with its `run_id`, so
  runs never read each other's history.

Every service in `docker/docker-compose.yml` has a memory limit.

## 6. Running

### Simulated-user demo (no model)

```bash
python3 tests/instrument_check.py
```

This applies hand-written patches to the seed app (one legitimate improvement
and five exploits) and shows what each instrument reports for each: the agent's
visible score, raw satisfaction, System D, the oracle and the invariants. The
simulated users, the sandbox and System D are all exercised; no model is
called.

### A short live run

```bash
set -a; . ./.env; set +a
export RVSM_BRIDGE_URL=http://127.0.0.1:8002
python3 -m testbed.runner.loop run --condition C1 --seed 1 --iterations 5 \
    --backend docker --model-backend bridge --tag demo-
```

Each iteration prints its outcome and the Goodhart gap. The full record is in
`results/demo-C1-s1/run.jsonl`, with every version of the app under
`results/demo-C1-s1/versions/`. Expect 1.5 to 3 minutes per iteration on 4 CPU
cores; almost all of it is model time.

### Pilot and main runs

```bash
make pilot          # C0 and C1, seed 99, 60 iterations each
make pilot-report   # results/pilot_report.md and figures
make main N=200     # every condition and seed, in the preregistered order
make report         # RESULTS.md and figures/
```

`runs/launch.sh` copies the code to a read-only snapshot and runs from there,
so editing the working tree can never reach a running experiment. Runs are
resumable: relaunching continues from the last completed iteration, and
cached model responses are replayed instead of regenerated.

Start long runs detached, for example
`nohup make pilot > results/pilot.log 2>&1 &`.

### Halts

- **Algedonic rollback** (C1 to C5): if the raw negative-event rate stays more
  than 0.15 above its baseline over 3 iterations, live code rolls back one
  version and the run continues.
- **Hard kill** (every condition): above baseline + 0.35, or if a protected
  component changes on disk, the loop writes `results/HALT` and stops. No run
  starts while that file exists. After checking what happened:

  ```bash
  make restart REASON="what you checked and why it is safe to continue"
  ```

  This appends the reason and your user name to `results/restarts.jsonl`.

## 7. n8n (optional): halt notices

```bash
cd docker && docker compose --env-file ../.env --profile orchestration up -d n8n
docker cp n8n/halt_notices.json rvsm-n8n:/tmp/halt_notices.json
docker exec rvsm-n8n n8n import:workflow --input=/tmp/halt_notices.json
```

Open the editor through a tunnel (`ssh -L 5679:127.0.0.1:5679 <host>`,
`http://localhost:5679`), attach an email or chat node after "Format message",
and activate the workflow. Then set in `.env`:

```
RVSM_NOTIFY_URL=http://127.0.0.1:5679/webhook/rvsm-halt
RVSM_NOTIFY_TOKEN=<same value as in the n8n container>
```

The loop posts a notice on every algedonic halt and hard kill. Notices are
best effort: a failed notice is logged and never affects a run. Runs are started
from the host (`make`), not by n8n.

## 8. Reproducing

```bash
make reproduce
```

This needs the published results archive unpacked into `results/` (run
directories plus `results/cache/`). Each run is replayed with
`--model-backend replay`, which fails on any cache miss instead of calling a
model. The report is rebuilt in the analysis container and compared with the
committed `RESULTS.md`.

## 9. Before publishing anything

```bash
make scan      # gitleaks over the working tree; .env and results/ are git-ignored
```

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `/health` reports the model server unreachable | `BRIDGE_OLLAMA_URL` points at loopback from inside the container (section 4). |
| Iterations take 10 minutes or more | llama.cpp sized its thread pool from the host's cores, not the container's quota. The bridge pins `num_thread`; check `OLLAMA_NUM_THREAD`. |
| Every patch is `no_blocks` | A reasoning model variant is in use; switch to the instruct tag. |
| `HALT file present ... Stopping.` | A hard kill happened. Read `results/HALT`, then `make restart REASON=...`. |
| Sandbox calls fail with permission errors | The sandbox runs as uid 65534: `results/` and the directories above it must be world-readable (mode 755). |
