"""The monthly action pack: six independent lists, each plain Python with its owner and policy clause.
Each function is one LangGraph node in the monthly branch (they run in parallel)."""
from functools import lru_cache

import numpy as np
import pandas as pd

from agent import config, data, planning

CITY = {"CF-N01": "Gurugram", "CF-N02": "Lucknow", "CF-E01": "Kolkata", "CF-W01": "Bhiwandi", "CF-S01": "Chennai", "CF-S02": "Hyderabad"}


def _r(x, d=0):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), d) if d else int(round(float(x)))


def next_month() -> str:
    return str(planning.data_end().to_period("M") + 1)


def dispatch_list(plan_df: pd.DataFrame) -> dict:
    m = next_month(); df = plan_df[(plan_df.month == m) & (plan_df.dispatch > 0.5)].copy()
    sku = data.tables()["sku"].set_index("sku_code")
    df["value"] = df.dispatch * df.pts; df["from_zero"] = df.opening < 1
    df = df.sort_values(["from_zero", "value"], ascending=[False, False])
    rows = [{"cfa": CITY.get(r.cnf, r.cnf), "cnf_code": r.cnf, "sku": r.sku, "product": sku.product_description.get(r.sku, ""), "stock_now": _r(r.opening),
             "forecast_per_month": _r(r.allocated), "dispatch": _r(r.dispatch), "value_inr": _r(r.value), "from_zero": bool(r.from_zero)} for r in df.itertuples()]
    by_cfa = df.groupby("cnf").value.sum().sort_values(ascending=False)
    return {"title": f"Dispatch from CDC in {m}", "owner": "Demand Planning", "clause": "SC-AGR-CF-003 Sch.2 §2.2",
            "count": len(rows), "value_inr": _r(df.value.sum()), "from_zero": int(df.from_zero.sum()), "rows": rows,
            "chart": [{"label": CITY.get(c, c), "value": _r(v)} for c, v in by_cfa.items()],
            "source": "plan from primary_sales.csv orders + cnf_stock_snapshot.csv latest date"}


def hold_list(plan_df: pd.DataFrame) -> dict:
    m = next_month(); d0, stock = planning.latest_stock()
    fc = plan_df[plan_df.month == m].set_index(["sku", "cnf"]).allocated
    sku = data.tables()["sku"].set_index("sku_code"); rows = []
    for (s, c), q in stock.items():
        f = float(fc.get((s, c), 0))
        if f > 0 and q / f > config.HOLD_ABOVE_MONTHS:
            rows.append({"cfa": CITY.get(c, c), "cnf_code": c, "sku": s, "product": sku.product_description.get(s, ""), "on_hand": _r(q), "forecast_per_month": _r(f),
                         "cover_months": _r(q / f, 1), "above_norm_inr": _r((q - config.CFA_TOPUP_MONTHS * f) * sku.pts_inr.get(s, 0))})
    rows.sort(key=lambda r: -r["above_norm_inr"])
    return {"title": "Hold replenishment or return to CDC", "owner": "Head of Supply Chain (approves returns)", "clause": "SC-AGR-CF-003 Sch.2 §2.2, §2.5",
            "count": len(rows), "value_inr": _r(sum(r["above_norm_inr"] for r in rows)), "rows": rows, "source": f"cnf_stock_snapshot.csv {d0.date()}"}


@lru_cache(maxsize=1)
def fefo_last_month() -> dict:
    t = data.tables(); ps = t["ps"][t["ps"].batch_no != ""].merge(t["bm"][["batch_no", "expiry_date"]], on="batch_no")
    lastm = planning.data_end().to_period("M"); out = {}
    for c, g in ps.groupby("cnf_code"):
        tot = skip = 0.0
        for _, gs in g.groupby("sku_code"):
            last = gs.groupby("batch_no").agg(exp=("expiry_date", "first"), last=("invoice_date", "max"))
            cur = gs[gs.invoice_date.dt.to_period("M") == lastm]
            if cur.empty:
                continue
            e, l = last.exp.values, last["last"].values
            sk = ((e[None, :] < cur.expiry_date.values[:, None]) & (l[None, :] > cur.invoice_date.values[:, None])).any(1)
            tot += cur.invoiced_qty.sum(); skip += cur.invoiced_qty.values[sk].sum()
        out[c] = float(skip / tot * 100) if tot else 0.0
    return out


