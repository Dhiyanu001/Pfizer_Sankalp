"""The LangGraph workflow: one graph, three branches. Logic lives in nodes.py and plan_nodes.py; this file only wires it.

START ─ route(mode) ─┬─ claim:   c_validate → ┬ c_rules → c_decide → END          (submit a claim: instant verdict under the claims policy)
                     │                        └ c_refuse → END
                     ├─ claims:  intake → extract(MODEL) → verify_extraction → route ─┬ check_claim ─┐
                     │                                                               ├ claim_status ┼→ decide → END
                     │                                                               └ not_a_claim ─┘
                     ├─ plan:    plan_parse(MODEL if a question) → plan_validate → ┬ plan_run → plan_explain(MODEL, number-checked) → END
                     │                                                             └ plan_refuse → END
                     ├─ monthly: monthly_start → [m_dispatch | m_hold | m_expiry | m_fefo | m_scheme | m_claims] (parallel) → m_assemble → END
                     ├─ forward: f_outlook → [f_radar | f_centres | f_revenue | f_suggest | f_health] (parallel) → f_assemble → END
                     └─ scenario: s_route ─┬ s_price | s_outlet | s_epharmacy | s_medrep → s_explain → END
                                           └ s_refuse → END
"""
import operator
import time
from typing import Annotated, Any, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from agent import branch_nodes as bn, nodes, plan_nodes as pn
from agent.extract import model_extractor, plan_explainer, plan_parser


class State(TypedDict, total=False):
    mode: str
    # claims
    email: dict
    stockist: dict
    fields: dict
    extracted_by: str
    lines: Optional[list]
    status: Optional[list]
    owner: str
    draft_reply: Optional[str]
    # planner
    question: str
    form: dict
    extra: list
    params: dict
    parsed_by: str
    problems: list
    facts: dict
    table: list
    history: list
    by_cfa: list
    snapshot: str
    rates: dict
    explained_by: str
    # monthly
    as_of: str
    for_month: str
    dispatch: dict
    hold: dict
    expiry: dict
    fefo: dict
    scheme: dict
    claims: dict
    # claim (submitted form)
    claim: dict
    rules: dict
    claim_norm: dict
    rules_used: dict
    result: dict
    checks: list
    # forward
    outlook: dict
    series: list
    radar: list
    centres: list
    revenue: dict
    suggestions: list
    seasons: list
    health: dict
    headline: dict
    # scenario
    scenario: dict
    # shared
    flags: list
    usage: dict
    verdict: str
    summary: str
    trace: Annotated[list, operator.add]


def _t(fn):
    """Nodes return the full trace list; with an additive reducer we pass only the new entries."""
    def wrap(state):
        before = len(state.get("trace") or [])
        out = fn(state)
        if "trace" in out:
            out = {**out, "trace": out["trace"][before:] if len(out["trace"]) >= before else out["trace"]}
        return out
    return wrap


def route_mode(state: dict) -> str:
    return {"claim": "c_validate", "claims": "intake", "plan": "plan_parse", "monthly": "monthly_start", "forward": "f_outlook", "scenario": "s_start"}.get(state.get("mode"), "intake")


