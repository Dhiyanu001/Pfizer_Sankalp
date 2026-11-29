"""Supply desk (P1) rules in plain Python: how much of each order went unfilled and where it fell (inside or outside the scheme
windows), how the allocation shares compare with what each C&F's stockists order, and which spare stock could cover unmet need
through the CDC. Reads data/clean/ only; no model is used for any number. A person (Kavita Rao) approves any move or share change."""
from collections import defaultdict
from datetime import date, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd

from agent import config as C
from agent.tools import table


def fy_q(d: date) -> str:
    fy = d.year + (1 if d.month >= 4 else 0)
    return f"FY{fy % 100}Q{((d.month - 4) % 12) // 3 + 1}"


@lru_cache(maxsize=1)
def lines() -> tuple:
    """One row per invoice and SKU: ordered (largest ordered_qty on the invoice), supplied (invoiced + free), unfilled packs and value.
    ordered_qty includes the free packs, so fill = (invoiced + free) / ordered."""
    s = table("primary_sales.csv")[["src_line", "invoice_no", "invoice_date", "cnf_code", "stockist_code", "sku_code", "ordered_qty",
                                    "invoiced_qty", "free_qty", "pts_inr"]].copy()
    for c in ("ordered_qty", "invoiced_qty", "free_qty", "pts_inr", "src_line"):
        s[c] = pd.to_numeric(s[c].replace("", np.nan), errors="coerce").fillna(0)
    s["supplied"] = s["invoiced_qty"] + s["free_qty"]
    s = s[s["invoice_date"].notna()]
    g = s.groupby(["invoice_no", "sku_code"], sort=False).agg(
        date=("invoice_date", "first"), cnf=("cnf_code", "first"), stockist=("stockist_code", "first"), ordered=("ordered_qty", "max"),
        supplied=("supplied", "sum"), pts=("pts_inr", "first"), rows=("src_line", lambda x: [int(v) for v in x])).reset_index()
    out = []
    for e in g.itertuples(index=False):
        d = e.date.date()
        unfilled = max(e.ordered - e.supplied, 0.0)
        out.append(dict(invoice=e.invoice_no, sku=e.sku_code, date=d, cnf=e.cnf, stockist=e.stockist, ordered=float(e.ordered),
                        supplied=float(e.supplied), pts=float(e.pts), rows=e.rows, unfilled=float(unfilled), unfilled_value=float(unfilled * e.pts),
                        in_window=d.month in C.SCHEME_MONTHS and d.day >= C.SCHEME_WINDOW_FROM_DAY, quarter=fy_q(d)))
    return tuple(out)


def last_invoice_date() -> date:
    return max(l["date"] for l in lines())


@lru_cache(maxsize=1)
def _pts() -> dict:
    t = table("sku_master.csv")
    return dict(zip(t["sku_code"], pd.to_numeric(t["pts_inr"], errors="coerce").fillna(0.0)))


@lru_cache(maxsize=1)
def snapshots() -> tuple:
    s = table("cnf_stock_snapshot.csv").drop_duplicates(subset=[c for c in table("cnf_stock_snapshot.csv").columns if c != "src_line"])
    out = []
    for r in s.itertuples(index=False):
        if pd.isna(r.snapshot_date):
            continue
        out.append(dict(row=int(r.src_line), as_of=r.snapshot_date.date(), cnf=r.cnf_code, sku=r.sku_code, batch=r.batch_no or None,
                        qty=float(pd.to_numeric(r.qty_on_hand_packs, errors="coerce") or 0),
                        outward=float(pd.to_numeric(r.avg_monthly_outward_packs, errors="coerce") or 0)))
    return tuple(out)


def latest_snapshot() -> date:
    return max(r["as_of"] for r in snapshots())


