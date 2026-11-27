"""Revenue & growth scenarios: price rise, season plan and suggestions, new outlet, e-pharmacy, medical representative.
Plain Python; every percentage the user sets is an assumption and is labelled as one on screen."""
from functools import lru_cache

import pandas as pd

from agent import config, data, planning

CITY = {"CF-N01": "Gurugram", "CF-N02": "Lucknow", "CF-E01": "Kolkata", "CF-W01": "Bhiwandi", "CF-S01": "Chennai", "CF-S02": "Hyderabad"}
# Pricing law (checked at source, Nov 2026): scheduled packs may rise only by NPPA's WPI change (DPCO 2013 para 16(2));
# the last one, from 1 Apr 2026, was 0.64956%. Non-scheduled packs: at most 10% of MRP in 12 months (para 20).
WPI_LAST_PCT = 0.64956
NON_SCHED_CAP_PCT = 10.0
WPI_NOTE = "NPPA WPI change applied from 1 Apr 2026 (DPCO 2013 para 16(2)); the Apr 2027 figure is not yet notified"


def _sku():
    return data.tables()["sku"].set_index("sku_code")


@lru_cache(maxsize=4)
def base_plan(horizon: int = 12) -> pd.DataFrame:
    return planning.plan(horizon, "last_2_quarters", "keep", 0)["rows"]


def price_scenario(sched_pct: float, non_sched_pct: float, effective: str, elasticity: float = 0.0, override: dict | None = None, rows: pd.DataFrame | None = None) -> dict:
    """PTS moves with MRP from the effective month (CO-POL-014 §6.1). Volume moves by elasticity × % price change."""
    rows = base_plan(12) if rows is None else rows; sku = _sku(); override = override or {}
    sched = sku.nlem_scheduled.str.strip().str.upper().eq("Y")
    pct = {s: float(override[s]) if s in override and override[s] is not None else (sched_pct if sched[s] else non_sched_pct) for s in sku.index}
    df = rows[["month", "sku", "forecast"]].copy(); df["pts"] = df.sku.map(sku.pts_inr)
    df["p"] = [pct[s] if m >= effective else 0.0 for s, m in zip(df.sku, df.month)]
    df["base"] = df.forecast * df.pts; df["scen"] = df.forecast * (1 + elasticity * df.p / 100) * df.pts * (1 + df.p / 100)
    months = [{"month": m, "base": float(g.base.sum()), "scen": float(g.scen.sum())} for m, g in df.groupby("month")]
    skus = []
    for s, g in df.groupby("sku"):
        p = pct[s]; breach = p > WPI_LAST_PCT + 1e-9 if sched[s] else p > NON_SCHED_CAP_PCT + 1e-9
        skus.append({"sku": s, "product": sku.product_description[s], "ta": sku.therapy_area[s], "sched": bool(sched[s]), "pct": p, "pts": float(sku.pts_inr[s]),
                     "newPts": float(sku.pts_inr[s] * (1 + p / 100)), "base": float(g.base.sum()), "scen": float(g.scen.sum()), "uplift": float(g.scen.sum() - g.base.sum()), "breach": bool(breach)})
    base, scen = sum(k["base"] for k in skus), sum(k["scen"] for k in skus)
    return {"months": months, "skus": sorted(skus, key=lambda k: -k["base"]), "base": base, "scen": scen, "breaches": [k for k in skus if k["breach"]],
            "effective": effective, "wpi_last_pct": WPI_LAST_PCT, "wpi_note": WPI_NOTE}


