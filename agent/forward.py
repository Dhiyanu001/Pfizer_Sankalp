"""Forward view and diagnosis: expiry outlook, risk radar, centre breakdown, distributors, C&F health, quarterly KPIs,
problem sizing. Plain Python over data.tables(); same methods and numbers as the dashboard."""
from datetime import date
from functools import lru_cache

import numpy as np
import pandas as pd

from agent import config, data, planning

CITY = {"CF-N01": "Gurugram", "CF-N02": "Lucknow", "CF-E01": "Kolkata", "CF-W01": "Bhiwandi", "CF-S01": "Chennai", "CF-S02": "Hyderabad"}
STOCK_BUCKETS = ["Below 60% shelf life now", "Falls below within 3 months", "Falls below in 3–6 months", "Healthy beyond 6 months"]
CLAIM_TYPES = ["Near expiry", "Expired", "Breakage in transit", "Short supply"]


def _iso(x):
    return None if x is None or pd.isna(x) else pd.Timestamp(x).date().isoformat()


def _m(d: str) -> str:
    return d[:7]


def _add_m(m: str, n: int) -> str:
    return str(pd.Period(m, "M") + n)


@lru_cache(maxsize=1)
def stock_health() -> list:
    t = data.tables(); sn, sku = t["sn"], t["sku"].set_index("sku_code")
    s = sn.join(sku[["pts_inr", "shelf_life_months"]], on="sku_code")
    s["val"] = s.qty_on_hand_packs * s.pts_inr
    s["rsl"] = (s.expiry_date - s.snapshot_date).dt.days / (s.shelf_life_months * 30.44) * 100
    s["low"] = np.where((s.qty_on_hand_packs > 0) & (s.rsl < config.RSL_MIN_PCT), s.val, 0.0)
    g = s.groupby(["snapshot_date", "cnf_code", "sku_code"]).agg(q=("qty_on_hand_packs", "sum"), o=("avg_monthly_outward_packs", "max"), val=("val", "sum"),
                                                                   nb=("batch_no", lambda b: (b != "").sum()), low=("low", "sum")).reset_index()
    g["cover"] = g.q / g.o.replace(0, np.nan); g["excess"] = (g.q - config.CFA_TOPUP_MONTHS * g.o).clip(lower=0) * g.sku_code.map(sku.pts_inr)
    out = g.groupby(["snapshot_date", "cnf_code"]).agg(cover=("cover", "median"), zero=("q", lambda x: int((x == 0).sum())), value=("val", "sum"),
                                                       excess=("excess", "sum"), batchesPerSku=("nb", "mean"), rslLow=("low", "sum")).reset_index()
    return [{"date": _iso(r.snapshot_date), "cnf": r.cnf_code, "cover": None if pd.isna(r.cover) else float(r.cover), "zero": int(r.zero), "value": float(r.value),
             "excess": float(r.excess), "batchesPerSku": float(r.batchesPerSku), "rslLow": float(r.rslLow)} for r in out.sort_values("snapshot_date").itertuples()]


@lru_cache(maxsize=1)
def fefo_monthly() -> list:
    t = data.tables(); ps = t["ps"][t["ps"].batch_no != ""].merge(t["bm"][["batch_no", "expiry_date"]], on="batch_no")
    ps["month"] = ps.invoice_date.dt.to_period("M").astype(str); parts = []
    for _, g in ps.groupby(["cnf_code", "sku_code"]):
        last = g.groupby("batch_no").agg(exp=("expiry_date", "first"), last=("invoice_date", "max"))
        e, l = last.exp.values, last["last"].values
        skip = ((e[None, :] < g.expiry_date.values[:, None]) & (l[None, :] > g.invoice_date.values[:, None])).any(1)
        parts.append(pd.DataFrame({"month": g.month.values, "cnf": g.cnf_code.values, "q": g.invoiced_qty.values, "s": g.invoiced_qty.values * skip}))
    a = pd.concat(parts).groupby(["month", "cnf"]).agg(q=("q", "sum"), s=("s", "sum")).reset_index()
    return [{"month": r.month, "cnf": r.cnf, "pct": float(r.s / r.q * 100) if r.q else 0.0} for r in a.sort_values("month").itertuples()]


def fefo_last() -> dict:
    lm = str(planning.data_end().to_period("M"))
    return {f["cnf"]: f["pct"] for f in fefo_monthly() if f["month"] == lm}


