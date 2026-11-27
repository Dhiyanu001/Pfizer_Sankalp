"""Nodes for the claim, forward and scenario branches. Plain functions over a dict state; graph.py wires them."""
import json
import time

import pandas as pd

from agent import claim_rules as cr, data, forward as fw, monthly, planning, scenarios as sc


def _tr(state, node, **kw):
    return [{"node": node, "ms": 0, **kw}]


# ======================= claim branch: submit a claim, instant verdict =======================
def c_validate(state: dict) -> dict:
    c, problems = cr.normalise_input(state.get("claim") or {})
    return {"claim_norm": c, "problems": problems, "rules_used": cr.merge_rules(state.get("rules")), "trace": _tr(state, "c_validate")}


def c_route(state: dict) -> str:
    return "c_refuse" if state.get("problems") else "c_rules"


def c_refuse(state: dict) -> dict:
    return {"verdict": "Needs a person", "summary": " ".join(state["problems"]), "checks": [], "trace": _tr(state, "c_refuse")}


def c_rules(state: dict) -> dict:
    t0 = time.time(); r = cr.check_new([state["claim_norm"]], state["rules_used"])[0]
    return {"result": r, "verdict": r["verdict"], "checks": r["checks"], "trace": _tr(state, "c_rules", ms=int((time.time() - t0) * 1000))}


TEXT = {"Reject": "Do not credit: at least one policy rule with a number failed. Reply to the stockist with the reason.",
        "Needs a person": "Do not credit yet: information is missing or a control asks for a person to look.",
        "Pass": "Qualifies under the claims policy. Finance raises the credit note; a person approves it."}


def c_decide(state: dict) -> dict:
    r = state["result"]; bad = [x for x in r["checks"] if x["status"] in ("reject", "person")]
    reply = " ".join(f"{x['detail']} ({x['clause']})" for x in bad) or "All checks passed."
    return {"summary": TEXT[r["verdict"]], "draft_reply": reply, "trace": _tr(state, "c_decide")}


# ======================= forward branch: outlook first, then five parallel nodes =======================
def f_outlook(state: dict) -> dict:
    O = fw.expiry_outlook(); return {"outlook": O, "series": fw.outlook_series(O), "trace": _tr(state, "f_outlook")}


def f_radar(state: dict) -> dict:
    return {"radar": fw.risk_radar(state["outlook"]), "trace": _tr(state, "f_radar")}


def f_centres(state: dict) -> dict:
    reg = cr.check_register_cached(json.dumps(state.get("rules") or {}, sort_keys=True))
    return {"centres": fw.centre_breakdown(state["outlook"], reg), "trace": _tr(state, "f_centres")}


def f_revenue(state: dict) -> dict:
    rows = sc.base_plan(12); months = sorted(rows.month.unique())
    rev = [{"month": m, "value": float((g.forecast * g.pts).sum())} for m, g in rows.groupby("month")]
    ps = planning.data_end(); t = data.tables()["ps"]
    hist = []
    for i in range(11, -1, -1):
        m = ps.to_period("M") - i; w = t[t.invoice_date.dt.to_period("M") == m]; hist.append({"month": str(m), "value": float((w.invoiced_qty * w.pts_inr).sum())})
    eff = f"{ps.year + 1 if ps.month >= 4 else ps.year}-04"
    price = sc.price_scenario(sc.WPI_LAST_PCT, 5, eff, 0, None, rows)
    return {"revenue": {"forecast": rev, "history": hist, "price_default": {"months": price["months"], "base": price["base"], "scen": price["scen"], "effective": eff}}, "trace": _tr(state, "f_revenue")}


def f_suggest(state: dict) -> dict:
    return {"suggestions": sc.revenue_suggestions(), "seasons": sc.seasonality(), "trace": _tr(state, "f_suggest")}


def f_health(state: dict) -> dict:
    reg = cr.check_register_cached(json.dumps(state.get("rules") or {}, sort_keys=True))
    ol = planning.order_lines(); end = planning.data_end().to_period("M")
    lost = [{"month": str(end - i), "value": float((ol.ordered * ol.pts)[(ol.month == end - i) & (ol.inv == 0)].sum())} for i in range(11, -1, -1)]
    return {"health": {"stock": fw.stock_health(), "fefo": fw.fefo_monthly()[-21 * 6:], "quarterly": fw.quarterly(), "problems": fw.problems(reg), "lost": lost,
                       "backtest": planning.backtest()}, "trace": _tr(state, "f_health")}


FORWARD_PARALLEL = {"f_radar": f_radar, "f_centres": f_centres, "f_revenue": f_revenue, "f_suggest": f_suggest, "f_health": f_health}


def f_assemble(state: dict) -> dict:
    s = state["series"]; rsl3 = sum(x["rsl"] for x in s[:3]); wo = sum(x["block"] for x in s); rev3 = sum(x["value"] for x in state["revenue"]["forecast"][:3])
    lost3 = sum(x["value"] for x in state["health"]["lost"][-3:]); worst = max(state["radar"], key=lambda r: r["total"])["cnf"] if state["radar"] else ""
    head = {"revenue_3m": rev3, "revenue_12m": sum(x["value"] for x in state["revenue"]["forecast"]), "rsl_90d": rsl3, "writeoff_12m": wo, "lost_3m": lost3,
            "lost_12m": sum(x["value"] for x in state["health"]["lost"]), "worst_cnf": worst, "data_end": planning.data_end().date().isoformat()}
    return {"headline": head, "verdict": "Outlook ready", "trace": _tr(state, "f_assemble")}


