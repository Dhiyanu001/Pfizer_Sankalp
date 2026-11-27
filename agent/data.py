"""Loads the CSVs once, cleans codes/dates/numbers, and offers typed lookups.
Every record returned carries `source` = "<file> line <n>" (header is line 1) so the UI can cite it."""
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"


def _date(s):
    s = s.astype(str).str.strip()
    out = pd.to_datetime(s, format="%d-%m-%Y", errors="coerce")
    for fmt in ("%Y-%m-%d", "%d-%b-%Y"):          # strict formats only: a loose parser swaps ISO day/month
        out = out.fillna(pd.to_datetime(s, format=fmt, errors="coerce"))
    return out


def _num(s):
    return pd.to_numeric(s.astype(str).str.replace(",", "").str.strip().replace("", np.nan), errors="coerce")


def _code(s, cf=False):
    s = s.astype(str).str.strip().str.upper().str.replace("-", "", regex=False)
    return s.str.replace(r"^CF", "CF-", regex=True) if cf else s


def _inv(s):
    return s.astype(str).str.strip().str.upper().str.replace(r"^INV-", "INV/", regex=True)


def _read(name):
    df = pd.read_csv(DATA / f"{name}.csv", dtype=str, keep_default_na=False)
    df["source"] = [f"{name}.csv line {i}" for i in range(2, len(df) + 2)]
    return df


@lru_cache(maxsize=1)
def tables():
    sku = _read("sku_master"); sku["pts_inr"] = _num(sku.pts_inr)
    bm = _read("batch_master"); bm["batch_no"] = bm.batch_no.str.strip().str.upper()
    bm["sku_code"] = _code(bm.sku_code); bm["mfg_date"] = _date(bm.mfg_date); bm["expiry_date"] = _date(bm.expiry_date)
    st = _read("stockist_master"); st["stockist_code"] = _code(st.stockist_code); st["cnf_code"] = _code(st.cnf_code, cf=True)
    sku["sku_code"] = _code(sku.sku_code); sku["shelf_life_months"] = _num(sku.shelf_life_months)
    sn = _read("cnf_stock_snapshot")
    sn["cnf_code"] = _code(sn.cnf_code, cf=True); sn["sku_code"] = _code(sn.sku_code); sn["batch_no"] = sn.batch_no.str.strip().str.upper()
    sn["snapshot_date"] = _date(sn.snapshot_date); sn["expiry_date"] = _date(sn.expiry_date)
    sn["qty_on_hand_packs"] = _num(sn.qty_on_hand_packs).fillna(0); sn["avg_monthly_outward_packs"] = _num(sn.avg_monthly_outward_packs).fillna(0)

    ps = _read("primary_sales")
    for c in ("stockist_code", "sku_code"): ps[c] = _code(ps[c])
    ps["cnf_code"] = _code(ps.cnf_code, cf=True); ps["batch_no"] = ps.batch_no.str.strip().str.upper()
    ps["invoice_no"] = _inv(ps.invoice_no); ps["invoice_date"] = _date(ps.invoice_date)
    for c in ("invoiced_qty", "free_qty"): ps[c] = _num(ps[c]).fillna(0)
    for c in ("ordered_qty", "pts_inr", "net_value_inr"): ps[c] = _num(ps[c])
    ps["scheme_code"] = ps.scheme_code.str.strip().replace({"NA": "", "-": ""})
    ps = ps[~ps.drop(columns="source").duplicated()]           # 746 repeated export rows

    ec = _read("expiry_claims")
    for c in ("stockist_code", "sku_code"): ec[c] = _code(ec[c])
    ec["batch_no"] = ec.batch_no.str.strip().str.upper(); ec["claim_no"] = ec.claim_no.str.strip().str.upper()
    for c in ("claim_date", "credit_note_date"): ec[c] = _date(ec[c])
    for c in ("qty_claimed", "claim_value_inr"): ec[c] = _num(ec[c])
    ec["cnf_code"] = _code(ec.cnf_code, cf=True)
    ec = ec[~ec.drop(columns="source").duplicated()]            # 23 repeated rows

    em = _read("claim_emails"); em["received_date"] = _date(em.received_date)
    return dict(sku=sku, bm=bm, st=st, ps=ps, ec=ec, em=em, sn=sn)


