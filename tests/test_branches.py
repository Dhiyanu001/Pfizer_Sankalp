"""Forward and scenario branches through the real graph wiring (skipped without langgraph)."""
import pytest
pytest.importorskip("langgraph")
from agent import graph as G


@pytest.fixture(scope="module")
def g():
    def no_model(*a, **k): raise ValueError("no key in tests")
    return G.build(parser=no_model, explainer=None)


def nodes(out): return [t["node"] for t in out["trace"]]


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
