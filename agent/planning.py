"""Forecast, allocation and dispatch plan. Plain Python over data.tables(); no model.

Method (same as the dashboard, so numbers agree):
- Demand = ordered packs per SKU x C&F x fiscal quarter (ordered, not invoiced, because stock-outs cut invoices).
- National forecast per SKU = same quarter in the latest year of data x trend (last 4 quarters / prior 4, capped 0.7-1.3).
- C&F split = each C&F's share of orders over the chosen quarters (or the frozen FY25 shares, for comparison).
- Months = the SKU's own share of each month-in-quarter over the last 4 quarters (shows the quarter-end spike).
- Dispatch = top up to 2 months of allocated (flat) volume, one shipment <= 1.2 months (SC-AGR-CF-003 Sch.2 s2.2),
  starting from the latest stock snapshot. Assumes the CDC can supply.
"""
from functools import lru_cache

import numpy as np
import pandas as pd

from agent import config, data

SHARE_BASIS = {"last_quarter": 1, "last_2_quarters": 2, "last_4_quarters": 4, "fy25": "FY25"}


def _fq(d: pd.Series):
    p = d.dt.to_period("Q-MAR")
    return p.dt.qyear * 4 + p.dt.quarter


def qidx_of_month(m: pd.Period) -> int:
    p = m.asfreq("Q-MAR")
    return p.qyear * 4 + p.quarter


def q_label(idx: int) -> str:
    fy, q = (idx - 1) // 4, idx - ((idx - 1) // 4) * 4
    return f"Q{q} FY{str(fy)[2:]}"


@lru_cache(maxsize=1)
def order_lines() -> pd.DataFrame:
    """One row per sales-order line (a line split across batches repeats; ordered_qty sits on its first row)."""
    ps = data.tables()["ps"]
    ol = ps.groupby(["invoice_no", "sku_code"], sort=False).agg(
        ordered=("ordered_qty", "sum"), inv=("invoiced_qty", "sum"), cnf=("cnf_code", "first"), stk=("stockist_code", "first"),
        date=("invoice_date", "first"), pts=("pts_inr", "first")).reset_index()
    ol["month"] = ol.date.dt.to_period("M")
    ol["qidx"] = _fq(ol.date)
    ol["miq"] = (ol.date.dt.month - 4) % 3
    return ol


def data_end() -> pd.Timestamp:
    return data.tables()["ps"].invoice_date.max()


@lru_cache(maxsize=1)
def full_quarters() -> list:
    end = data_end(); endq = qidx_of_month(end.to_period("M"))
    complete = endq if ((end.month - 4) % 3 == 2 and end == end + pd.offsets.MonthEnd(0)) else endq - 1
    return sorted(q for q in order_lines().qidx.unique() if q <= complete)


@lru_cache(maxsize=1)
def cube() -> pd.DataFrame:
    """ordered packs: index (sku, cnf), columns = quarter index."""
    return order_lines().pivot_table(index=["sku_code", "cnf"], columns="qidx", values="ordered", aggfunc="sum", fill_value=0)


def national() -> pd.DataFrame:
    return cube().groupby(level=0).sum()


def shares(quarters) -> pd.Series:
    c = cube(); v = c[[q for q in quarters if q in c.columns]].sum(axis=1)
    tot = v.groupby(level=0).transform("sum")
    return (v / tot.replace(0, np.nan)).fillna(0)