@lru_cache(maxsize=1)
def expiry_outlook(horizon: int = 12) -> dict:
    """Each batch at each stock point in the latest snapshot, consumed at that point's outward rate (newest-first where the
    point skipped FEFO on >40% of packs last month): month it falls below 60% shelf life (§7.1) and month it is blocked (§7.2)."""
    t = data.tables(); sn, sku = t["sn"], t["sku"].set_index("sku_code"); d0 = sn.snapshot_date.max(); m0 = str(d0.to_period("M"))
    months = [_add_m(m0, i + 1) for i in range(horizon)]; fl = fefo_last(); events = []; points = set()
    cur = sn[(sn.snapshot_date == d0) & (sn.qty_on_hand_packs > 0) & (sn.batch_no != "") & sn.expiry_date.notna()]
    for (c, s), g in cur.groupby(["cnf_code", "sku_code"]):
        if s not in sku.index:
            continue
        points.add(c); k = sku.loc[s]; rate = max(1.0, float(g.avg_monthly_outward_packs.max())); newest = fl.get(c, 0) > config.FEFO_ALERT_PCT; before = 0.0
        for b in g.sort_values("expiry_date", ascending=not newest).itertuples():
            def left(dt):
                tm = max(0.0, (dt - d0).days / 30.44); return max(0.0, min(b.qty_on_hand_packs, b.qty_on_hand_packs - (rate * tm - before)))
            rsl_d = b.expiry_date - pd.Timedelta(days=round(config.RSL_MIN_PCT / 100 * k.shelf_life_months * 30.44)); blk_d = b.expiry_date - pd.Timedelta(days=config.BLOCK_DAYS)
            qr = b.qty_on_hand_packs if rsl_d <= d0 else left(rsl_d); qb = left(blk_d)
            events.append({"cnf": c, "sku": s, "product": k.product_description, "ta": k.therapy_area, "batch": b.batch_no, "exp": _iso(b.expiry_date), "qty": float(b.qty_on_hand_packs),
                           "rate": rate, "picking": "Newest first" if newest else "FEFO", "rslNow": float((b.expiry_date - d0).days / (k.shelf_life_months * 30.44) * 100),
                           "rslMonth": m0 if rsl_d <= d0 else str(rsl_d.to_period("M")), "rslQty": float(qr), "rslValue": float(qr * k.pts_inr),
                           "blockMonth": str(blk_d.to_period("M")), "blockQty": float(qb), "blockValue": float(qb * k.pts_inr), "value": float(b.qty_on_hand_packs * k.pts_inr), "src": b.source})
            before += b.qty_on_hand_packs
    return {"events": events, "months": months, "m0": m0, "points": sorted(points), "snapshot": _iso(d0)}


def outlook_series(O: dict, cnf: str | None = None) -> list:
    ev = [e for e in O["events"] if not cnf or e["cnf"] == cnf]
    return [{"month": m, "rsl": sum(e["rslValue"] for e in ev if e["rslMonth"] == m and e["rslQty"] > 0),
             "block": sum(e["blockValue"] for e in ev if e["blockMonth"] == m and e["blockQty"] > 0)} for m in O["months"]]


def risk_radar(O: dict) -> list:
    last = {}
    for s in stock_health():
        last[s["cnf"]] = s
    fl = fefo_last(); six = O["months"][5]; nsku = len(data.tables()["sku"]); out = []
    for c in O["points"]:
        s = last.get(c, {}); ev = [e for e in O["events"] if e["cnf"] == c]; val = sum(e["value"] for e in ev) or 1
        soon = sum(e["rslValue"] for e in ev if e["rslMonth"] <= six and e["rslQty"] > 0); wo = sum(e["blockValue"] for e in ev)
        raw = {"overstock": s.get("cover") or 0, "shortDated": soon / val * 100, "fefo": fl.get(c, 0), "writeOff": wo / val * 100, "stockOut": s.get("zero", 0) / nsku * 100, "ageing": s.get("batchesPerSku", 0)}
        score = {"overstock": min(100, max(0, (raw["overstock"] - 2) / 4 * 100)), "shortDated": min(100, raw["shortDated"] * 4), "fefo": min(100, raw["fefo"]),
                 "writeOff": min(100, raw["writeOff"] * 20), "stockOut": min(100, raw["stockOut"] * 2), "ageing": min(100, max(0, (raw["ageing"] - 1) / 4 * 100))}
        out.append({"cnf": c, "raw": raw, "score": score, "stock": val, "total": sum(score.values()) / 6})
    return out


def last12():
    a, b = planning.last12(); return a, b


