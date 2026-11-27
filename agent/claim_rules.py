"""Claim policy rules for a submitted claim (form, CSV batch or the register). Plain Python, no model.
Core rules follow CO-POL-014 (thresholds editable); extra controls can be switched off. Same rules as the dashboard."""
import copy
import json
from datetime import date
from functools import lru_cache

import pandas as pd

from agent import data

DEFAULT_RULES = {
    "ne_window_days":      {"value": 90, "label": "Near-expiry window opens (days before expiry)", "clause": "CO-POL-014 §5.2", "kind": "core"},
    "expired_window_days": {"value": 90, "label": "Expired window closes (days after expiry)", "clause": "CO-POL-014 §5.2", "kind": "core"},
    "transit_window_days": {"value": 7, "label": "Breakage / short-supply window (days after invoice)", "clause": "CO-POL-014 §5.2", "kind": "core"},
    "qty_tolerance_packs": {"value": 0, "label": "Packs allowed above quantity supplied", "clause": "CO-POL-014 §5.5", "kind": "core"},
    "duplicate_match":     {"value": "batch+qty", "options": ["batch+qty", "batch"], "label": "Earlier claim counts as duplicate when it matches", "clause": "CO-POL-014 §5.6 · SC-AGR-CF-003 Sch.2 §2.6(3)", "kind": "core"},
    "no_invoice_action":   {"value": "person", "options": ["person", "reject"], "label": "Claim without invoice reference", "clause": "CO-POL-014 §5.3(2), §5.4", "kind": "core"},
    "sales_history_from":  {"value": "2024-04-01", "label": "Sales history complete for batches made on/after", "clause": "Overview §5 (extract start)", "kind": "core"},
    "high_value":          {"on": True, "value": 100000, "label": "Send to a person when claim value ≥ ₹", "clause": "Control added by Sankalp (not in policy)", "kind": "extra"},
    "near_full_return":    {"on": True, "value": 90, "label": "Send to a person when stockist returns ≥ % of the packs it bought of the batch", "clause": "Control added by Sankalp: scheme stock coming back whole", "kind": "extra"},
    "repeat_claimant":     {"on": True, "value": 4, "label": "Send to a person when stockist filed ≥ N claims in the previous 30 days", "clause": "Control added by Sankalp: resend pattern", "kind": "extra"},
    "scheme_bought":       {"on": True, "value": 50, "label": "Flag when ≥ % of the batch was bought on a quarter-end scheme", "clause": "Control added by Sankalp: discovery problem 1", "kind": "extra"},
}
CLAIM_TYPES = ["Near expiry", "Expired", "Breakage in transit", "Short supply"]


def merge_rules(overrides: dict | None) -> dict:
    """Defaults with only the editable parts of the overrides applied (value; on/off for extra controls), type-checked."""
    r = copy.deepcopy(DEFAULT_RULES)
    for k, o in (overrides or {}).items():
        if k not in r or not isinstance(o, dict):
            continue
        if "value" in o:
            v = o["value"]
            if "options" in r[k]:
                if v in r[k]["options"]:
                    r[k]["value"] = v
            elif k == "sales_history_from":
                try:
                    r[k]["value"] = date.fromisoformat(str(v)).isoformat()
                except ValueError:
                    pass
            else:
                try:
                    r[k]["value"] = max(0, float(v)) if k == "high_value" else max(0, int(float(v)))
                except (TypeError, ValueError):
                    pass
        if "on" in o and r[k]["kind"] == "extra":
            r[k]["on"] = bool(o["on"])
    return r


def _d(x):
    return None if x is None or pd.isna(x) else x.date().isoformat()


def _inv(s):
    s = str(s or "").strip().upper()
    return "INV/" + s[4:] if s.startswith("INV-") else s


@lru_cache(maxsize=1)
def index():
    t = data.tables(); ps, bm, sku, st = t["ps"], t["bm"], t["sku"], t["st"]
    supply, invoices = {}, {}
    for r in ps.itertuples(index=False):
        if r.batch_no:
            k = (r.stockist_code, r.batch_no); s = supply.setdefault(k, {"packs": 0.0, "scheme": 0.0, "rows": []})
            p = r.invoiced_qty + r.free_qty; s["packs"] += p; s["rows"].append(r.source)
            if r.scheme_code:
                s["scheme"] += p
        iv = invoices.setdefault(r.invoice_no, {"stk": r.stockist_code, "date": r.invoice_date, "batches": set(), "src": r.source})
        if r.batch_no:
            iv["batches"].add(r.batch_no)
    batches = {r.batch_no: {"sku": r.sku_code, "mfg": _d(r.mfg_date), "exp": _d(r.expiry_date), "src": r.source} for r in bm.itertuples(index=False)}
    skus = {r.sku_code: {"pts": float(r.pts_inr), "product": r.product_description, "src": r.source} for r in sku.itertuples(index=False)}
    stockists = set(st.stockist_code)
    start = ps.invoice_date.min()
    return {"supply": supply, "invoices": invoices, "batches": batches, "skus": skus, "stockists": stockists, "yymm_start": start.strftime("%y%m")}


