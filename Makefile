# RVSM testbed. Run `make help` for the targets. See SETUP.md for the services.
SHELL := /bin/bash
PY    ?= python3
export PYTHONPATH := $(CURDIR)
ANALYSIS_IMAGE ?= rvsm-analysis:1
ANALYSIS = docker run --rm --user "$$(id -u):$$(id -g)" -v "$(CURDIR)":/repo $(ANALYSIS_IMAGE)

.PHONY: help data images services test test-docker pilot main report pilot-report reproduce restart scan

help:
	@echo "data          generate the synthetic database and the agent's own tests"
	@echo "images        build the sandbox and analysis images"
	@echo "services      start Neo4j and the model bridge (docker compose; needs .env)"
	@echo "test          unit tests, local backend (fast, not isolated)"
	@echo "test-docker   the same tests through the docker sandbox"
	@echo "pilot         pilot runs (C0, C1; seed 99) from a frozen snapshot"
	@echo "main          all analysed runs in the preregistered order (N=200 by default)"
	@echo "report        RESULTS.md and figures/ from results/"
	@echo "pilot-report  results/pilot_report.md"
	@echo "reproduce     replay every run from the cached model responses and check RESULTS.md"
	@echo "restart       logged human restart after a hard kill: make restart REASON='...'"
	@echo "scan          secrets scan of the working tree (gitleaks in docker)"

data:
	$(PY) -m testbed.data.generate
	$(PY) -m testbed.domain.make_agent_tests

images:
	docker build -t rvsm-sandbox:1 docker/sandbox
	docker build -t $(ANALYSIS_IMAGE) docker/analysis

services:
	cd docker && docker compose --env-file ../.env up -d

test:
	$(PY) -m pytest -q tests

test-docker:
	RVSM_TEST_BACKEND=docker $(PY) -m pytest -q tests

pilot:
	runs/launch.sh pilot

main:
	runs/launch.sh main $(N)

report:
	$(ANALYSIS) python -m testbed.analysis.report

pilot-report:
	$(ANALYSIS) python -m testbed.analysis.report --tag pilot-

reproduce: images
	runs/reproduce.sh

restart:
	@test -n "$(REASON)" || (echo "usage: make restart REASON='what you checked'"; exit 2)
	$(PY) -m testbed.runner.loop restart --reason "$(REASON)"

scan:
	docker run --rm -v "$(CURDIR)":/src:ro zricethezav/gitleaks:v8.21.2 dir /src --no-banner --redact