@lru_cache(maxsize=1)
def seasonality() -> list:
    ol = planning.order_lines(); sku = _sku(); a, b = planning.last12()
    w = ol.assign(ta=ol.sku_code.map(sku.therapy_area), v=ol.ordered * ol.pts, fy=ol.qidx // 4 - (ol.qidx % 4 == 0).astype(int), q=(ol.qidx - 1) % 4 + 1)
    out = []
    for ta, g in w.groupby("ta"):
        t = g.pivot_table(index="fy", columns="q", values="v", aggfunc="sum").dropna()
        t = t[(t > 0).all(axis=1)] if len(t) else t
        idx = (t.div(t.mean(axis=1), axis=0)).mean().reindex([1, 2, 3, 4]).fillna(1.0).tolist() if len(t) else [1.0] * 4
        lost = g[(g.date >= a) & (g.date <= b) & (g.inv == 0)].groupby("q").v.sum().reindex([1, 2, 3, 4]).fillna(0).tolist()
        out.append({"ta": ta, "index": [float(x) for x in idx], "peakQ": int(max(range(4), key=lambda i: idx[i]) + 1), "lost": [float(x) for x in lost], "years": int(len(t))})
    return out


@lru_cache(maxsize=1)
def new_outlet_analog() -> dict:
    t = data.tables(); st = t["st"]; ol = planning.order_lines(); start = planning.data_end() - pd.DateOffset(years=10)
    fresh = st[st.appointed_on.astype(str).str.strip() != ""]
    curves = []
    for r in fresh.itertuples():
        g = ol[ol.stk == r.stockist_code]
        if g.empty:
            continue
        m0 = g.month.min(); v = g.assign(i=(g.month - m0).apply(lambda x: x.n), val=g.ordered * g.pts).groupby("i").val.sum()
        curves.append({"code": r.stockist_code, "name": r.stockist_name, "city": r.city, "start": str(m0), "v": [float(v.get(i, 0)) for i in range(int(v.index.max()) + 1)]})
    n = max([len(c["v"]) for c in curves] or [0])
    avg = [sum(c["v"][i] for c in curves if len(c["v"]) > i) / max(1, sum(1 for c in curves if len(c["v"]) > i)) for i in range(n)]
    tail = avg[5:]; run = sum(tail) / len(tail) if tail else (avg[-1] if avg else 1)
    ramp = [min(1.5, avg[i] / run) if i < len(avg) else 1.0 for i in range(12)]
    return {"curves": curves, "avg": avg, "run": run, "ramp": ramp, "n": len(curves)}


def stockist_monthly(cnf: str) -> float:
    ps = data.tables()["ps"]; a, b = planning.last12()
    w = ps[(ps.cnf_code == cnf) & (ps.invoice_date >= a) & (ps.invoice_date <= b)]
    v = (w.invoiced_qty * w.pts_inr).groupby(w.stockist_code).sum() / 12
    return float(v.median()) if len(v) else 0.0


def _months(start: str, n: int):
    return [str(pd.Period(start, "M") + i) for i in range(n)]


def _snapshot(cnf: str) -> pd.Series:
    sn = data.tables()["sn"]; d0 = sn.snapshot_date.max()
    return sn[(sn.snapshot_date == d0) & (sn.cnf_code == cnf)].groupby("sku_code").qty_on_hand_packs.sum()


def _summarise(rows: list, extra: dict) -> dict:
    sku = _sku(); df = pd.DataFrame(rows) if rows else pd.DataFrame(columns=["month", "sku", "cnf", "packs"])
    df["value"] = df.packs * df.sku.map(sku.pts_inr)
    rates = planning.claim_rates(); total = float(df.value.sum())
    skus = [{"sku": s, "product": sku.product_description.get(s, ""), "ta": sku.therapy_area.get(s, ""), "packs": float(g.packs.sum()), "value": float(g.value.sum())} for s, g in df.groupby("sku")]
    return {"rows": df[["month", "sku", "cnf", "packs"]].to_dict("records"), "months": [{"month": m, "value": float(g.value.sum())} for m, g in df.groupby("month")],
            "skus": sorted(skus, key=lambda k: -k["value"]), "byCnf": [{"cnf": c, "value": float(g.value.sum())} for c, g in df.groupby("cnf")],
            "total": total, "expiry": max(0.0, total) * rates["base"], "baseRate": rates["base"], **extra}


def _cnf_mix(cnf: str) -> pd.Series:
    ps = data.tables()["ps"]; a, b = planning.last12(); w = ps[(ps.cnf_code == cnf) & (ps.invoice_date >= a) & (ps.invoice_date <= b)]
    v = (w.invoiced_qty * w.pts_inr).groupby(w.sku_code).sum(); return v / v.sum()


def new_outlet(cnf: str, start: str, monthly: float, months: int = 12) -> dict:
    an = new_outlet_analog(); mix = _cnf_mix(cnf); pts = _sku().pts_inr; rows = []
    for i, m in enumerate(_months(start, months)):
        val = monthly * (an["ramp"][i] if i < len(an["ramp"]) else 1)
        rows += [{"month": m, "sku": s, "cnf": cnf, "packs": float(val * sh / pts[s])} for s, sh in mix.items()]
    S = _summarise(rows, {"analog_n": an["n"], "ramp_month1": an["ramp"][0] if an["ramp"] else 1})
    snap = _snapshot(cnf)
    for k in S["skus"]:
        k["stockNow"] = float(snap.get(k["sku"], 0))
    S["out_of_stock"] = [k["sku"] for k in S["skus"] if k["stockNow"] == 0]
    return S


def _monthly_demand(cnf: str | None = None) -> pd.Series:
    ol = planning.order_lines(); a, b = planning.last12(); w = ol[(ol.date >= a) & (ol.date <= b)]
    if cnf:
        w = w[w.cnf == cnf]
    return w.groupby(["sku_code", "cnf"]).ordered.sum() / 12


def epharmacy(cnf: str, tas: list, share_pct: float, cannibal_pct: float, start: str, ramp_months: int, months: int = 12) -> dict:
    md = _monthly_demand(); nat = md.groupby(level=0).sum(); ta = _sku().therapy_area; rows = []
    for i, m in enumerate(_months(start, months)):
        r = min(1.0, (i + 1) / ramp_months) if ramp_months > 0 else 1.0
        for s, v in nat.items():
            if ta.get(s) not in tas or v <= 0:
                continue
            gross = v * share_pct / 100 * r; rows.append({"month": m, "sku": s, "cnf": cnf, "packs": float(gross)})
            for (sk, c), cv in md[md.index.get_level_values(0) == s].items():
                rows.append({"month": m, "sku": s, "cnf": c, "packs": float(-gross * cannibal_pct / 100 * cv / v)})
    pts = _sku().pts_inr
    gross = sum(r["packs"] * pts[r["sku"]] for r in rows if r["packs"] > 0); moved = -sum(r["packs"] * pts[r["sku"]] for r in rows if r["packs"] < 0)
    snap = _snapshot(cnf); S = _summarise(rows, {"gross": gross, "moved": moved})
    S["out_of_stock"] = [k["sku"] for k in S["skus"] if k["packs"] > 0 and snap.get(k["sku"], 0) == 0]
    return S


def medrep(cnf: str, tas: list, uplift_pct: float, ramp_months: int, cost_per_month: float, start: str, months: int = 12) -> dict:
    md = _monthly_demand(cnf); ta = _sku().therapy_area; pts = _sku().pts_inr; rows = []
    for i, m in enumerate(_months(start, months)):
        r = min(1.0, (i + 1) / ramp_months) if ramp_months > 0 else 1.0
        rows += [{"month": m, "sku": s, "cnf": c, "packs": float(v * uplift_pct / 100 * r)} for (s, c), v in md.items() if ta.get(s) in tas]
    base = float(sum(v * pts[s] for (s, c), v in md.items() if ta.get(s) in tas)); cost = cost_per_month * months
    S = _summarise(rows, {"cost": cost, "baseMonthly": base, "breakevenPct": cost_per_month / base * 100 if base else None})
    S["ratio"] = S["total"] / cost if cost else None
    ol = planning.order_lines(); a, b = planning.last12(); w = ol[(ol.cnf == cnf) & (ol.date >= a) & (ol.date <= b)]
    S["lost_share"] = float((w.ordered * w.pts)[w.inv == 0].sum() / max(1, (w.ordered * w.pts).sum()))
    return S


def revenue_suggestions() -> list:
    out = []; seas = seasonality(); rates = planning.claim_rates(); end = planning.data_end().to_period("M"); fnow = planning.qidx_of_month(end); qnow = (fnow - 1) % 4 + 1
    qname = {1: "Apr–Jun", 2: "Jul–Sep", 3: "Oct–Dec", 4: "Jan–Mar"}
    for s in seas:
        pk = s["index"][s["peakQ"] - 1]
        if pk < 1.04:
            continue
        ahead = s["peakQ"] - qnow
        if ahead <= 0:
            ahead += 4
        q = fnow + ahead; fy, qq = (q - 1) // 4, (q - 1) % 4 + 1
        first = pd.Period(f"{fy - 1 if qq <= 3 else fy}-{[4, 7, 10, 1][qq - 1]:02d}", "M"); when_m = first - 1
        out.append({"kind": "Season", "title": f"Build {s['ta'].lower()} stock before {qname[s['peakQ']]} {first.year}", "value": s["lost"][s["peakQ"] - 1] * 0.6,
                    "detail": f"Demand runs {(pk - 1) * 100:.0f}% above an average quarter in {qname[s['peakQ']]} ({s['years']} full years of data). In the last 12 months ₹{s['lost'][s['peakQ'] - 1] / 1e5:.1f} L of {s['ta'].lower()} orders went unsupplied in that quarter; value shown assumes 60% is won back.",
                    "when": f"Now: the season starts {first}" if when_m <= end else f"Raise C&F allocation from {when_m}", "owner": "Demand Planning", "basis": "orders not supplied in the peak quarter × 60%"})
    t = data.tables(); ps, ec = t["ps"], t["ec"]; a, b = planning.last12(); sku = _sku(); schemed = set(config.TIER_A + config.TIER_B)
    seasonal = [s["ta"] for s in seas if s["index"][s["peakQ"] - 1] >= 1.04]
    c = ec[ec.claim_type.isin(["Near expiry", "Expired"]) & (ec.claim_date >= a) & (ec.claim_date <= b) & ec.sku_code.isin(schemed)]
    p = ps[(ps.invoice_date >= a) & (ps.invoice_date <= b) & ps.sku_code.isin(schemed)]
    cta = c.claim_value_inr.groupby(c.sku_code.map(sku.therapy_area)).sum(); sta = (p.invoiced_qty * p.pts_inr).groupby(p.sku_code.map(sku.therapy_area)).sum()
    sw = sum(max(0.0, cta.get(ta, 0) - rates["base"] * sta.get(ta, 0)) for ta in seasonal)
    if sw > 0:
        out.append({"kind": "Scheme", "title": "Swap quarter-end schemes for season-launch schemes on seasonal SKUs", "value": sw * 0.5,
                    "detail": f"Seasonal therapy areas ({', '.join(seasonal).lower()}) returned ₹{sw / 1e5:.1f} L more expiry than the never-schemed rate in the last 12 months. CO-POL-014 §4.2 allows season-launch (SL) schemes before the monsoon and winter; none has been issued since Nov 2024. Value assumes half the excess is avoided.",
                    "when": "Next scheme circular", "owner": "National Sales Manager", "basis": "excess expiry on schemed SKUs in seasonal areas × 50%"})
    ol = planning.order_lines(); w = ol[(ol.date >= a) & (ol.date <= b)]; v = w.ordered * w.pts; lost = v.where(w.inv == 0, 0); north = w.cnf.isin(["CF-N01", "CF-N02"])
    nex = max(0.0, float(lost[north].sum() - lost[~north].sum() / max(1, v[~north].sum()) * v[north].sum()))
    if nex > 0:
        out.append({"kind": "Supply", "title": "Supply the North on refreshed allocation shares", "value": nex * 0.6,
                    "detail": f"Lucknow and Gurugram lost ₹{nex / 1e7:.2f} cr of orders above the network stock-out rate in the last 12 months while Kolkata held surplus. Value assumes 60% is recovered once shares follow demand (Planner).",
                    "when": "Next monthly allocation", "owner": "Demand Planning · Head of Supply Chain", "basis": "excess North stock-outs × 60%"})
    an = new_outlet_analog()
    if an["n"]:
        out.append({"kind": "New outlets", "title": f"Appoint stockists where demand is unserved: {an['n']} new UP stockists reached ₹{an['run'] / 1e5:.1f} L a month", "value": an["run"] * 12,
                    "detail": f"Stockists appointed from {min(c['start'] for c in an['curves'])} ramped to about ₹{an['run'] / 1e5:.1f} L a month each. Each further appointment in an under-served district is worth roughly that a year, if the C&F can supply it.",
                    "when": "Quarterly territory review", "owner": "National Sales Manager", "basis": "average run-rate of recently appointed stockists × 12 months, per stockist"})
    return sorted(out, key=lambda x: -x["value"])