def centre_breakdown(O: dict, reg: list) -> list:
    a, b = last12(); fa, fb = a.date().isoformat(), b.date().isoformat(); m3, m6 = _add_m(O["m0"], 3), _add_m(O["m0"], 6)
    ol = planning.order_lines(); pts = sorted(set(O["points"]) | set(ol.cnf.unique()))
    out = {c: {"cnf": c, "stock": [0.0] * 4, "claims": {t: 0.0 for t in CLAIM_TYPES}, "claimN": 0, "claimReject": 0.0, "demand": {}, "supplied": 0.0, "lost": 0.0, "ordered": 0.0} for c in pts}
    for e in O["events"]:
        o = out.get(e["cnf"])
        if o:
            i = 0 if e["rslMonth"] <= O["m0"] else 1 if e["rslMonth"] <= m3 else 2 if e["rslMonth"] <= m6 else 3; o["stock"][i] += e["value"]
    for c in reg:
        if c["date"] < fa or c["date"] > fb or c.get("value") is None:
            continue
        o = out.get(c["cnf"])
        if o:
            o["claims"][c["type"]] = o["claims"].get(c["type"], 0) + c["value"]; o["claimN"] += 1
            if c["verdict"] == "Reject":
                o["claimReject"] += c["value"]
    sku = data.tables()["sku"].set_index("sku_code").therapy_area
    w = ol[(ol.date >= a) & (ol.date <= b)].copy(); w["v"] = w.ordered * w.pts; w["ta"] = w.sku_code.map(sku)
    for (c, ta), v in w.groupby(["cnf", "ta"]).v.sum().items():
        out[c]["demand"][ta] = float(v)
    for c, g in w.groupby("cnf"):
        out[c]["ordered"] = float(g.v.sum()); out[c]["supplied"] = float((g.inv * g.pts).sum()); out[c]["lost"] = float(g.v[g.inv == 0].sum())
    return [{**o, "stockTotal": sum(o["stock"]), "claimTotal": sum(o["claims"].values())} for o in out.values()]


def distributors(cnf: str, reg: list, guard: pd.DataFrame) -> list:
    t = data.tables(); a, b = last12(); fa, fb = a.date().isoformat(), b.date().isoformat()
    st = t["st"][t["st"].cnf_code == cnf]; rows = {}
    for r in st.itertuples():
        rows[r.stockist_code] = {"code": r.stockist_code, "name": r.stockist_name, "city": r.city, "state": r.state, "cnf": r.cnf_code, "appointed": r.appointed_on or None, "src": r.source,
                                 "purchases": 0.0, "ordered": 0.0, "supplied": 0.0, "lost": 0.0, "lastOrder": None, "claims": 0.0, "claimN": 0, "reject": 0, "person": 0, "dno": 0, "check": 0}
    ps = t["ps"][t["ps"].stockist_code.isin(rows)]
    for k, g in ps.groupby("stockist_code"):
        rows[k]["lastOrder"] = _iso(g.invoice_date.max()); w = g[(g.invoice_date >= a) & (g.invoice_date <= b)]; rows[k]["purchases"] = float((w.invoiced_qty * w.pts_inr).sum())
    ol = planning.order_lines(); ol = ol[ol.stk.isin(rows) & (ol.date >= a) & (ol.date <= b)]
    for k, g in ol.groupby("stk"):
        rows[k]["ordered"] = float((g.ordered * g.pts).sum()); rows[k]["supplied"] = float((g.inv * g.pts).sum()); rows[k]["lost"] = float((g.ordered * g.pts)[g.inv == 0].sum())
    for c in reg:
        o = rows.get(c["stk"])
        if o and fa <= c["date"] <= fb:
            o["claims"] += c.get("value") or 0; o["claimN"] += 1
            if c["verdict"] == "Reject":
                o["reject"] += 1
            elif c["verdict"] == "Needs a person":
                o["person"] += 1
    for g in guard[guard.stockist_code.isin(rows)].itertuples():
        if g.decision == "Do not offer":
            rows[g.stockist_code]["dno"] += 1
        elif g.decision == "Offer with RSM check":
            rows[g.stockist_code]["check"] += 1
    tot = sum(o["purchases"] for o in rows.values()) or 1
    out = [{**o, "share": o["purchases"] / tot * 100, "fill": o["supplied"] / o["ordered"] * 100 if o["ordered"] else None,
            "claimRate": o["claims"] / o["purchases"] * 100 if o["purchases"] else None} for o in rows.values()]
    return sorted(out, key=lambda o: -o["purchases"])