@lru_cache(maxsize=16)
def outward_by_pair(as_of: date) -> dict:
    """Monthly outward per (C&F, SKU): the median of the last OUTWARD_MONTHS calendar months of paid packs up to and including the month
    of `as_of`. Free packs are left out (scheme loading); a month with no sales counts as zero."""
    months, y, m = [], as_of.year, as_of.month
    for _ in range(C.OUTWARD_MONTHS):
        months.append((y, m))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    paid = defaultdict(float)
    s = table("primary_sales.csv")[["invoice_date", "cnf_code", "sku_code", "invoiced_qty"]]
    s = s[s["invoice_date"].notna()]
    ym = list(zip(s["invoice_date"].dt.year, s["invoice_date"].dt.month))
    for (yy, mm), c, k, q in zip(ym, s["cnf_code"], s["sku_code"], pd.to_numeric(s["invoiced_qty"], errors="coerce").fillna(0)):
        if (yy, mm) in months:
            paid[(c, k, yy, mm)] += q
    return {(c, k): float(np.median([paid.get((c, k, yy, mm), 0.0) for yy, mm in months])) for c, k in {(c, k) for (c, k, _, _) in paid}}


def _conservative(ls):
    """Repeat orders for the same unmet quantity count once: the largest single line per stockist, SKU and month (Arjun, 20 Nov)."""
    best = {}
    for l in ls:
        k = (l["stockist"], l["sku"], l["date"].year, l["date"].month)
        if k not in best or l["unfilled_value"] > best[k]["unfilled_value"]:
            best[k] = l
    return list(best.values())


def unfilled(since: date | None = None) -> dict:
    ls = [l for l in lines() if since is None or l["date"] >= since]
    by_q, by_c = defaultdict(lambda: dict(ordered=0.0, supplied=0.0, unfilled_value=0.0)), defaultdict(float)
    for l in ls:
        q = by_q[l["quarter"]]
        q["ordered"] += l["ordered"]
        q["supplied"] += min(l["supplied"], l["ordered"])
        q["unfilled_value"] += l["unfilled_value"]
        by_c[l["cnf"]] += l["unfilled_value"]
    tot = sum(l["unfilled_value"] for l in ls)
    win = sum(l["unfilled_value"] for l in ls if l["in_window"])
    return dict(total=tot, conservative=sum(l["unfilled_value"] for l in _conservative(ls)), in_window=win, outside_window=tot - win,
                by_quarter={q: dict(v, fill=v["supplied"] / v["ordered"] if v["ordered"] else None) for q, v in sorted(by_q.items())},
                by_cnf=dict(sorted(by_c.items(), key=lambda kv: -kv[1])))


