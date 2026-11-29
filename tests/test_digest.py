import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ACTION_LOG", str(tmp_path / "log.jsonl"))
    import app
    return TestClient(app.app)


def test_digest_sections_and_links(client):
    d = client.get("/api/digest").json()
    assert [s["owner"] for s in d["sections"]][0] == "Kavita Rao"
    assert len(d["sections"]) == 5
    assert all(i["text"] and i["tab"] for s in d["sections"] for i in s["items"])


def test_data_log_counts(client):
    d = client.get("/api/data-log").json()
    assert d["total"] == sum(r["count"] for r in d["rows"]) > 0


def test_action_log_roundtrip_and_validation(client):
    steps = client.get("/api/actions").json()["steps"]
    desk = "supply"
    r = client.post("/api/action", json={"desk": desk, "step": steps[desk][0], "by": "Kavita", "ref": "move 1"})
    assert r.status_code == 200 and r.json()["entry"]["seq"] == 1
    a = client.get("/api/actions").json()
    assert len(a["entries"]) == 1 and a["chain"]["ok"]
    bad = client.post("/api/action", json={"desk": desk, "step": "nonsense", "by": "x"})
    assert bad.status_code == 422
