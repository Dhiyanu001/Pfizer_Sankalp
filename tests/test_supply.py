"""Supply desk (P1): numbers agreed from the extracts, no model, every move is a proposal."""
from fastapi.testclient import TestClient

from app import app
from agent import supply as P
from agent.supply_graph import run_supply

client = TestClient(app)


def test_unfilled_value_last_four_quarters():
    u = run_supply()["unfilled"]
    assert round(u["total"] / 1e7, 2) == 33.31
    assert round(u["conservative"] / 1e7, 2) == 30.77
    assert round(u["in_window"] / 1e7, 2) == 28.16 and round(u["outside_window"] / 1e7, 2) == 5.15


def test_shares_sum_to_one_and_gaps_match():
    s = run_supply()["shares"]["by_cnf"]
    assert abs(sum(v["current"] for v in s.values()) - 1) < 1e-9 and abs(sum(v["proposed"] for v in s.values()) - 1) < 1e-9
    assert round(s["CF-N02"]["current"] * 100, 1) == 15.3 and round(s["CF-N02"]["proposed"] * 100, 1) == 20.7
    assert round(s["CF-E01"]["current"] * 100, 1) == 18.5 and round(s["CF-E01"]["proposed"] * 100, 1) == 14.0


def test_moves_go_through_the_cdc_and_never_exceed_spare_stock():
    m = run_supply()["moves"]
    assert len(m["moves"]) == 13 and round(m["covered_value"] / 1e5, 1) == 39.7
    assert all(x["via"] == "Bhiwandi" and x["from_cnf"] != x["to_cnf"] and x["packs"] >= 1 for x in m["moves"])
    assert all(x["evidence"]["spare_at"]["rows"] and x["evidence"]["need_at"]["invoice_lines"] for x in m["moves"])


def test_outward_comes_from_invoices_not_the_snapshot_field():
    ow = P.outward_by_pair(P.latest_snapshot())
    snap = {(r["cnf"], r["sku"]): r["outward"] for r in P.snapshots() if r["as_of"] == P.latest_snapshot()}
    both = [k for k in ow if snap.get(k)]
    assert both and sum(snap[k] for k in both) < 0.6 * sum(ow[k] for k in both)   # the snapshot field runs at about 0.35


def test_api_route_returns_json_without_a_model():
    r = client.get("/api/supply-desk")
    assert r.status_code == 200
    d = r.json()
    assert {"unfilled", "shares", "moves", "notes", "as_of"} <= set(d) and d["moves"]["moves"][0]["from_cnf"]