@lru_cache(maxsize=1)
def register() -> list:
    """The claims register as plain dicts, sorted by date then claim number."""
    ec = data.tables()["ec"]; out = []
    for r in ec.itertuples(index=False):
        d = _d(r.claim_date)
        if not d:
            continue
        exp = pd.to_datetime(str(r.expiry_date_as_claimed).strip(), format="%d-%m-%Y", errors="coerce")
        if pd.isna(exp):
            for f in ("%Y-%m-%d", "%d-%b-%Y"):
                exp = pd.to_datetime(str(r.expiry_date_as_claimed).strip(), format=f, errors="coerce")
                if not pd.isna(exp):
                    break
        out.append({"claim_no": r.claim_no, "date": d, "stk": r.stockist_code, "cnf": r.cnf_code, "sku": r.sku_code, "batch": r.batch_no, "exp_claimed": _d(exp),
                    "qty": None if pd.isna(r.qty_claimed) else float(r.qty_claimed), "value": None if pd.isna(r.claim_value_inr) else float(r.claim_value_inr),
                    "type": str(r.claim_type).strip(), "inv_ref": _inv(r.original_invoice_ref), "status": str(r.status).strip(), "src": r.source})
    out.sort(key=lambda c: (c["date"], c["claim_no"]))
    return out


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(a) - date.fromisoformat(b)).days


