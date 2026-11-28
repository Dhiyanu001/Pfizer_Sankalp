"""Postgres for the claims store and the audit log, used only when DATABASE_URL (or POSTGRES_URL) is set.
Otherwise agent/store.py and agent/audit.py keep their JSONL files exactly as before.

Two append-only tables hold the same JSON records the files hold, one per row, in `seq` order:
    claim_events  (agent/store.py: registered, checked, status, decision)
    audit_log     (agent/audit.py: recommendation, decision)
Rows are never updated or deleted. Locks are transaction-scoped advisory locks, so they hold across
several Vercel instances and are released at commit or rollback."""
import json
import os

LOCK_CLAIM_EVENTS = 7_301_001   # one store writer at a time (was the claims_store.jsonl file lock)
LOCK_DECISIONS = 7_301_002      # one decision at a time (was audit_log.lock)

DDL = [
    """CREATE TABLE IF NOT EXISTS claim_events (
         seq bigserial PRIMARY KEY, at timestamptz NOT NULL DEFAULT now(), rec jsonb NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS audit_log (
         seq bigserial PRIMARY KEY, at timestamptz NOT NULL DEFAULT now(), rec jsonb NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS audit_log_audit_id ON audit_log ((rec->>'audit_id'))",
    "CREATE INDEX IF NOT EXISTS audit_log_subject ON audit_log ((rec->>'subject')) WHERE rec->>'type' = 'decision'",
]
_ready: set = set()


def url() -> str | None:
    return os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL")


def connect():
    """A new connection; the tables are created on first use. prepare_threshold=None works behind Neon's pooler."""
    import psycopg
    u = url()
    conn = psycopg.connect(u, prepare_threshold=None)
    if u not in _ready:
        with conn.transaction():
            for q in DDL:
                conn.execute(q)
        _ready.add(u)
    return conn


def jsonb(rec: dict):
    """The record as the file would hold it (json.dumps(..., default=str)), wrapped for a jsonb column."""
    from psycopg.types.json import Jsonb
    return Jsonb(json.loads(json.dumps(rec, default=str)))