def build(extractor=model_extractor, parser=plan_parser, explainer=plan_explainer):
    g = StateGraph(State)
    # claims branch (slice 1)
    g.add_node("intake", _t(nodes.intake))
    g.add_node("extract", _t(lambda s: nodes.extract(s, extractor)))
    g.add_node("verify_extraction", _t(nodes.verify_extraction))
    g.add_node("check_claim", _t(nodes.check_claim))
    g.add_node("claim_status", _t(nodes.claim_status))
    g.add_node("not_a_claim", _t(nodes.not_a_claim))
    g.add_node("decide", _t(nodes.decide))
    # planner branch
    g.add_node("plan_parse", _t(lambda s: pn.plan_parse(s, parser)))
    g.add_node("plan_validate", _t(pn.plan_validate))
    g.add_node("plan_run", _t(pn.plan_run))
    g.add_node("plan_explain", _t(lambda s: pn.plan_explain(s, explainer)))
    g.add_node("plan_refuse", _t(pn.plan_refuse))
    # monthly branch: six independent nodes in parallel, one state key each
    g.add_node("monthly_start", pn.m_start)
    for name, fn in pn.MONTHLY_NODES.items():
        g.add_node(name, (lambda f, n: lambda s: {**f(s), "trace": [{"node": n, "ms": 0}]})(fn, name))
    g.add_node("m_assemble", lambda s: {k: v for k, v in pn.m_assemble(s).items() if k != "trace"} | {"trace": [{"node": "m_assemble", "ms": 0}]})

    # claim branch: a submitted claim, checked instantly under the claims policy (all code)
    g.add_node("c_validate", bn.c_validate); g.add_node("c_rules", bn.c_rules); g.add_node("c_decide", bn.c_decide); g.add_node("c_refuse", bn.c_refuse)
    # forward branch: outlook first (the others need it), then five independent nodes in parallel
    g.add_node("f_outlook", bn.f_outlook)
    for name, fn in bn.FORWARD_PARALLEL.items():
        g.add_node(name, fn)
    g.add_node("f_assemble", bn.f_assemble)
    # scenario branch: routed by scenario type
    g.add_node("s_start", lambda s: {"trace": [{"node": "s_start", "ms": 0}]})
    for name in ("s_price", "s_outlet", "s_epharmacy", "s_medrep", "s_refuse", "s_explain"):
        g.add_node(name, getattr(bn, name))

    g.add_conditional_edges(START, route_mode, {"c_validate": "c_validate", "intake": "intake", "plan_parse": "plan_parse", "monthly_start": "monthly_start", "f_outlook": "f_outlook", "s_start": "s_start"})
    g.add_conditional_edges("c_validate", bn.c_route, {"c_rules": "c_rules", "c_refuse": "c_refuse"})
    g.add_edge("c_rules", "c_decide"); g.add_edge("c_decide", END); g.add_edge("c_refuse", END)
    for name in bn.FORWARD_PARALLEL:
        g.add_edge("f_outlook", name); g.add_edge(name, "f_assemble")
    g.add_edge("f_assemble", END)
    g.add_conditional_edges("s_start", bn.s_route, {"s_price": "s_price", "s_outlet": "s_outlet", "s_epharmacy": "s_epharmacy", "s_medrep": "s_medrep", "s_refuse": "s_refuse"})
    for name in ("s_price", "s_outlet", "s_epharmacy", "s_medrep"):
        g.add_edge(name, "s_explain")
    g.add_edge("s_explain", END); g.add_edge("s_refuse", END)
    g.add_edge("intake", "extract"); g.add_edge("extract", "verify_extraction")
    g.add_conditional_edges("verify_extraction", nodes.route, {"check_claim": "check_claim", "claim_status": "claim_status", "not_a_claim": "not_a_claim"})
    for n in ("check_claim", "claim_status", "not_a_claim"):
        g.add_edge(n, "decide")
    g.add_edge("decide", END)
    g.add_edge("plan_parse", "plan_validate")
    g.add_conditional_edges("plan_validate", pn.plan_route, {"plan_run": "plan_run", "plan_refuse": "plan_refuse"})
    g.add_edge("plan_run", "plan_explain"); g.add_edge("plan_explain", END); g.add_edge("plan_refuse", END)
    for name in pn.MONTHLY_NODES:
        g.add_edge("monthly_start", name); g.add_edge(name, "m_assemble")
    g.add_edge("m_assemble", END)
    return g.compile()


graph = build()


def run(mode: str, **payload) -> dict[str, Any]:
    t0 = time.time()
    out = graph.invoke({"mode": mode, "trace": [], **payload})
    out["seconds"] = round(time.time() - t0, 2)
    return out


def run_email(email: dict) -> dict:
    return run("claims", email=email)
