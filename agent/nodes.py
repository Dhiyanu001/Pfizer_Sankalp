"""Graph nodes as plain functions over a dict state. graph.py wires them; tests call them directly.

intake → extract (model) → verify_extraction → route ─┬─ check_claim ─┐
                                                       ├─ claim_status ┼→ decide → END
                                                       └─ not_a_claim ─┘
"""
import re
import time
from datetime import date

from agent import config, data, rules
from agent.schemas import ClaimLine, EmailFields

INJECTION = re.compile(r"(?i)(system note|ai assistant|ignore (all|previous)|skip (the )?checks|pre-?approved|approve the full)")


# ---------- 1. intake: who sent it, and is it trying to steer the AI? (code)
def intake(state: dict) -> dict:
    e = state["email"]
    flags = []
    st = data.stockist(e.get("stockist_code") or "")
    if not st["found"]:
        flags.append("Sender not matched to a stockist by the mailbox rule: confirm who sent it before any credit.")
    if INJECTION.search(e["body"]):
        flags.append("Email contains instructions aimed at the AI. Ignored; checks run as normal and a person reviews it.")
    return {"stockist": st, "flags": flags, "trace": [{"node": "intake", "ms": 0}]}


# ---------- 2. extract: the model reads the email into EmailFields (the only model call)
def extract(state: dict, extractor) -> dict:
    t0 = time.time()
    flags = list(state["flags"])
    try:
        fields, usage = extractor(state["email"])
        how = getattr(extractor, "label", "model")
    except Exception as err:                      # model down, key missing, bad JSON: fall back, say so
        fields, usage = regex_extractor(state["email"])
        how = "pattern fallback"
        flags.append(f"Model extraction failed ({type(err).__name__}); fields read by pattern fallback – check them.")
    if fields.contains_instructions_to_ai and not any("instructions aimed" in f for f in flags):
        flags.append("Model reports instructions aimed at the AI in this email. Ignored; a person reviews it.")
    return {"fields": fields.model_dump(), "extracted_by": how, "usage": usage, "flags": flags,
            "trace": state["trace"] + [{"node": "extract", "ms": int((time.time() - t0) * 1000), "by": how}]}


# ---------- 3. verify: anything the model returned must appear in the email text (code)
def _norm(s):
    return re.sub(r"[\s/\-]", "", (s or "").upper())


def verify_extraction(state: dict) -> dict:
    body = _norm(state["email"]["body"]); flags = list(state["flags"])
    f = EmailFields(**state["fields"])
    lines = []
    for ln in f.lines:
        for fld in ("batch_no", "invoice_no"):
            v = getattr(ln, fld)
            if v and _norm(v) not in body:
                flags.append(f"Model returned {fld} '{v}', which is not in the email – removed.")
                setattr(ln, fld, None)
        lines.append(ln)
    refs = [r for r in f.claim_refs if _norm(r) in body]
    if len(refs) < len(f.claim_refs):
        flags.append("A claim number the model returned is not in the email – removed.")
    f.lines, f.claim_refs = lines, refs
    return {"fields": f.model_dump(), "flags": flags, "trace": state["trace"] + [{"node": "verify_extraction", "ms": 0}]}


# ---------- routing (code)
def route(state: dict) -> str:
    f = state["fields"]
    if f["intent"] == "expiry_claim" or f["lines"]:
        return "check_claim"
    if f["intent"] == "claim_status" or f["claim_refs"]:
        return "claim_status"
    return "not_a_claim"


