"""Audit log: every path ends here, and every human decision is appended to it.

The graph stops at a recommendation. The person's approve/reject arrives as a second
request (POST /api/decision), because Vercel keeps no process between requests.

Locally the log is a JSONL file. On Vercel the disk does not last.
TODO (open decision, "Where is the audit log kept?"): a small hosted store; until then
each decision is also returned for download.

Postgres: when DATABASE_URL (or POSTGRES_URL) is set, the same records are rows of the append-only
table audit_log (agent/pg.py) and the log is kept on Vercel too. decision_lock is then a transaction
holding pg_advisory_xact_lock; writes inside it join that transaction, so "already decided?" and the
write are atomic across servers. Without it, everything below works on the file as before.
"""
import fcntl
import json
import os
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path

from agent import pg
from agent.state import SankalpState

LOG = Path(os.getenv("AUDIT_LOG", Path(__file__).resolve().parent.parent / "data" / "audit_log.jsonl"))


_locked_conn: ContextVar = ContextVar("audit_locked_conn", default=None)  # the decision_lock transaction, if any


def _pg_append(record: dict) -> dict:
    import psycopg
    try:
        conn = _locked_conn.get()
        if conn is not None:  # inside decision_lock: part of its transaction
            conn.execute("INSERT INTO audit_log (rec) VALUES (%s)", (pg.jsonb(record),))
        else:
            with pg.connect() as c, c.transaction():
                c.execute("INSERT INTO audit_log (rec) VALUES (%s)", (pg.jsonb(record),))
    except psycopg.OperationalError:  # database unreachable: the caller still gets the record, as on a read-only disk
        record["stored"] = False
    return record


def _append(record: dict) -> dict:
    if pg.url():
        return _pg_append(record)
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a") as f:
            f.write(json.dumps(record, default=str) + "\n")
    except OSError:  # read-only disk (Vercel): the caller still gets the record to download
        record["stored"] = False
    return record


def audit_log(state: SankalpState) -> dict:
    audit_id = uuid.uuid4().hex[:12]
    _append({"type": "recommendation", "audit_id": audit_id, "at": datetime.now(timezone.utc).isoformat(),
             "entry": state.get("entry"), "source": (state.get("raw_input") or {}).get("email_id"),
             "route": state.get("route"), "lines": state.get("lines"), "status_facts": state.get("status_facts"), "errors": state.get("errors"), "citations": state.get("citations")})
    return {"audit_id": audit_id}


@contextmanager
def decision_lock():
    """One decision at a time on this server, so 'already decided?' and the write are atomic
    (QA D-02). Where the disk is read-only (Vercel) there is no log and nothing to lock."""
    if pg.url():  # across servers: a transaction holding an advisory lock; released at commit
        with pg.connect() as conn, conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (pg.LOCK_DECISIONS,))
            token = _locked_conn.set(conn)
            try:
                yield
            finally:
                _locked_conn.reset(token)
        return
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        fh = open(LOG.with_suffix(".lock"), "a")
    except OSError:
        yield
        return
    with fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def log_kept() -> bool:
    """True when this server keeps its log (locally). On Vercel nothing is kept, so nothing can be looked up."""
    if pg.url():  # the table keeps it, on every server
        return True
    return LOG.exists()


def _pg_select(where: str, args: tuple) -> list[dict]:
    conn = _locked_conn.get()
    q = f"SELECT rec FROM audit_log WHERE {where} ORDER BY seq"
    if conn is not None:  # inside decision_lock: read in its transaction
        return [r for (r,) in conn.execute(q, args)]
    with pg.connect() as c:
        return [r for (r,) in c.execute(q, args)]


def _records():
    if pg.url():
        yield from _pg_select("true", ())
        return
    try:
        with LOG.open() as f:
            for line in f:
                yield json.loads(line)
    except (OSError, ValueError):
        return


def subject_of(rec: dict) -> str | None:
    """What a decision is about: the register claim number, or the email the lines came from.
    Checking the same claim again gives a new audit id but the same subject."""
    if rec.get("entry") == "register":
        lines = rec.get("lines") or []
        return (lines[0].get("claim") or {}).get("claim_no") if lines else None
    if rec.get("entry") == "email" and rec.get("source"):
        return f"email:{rec['source']}"
    return None


def decisions_on(subject: str) -> list[dict]:
    """Earlier decisions on the same claim or email, under any audit id."""
    if pg.url():
        return _pg_select("rec->>'type' = 'decision' AND rec->>'subject' = %s", (subject,))
    return [r for r in _records() if r.get("type") == "decision" and r.get("subject") == subject]


def find_recommendation(audit_id: str) -> dict | None:
    """The logged recommendation for an audit id, if this server kept it (not on Vercel)."""
    if pg.url():
        hits = _pg_select("rec->>'type' = 'recommendation' AND rec->>'audit_id' = %s", (audit_id,))
        return hits[0] if hits else None
    try:
        with LOG.open() as f:
            for line in f:
                rec = json.loads(line)
                if rec.get("type") == "recommendation" and rec.get("audit_id") == audit_id:
                    return rec
    except (OSError, ValueError):
        return None
    return None


def record_decision(audit_id: str, decided_by: str, decision: str, note: str = "",
                    recommended: str | None = None, override: bool = False, subject: str | None = None,
                    changes: dict | None = None) -> dict:
    return _append({"type": "decision", "audit_id": audit_id, "subject": subject, "decided_by": decided_by,
                    "decision": decision, "recommended": recommended, "override": override, "note": note,
                    "changes": changes, "at": datetime.now(timezone.utc).isoformat()})
