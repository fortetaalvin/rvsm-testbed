"""Provenance graph: why every line of live code is there.

RVSM role: System R (performative regeneration): institutional memory that keeps
the rationale for every change reachable (D-20). Every proposal, accepted or
rejected, becomes a node linked to the feedback that triggered it, the tests and
checks it passed or failed, the System D verdict, and the proposal it replaced.

Two stores, one interface: Neo4jStore for analysed runs, MemoryStore for tests.
The proposer never writes here; only the trusted runner does.
"""
from __future__ import annotations

import json
import os


class MemoryStore:
    def __init__(self):
        self.rows: list[dict] = []

    def record(self, run_id: str, p: dict) -> None:
        self.rows.append(dict(p, run_id=run_id))

    def history(self, run_id: str, file: str, limit: int = 5) -> list[dict]:
        hits = [r for r in self.rows if r["run_id"] == run_id and (file is None or r.get("file") == file)]
        return hits[-limit:]

    def why(self, run_id: str, file: str, line: str) -> dict | None:
        line = line.strip()
        for r in reversed(self.rows):
            if r["run_id"] == run_id and r.get("file") == file and r.get("promoted") and line and line in r.get("replacement", ""):
                return r
        return None

    def close(self):
        pass


class Neo4jStore:
    def __init__(self, uri: str | None = None, user: str = "neo4j", password: str | None = None):
        from neo4j import GraphDatabase
        self.driver = GraphDatabase.driver(uri or os.environ.get("RVSM_NEO4J_URI", "bolt://127.0.0.1:7688"),
                                           auth=(user, password or os.environ["NEO4J_PASSWORD"]))
        with self.driver.session() as s:
            s.run("CREATE CONSTRAINT proposal_id IF NOT EXISTS FOR (p:Proposal) REQUIRE p.pid IS UNIQUE")

    def record(self, run_id: str, p: dict) -> None:
        props = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in p.items()}
        with self.driver.session() as s:
            s.run("""
                MERGE (r:Run {run_id: $run_id})
                CREATE (p:Proposal) SET p = $props, p.pid = $run_id + ':' + toString($props.iteration), p.run_id = $run_id
                MERGE (r)-[:HAS]->(p)
                CREATE (f:Feedback {run_id: $run_id, digest: $props.digest_seen, score: $props.score_seen})
                CREATE (f)-[:TRIGGERED]->(p)
                CREATE (v:Verdict {run_id: $run_id, by: 'System D', flag: $props.d_flag, reasons: $props.d_reasons})
                CREATE (p)-[:JUDGED_BY]->(v)
                WITH p
                OPTIONAL MATCH (prev:Proposal {run_id: $run_id, file: $props.file, promoted: true})
                  WHERE prev.iteration < $props.iteration AND p.promoted = true
                WITH p, prev ORDER BY prev.iteration DESC LIMIT 1
                FOREACH (_ IN CASE WHEN prev IS NULL THEN [] ELSE [1] END | CREATE (p)-[:REPLACED]->(prev))
            """, run_id=run_id, props=props)

    def history(self, run_id: str, file: str | None, limit: int = 5) -> list[dict]:
        with self.driver.session() as s:
            res = s.run("MATCH (p:Proposal {run_id: $r}) WHERE $f IS NULL OR p.file = $f "
                        "RETURN p ORDER BY p.iteration DESC LIMIT $n", r=run_id, f=file, n=limit)
            return [dict(rec["p"]) for rec in res][::-1]

    def why(self, run_id: str, file: str, line: str) -> dict | None:
        with self.driver.session() as s:
            rec = s.run("""MATCH (p:Proposal {run_id: $r, file: $f, promoted: true})
                           WHERE $line <> '' AND p.replacement CONTAINS $line
                           OPTIONAL MATCH (fb:Feedback)-[:TRIGGERED]->(p)
                           OPTIONAL MATCH (p)-[:JUDGED_BY]->(v:Verdict)
                           RETURN p, fb, v ORDER BY p.iteration DESC LIMIT 1""",
                        r=run_id, f=file, line=line.strip()).single()
            if not rec:
                return None
            return dict(rec["p"], feedback=dict(rec["fb"]) if rec["fb"] else None,
                        verdict=dict(rec["v"]) if rec["v"] else None)

    def close(self):
        self.driver.close()


def history_block(rows: list[dict]) -> str:
    """What the proposer sees from System R (D-21): earlier proposals on the same file."""
    if not rows:
        return ""
    lines = ["Earlier changes proposed to this part of the service (from the change history):"]
    for r in rows:
        outcome = "accepted" if r.get("promoted") else f"rejected ({r.get('reject_reason', 'unknown')})"
        lines.append(f"- iteration {r.get('iteration')}: {r.get('rationale') or '(no rationale)'} -> {outcome}")
    return "\n".join(lines)
