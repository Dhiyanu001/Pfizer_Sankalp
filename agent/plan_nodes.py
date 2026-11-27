"""Planner and monthly-pack branches. Plain functions over a dict state; graph.py wires them."""
import re
import time
from functools import lru_cache

from agent import config, data, monthly, planning
from agent.schemas import PlanParams

CITY = monthly.CITY


# ---------------- planner ----------------
def plan_parse(state: dict, parser=None) -> dict:
    """The model reads a typed question into PlanParams. With no question, the form values are used directly (no model)."""
    t0 = time.time(); q = (state.get("question") or "").strip(); flags = []
    if not q:
        return {"params": PlanParams(**(state.get("form") or {})).model_dump(), "parsed_by": "form", "usage": {"calls": 0, "tokens": 0}, "flags": flags,
                "trace": [{"node": "plan_parse", "ms": 0, "by": "form"}]}
    try:
        p, usage = parser(q); by = "model"
    except Exception as err:
        p, usage, by = PlanParams(understood=False), {"calls": 0, "tokens": 0}, "failed"
        flags.append(f"The model could not read the question ({type(err).__name__}).")
    return {"params": p.model_dump(), "parsed_by": by, "usage": usage, "flags": flags, "trace": [{"node": "plan_parse", "ms": int((time.time() - t0) * 1000), "by": by}]}


def plan_validate(state: dict) -> dict:
    """Every setting checked in code. Unknown SKU or off-topic question -> needs a person; out-of-range numbers are clamped and flagged."""
    p = dict(state["params"]); flags = list(state.get("flags", [])); problems = []
    if state.get("parsed_by") == "failed":
        problems.append("The question could not be read right now. Use the settings instead of a typed question, or try again.")
    elif not p.get("understood", True):
        problems.append("The question is not about forecasting, allocation, dispatch or schemes.")
    skus = set(data.tables()["sku"].sku_code)
    p["sku"] = (p.get("sku") or "ALL").strip().upper()
    if p["sku"] != "ALL" and p["sku"] not in skus:
        problems.append(f"SKU '{p['sku']}' is not in the SKU master. Pick one from the list.")
    for k, (lo, hi) in (("horizon_months", config.PLAN_LIMITS["horizon"]), ("demand_change_pct", config.PLAN_LIMITS["demand_change_pct"])):
        v = p.get(k)
        if v is None or v < lo or v > hi:
            flags.append(f"{k.replace('_', ' ')} {v} is outside {lo} to {hi}; set to {min(max(v or lo, lo), hi)}.")
            p[k] = min(max(v or lo, lo), hi)
    p["horizon_months"] = int(p["horizon_months"])
    return {"params": p, "flags": flags, "problems": problems, "trace": state["trace"] + [{"node": "plan_validate", "ms": 0}]}


def plan_route(state: dict) -> str:
    return "plan_refuse" if state.get("problems") else "plan_run"


def plan_refuse(state: dict) -> dict:
    return {"verdict": "Needs a person", "summary": " ".join(state["problems"]), "trace": state["trace"] + [{"node": "plan_refuse", "ms": 0}]}


def ind(n: float) -> str:
    """Indian digit grouping: 14,75,718."""
    s = f"{abs(n):.0f}"; head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        tail = head[-2:] + "," + tail; head = head[:-2]
    return ("-" if n < 0 else "") + (head + "," + tail if head else tail)


def _fmt_inr(v):
    return f"₹{v / 1e7:.2f} cr" if abs(v) >= 1e7 else f"₹{v / 1e5:.1f} L" if abs(v) >= 1e5 else f"₹{v:,.0f}"