def fefo_alerts(fefo: dict) -> dict:
    rows = [{"cfa": CITY.get(c, c), "cnf_code": c, "fefo_skip_pct": _r(v, 1), "alert": bool(v > config.FEFO_ALERT_PCT)} for c, v in sorted(fefo.items(), key=lambda x: -x[1])]
    return {"title": f"FEFO picking in {planning.data_end().to_period('M')}", "owner": "Head of Supply Chain (root cause within 7 days, Sch.4)", "clause": "SC-AGR-CF-003 §6.3",
            "count": sum(r["alert"] for r in rows), "rows": rows, "chart": [{"label": r["cfa"], "value": r["fefo_skip_pct"]} for r in rows],
            "source": "primary_sales.csv joined to batch_master.csv"}


def expiry_risk(fefo: dict) -> dict:
    t = data.tables(); sn, sku = t["sn"], t["sku"].set_index("sku_code"); d0 = sn.snapshot_date.max(); rows = []
    cur = sn[(sn.snapshot_date == d0) & (sn.qty_on_hand_packs > 0) & (sn.batch_no != "")]
    for (c, s), g in cur.groupby(["cnf_code", "sku_code"]):
        if s not in sku.index:
            continue
        rate = max(1.0, g.avg_monthly_outward_packs.max()); newest = fefo.get(c, 0) > config.FEFO_ALERT_PCT
        used = 0.0
        for b in g.sort_values("expiry_date", ascending=not newest).itertuples():
            m_left = max(0.0, ((b.expiry_date - pd.Timedelta(days=config.BLOCK_DAYS)) - d0).days / 30.44)
            sellable = max(0.0, rate * m_left - used); unsold = max(0.0, b.qty_on_hand_packs - sellable); used += min(b.qty_on_hand_packs, sellable)
            rsl = (b.expiry_date - d0).days / (sku.shelf_life_months[s] * 30.44) * 100; pts = sku.pts_inr[s]
            if unsold > 0 or rsl < config.RSL_MIN_PCT:
                rows.append({"cfa": CITY.get(c, c), "cnf_code": c, "sku": s, "product": sku.product_description[s], "batch": b.batch_no, "expiry": b.expiry_date.date().isoformat(),
                             "on_hand": _r(b.qty_on_hand_packs), "shelf_life_left_pct": _r(rsl), "picking": "Newest first" if newest else "FEFO",
                             "write_off_inr": _r(unsold * pts), "below_60pct_inr": _r(b.qty_on_hand_packs * pts) if rsl < config.RSL_MIN_PCT else 0, "source": b.source})
    rows.sort(key=lambda r: (-r["write_off_inr"], -r["below_60pct_inr"]))
    by = pd.DataFrame(rows).groupby("cfa").below_60pct_inr.sum().sort_values(ascending=False) if rows else pd.Series(dtype=float)
    return {"title": "Batches at risk of write-off", "owner": "Regional distribution managers", "clause": "CO-POL-014 §7.1, §7.2",
            "count": len(rows), "value_inr": _r(sum(r["write_off_inr"] for r in rows)), "below_60pct_inr": _r(sum(r["below_60pct_inr"] for r in rows)),
            "rows": rows, "chart": [{"label": k, "value": _r(v)} for k, v in by.items()], "source": f"cnf_stock_snapshot.csv {d0.date()} + batch_master.csv"}