# ======================= scenario branch =======================
def s_route(state: dict) -> str:
    return {"price": "s_price", "outlet": "s_outlet", "epharmacy": "s_epharmacy", "medrep": "s_medrep"}.get((state.get("scenario") or {}).get("kind"), "s_refuse")


def _num(v, lo, hi, default):
    try:
        return min(max(float(v), lo), hi)
    except (TypeError, ValueError):
        return default


def _month(v, default):
    try:
        return str(pd.Period(str(v), "M"))
    except Exception:
        return default


def _start_default():
    return str(planning.data_end().to_period("M") + 2)


def s_price(state: dict) -> dict:
    p = state["scenario"]; end = planning.data_end()
    eff = _month(p.get("effective"), f"{end.year + 1 if end.month >= 4 else end.year}-04")
    ov = {k: _num(v, 0, 100, None) for k, v in (p.get("override") or {}).items() if v not in (None, "")}
    r = sc.price_scenario(_num(p.get("sched_pct"), 0, 100, sc.WPI_LAST_PCT), _num(p.get("non_sched_pct"), 0, 100, 5), eff, _num(p.get("elasticity"), -2, 0, 0), ov)
    return {"result": r, "trace": _tr(state, "s_price")}


def s_outlet(state: dict) -> dict:
    p = state["scenario"]; cnf = p.get("cnf") if p.get("cnf") in fw.CITY else "CF-N02"
    share = {"stockist": 1.0, "hospital": 0.3, "store": 0.1}.get(p.get("type"), 1.0); med = sc.stockist_monthly(cnf)
    monthly_v = _num(p.get("monthly"), 0, 1e9, round(med * share / 1000) * 1000) if p.get("monthly") not in (None, "") else round(med * share / 1000) * 1000
    r = sc.new_outlet(cnf, _month(p.get("start"), _start_default()), monthly_v)
    r.update({"median_stockist": med, "type_share": share, "monthly": monthly_v, "cnf": cnf})
    return {"result": r, "trace": _tr(state, "s_outlet")}


def s_epharmacy(state: dict) -> dict:
    p = state["scenario"]; cnf = p.get("cnf") if p.get("cnf") in fw.CITY else "CF-W01"
    r = sc.epharmacy(cnf, p.get("tas") or [], _num(p.get("share_pct"), 0, 50, 3), _num(p.get("cannibal_pct"), 0, 100, 40), _month(p.get("start"), _start_default()), int(_num(p.get("ramp_months"), 1, 12, 6)))
    r["cnf"] = cnf; return {"result": r, "trace": _tr(state, "s_epharmacy")}


def s_medrep(state: dict) -> dict:
    p = state["scenario"]; cnf = p.get("cnf") if p.get("cnf") in fw.CITY else "CF-N02"
    r = sc.medrep(cnf, p.get("tas") or [], _num(p.get("uplift_pct"), 0, 100, 8), int(_num(p.get("ramp_months"), 1, 12, 4)), _num(p.get("cost_per_month"), 0, 1e8, 60000), _month(p.get("start"), _start_default()))
    r["cnf"] = cnf; return {"result": r, "trace": _tr(state, "s_medrep")}


def s_refuse(state: dict) -> dict:
    return {"verdict": "Needs a person", "summary": "Unknown scenario type.", "trace": _tr(state, "s_refuse")}


def _inr(v):
    return f"₹{v / 1e7:.2f} cr" if abs(v) >= 1e7 else f"₹{v / 1e5:.1f} L" if abs(v) >= 1e5 else f"₹{v:,.0f}"


def s_explain(state: dict) -> dict:
    """Plain-language summary built from the computed result only (no model: every sentence is a template over code numbers)."""
    k = state["scenario"]["kind"]; r = state["result"]; city = fw.CITY
    if k == "price":
        txt = f"From {r['effective']}, 12-month revenue moves from {_inr(r['base'])} to {_inr(r['scen'])} ({_inr(r['scen'] - r['base'])})." + (f" {len(r['breaches'])} SKU(s) are above the legal limit." if r["breaches"] else " All SKUs are within the DPCO limits.")
    elif k == "outlet":
        txt = f"The new account served by {city[r['cnf']]} brings {_inr(r['total'])} in 12 months at PTS." + (f" {len(r['out_of_stock'])} of its SKUs are at zero at the C&F today: raise allocation first." if r["out_of_stock"] else "")
    elif k == "epharmacy":
        txt = f"Net new revenue {_inr(r['total'])} in 12 months: {_inr(r['gross'])} billed via {city[r['cnf']]}, {_inr(r['moved'])} moving from other stockists. Extra expiry claims about {_inr(r['expiry'])}."
    else:
        txt = f"Extra revenue {_inr(r['total'])} in 12 months against {_inr(r['cost'])} of cost" + (f"; the uplift needed to cover cost is {r['breakevenPct']:.2f}%." if r.get("breakevenPct") else ".")
    return {"summary": txt, "verdict": "Scenario ready", "trace": _tr(state, "s_explain")}