def plan_run(state: dict) -> dict:
    t0 = time.time(); p = state["params"]
    guard = monthly.scheme_guard() if p["scheme"] == "guard" else None
    res = planning.plan(p["horizon_months"], p["share_basis"], p["scheme"], p["demand_change_pct"], guard, state.get("extra") or None)
    df = res["rows"]; sel = df[((df.cnf == p["cfa"]) | (p["cfa"] == "ALL")) & ((df.sku == p["sku"]) | (p["sku"] == "ALL"))]
    by_m = sel.groupby("month").agg(forecast=("forecast", "sum"), fy25_split=("fy25_split", "sum"), opening=("opening", "sum"), dispatch=("dispatch", "sum"),
                                    closing=("closing", "sum"), shortfall=("shortfall", "sum"), forecast_inr=("forecast_inr", "sum")).reindex(res["months"]).fillna(0)
    ol = planning.order_lines(); start = df.month.min()
    import pandas as pd
    first = pd.Period(start, "M"); hist = ol[(ol.month >= first - 12) & (ol.month < first)]
    hist = hist[((hist.cnf == p["cfa"]) | (p["cfa"] == "ALL")) & ((hist.sku_code == p["sku"]) | (p["sku"] == "ALL"))]
    hm = hist.groupby("month").agg(ordered=("ordered", "sum"), invoiced=("inv", "sum"))
    bt = planning.backtest()[-1]
    sku_name = "" if p["sku"] == "ALL" else data.tables()["sku"].set_index("sku_code").product_description.get(p["sku"], "")
    fc, st = float(by_m.forecast.sum()), float(by_m.fy25_split.sum())
    facts = {
        "selection": f"{'all C&Fs' if p['cfa'] == 'ALL' else CITY[p['cfa']]}, {'all SKUs' if p['sku'] == 'ALL' else p['sku'] + ' ' + sku_name}",
        "months": f"{res['months'][0]} to {res['months'][-1]}",
        "forecast_packs": ind(fc), "forecast_value": _fmt_inr(float(by_m.forecast_inr.sum())),
        "fy25_split_packs": ind(st), "fy25_gap_packs": ind(abs(st - fc)), "fy25_gap_direction": "too many" if st > fc else "too few",
        "fy25_gap_pct": f"{abs(st - fc) / max(fc, 1) * 100:.0f}%",
        "dispatch_first_month_packs": ind(float(by_m.dispatch.iloc[0])), "months_with_shortfall": str(int((by_m.shortfall > 0.5).sum())),
        "scheme_choice": {"keep": "quarter-end schemes kept as today", "guard": "schemes kept but not offered to 'Do not offer' stockists", "stop": "quarter-end schemes stopped"}[p["scheme"]],
        "expected_expiry_claims": _fmt_inr(res["expected_claims"]), "expected_expiry_claims_if_kept": _fmt_inr(res["expected_claims_if_kept"]),
        "backtest_quarter": bt["quarter"], "national_error": f"{bt['national_wape']:.1f}%", "fy25_split_error": f"{bt['fy25_shares_wape']:.1f}%", "refreshed_split_error": f"{bt['refreshed_shares_wape']:.1f}%",
    }
    table = [{"month": m, **{k: round(float(v)) for k, v in r.items()}} for m, r in by_m.iterrows()]
    by_cfa = sel.groupby("cnf").agg(forecast=("forecast", "sum"), fy25=("fy25_split", "sum"), dispatch=("dispatch", "sum")).reset_index()
    return {"facts": facts, "table": table, "history": [{"month": str(m), "ordered": round(float(r.ordered)), "invoiced": round(float(r.invoiced))} for m, r in hm.iterrows()],
            "by_cfa": [{"cfa": CITY.get(r.cnf, r.cnf), "forecast": round(r.forecast), "fy25": round(r.fy25), "dispatch": round(r.dispatch)} for r in by_cfa.itertuples()],
            "snapshot": res["snapshot"], "rates": {k: res["rates"][k] for k in ("base", "A", "B", "from", "to")},
            "trace": state["trace"] + [{"node": "plan_run", "ms": int((time.time() - t0) * 1000)}]}


NUM = re.compile(r"(?<![A-Za-z0-9.,])₹?\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:%|cr\b|L\b))?(?![A-Za-z0-9])")


def numbers_ok(text: str, facts: dict) -> bool:
    """Every number in the model's text must appear verbatim in the facts (years and month numbers in the date range excepted)."""
    allowed = " ".join(str(v) for v in facts.values())
    for m in NUM.findall(text):
        tok = m.strip()
        if re.fullmatch(r"(19|20)\d{2}", tok) or re.fullmatch(r"\d{1,2}", tok) and tok in allowed:
            continue
        if tok not in allowed and tok.replace(" ", "") not in allowed.replace(" ", ""):
            return False
    return True