def _d(ts):
    return None if pd.isna(ts) else ts.strftime("%Y-%m-%d")


def batch(batch_no: str) -> dict:
    t = tables(); r = t["bm"][t["bm"].batch_no == batch_no.strip().upper()]
    if r.empty:
        return {"found": False, "batch_no": batch_no}
    r = r.iloc[0]; s = t["sku"][t["sku"].sku_code.str.upper() == r.sku_code].iloc[0]
    return {"found": True, "batch_no": r.batch_no, "sku_code": r.sku_code, "product": s.product_description,
            "pts_inr": float(s.pts_inr), "mfg_date": _d(r.mfg_date), "expiry_date": _d(r.expiry_date), "source": r.source}


def stockist(code: str) -> dict:
    t = tables(); r = t["st"][t["st"].stockist_code == (code or "").strip().upper()]
    if r.empty:
        return {"found": False, "stockist_code": code}
    r = r.iloc[0]
    return {"found": True, "stockist_code": r.stockist_code, "name": r.stockist_name, "city": r.city, "source": r.source}


def supplied(stockist_code: str, batch_no: str) -> dict:
    """Packs of a batch Pfizer invoiced to a stockist (incl. free), with the invoice lines."""
    t = tables(); ps = t["ps"]
    r = ps[(ps.stockist_code == stockist_code) & (ps.batch_no == batch_no)]
    return {"packs": int((r.invoiced_qty + r.free_qty).sum()),
            "lines": [{"invoice_no": x.invoice_no, "date": _d(x.invoice_date), "packs": int(x.invoiced_qty + x.free_qty), "source": x.source}
                      for x in r.itertuples()]}


def invoice(invoice_no: str) -> dict:
    t = tables(); ps = t["ps"]; r = ps[ps.invoice_no == invoice_no.strip().upper().replace("-", "/")]
    if r.empty:
        return {"found": False, "invoice_no": invoice_no}
    return {"found": True, "invoice_no": r.invoice_no.iloc[0], "date": _d(r.invoice_date.iloc[0]),
            "stockist_code": r.stockist_code.iloc[0], "batches": sorted(set(r.batch_no) - {""}), "source": r.source.iloc[0]}


def earlier_claims(stockist_code: str, batch_no: str) -> list:
    t = tables(); ec = t["ec"]
    r = ec[(ec.stockist_code == stockist_code) & (ec.batch_no == batch_no) & (ec.status != "Rejected")]
    return [{"claim_no": x.claim_no, "date": _d(x.claim_date), "qty": None if pd.isna(x.qty_claimed) else int(x.qty_claimed),
             "status": x.status, "credit_note_no": x.credit_note_no or None, "source": x.source} for x in r.itertuples()]


def claim(claim_no: str) -> dict:
    t = tables(); r = t["ec"][t["ec"].claim_no == claim_no.strip().upper()]
    if r.empty:
        return {"found": False, "claim_no": claim_no}
    x = r.iloc[0]
    return {"found": True, "claim_no": x.claim_no, "date": _d(x.claim_date), "status": x.status,
            "value_inr": None if pd.isna(x.claim_value_inr) else float(x.claim_value_inr),
            "credit_note_no": x.credit_note_no or None, "credit_note_date": _d(x.credit_note_date), "source": x.source}


def emails() -> list:
    t = tables()
    return [{"email_id": x.email_id, "received_date": _d(x.received_date), "from_name": x.from_name,
             "stockist_code": x.stockist_code_by_mailbox_rule, "subject": x.subject, "body": x.body, "source": x.source}
            for x in t["em"].itertuples()]