def fy25_quarters():
    return [q for q in full_quarters() if (q - 1) // 4 == 2025]


TREND_CAP = (0.7, 1.3)


def trend_factor(last4: float, prior4: float) -> float:
    """Year-on-year trend, capped at -30% / +30% so one odd year cannot swing the forecast."""
    if not prior4 or prior4 <= 0:
        return 1.0
    return float(min(max(last4 / prior4, TREND_CAP[0]), TREND_CAP[1]))


def dispatch_step(stock: float, allocated: float, forecast: float) -> tuple:
    """One month at one C&F: top up to 2 months of allocated volume, one shipment <= 1.2 months (Sch.2 s2.2).
    Returns (dispatch, closing stock, shortfall)."""
    ship = min(max(0.0, config.CFA_TOPUP_MONTHS * allocated - stock), config.CFA_MAX_SHIP_MONTHS * allocated)
    avail = stock + ship
    return ship, max(0.0, avail - forecast), max(0.0, forecast - avail)


def nat_forecast(target: int, hist: list) -> pd.Series:
    nat = national(); h4, p4 = hist[-4:], hist[-8:-4]
    if len(p4) == 4:
        trend = pd.Series([trend_factor(a, b) for a, b in zip(nat[h4].sum(axis=1), nat[p4].sum(axis=1))], index=nat.index)
    else:
        trend = pd.Series(1.0, index=nat.index)
    base, years = target - 4, 1
    while base > hist[-1]:
        base -= 4; years += 1
    return nat.get(base, pd.Series(0, index=nat.index)) * trend ** years


@lru_cache(maxsize=1)
def phasing() -> pd.DataFrame:
    ol = order_lines(); last4 = full_quarters()[-4:]
    p = ol[ol.qidx.isin(last4)].pivot_table(index="sku_code", columns="miq", values="ordered", aggfunc="sum", fill_value=0)
    return p.div(p.sum(axis=1).replace(0, np.nan), axis=0).fillna(1 / 3)


def backtest() -> list:
    """Forecast error (WAPE %) for the last two complete quarters, each forecast only from earlier quarters."""
    Q = full_quarters(); c = cube(); nat = national(); s25 = shares(fy25_quarters()); out = []
    for i in (len(Q) - 2, len(Q) - 1):
        if i < 8:
            continue
        tq, hist = Q[i], Q[:i]; f = nat_forecast(tq, hist); act_n = nat[tq]
        sf = shares(hist[-2:]); act = c[tq]; fv = f.reindex(act.index.get_level_values(0)).values
        out.append({"quarter": q_label(tq), "national_wape": float((f - act_n).abs().sum() / act_n.sum() * 100),
                    "fy25_shares_wape": float((fv * s25.reindex(act.index).values - act.values).__abs__().sum() / act.sum() * 100),
                    "refreshed_shares_wape": float((fv * sf.reindex(act.index).values - act.values).__abs__().sum() / act.sum() * 100)})
    return out


def latest_stock() -> tuple:
    sn = data.tables()["sn"]; d0 = sn.snapshot_date.max()
    st = sn[sn.snapshot_date == d0].groupby(["sku_code", "cnf_code"]).qty_on_hand_packs.sum()
    return d0, st


def last12():
    end = data_end(); start = (end.to_period("M") - 11).to_timestamp()
    return start, end


def group_of(sku: str) -> str:
    return "A" if sku in config.TIER_A else "B" if sku in config.TIER_B else "N"


def claim_rates(guard: pd.DataFrame | None = None) -> dict:
    t = data.tables(); ps, ec = t["ps"], t["ec"]; a, b = last12()
    p = ps[(ps.invoice_date >= a) & (ps.invoice_date <= b)]
    S = (p.invoiced_qty * p.pts_inr).groupby(p.sku_code.map(group_of)).sum()
    c = ec[ec.claim_type.isin(["Near expiry", "Expired"]) & (ec.claim_date >= a) & (ec.claim_date <= b)]
    C = c.claim_value_inr.groupby(c.sku_code.map(group_of)).sum()
    flagged = set()
    if guard is not None and len(guard):
        g = guard[guard.decision == "Do not offer"]; flagged = set(g.stockist_code + "|" + g.sku_code)
    cf = c[(c.stockist_code + "|" + c.sku_code).isin(flagged)]
    CF = cf.claim_value_inr.groupby(cf.sku_code.map(group_of)).sum()
    base = C.get("N", 0) / S.get("N", 1)
    r = {"base": base, "from": a.date().isoformat(), "to": b.date().isoformat(), "sales": S.to_dict(), "claims": C.to_dict()}
    for k in ("A", "B"):
        r[k] = C.get(k, 0) / S.get(k, 1)
        r["flag_share_" + k] = CF.get(k, 0) / C.get(k, 1) if C.get(k, 0) else 0
    return r


def plan(horizon: int = 6, share_basis: str = "last_2_quarters", scheme: str = "keep", demand_change_pct: float = 0,
         guard: pd.DataFrame | None = None, extra: list | None = None) -> dict:
    """extra: scenario rows [{month, sku, cnf, packs}] (new outlet, e-pharmacy, medical rep) added to forecast and allocation."""
    Q = full_quarters(); sb = SHARE_BASIS[share_basis]
    sh = shares(fy25_quarters() if sb == "FY25" else Q[-sb:]); s25 = shares(fy25_quarters()); ph = phasing()
    start = data_end().to_period("M") + 1; months = [start + i for i in range(horizon)]
    g = 1 + demand_change_pct / 100; rows = []; cache = {}
    schemed = set(config.TIER_A + config.TIER_B)
    for m in months:
        qi = qidx_of_month(m); miq = (m.month - 4) % 3
        if qi not in cache:
            cache[qi] = nat_forecast(qi, Q)
        nf = cache[qi]
        for (sku, cnf), share in sh.items():
            qv = float(nf.get(sku, 0)) * g
            phase = 1 / 3 if (scheme == "stop" and sku in schemed) else float(ph.loc[sku, miq]) if sku in ph.index else 1 / 3
            rows.append({"month": str(m), "sku": sku, "cnf": cnf, "forecast": qv * share * phase, "fy25_split": qv * float(s25.get((sku, cnf), 0)) * phase,
                         "allocated": qv * share / 3})
    df = pd.DataFrame(rows)
    if extra:
        ex = pd.DataFrame(extra)
        if len(ex) and {"month", "sku", "cnf", "packs"} <= set(ex.columns):
            ex = ex.groupby(["month", "sku", "cnf"]).packs.sum()
            add = pd.Series([float(ex.get((m, s, c), 0)) for m, s, c in zip(df.month, df.sku, df.cnf)], index=df.index)
            df["forecast"] = (df.forecast + add).clip(lower=0); df["allocated"] = (df.allocated + add).clip(lower=0); df["scenario_packs"] = add
    d0, stock = latest_stock()
    out = []
    for (sku, cnf), grp in df.groupby(["sku", "cnf"], sort=False):
        st = float(stock.get((sku, cnf), 0))
        for r in grp.itertuples():
            ship, close, short = dispatch_step(st, r.allocated, r.forecast)
            out.append((r.Index, st, ship, close, short)); st = close
    o = pd.DataFrame(out, columns=["i", "opening", "dispatch", "closing", "shortfall"]).set_index("i")
    df = df.join(o)
    pts = data.tables()["sku"].set_index("sku_code").pts_inr
    df["pts"] = df.sku.map(pts); df["forecast_inr"] = df.forecast * df.pts
    rates = claim_rates(guard)
    sales = df.groupby(df.sku.map(group_of)).forecast_inr.sum()

    def rate(k):
        if k == "N" or scheme == "stop":
            return rates["base"]
        if scheme == "guard":
            return rates["base"] + (rates[k] - rates["base"]) * (1 - rates["flag_share_" + k])
        return rates[k]
    expected = float(sum(sales.get(k, 0) * rate(k) for k in ("A", "B", "N")))
    expected_keep = float(sum(sales.get(k, 0) * (rates["base"] if k == "N" else rates[k]) for k in ("A", "B", "N")))
    return {"rows": df, "months": [str(m) for m in months], "snapshot": d0.date().isoformat(), "expected_claims": expected,
            "expected_claims_if_kept": expected_keep, "rates": rates}