def check_claim(c: dict, ctx: dict, R: dict) -> dict:
    ix = index(); out = []
    add = lambda rule, status, detail, clause, ev=None: out.append({"rule": rule, "status": status, "detail": detail, "clause": clause, "evidence": ev or []})
    b = ix["batches"].get(c["batch"]); s = ix["skus"].get(c.get("sku") or (b and b["sku"]))
    expiry = (b and b["exp"]) or c.get("exp_claimed")
    complete = bool(b and b["mfg"] and b["mfg"] >= R["sales_history_from"]["value"])
    is_exp = c["type"] in ("Near expiry", "Expired"); is_tr = c["type"] in ("Breakage in transit", "Short supply")
    if not b:
        add("batch", "person", f"Batch {c['batch']} is not in the batch master (made before Oct 2023 and archived, or wrong).", "CO-POL-014 §5.3(1)")
    elif c.get("sku") and b["sku"] != c["sku"]:
        add("batch", "reject", f"Batch {c['batch']} belongs to {b['sku']}, not {c['sku']}.", "CO-POL-014 §5.3(1)", [b["src"]])
    if b and c.get("exp_claimed") and c["exp_claimed"] != b["exp"]:
        add("expiry", "person", f"Expiry claimed {c['exp_claimed']} ≠ batch master {b['exp']}.", "CO-POL-014 §5.3(1)", [b["src"]])
    if is_exp and expiry:
        d = _days(c["date"], expiry); ev = [b["src"]] if b else []
        if d < -R["ne_window_days"]["value"]:
            add("window", "reject", f"Filed {-d} days before expiry; window opens {R['ne_window_days']['value']} days before.", R["ne_window_days"]["clause"], ev)
        elif d > R["expired_window_days"]["value"]:
            add("window", "reject", f"Filed {d} days after expiry; limit is {R['expired_window_days']['value']}.", R["expired_window_days"]["clause"], ev)
        else:
            add("window", "pass", f"{abs(d)} days {'before' if d <= 0 else 'after'} expiry.", R["ne_window_days"]["clause"])
            if c["type"] == "Near expiry" and d > 0:
                add("type", "flag", "Filed as near expiry but the batch had already expired.", "CO-POL-014 §5.2")
            if c["type"] == "Expired" and d < 0:
                add("type", "flag", "Filed as expired before the expiry date.", "CO-POL-014 §5.2")
    iv = ix["invoices"].get(c["inv_ref"]) if c.get("inv_ref") else None
    if is_tr:
        if iv:
            d = _days(c["date"], _d(iv["date"]))
            add("window", "reject" if d > R["transit_window_days"]["value"] else "pass", f"{d} days after invoice {c['inv_ref']} (limit {R['transit_window_days']['value']}).", R["transit_window_days"]["clause"], [iv["src"]])
        else:
            add("window", "person", "Transit claim without a findable invoice: cannot check the 7-day window.", R["transit_window_days"]["clause"])
    sup = ix["supply"].get((c["stk"], c["batch"]), {"packs": 0.0, "scheme": 0.0, "rows": []})
    prior = ctx["live"].get((c["stk"], c["batch"]), []); prior_qty = sum(p["qty"] or 0 for p in prior)
    if c.get("qty") is not None and is_exp:
        tol = R["qty_tolerance_packs"]["value"]
        if complete and sup["packs"] == 0:
            add("qty", "reject", f"Batch {c['batch']} was never invoiced to {c['stk']}.", R["qty_tolerance_packs"]["clause"])
        elif complete and prior_qty + c["qty"] > sup["packs"] + tol:
            add("qty", "reject", f"{c['qty']:.0f} + {prior_qty:.0f} claimed before = {prior_qty + c['qty']:.0f} packs, above {sup['packs']:.0f} supplied.", R["qty_tolerance_packs"]["clause"], sup["rows"][:5])
        elif not complete:
            add("qty", "person", f"Batch made before {R['sales_history_from']['value']}: sales history incomplete ({sup['packs']:.0f} packs seen).", R["sales_history_from"]["clause"], sup["rows"][:5])
        else:
            add("qty", "pass", f"{prior_qty + c['qty']:.0f} of {sup['packs']:.0f} packs supplied.", R["qty_tolerance_packs"]["clause"], sup["rows"][:5])
    dup = next((p for p in prior if R["duplicate_match"]["value"] == "batch" or p["qty"] == c.get("qty")), None)
    if dup:
        add("duplicate", "reject", f"Repeat of {dup['claim_no']} ({dup['date']}, {dup['qty']:.0f} packs, {dup['status']}).", R["duplicate_match"]["clause"], [dup["src"]])
    if not c.get("inv_ref"):
        add("invoice", "reject" if R["no_invoice_action"]["value"] == "reject" else "person", "No invoice reference: ledger check with written Area Manager approval required.", R["no_invoice_action"]["clause"])
    elif iv:
        if iv["stk"] != c["stk"]:
            add("invoice", "reject", f"Invoice {c['inv_ref']} was billed to {iv['stk']}, not {c['stk']}.", "CO-POL-014 §5.3(2)", [iv["src"]])
        elif is_exp and c["batch"] not in iv["batches"]:
            add("invoice", "person", f"Batch {c['batch']} is not on invoice {c['inv_ref']}.", "CO-POL-014 §5.3(2)", [iv["src"]])
        else:
            add("invoice", "pass", f"Invoice {c['inv_ref']} ({_d(iv['date'])}) matches.", "CO-POL-014 §5.3(2)", [iv["src"]])
    else:
        parts = c["inv_ref"].split("/")
        yymm = parts[2] if len(parts) >= 3 and parts[2].isdigit() else ""
        if yymm and yymm >= ix["yymm_start"]:
            add("invoice", "reject", f"Invoice {c['inv_ref']} not found in sales for its period.", "CO-POL-014 §5.3(2)")
        else:
            add("invoice", "person", f"Invoice {c['inv_ref']} is older than the sales extract.", "CO-POL-014 §5.3(2)")
    value = c["value"] if c.get("value") is not None else (c["qty"] * s["pts"] if c.get("qty") is not None and s else None)
    if c.get("value") is None and c.get("qty") is not None and s:
        add("value", "flag", f"Value at PTS ₹{c['qty'] * s['pts']:,.0f} (₹{s['pts']} × {c['qty']:.0f}).", "CO-POL-014 §5.7", [s["src"]])
    if R["high_value"]["on"] and value is not None and value >= R["high_value"]["value"]:
        add("high_value", "person", f"Value ₹{value:,.0f} ≥ ₹{R['high_value']['value']:,.0f}.", R["high_value"]["clause"])
    if R["near_full_return"]["on"] and is_exp and sup["packs"] > 0 and c.get("qty") is not None and (prior_qty + c["qty"]) / sup["packs"] * 100 >= R["near_full_return"]["value"]:
        add("near_full_return", "person", f"Returning {(prior_qty + c['qty']) / sup['packs'] * 100:.0f}% of the {sup['packs']:.0f} packs bought.", R["near_full_return"]["clause"])
    recent = sum(1 for x in ctx["by_stk"].get(c["stk"], []) if 0 <= _days(c["date"], x) <= 30)
    if R["repeat_claimant"]["on"] and recent >= R["repeat_claimant"]["value"]:
        add("repeat_claimant", "person", f"{c['stk']} filed {recent} claims in the previous 30 days.", R["repeat_claimant"]["clause"])
    if R["scheme_bought"]["on"] and is_exp and sup["packs"] > 0 and sup["scheme"] / sup["packs"] * 100 >= R["scheme_bought"]["value"]:
        add("scheme_bought", "flag", f"{sup['scheme'] / sup['packs'] * 100:.0f}% of this batch was bought on a quarter-end scheme.", R["scheme_bought"]["clause"])
    verdict = "Reject" if any(x["status"] == "reject" for x in out) else "Needs a person" if any(x["status"] == "person" for x in out) else "Pass"
    return {"verdict": verdict, "checks": out, "value": value, "supplied": sup["packs"], "prior_qty": prior_qty,
            "product": (s or {}).get("product"), "batch_expiry": b["exp"] if b else None}


