# Sandbox image: runs agent-written application code. Built once with network;
# every run uses --network none, a read-only root filesystem and an unprivileged user
# (testbed/runner/sandbox.py). Nothing here may be writable by the agent.
FROM python:3.12.8-slim-bookworm
RUN pip install --no-cache-dir pytest==8.3.4 \
 && useradd --uid 10001 --no-create-home sandbox
USER 10001
WORKDIR /tmp