def shares(asof: date | None = None) -> dict:
    """Allocation share of each C&F by SKU: the FY25 share still in use (packs dispatched in FY25) against a proposal on ordered packs
    incl. free over the last six months, repeats once, scheme spikes capped. Gap = proposed - current, in share points."""
    asof = asof or last_invoice_date()
    start = date(asof.year, asof.month, 1)
    for _ in range(C.ALLOC_LOOKBACK_MONTHS - 1):
        start = (start - timedelta(days=1)).replace(day=1)
    cur, mon = defaultdict(float), defaultdict(lambda: defaultdict(float))
    for l in lines():
        if l["quarter"].startswith(C.BASE_SHARE_FY):
            cur[(l["sku"], l["cnf"])] += l["supplied"]
    best = {}
    for l in lines():
        if l["date"] >= start:
            k = (l["stockist"], l["sku"], l["date"].year, l["date"].month)
            if k not in best or l["ordered"] > best[k]["ordered"]:
                best[k] = l
    for l in best.values():
        mon[(l["sku"], l["cnf"])][(l["date"].year, l["date"].month)] += l["ordered"]
    new = {}
    for k, m in mon.items():
        v = sorted(m.values())
        med = v[len(v) // 2]
        new[k] = sum(min(x, C.ALLOC_SPIKE_CAP * med) if med else x for x in v)
    skus = sorted({k[0] for k in list(cur) + list(new)})
    cnfs = sorted({k[1] for k in list(cur) + list(new)})
    rows = []
    for sk in skus:
        ct, nt = sum(cur[(sk, c)] for c in cnfs), sum(new.get((sk, c), 0) for c in cnfs)
        for c in cnfs:
            a, b = (cur[(sk, c)] / ct if ct else 0), (new.get((sk, c), 0) / nt if nt else 0)
            rows.append(dict(sku=sk, cnf=c, current=a, proposed=b, gap=b - a))
    pts = {k: _pts().get(k, 0) for k in skus}
    tot_cur = sum(cur[(sk, c)] * pts[sk] for sk in skus for c in cnfs)
    tot_new = sum(new.get((sk, c), 0) * pts[sk] for sk in skus for c in cnfs)
    by_cnf = {c: dict(cnf=c, current=sum(cur[(sk, c)] * pts[sk] for sk in skus) / tot_cur,
                      proposed=sum(new.get((sk, c), 0) * pts[sk] for sk in skus) / tot_new) for c in cnfs}
    for v in by_cnf.values():
        v["gap"] = v["proposed"] - v["current"]
    return dict(rows=rows, by_cnf=by_cnf, window_from=start, as_of=asof, review=C.ALLOC_REVIEW,
                basis=f"ordered packs incl. free, repeats once, last {C.ALLOC_LOOKBACK_MONTHS} months, a month capped at {C.ALLOC_SPIKE_CAP} x the median; "
                      f"current = packs dispatched in {C.BASE_SHARE_FY}; value at PTS")


def moves(as_of: date | None = None, months: int = 3) -> dict:
    """Unmet need (average monthly unfilled packs in the last `months` months, per C&F and SKU) matched with spare stock
    (stock above 2 months of outward) at other C&Fs, through the CDC. A proposal for Kavita; nothing moves by itself."""
    as_of = as_of or latest_snapshot()
    since = as_of - timedelta(days=int(months * C.DAYS_PER_MONTH))
    need, need_ls = defaultdict(float), defaultdict(list)
    for l in lines():
        if since < l["date"] <= as_of:
            need[(l["cnf"], l["sku"])] += l["unfilled"] / months
            if l["unfilled"] > 0:
                need_ls[(l["cnf"], l["sku"])].append(l)
    held, outward, snap_rows = defaultdict(float), {}, defaultdict(list)
    ow = outward_by_pair(as_of)
    for r in snapshots():
        if r["as_of"] != as_of:
            continue
        if r["batch"]:
            held[(r["cnf"], r["sku"])] += r["qty"]
            snap_rows[(r["cnf"], r["sku"])].append(r["row"])
        outward[(r["cnf"], r["sku"])] = ow.get((r["cnf"], r["sku"]), r["outward"])
    spare = {k: max(held[k] - C.SPARE_BUFFER_MONTHS * outward.get(k, 0), 0) for k in held}
    pts = lambda sk: _pts().get(sk, 0)
    out = []
    for (rc, sk), n in sorted(need.items(), key=lambda kv: -kv[1] * pts(kv[0][1])):
        gap = n - held.get((rc, sk), 0)
        if gap <= 0:
            continue
        donors = sorted(((c, spare[(c, s)]) for (c, s) in spare if s == sk and c != rc and spare[(c, s)] > 0), key=lambda x: -x[1])
        for dc, avail in donors:
            q = min(gap, avail)
            if q < 1:
                continue
            out.append(dict(sku=sk, from_cnf=dc, to_cnf=rc, packs=round(q), value=q * pts(sk), via=C.CDC, days=C.TRANSFER_DAYS,
                            evidence=dict(spare_at=dict(file="cnf_stock_snapshot.csv", rows=snap_rows[(dc, sk)][:6]),
                                          need_at=dict(file="primary_sales.csv", invoice_lines=[dict(invoice=l["invoice"], rows=l["rows"])
                                                       for l in sorted(need_ls[(rc, sk)], key=lambda l: -l["unfilled"])[:3]]))))
            spare[(dc, sk)] -= q
            gap -= q
            if gap < 1:
                break
    short = sum(max(n - held.get(k, 0), 0) * pts(k[1]) for k, n in need.items())
    return dict(as_of=as_of, moves=out, covered_value=sum(m["value"] for m in out), unmet_value=short, via=C.CDC,
                note=f"Approval is same day (Kavita Rao); the move takes {C.TRANSFER_DAYS} days; stock goes to the CDC, never C&F to C&F. "
                     "Take the oldest batches first (see the FEFO monitor).")