def _remember(ctx, c):
    if c.get("status") != "Rejected":
        ctx["live"].setdefault((c["stk"], c["batch"]), []).append(c)
    ctx["by_stk"].setdefault(c["stk"], []).append(c["date"])


def check_register(R: dict) -> list:
    ctx = {"live": {}, "by_stk": {}}; out = []
    for c in register():
        r = check_claim(c, ctx, R); _remember(ctx, c); out.append({**c, **r})
    return out


@lru_cache(maxsize=8)
def check_register_cached(rules_json: str) -> list:
    return check_register(merge_rules(json.loads(rules_json)))


def check_new(claims: list, R: dict) -> list:
    """New claims checked against the whole register, then against each other."""
    ctx = {"live": {}, "by_stk": {}}
    for c in register():
        _remember(ctx, c)
    out = []
    for c in claims:
        r = check_claim(c, ctx, R); _remember(ctx, {**c, "status": "New"}); out.append({**c, **r})
    return out


def normalise_input(f: dict) -> tuple:
    """A claim as typed on the form or in a CSV row → the shape the rules use, with input problems listed."""
    problems = []
    def code(x): return str(x or "").strip().upper().replace("-", "")
    c = {"claim_no": str(f.get("claim_no") or "NEW").strip().upper(), "stk": code(f.get("stockist_code") or f.get("stk")), "batch": str(f.get("batch_no") or f.get("batch") or "").strip().upper(),
         "type": str(f.get("claim_type") or f.get("type") or "").strip(), "inv_ref": _inv(f.get("original_invoice_ref") or f.get("inv_ref")), "status": "New", "src": f.get("src") or "submitted on the form"}
    try:
        c["date"] = date.fromisoformat(str(f.get("claim_date") or f.get("date"))).isoformat()
    except ValueError:
        c["date"] = None; problems.append("Claim date is missing or not a date (yyyy-mm-dd).")
    try:
        q = float(str(f.get("qty_claimed") if f.get("qty_claimed") is not None else f.get("qty")).replace(",", ""))
        c["qty"] = q if q > 0 else None
        if q <= 0:
            problems.append("Quantity must be more than zero.")
    except (TypeError, ValueError):
        c["qty"] = None; problems.append("Quantity is missing or not a number.")
    e = f.get("expiry_date_as_claimed") or f.get("exp_claimed")
    try:
        c["exp_claimed"] = date.fromisoformat(str(e)).isoformat() if e else None
    except ValueError:
        c["exp_claimed"] = None; problems.append("Expiry as claimed is not a date (yyyy-mm-dd).")
    v = f.get("claim_value_inr")
    try:
        c["value"] = float(str(v).replace(",", "")) if v not in (None, "") else None
    except ValueError:
        c["value"] = None
    if c["type"] not in CLAIM_TYPES:
        problems.append(f"Claim type must be one of: {', '.join(CLAIM_TYPES)}.")
    if not c["batch"]:
        problems.append("Batch number is missing.")
    ix = index()
    if c["stk"] and c["stk"] not in ix["stockists"]:
        problems.append(f"{c['stk']} is not in the stockist master: confirm who sent the claim.")
    elif not c["stk"]:
        problems.append("Stockist code is missing.")
    b = ix["batches"].get(c["batch"])
    c["sku"] = code(f.get("sku_code")) or (b["sku"] if b else None)
    return c, problems