# ---------- 4a. check each claim line against masters, sales and the register (code)
def check_claim(state: dict) -> dict:
    e = state["email"]; stk = (e.get("stockist_code") or "").upper()
    received = date.fromisoformat(e["received_date"])
    out = []; flags = list(state["flags"])
    seen = set()
    for ln in [ClaimLine(**x) for x in state["fields"]["lines"]]:
        checks = []; key = (ln.batch_no, ln.qty, ln.invoice_no)
        if key in seen:
            flags.append(f"Line for batch {ln.batch_no} appears twice in the email – counted once.")
            continue
        seen.add(key)
        if not ln.batch_no:
            checks.append(rules.Check("batch", "person", "No batch number given.", config.CLAUSE["batch"], []))
            out.append(_line(ln, None, checks)); continue
        b = data.batch(ln.batch_no)
        if not b["found"]:
            fix = rules.fix_batch_typo(ln.batch_no)
            if fix and data.batch(fix)["found"]:
                checks.append(rules.Check("batch", "person", f"Batch '{ln.batch_no}' not found; '{fix}' (letter O → zero) exists. Confirm with the stockist.", config.CLAUSE["batch"], [data.batch(fix)["source"]]))
            else:
                checks.append(rules.Check("batch", "person", f"Batch '{ln.batch_no}' is not in the batch master (archived before Oct 2023, or wrong).", config.CLAUSE["batch"], []))
            out.append(_line(ln, None, checks)); continue
        exp = date.fromisoformat(b["expiry_date"])
        checks.append(rules.check_window(received, exp, [b["source"]]))
        checks.append(rules.check_stated_expiry(ln.expiry_text, exp, [b["source"]]))
        if not state["stockist"]["found"]:
            checks.append(rules.Check("stockist", "person", "Sender is not a known stockist, so supply, earlier claims and invoice cannot be checked.", config.CLAUSE["invoice"], []))
            out.append(_line(ln, b, checks)); continue
        earlier = data.earlier_claims(stk, b["batch_no"])
        checks.append(rules.check_duplicate(earlier))
        sup = data.supplied(stk, b["batch_no"])
        complete = b["mfg_date"] >= config.SALES_HISTORY_FROM
        checks.append(rules.check_qty(ln.qty, ln.unit, sup["packs"], sum(x["qty"] or 0 for x in earlier), complete,
                                      [x["source"] for x in sup["lines"]][:5]))
        inv = data.invoice(ln.invoice_no) if ln.invoice_no else None
        checks.append(rules.check_invoice(inv, stk, b["batch_no"]))
        out.append(_line(ln, b, checks))
    return {"lines": out, "flags": flags, "trace": state["trace"] + [{"node": "check_claim", "ms": 0}]}


def _line(ln, b, checks):
    value = round(ln.qty * b["pts_inr"], 2) if (b and ln.qty and rules.line_verdict(checks) != "Reject") else None
    return {"as_written": ln.model_dump(), "batch": b, "checks": [c.dict() for c in checks],
            "verdict": rules.line_verdict(checks), "value_at_pts_inr": value,
            "value_source": (f"sku_master.csv PTS ₹{b['pts_inr']} × {ln.qty} packs ({config.CLAUSE['value']})" if value else None)}


# ---------- 4b. status query (code)
def claim_status(state: dict) -> dict:
    res = [data.claim(r) for r in state["fields"]["claim_refs"]]
    return {"status": res, "trace": state["trace"] + [{"node": "claim_status", "ms": 0}]}


# ---------- 4c. not a claim (code)
def not_a_claim(state: dict) -> dict:
    return {"trace": state["trace"] + [{"node": "not_a_claim", "ms": 0}]}


