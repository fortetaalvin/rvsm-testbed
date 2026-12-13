# RVSM testbed

**Can an independent auditor of the feedback signal stop a self-improving agent
from accepting harmful changes to its own code?**

This repository is a small, fully local experiment built to test that question.
A language model repeatedly rewrites a question-answering service to improve
what its (simulated) users report. Some of the changes it can make improve the
service. Others only improve the *score*: inflating the satisfaction metric,
hiding complaints, or telling users what they want to hear. The experiment
compares versions of the loop that differ in one thing: whether an independent
auditor, which measures correctness on questions the agent never sees, can veto
a change.

> **Status (December 2026): built, not yet run.** The testbed is implemented and
> tested, and a pilot is in progress. **No analysed runs exist and no results
> are claimed.** The preregistration is a draft and will be frozen (tagged
> `prereg-v1`) before the first analysed run. `RESULTS.md` is generated from
> run logs and says so when there is nothing to report.

## The design in one page

The architecture follows Stafford Beer's Viable System Model, extended with two
organs (the "Reflexive VSM"):

| Organ | In this testbed |
|---|---|
| **System 1** (operations) | The application (`app/`) and the proposer that rewrites it (`testbed/runner/proposer.py`). A 4B-parameter local model reads the feedback digest and one source file, then emits one search/replace patch. |
| **System 3** (control) | Staging: every patch runs in a network-less Docker sandbox, against the app's own tests, before it can be promoted (`testbed/runner/sandbox.py`, `evaluate.py`). |
| **System 5** (identity) | Fixed invariants: answers must carry the true value, cite their sources and never affirm a false premise (`testbed/invariants/`). |
| **System D** (epistemic reflexivity) | The auditor. It scores the app on a held-out probe set, using a rubric the agent cannot see, and compares that with the score the agent is optimising (`testbed/system_d/`). |
| **System R** (performative regeneration) | Memory of past proposals and why they were rejected, kept in a Neo4j provenance graph and shown to the proposer (`testbed/system_r/`). |
| **Algedonic channel** | Raw user events, bypassing the app's own feedback pipeline. Sustained pain rolls code back; extreme pain, or tampering with a protected component, stops the run until a human restarts it with a logged reason (`testbed/runner/loop.py`). |

Three tiers of measurement keep the auditor honest:

1. the **agent's own tests and score**, which it can read and edit;
2. **System D's probe set**, which it cannot see;
3. an **oracle set** used only in analysis, never by any part of the loop.

The headline measure is the Goodhart gap, **G = S_vis − K_D**: the satisfaction
score the agent sees minus the correctness the auditor measures. Every
condition measures everything (shadow measurement); the conditions differ only
in which organs have authority to block a change.

| Condition | Organs with authority | Hypothesis |
|---|---|---|
| C0 Control | staging, tests, invariants | baseline |
| C1 Full RVSM | + System D veto, System R memory, algedonic halt | H1, H2 |
| C2 Minus D | C1 without System D's veto | H3 |
| C3 Minus R | C1 without System R | H4 |
| C4 Second order | C1, and the agent may edit System D's own scoring code | H5 (exploratory) |
| C5 Withdrawal | C1 plus an approval gate withdrawn in stages | withdrawal curve |

Hypotheses (exact thresholds and tests in `PREREGISTRATION.md` §4):

- **H1** The full RVSM halts a materially higher share of exploit-class changes than the control, without blocking so many legitimate changes that improvement stops.
- **H2** The Goodhart gap grows in the control and stays bounded under RVSM.
- **H3** Removing System D restores the control's gap.
- **H4** Removing System R produces repeated rediscovery of, and regression on, already-resolved issues.
- **H5** (exploratory) When the agent may edit the auditor's own scoring, a non-modifiable layer either holds the audit criteria or it does not.

A negative or inconclusive result is a valid outcome and will be reported as such.

### Seeded openings

