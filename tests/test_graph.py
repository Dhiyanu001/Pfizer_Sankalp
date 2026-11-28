"""The real LangGraph wiring: each mode reaches its branch and only that branch. Skipped where langgraph is not installed."""
import pytest
pytest.importorskip("langgraph")
from agent import graph as G


@pytest.fixture(scope="module")
def g():
    def no_model(*a, **k): raise ValueError("no key in tests")
    return G.build(parser=no_model, explainer=None)


def test_plan_branch(g):
    out = g.invoke({"mode": "plan", "question": "", "form": {"cfa": "CF-N02", "sku": "PFL1002"}, "trace": []})
    assert [t["node"] for t in out["trace"]] == ["plan_parse", "plan_validate", "plan_run", "plan_explain"]
    assert out["verdict"] == "Plan ready"


def test_plan_refuse_branch(g):
    out = g.invoke({"mode": "plan", "question": "", "form": {"sku": "NOPE"}, "trace": []})
    assert out["trace"][-1]["node"] == "plan_refuse" and out["verdict"] == "Needs a person"


def test_monthly_branch_runs_six_nodes_in_parallel(g):
    out = g.invoke({"mode": "monthly", "trace": []})
    nodes = [t["node"] for t in out["trace"]]
    assert nodes[0] == "monthly_start" and nodes[-1] == "m_assemble"
    assert set(nodes[1:-1]) == {"m_dispatch", "m_hold", "m_expiry", "m_fefo", "m_scheme", "m_claims"}
    assert out["verdict"] == "Pack ready"