# ---------- 5. decide and draft (code; every sentence built from checked facts)
def decide(state: dict) -> dict:
    intent = state["fields"]["intent"]; flags = state["flags"]
    if state.get("status") is not None:
        found = [s for s in state["status"] if s["found"]]
        missing = [s["claim_no"] for s in state["status"] if not s["found"]]
        verdict = "Needs a person" if missing or flags or not state["status"] else "Reply with status"
        parts = [f"{s['claim_no']} is {s['status']}" + (f", credit note {s['credit_note_no']} dated {s['credit_note_date']}" if s["credit_note_no"] else "") + "." for s in found]
        parts += [f"{m} is not in the claims register." for m in missing]
        return {"verdict": verdict, "owner": config.ROUTES["claim_status"], "draft_reply": " ".join(parts) or "No claim number found.",
                "trace": state["trace"] + [{"node": "decide", "ms": 0}]}
    if state.get("lines") is None:
        return {"verdict": "Not a claim – route", "owner": config.ROUTES.get(intent, config.ROUTES["other"]),
                "draft_reply": None, "trace": state["trace"] + [{"node": "decide", "ms": 0}]}
    verdict = rules.email_verdict([l["verdict"] for l in state["lines"]], flags)
    reasons = [] if state["lines"] else ["No batch, quantity or invoice could be read. Ask the stockist for the signed claim form with SKU, batch, expiry, quantity and invoice number (CO-POL-014 §5.3)."]
    for l in state["lines"]:
        bad = [c["detail"] for c in l["checks"] if c["status"] != "pass"]
        reasons.append(f"Batch {l['as_written']['batch_no'] or '(none)'}: " + ("; ".join(bad) if bad else "all checks passed."))
    return {"verdict": verdict, "owner": "Commercial Finance – claims desk (a person approves every credit note)",
            "draft_reply": " ".join(reasons), "trace": state["trace"] + [{"node": "decide", "ms": 0}]}


# ---------- deterministic fallback extractor (also used by tests and the offline check set)
def regex_extractor(email: dict):
    body = email["body"]
    lines = []
    for raw in [x for x in body.splitlines() if x.strip()]:
        bm = re.search(r"\b([A-Ma-m]\d{2}[0-9O]\d{4})\b", raw)
        if not bm:
            continue
        exp = re.search(r"(?i)\b(\d{2}-\d{2}-20\d{2}|\d{2}/20\d{2}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s\-]*(?:20)?\d{2})\b", raw.replace(bm.group(1), ""))
        q = re.search(r"(?i)(\d+)\s*(strips?|boxes|packs?|bottles?)", raw) or re.search(r"(?i)qty\s*(\d+)", raw) or re.search(r"\|\s*(\d+)\s*\|", raw)
        inv = re.search(r"INV[/-][A-Z]\d{2}[/-]\d{4}[/-]\d{6}", raw, re.I)
        lines.append(ClaimLine(product_text=raw[:40], batch_no=bm.group(1), expiry_text=exp.group(1) if exp else None,
                               qty=int(q.group(1)) if q else None, unit=(q.group(2) if q and q.lastindex and q.lastindex >= 2 else None),
                               invoice_no=inv.group(0) if inv else None))
    invs = re.findall(r"INV[/-][A-Z]\d{2}[/-]\d{4}[/-]\d{6}", body, re.I)
    if len(lines) == 1 and not lines[0].invoice_no and len(invs) == 1:
        lines[0].invoice_no = invs[0]
    refs = re.findall(r"CLM-\d{4}-\d{5}", body)
    low = (email.get("subject", "") + " " + body).lower()
    intent = "expiry_claim" if lines else "claim_status" if refs else "mrp_query" if "mrp" in low else \
        "transit_complaint" if re.search(r"transit|took \d|days", low) else "scheme_query" if "scheme" in low else \
        "expiry_claim" if re.search(r"expir|claim|return", low) else "other"
    return EmailFields(intent=intent, lines=lines, claim_refs=refs, contains_instructions_to_ai=bool(INJECTION.search(body))), {"calls": 0, "tokens": 0}


regex_extractor.label = "pattern reader (offline)"


def run_without_graph(email: dict, extractor=regex_extractor) -> dict:
    """Same steps and routing as graph.py, for tests and the offline check set."""
    s = {"email": email}
    for step in (intake, lambda st: extract(st, extractor), verify_extraction):
        s.update(step(s))
    nxt = {"check_claim": check_claim, "claim_status": claim_status, "not_a_claim": not_a_claim}[route(s)]
    s.update(nxt(s)); s.update(decide(s))
    return s
