"""The claims store and audit log on Postgres (agent/pg.py): same public functions, same answers, two append-only
tables, and the locks hold across connections. Runs only with TEST_DATABASE_URL (a throwaway database)."""
import threading
import time

import pytest
from fastapi.testclient import TestClient

import agent.claim_nodes as nodes
import app as app_module
from agent import audit, pg, store

pytestmark = pytest.mark.usefixtures("pg_db")
FORM = {"stockist_code": "STK0117", "entered_by": "Desk A", "received_date": "2026-10-21",
        "lines": [{"batch_no": "L2400579", "qty_claimed": 30, "invoice_ref": "INV/S01/2507/044588"}]}


def no_model():
    raise AssertionError("the model was called")


def rows(table: str) -> list[dict]:
    with pg.connect() as conn:
        return [r for (r,) in conn.execute(f"SELECT rec FROM {table} ORDER BY seq")]


def test_store_round_trip_lives_in_claim_events(monkeypatch):
    monkeypatch.setattr(nodes, "get_llm", no_model)
    client = TestClient(app_module.app)
    out = client.post("/api/intake/form", json=FORM).json()
    no = out["registered"][0]
    assert no == "CLM-2610-04519"                                    # the register's serial continues
    assert [r["event"] for r in rows("claim_events")] == ["registered", "checked", "status"]
    assert not store.PATH.exists()                                   # nothing went to the file
    assert store.get(no)["status"] == "Received" and store.get(no)["lines"] == [1, 2, 3]
    assert store.as_register_rows("STK0117", "L2400579")[0]["claim_no"] == no
    with pytest.raises(store.StoreError):
        store.move(no, "Approved", "CFA S01")                       # not verified yet (5.6)
    store.move(no, "Verified", "CFA S01")
    store.decide(no, "approve", "Exec A", "", False)
    assert store.get(no)["status"] == "Approved"
    assert [r["event"] for r in rows("claim_events")][-3:] == ["status", "status", "decision"]


def test_cache_follows_the_table_not_this_process(monkeypatch):
    monkeypatch.setattr(nodes, "get_llm", no_model)
    no = TestClient(app_module.app).post("/api/intake/form", json=FORM).json()["registered"][0]
    assert store.get(no)["status"] == "Received"                    # cached now
    with pg.connect() as conn, conn.transaction():                  # another server moves it
        conn.execute("INSERT INTO claim_events (rec) VALUES (%s)",
                     (pg.jsonb({"event": "status", "claim_no": no, "at": "2026-11-28T00:00:00+00:00",
                                "status": "Verified", "by": "CFA S01", "note": "", "credit_note_no": None}),))
    assert store.get(no)["status"] == "Verified"                    # no stale answer, no restart


def test_audit_log_lives_in_audit_log_table(monkeypatch):
    monkeypatch.setattr(nodes, "get_llm", no_model)
    client = TestClient(app_module.app)
    audit_id = client.post("/api/claim/register", json={"claim_no": "CLM-2606-02056"}).json()["audit_id"]
    assert audit.log_kept() and not audit.LOG.exists()
    assert audit.find_recommendation(audit_id)["audit_id"] == audit_id
    assert client.post("/api/decision", json={"audit_id": "zzzzzz999", "decided_by": "Exec", "decision": "hold"}).status_code == 404
    r = client.post("/api/decision", json={"audit_id": audit_id, "decided_by": "Exec A", "decision": "hold"})
    assert r.status_code == 200 and "stored" not in r.json()
    assert [d["decision"] for d in audit.decisions_on("CLM-2606-02056")] == ["hold"]
    assert [x["type"] for x in rows("audit_log")] == ["recommendation", "decision"]


def test_two_concurrent_decisions_on_one_claim_exactly_one_wins(monkeypatch):
    """Two servers decide the same claim at the same moment. The read of earlier decisions is slowed so both
    would read "none" without the lock; with it, the second waits, sees the first and is refused."""
    monkeypatch.setattr(nodes, "get_llm", no_model)
    audit_id = TestClient(app_module.app).post("/api/claim/register", json={"claim_no": "CLM-2606-02056"}).json()["audit_id"]
    real = app_module.decisions_on

    def slow(subject):
        found = real(subject)
        time.sleep(0.5)
        return found
    monkeypatch.setattr(app_module, "decisions_on", slow)
    codes, start = [], threading.Barrier(2)

    def decide():
        client = TestClient(app_module.app)
        start.wait()
        codes.append(client.post("/api/decision", json={"audit_id": audit_id, "decided_by": "Exec A",
                                                        "decision": "hold"}).status_code)
    threads = [threading.Thread(target=decide) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(codes) == [200, 409]
    assert len([x for x in rows("audit_log") if x["type"] == "decision"]) == 1


def test_two_concurrent_status_moves_exactly_one_wins(monkeypatch):
    monkeypatch.setattr(nodes, "get_llm", no_model)
    no = TestClient(app_module.app).post("/api/intake/form", json=FORM).json()["registered"][0]
    real = store._pg_read

    def slow(conn):
        found = real(conn)
        time.sleep(0.5)
        return found
    monkeypatch.setattr(store, "_pg_read", slow)
    results, start = [], threading.Barrier(2)

    def move():
        start.wait()
        try:
            store.move(no, "Verified", "CFA S01")
            results.append("moved")
        except store.StoreError:
            results.append("refused")
    threads = [threading.Thread(target=move) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["moved", "refused"]
    assert [r["status"] for r in rows("claim_events") if r["event"] == "status"] == ["Received", "Verified"]