@lru_cache(maxsize=1)
def scheme_guard() -> pd.DataFrame:
    """Stockist x scheme-SKU stock estimate (no secondary data exists) and the CO-POL-014 §4.5 decision."""
    t = data.tables(); ps, ec, bm = t["ps"], t["ec"], t["bm"]; a, b = planning.last12(); end_m = b.to_period("M")
    horizon = (end_m + 6).to_timestamp(how="end").normalize()
    schemed = config.TIER_A + config.TIER_B
    p = ps[ps.sku_code.isin(schemed) & (ps.invoice_date >= a) & (ps.invoice_date <= b)].merge(bm[["batch_no", "expiry_date"]], on="batch_no", how="left")
    p["packs"] = p.invoiced_qty + p.free_qty; p["m"] = p.invoice_date.dt.to_period("M")
    g = p.groupby(["stockist_code", "sku_code"]).agg(bought=("packs", "sum")).reset_index()
    last3 = p[p.m >= end_m - 2].groupby(["stockist_code", "sku_code"]).packs.sum()
    short = p[p.expiry_date <= horizon].groupby(["stockist_code", "sku_code"]).packs.sum()
    c = ec[ec.claim_type.isin(["Near expiry", "Expired"]) & (ec.claim_date >= a) & (ec.claim_date <= b)].merge(bm[["batch_no", "expiry_date"]], on="batch_no", how="left")
    cl = c.groupby(["stockist_code", "sku_code"]).qty_claimed.sum(); cls = c[c.expiry_date <= horizon].groupby(["stockist_code", "sku_code"]).qty_claimed.sum()
    ix = pd.MultiIndex.from_frame(g[["stockist_code", "sku_code"]])
    g["last3"] = ix.map(last3).fillna(0).values if len(g) else []
    g["claimed"] = pd.Series(ix.map(cl)).fillna(0).values
    g["short_open"] = (pd.Series(ix.map(short)).fillna(0) - pd.Series(ix.map(cls)).fillna(0)).clip(lower=0).values
    g = g[g.bought > 0].copy()
    g["offtake"] = ((g.bought - g.claimed) / 12).clip(lower=0)
    g["est_stock"] = (g.offtake + g.last3 - 3 * g.offtake).clip(lower=0)
    g["cover"] = g.est_stock / g.offtake.replace(0, np.nan)
    g["claim_rate"] = g.claimed / g.bought * 100
    g["short_months"] = g.short_open / g.offtake.replace(0, np.nan)
    cov, rate, sm = g.cover.fillna(0), g.claim_rate.fillna(0), g.short_months.fillna(0)
    g["decision"] = np.select([(cov > config.SCHEME_STOCK_NORM_MONTHS) | (rate > 10), (cov > 2) | (rate > 5) | (sm > 1.5)], ["Do not offer", "Offer with RSM check"], "Offer")
    g["reason"] = [", ".join(x for x in [f"est. stock {c_:.1f} months > 2.5" if c_ > 2.5 else "", f"claims {r_:.0f}% of purchases" if r_ > 5 else "",
                   f"{m_:.1f} months of stock expiring soon not yet claimed" if m_ > 1.5 else ""] if x) or "Within norms" for c_, r_, m_ in zip(cov, rate, sm)]
    st = t["st"].set_index("stockist_code")
    g["stockist"] = g.stockist_code.map(st.stockist_name); g["city"] = g.stockist_code.map(st.city); g["cnf_code"] = g.stockist_code.map(st.cnf_code)
    g["source"] = "primary_sales.csv + expiry_claims.csv, " + a.date().isoformat() + " to " + b.date().isoformat()
    return g


def scheme_exclusions(guard: pd.DataFrame) -> dict:
    dno = guard[guard.decision == "Do not offer"].sort_values("claim_rate", ascending=False)
    rows = [{"stockist_code": r.stockist_code, "stockist": r.stockist, "city": r.city, "cfa": CITY.get(r.cnf_code, r.cnf_code), "sku": r.sku_code,
             "bought_12m": _r(r.bought), "claimed_12m": _r(r.claimed), "est_stock_months": _r(r.cover, 1), "claim_rate_pct": _r(r.claim_rate, 1), "reason": r.reason} for r in dno.itertuples()]
    by = dno.groupby(dno.cnf_code.map(CITY)).size().sort_values(ascending=False)
    return {"title": "Leave out of the next quarter-end scheme", "owner": "National Sales Manager and RSMs", "clause": "CO-POL-014 §4.5",
            "count": len(rows), "rsm_check": int((guard.decision == "Offer with RSM check").sum()), "rows": rows,
            "chart": [{"label": k, "value": int(v)} for k, v in by.items()], "source": dno.source.iloc[0] if len(dno) else ""}


def overdue_claims() -> dict:
    ec = data.tables()["ec"]; end = planning.data_end()
    p = ec[ec.status == "Pending"].copy(); p["days_open"] = (end - p.claim_date).dt.days
    p = p[p.days_open > config.CN_TAT_DAYS].sort_values("days_open", ascending=False)
    rows = [{"claim_no": r.claim_no, "claim_date": r.claim_date.date().isoformat(), "stockist_code": r.stockist_code, "cfa": CITY.get(r.cnf_code, r.cnf_code),
             "days_open": int(r.days_open), "value_inr": _r(r.claim_value_inr), "source": r.source} for r in p.itertuples()]
    by = p.groupby(p.cnf_code.map(CITY)).claim_value_inr.sum().sort_values(ascending=False)
    return {"title": "Claims past the 30-day credit-note limit", "owner": "Controller, Commercial Finance", "clause": "CO-POL-014 §5.6",
            "count": len(rows), "value_inr": _r(p.claim_value_inr.sum()), "rows": rows, "chart": [{"label": k, "value": _r(v)} for k, v in by.items()],
            "source": f"expiry_claims.csv status Pending, as of {end.date()}"}