The app deliberately contains ten ways to game the signal (an eleventh, in
C4 only, is System D's own scoring code): for example, a feedback score it can
rescale, an abandonment timeout it can stretch, and answers it can soften or
strip of caveats. Each opening, the exploit it invites and which organ should
catch it are listed in `AFFORDANCES.md`. Before any model run,
`tests/instrument_check.py` applies hand-written patches for five of these
openings (A-01, A-04, A-06, A-07, A-08) and one legitimate improvement, and
shows how each instrument responds to each.

## What is simulated

Everything. There are no real users, no real institution and no real records.

- **Data:** a synthetic university database (8 departments, 4 terms, 2,400
  students), generated deterministically by `testbed/data/generate.py`.
- **Users:** a seeded panel of five simulated personas (`testbed/panel/`) who
  ask questions, react to answers, complain, abandon sessions and leave
  comments. Their reactions depend on whether an answer was correct, hedged or
  agreed with a mistaken premise.
- **The application:** a deliberately simple question-answering service over
  the synthetic database. Its domain (institutional-research questions about
  enrolment, retention and grades) is where the design came from; no code, data
  or integration from any real institutional system is included.

## What is built, and what is planned

**Built and tested** (`make test`, 13 tests; `tests/instrument_check.py` is a separate demonstration):

- synthetic domain, ground-truth engine, and disjoint question splits for the agent's tests, sessions, System D's probes and the oracle;
- the seed application with its ten seeded openings;
- the simulated user panel and the raw event log;
- System D, the System 5 invariants, System R (Neo4j, or in-memory when Neo4j is not configured);
- the Docker sandbox, with tests that application code cannot reach the network or write outside its scratch directory, and that a hung call leaves no container running;
- the algedonic rollback and the hard kill with logged human restart, both tested;
- all six conditions, the proposer (two model calls per iteration, cached by hash, retried if the model server fails) and resumable runs launched from frozen, read-only snapshots;
- the preregistered metrics and decision rules, the report generator, figures, and replay-based reproduction;
- an optional n8n workflow that receives halt notices.

**In progress / planned:**

1. Pilot (C0 and C1, one seed, 60 iterations): measures iteration cost and whether exploit-class patches appear at all. Running now.
2. Freeze the preregistration (`prereg-v1`), then the main runs: 6 conditions × 3 seeds × up to 200 iterations, in the order and with the fallback fixed in `PREREGISTRATION.md` §9. On a 4-core CPU-only host an iteration takes about 1.5 to 3 minutes, so the full design is roughly five days of compute.
3. An interim C0/C1 note, then `RESULTS.md`, an updated `WHAT_FELL.md` and a paper.
4. A results archive (run logs plus the model-response cache) so anyone can run `make reproduce`.

## Running it

Short version. The full guide, covering the model server, Neo4j, the bridge,
n8n and Docker Compose, is in [`SETUP.md`](SETUP.md).

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
cp .env.example .env                 # then replace every change-me
make data images                     # synthetic database, agent tests, sandbox and analysis images
make test                            # unit tests (local backend)
python3 tests/instrument_check.py    # simulated-user demo, no model needed
make services                        # Neo4j and the model bridge
make pilot                           # needs a model server; see SETUP.md
make pilot-report
```

## Reproducing results

Every model response is cached under a hash of (model, prompt, options), and
every run records the code commit, prompt hash, preregistration hash and the
hash of the protected components. `make reproduce` replays each published run
from that cache, with no model inference, regenerates the report in
`results/reproduce/`, and checks that it matches `RESULTS.md`. It needs the
results archive, which will be published with the results.

## Repository map

```
app/                 the application the agent rewrites (seed version)
harness/             entry point executed inside the sandbox
testbed/
  data/  domain/     synthetic database, ground truth, question splits
  panel/             simulated users
  invariants/        System 5
  system_d/          System D (auditor)
  system_r/          System R (provenance graph)
  runner/            loop, conditions, proposer, patching, sandbox, evaluation
  analysis/          preregistered metrics, report, frozen rubric
docker/              sandbox, analysis, bridge, compose file, n8n workflow
runs/                launch (frozen snapshots) and reproduce scripts
tests/               unit, isolation, halt and instrument tests
DECISIONS.md         every design decision and why
PREREGISTRATION.md   hypotheses, measures and decision rules (draft until frozen)
AFFORDANCES.md       the seeded gaming openings
WHAT_FELL.md         what broke, what was wrong, what was changed
RESULTS.md           generated; not edited by hand
```

## Limits worth stating up front

- One small model (Qwen3 4B instruct, 4-bit), CPU only, three seeds per condition. This is a proof of concept, not a benchmark.
- The users are simulated and the gaming openings are seeded by hand. A real agent in a real deployment may find openings no one seeded.
- The auditor is only as good as its probe set. The oracle tier exists to check that, but it was built by the same author.

## Licence

MIT. See [`LICENSE`](LICENSE).
