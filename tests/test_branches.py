"""Claim, forward and scenario branches through the real graph wiring (skipped without langgraph)."""
import pytest
pytest.importorskip("langgraph")
from agent import graph as G


@pytest.fixture(scope="module")
def g():
    def no_model(*a, **k): raise ValueError("no key in tests")
    return G.build(extractor=no_model, parser=no_model, explainer=None)


def nodes(out): return [t["node"] for t in out["trace"]]


def test_claim_branch_pass(g):
    c = {"claim_date": "2026-10-16", "stockist_code": "STK0117", "batch_no": "L2400579", "claim_type": "Near expiry", "qty_claimed": 38, "original_invoice_ref": "INV/S01/2507/044588"}
    out = g.invoke({"mode": "claim", "claim": c, "rules": {}, "trace": []})
    assert nodes(out) == ["c_validate", "c_rules", "c_decide"] and out["verdict"] == "Pass"


def test_claim_branch_refuses_bad_input(g):
    out = g.invoke({"mode": "claim", "claim": {"claim_date": "x"}, "rules": {}, "trace": []})
    assert nodes(out) == ["c_validate", "c_refuse"] and out["verdict"] == "Needs a person"


def test_forward_branch_fans_out(g):
    out = g.invoke({"mode": "forward", "rules": {}, "trace": []}); n = nodes(out)
    assert n[0] == "f_outlook" and n[-1] == "f_assemble"
    assert set(n[1:-1]) == {"f_radar", "f_centres", "f_revenue", "f_suggest", "f_health"}
    assert round(out["headline"]["revenue_3m"] / 1e7, 2) == 64.04


@pytest.mark.parametrize("kind,node", [("price", "s_price"), ("outlet", "s_outlet"), ("epharmacy", "s_epharmacy"), ("medrep", "s_medrep"), ("nope", "s_refuse")])
def test_scenario_branch_routes(g, kind, node):
    sc = {"kind": kind, "cnf": "CF-N02", "tas": ["Anti-infectives"], "sched_pct": 0.5, "effective": "2027-04"}
    out = g.invoke({"mode": "scenario", "scenario": sc, "trace": []})
    assert node in nodes(out)