@lru_cache(maxsize=1)
def quarterly() -> list:
    t = data.tables(); ps, ec = t["ps"], t["ec"]; ol = planning.order_lines()
    q = ps.assign(qi=planning._fq(ps.invoice_date), m=ps.invoice_date.dt.to_period("M"), primary=ps.invoiced_qty * ps.pts_inr, foc=ps.free_qty * ps.pts_inr).groupby("qi").agg(primary=("primary", "sum"), foc=("foc", "sum"), months=("m", "nunique"))
    c = ec[ec.claim_type.isin(["Near expiry", "Expired"])]; q["claims"] = c.claim_value_inr.groupby(planning._fq(c.claim_date)).sum()
    f = ol.groupby("qidx").agg(o=("ordered", "sum"), i=("inv", "sum")); q = q.join(f).fillna(0)
    return [{"quarter": planning.q_label(int(i)), "months": int(r.months), "primary": float(r.primary), "foc_pct": float(r.foc / r.primary * 100), "claims_pct": float(r.claims / r.primary * 100),
             "fill_pct": float(r.i / r.o * 100), "over_cap": float(max(0, r.foc - 0.03 * r.primary))} for i, r in q.iterrows()]


def problems(reg: list) -> list:
    a, b = last12(); fa, fb = a.date().isoformat(), b.date().isoformat(); rates = planning.claim_rates()
    S, C = rates["sales"], rates["claims"]
    scheme_excess = (C.get("A", 0) - rates["base"] * S.get("A", 0)) + (C.get("B", 0) - rates["base"] * S.get("B", 0))
    foc_over = sum(x["over_cap"] for x in [q for q in quarterly() if q["months"] == 3][-4:])
    ol = planning.order_lines(); w = ol[(ol.date >= a) & (ol.date <= b)]; v = w.ordered * w.pts; out = v.where(w.inv == 0, 0)
    north = w.cnf.isin(["CF-N01", "CF-N02"]); north_ex = max(0.0, float(out[north].sum() - out[~north].sum() / max(1, v[~north].sum()) * v[north].sum()))
    kol = [s for s in stock_health() if s["cnf"] == "CF-E01"]; k_now = kol[-1]
    k6d = (pd.Timestamp(k_now["date"]).to_period("M") - 6).to_timestamp(how="end").date().isoformat(); k6 = next((s for s in kol if s["date"] == k6d), kol[0])
    months = max(1.0, (pd.Timestamp(k_now["date"]) - pd.Timestamp(k6["date"])).days / 30.44); kol_growth = max(0.0, (k_now["rslLow"] - k6["rslLow"]) / months * 12)
    leak = sum(c.get("value") or 0 for c in reg if fa <= c["date"] <= fb and c["status"] != "Rejected" and any(x["status"] == "reject" and x["rule"] in ("duplicate", "window", "qty") for x in c["checks"]))
    P = [{"rank": 1, "title": "Quarter-end schemes load the trade; the stock comes back as expiry", "annual": scheme_excess + foc_over, "pct": 50, "owner": "NSM · CFO approves cap exceptions",
          "evidence": f"Schemed SKUs return {rates['A'] * 100:.1f}% (Tier A) and {rates['B'] * 100:.1f}% (Tier B) of sales as expiry vs {rates['base'] * 100:.2f}% for never-schemed SKUs; free goods above the 3% cap ₹{foc_over / 1e5:.1f} L.", "fix": "Scheme guard (Monthly actions, Planner)"},
         {"rank": 2, "title": "Allocation shares frozen: the North runs out while Kolkata overstocks", "annual": north_ex, "pct": 60, "owner": "Demand Planning · Head of Supply Chain",
          "evidence": f"North stock-out sales above the network rate; Kolkata holds ₹{k_now['excess'] / 1e7:.2f} cr above the 2-month norm on {k_now['date']}.", "fix": "Planner: refreshed shares and dispatch plan"},
         {"rank": 3, "title": "Kolkata picks newest-first since its WMS change; old stock ages", "annual": kol_growth, "pct": 50, "owner": "Head of Supply Chain · RDM East",
          "evidence": f"Stock below 60% shelf life at Kolkata ₹{k_now['rslLow'] / 1e5:.1f} L on {k_now['date']}, from ₹{k6['rslLow'] / 1e5:.1f} L on {k6['date']}.", "fix": "Expiry radar and FEFO alerts"},
         {"rank": 4, "title": "Claims credited without checking sales history", "annual": leak, "pct": 90, "owner": "Controller, Commercial Finance",
          "evidence": "Duplicate, out-of-window and over-quantity claims not rejected in the register, last 12 months, under the current rule settings.", "fix": "Claim check"}]
    return [{**p, "recoverable": p["annual"] * p["pct"] / 100} for p in P]