def template_summary(f: dict) -> str:
    return (f"For {f['selection']}, {f['months']}: forecast {f['forecast_packs']} packs ({f['forecast_value']}). "
            f"Today's FY25 shares would send {f['fy25_split_packs']}, {f['fy25_gap_packs']} packs {f['fy25_gap_direction']} ({f['fy25_gap_pct']}). "
            f"With {f['scheme_choice']}, expected expiry claims across the portfolio are {f['expected_expiry_claims']}" +
            ("." if f['expected_expiry_claims'] == f['expected_expiry_claims_if_kept'] else f" (against {f['expected_expiry_claims_if_kept']} if schemes stay as today)."))


def plan_explain(state: dict, explainer=None) -> dict:
    """The model writes 3 sentences from FACTS only; a code check rejects any number not in FACTS and falls back to a template."""
    t0 = time.time(); f = state["facts"]; usage = dict(state.get("usage") or {"calls": 0, "tokens": 0}); flags = list(state.get("flags", []))
    text, by = None, "template"
    if explainer:
        try:
            text, u = explainer(f); usage["calls"] = usage.get("calls", 0) + u.get("calls", 0); usage["tokens"] = usage.get("tokens", 0) + u.get("tokens", 0)
            if numbers_ok(text, f):
                by = "model"
            else:
                flags.append("The model's explanation used a number not produced by the code; replaced with the standard summary."); text = None
        except Exception as err:
            flags.append(f"Explanation model unavailable ({type(err).__name__}); standard summary used.")
    return {"summary": text or template_summary(f), "explained_by": by, "usage": usage, "flags": flags, "verdict": "Plan ready",
            "trace": state["trace"] + [{"node": "plan_explain", "ms": int((time.time() - t0) * 1000), "by": by}]}


# ---------------- monthly pack: six independent nodes, then assemble ----------------
def m_start(state: dict) -> dict:
    return {"trace": [{"node": "monthly_start", "ms": 0}], "as_of": planning.data_end().date().isoformat(), "for_month": monthly.next_month()}


@lru_cache(maxsize=1)
def _plan3():
    return planning.plan(3, "last_2_quarters", "keep", 0)["rows"]


def m_dispatch(state: dict) -> dict:
    return {"dispatch": monthly.dispatch_list(_plan3())}


def m_hold(state: dict) -> dict:
    return {"hold": monthly.hold_list(_plan3())}


def m_expiry(state: dict) -> dict:
    return {"expiry": monthly.expiry_risk(monthly.fefo_last_month())}


def m_fefo(state: dict) -> dict:
    return {"fefo": monthly.fefo_alerts(monthly.fefo_last_month())}


def m_scheme(state: dict) -> dict:
    return {"scheme": monthly.scheme_exclusions(monthly.scheme_guard())}


def m_claims(state: dict) -> dict:
    return {"claims": monthly.overdue_claims()}


MONTHLY_NODES = {"m_dispatch": m_dispatch, "m_hold": m_hold, "m_expiry": m_expiry, "m_fefo": m_fefo, "m_scheme": m_scheme, "m_claims": m_claims}
SECTIONS = ["dispatch", "hold", "expiry", "scheme", "claims", "fefo"]


def m_assemble(state: dict) -> dict:
    s = {k: state[k] for k in SECTIONS}
    headline = (f"For {state['for_month']}: ship {ind(s['dispatch']['count'])} lines ({_fmt_inr(s['dispatch']['value_inr'])}), {s['dispatch']['from_zero']} of them to C&Fs at zero stock; "
                f"hold {s['hold']['count']}; {s['expiry']['count']} batches at risk; leave {s['scheme']['count']} stockist-SKU pairs out of the scheme; "
                f"clear {s['claims']['count']} overdue claims; {s['fefo']['count']} C&F FEFO alert{'s' if s['fefo']['count'] != 1 else ''}.")
    return {"summary": headline, "verdict": "Pack ready", "trace": state["trace"] + [{"node": n, "ms": 0} for n in list(MONTHLY_NODES) + ["m_assemble"]]}


def run_monthly_without_graph() -> dict:
    s = m_start({})
    for f in MONTHLY_NODES.values():
        s.update(f(s))
    s.update(m_assemble(s)); return s


def run_plan_without_graph(question: str = "", form: dict | None = None, parser=None, explainer=None) -> dict:
    s = {"question": question, "form": form or {}}
    s.update(plan_parse(s, parser)); s.update(plan_validate(s))
    if plan_route(s) == "plan_refuse":
        s.update(plan_refuse(s)); return s
    s.update(plan_run(s)); s.update(plan_explain(s, explainer)); return s
