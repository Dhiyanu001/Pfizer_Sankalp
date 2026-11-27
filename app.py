"""FastAPI entrypoint. Routes only; logic lives in agent/.
Local: uvicorn app:app --reload   →  http://127.0.0.1:8000"""
import os
from datetime import date
from pathlib import Path
from typing import Optional

import numpy as np
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

import csv
import io
import json

from agent import claim_rules as cr, data, forward as fw, monthly as mo, planning
from agent.graph import run

app = FastAPI(title="Project Sankalp pilot")
ROOT = Path(__file__).resolve().parent


def clean(o):
    """numpy → plain JSON types, recursively."""
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return None if np.isnan(o) else float(o)
    if isinstance(o, float) and o != o:
        return None
    return o


class EmailIn(BaseModel):
    from_name: str = ""
    stockist_code: str = ""
    subject: str = ""
    body: str
    received_date: Optional[str] = None


class CheckReq(BaseModel):
    email_id: Optional[str] = None
    email: Optional[EmailIn] = None


class PlanReq(BaseModel):
    question: str = ""
    form: dict = {}
    extra: list = []


class ClaimReq(BaseModel):
    claim: dict
    rules: dict = {}


class BatchReq(BaseModel):
    csv: str
    rules: dict = {}


class RegisterReq(BaseModel):
    rules: dict = {}
    verdict: str = ""
    status: str = ""
    rule: str = ""
    q: str = ""
    limit: int = 300


class RulesReq(BaseModel):
    rules: dict = {}


class ScenarioReq(BaseModel):
    scenario: dict


@app.get("/api/health")
def health():
    return {"ok": True, "model_key_set": bool(os.getenv("OPENROUTER_API_KEY")), "emails": len(data.emails()), "data_end": planning.data_end().date().isoformat()}


@app.get("/api/meta")
def meta():
    sku = data.tables()["sku"]; st = data.tables()["st"]
    return {"data_end": planning.data_end().date().isoformat(), "skus": [{"code": r.sku_code, "name": r.product_description, "ta": r.therapy_area} for r in sku.itertuples()],
            "tas": sorted(sku.therapy_area.unique().tolist()), "stockists": [{"code": r.stockist_code, "name": r.stockist_name, "city": r.city} for r in st.itertuples()],
            "rules": cr.DEFAULT_RULES,
            "cfas": [{"code": c, "city": n} for c, n in {"CF-N01": "Gurugram", "CF-N02": "Lucknow", "CF-E01": "Kolkata", "CF-W01": "Bhiwandi", "CF-S01": "Chennai", "CF-S02": "Hyderabad"}.items()]}


@app.get("/api/emails")
def emails():
    return [{k: e[k] for k in ("email_id", "received_date", "from_name", "stockist_code", "subject")} for e in data.emails()]


@app.post("/api/check")
def check(req: CheckReq):
    if req.email_id:
        e = next((x for x in data.emails() if x["email_id"] == req.email_id), None)
        if e is None:
            return JSONResponse({"error": f"{req.email_id} not found"}, status_code=404)
    elif req.email and req.email.body.strip():
        e = req.email.model_dump(); e["email_id"] = "PASTED"; e["source"] = "pasted by user"
        e["received_date"] = e["received_date"] or date.today().isoformat()
    else:
        return JSONResponse({"error": "Send an email_id or an email with a body."}, status_code=400)
    out = run("claims", email=e)
    return clean({k: out.get(k) for k in ("email", "stockist", "verdict", "owner", "draft_reply", "flags", "fields", "extracted_by", "lines", "status", "usage", "trace", "seconds")})


@app.post("/api/plan")
def plan(req: PlanReq):
    out = run("plan", question=req.question, form=req.form, extra=req.extra)
    return clean({k: out.get(k) for k in ("verdict", "summary", "params", "parsed_by", "explained_by", "flags", "problems", "facts", "table", "history", "by_cfa",
                                          "snapshot", "rates", "usage", "trace", "seconds")})


@app.post("/api/monthly")
def monthly_pack():
    out = run("monthly")
    return clean({k: out.get(k) for k in ("verdict", "summary", "as_of", "for_month", "dispatch", "hold", "expiry", "scheme", "claims", "fefo", "trace", "seconds")})


@app.post("/api/claim")
def claim(req: ClaimReq):
    """Submit one claim: instant verdict under the claims policy (graph: claim branch)."""
    out = run("claim", claim=req.claim, rules=req.rules)
    return clean({k: out.get(k) for k in ("verdict", "summary", "draft_reply", "checks", "result", "claim_norm", "problems", "trace", "seconds")})


@app.post("/api/claims/batch")
def claims_batch(req: BatchReq):
    """Many claims in the register's CSV layout, checked against the register and each other (same rules as /api/claim)."""
    rows = list(csv.DictReader(io.StringIO(req.csv.strip())))
    if not rows or "claim_date" not in rows[0] or "batch_no" not in rows[0]:
        return JSONResponse({"error": "Columns don't match the claims register (need claim_no, claim_date, stockist_code, batch_no, qty_claimed, claim_type…)."}, status_code=400)
    R = cr.merge_rules(req.rules); known = {c["claim_no"] for c in cr.register()}; good, bad = [], []
    for i, r in enumerate(rows):
        c, problems = cr.normalise_input({**r, "src": f"uploaded line {i + 2}"})
        if c["claim_no"] in known:
            continue
        (bad if problems else good).append((c, problems))
    res = cr.check_new([c for c, _ in good], R) + [{**c, "verdict": "Needs a person", "checks": [{"rule": "input", "status": "person", "detail": " ".join(p), "clause": "CO-POL-014 §5.3", "evidence": []}], "value": None} for c, p in bad]
    return clean({"results": res, "skipped_existing": len(rows) - len(good) - len(bad)})


@app.post("/api/register")
def register(req: RegisterReq):
    """The whole claims register re-checked in date order under the given rules; filtered rows plus totals."""
    reg = cr.check_register_cached(json.dumps(req.rules or {}, sort_keys=True))
    summary = {v: {"n": sum(1 for c in reg if c["verdict"] == v), "credited_n": sum(1 for c in reg if c["verdict"] == v and c["status"] == "Credited"),
                   "credited_value": sum(c.get("value") or 0 for c in reg if c["verdict"] == v and c["status"] == "Credited")} for v in ("Reject", "Needs a person", "Pass")}
    q = req.q.strip().upper()
    rows = [c for c in reg if (not req.verdict or c["verdict"] == req.verdict) and (not req.status or c["status"] == req.status)
            and (not req.rule or any(x["rule"] == req.rule and x["status"] != "pass" for x in c["checks"])) and (not q or q in f"{c['claim_no']} {c['stk']} {c['batch']}")]
    rows.sort(key=lambda c: -(c.get("value") or 0))
    rules_seen = sorted({x["rule"] for c in reg for x in c["checks"] if x["status"] != "pass"})
    return clean({"summary": summary, "count": len(rows), "value": sum(c.get("value") or 0 for c in rows), "rows": rows[:max(1, min(req.limit, 1000))], "rules_seen": rules_seen})


@app.post("/api/forward")
def forward(req: RulesReq):
    """Outlook, expiry radar, centres, revenue, suggestions and C&F health (graph: forward branch)."""
    out = run("forward", rules=req.rules)
    return clean({k: out.get(k) for k in ("headline", "outlook", "series", "radar", "centres", "revenue", "suggestions", "seasons", "health", "trace", "seconds")})


@app.post("/api/distributors")
def distributors(cnf: str, req: RulesReq):
    reg = cr.check_register_cached(json.dumps(req.rules or {}, sort_keys=True))
    return clean({"cnf": cnf, "rows": fw.distributors(cnf, reg, mo.scheme_guard())})


@app.post("/api/scenario")
def scenario(req: ScenarioReq):
    """Price rise, new outlet, e-pharmacy or medical rep (graph: scenario branch)."""
    out = run("scenario", scenario=req.scenario)
    return clean({k: out.get(k) for k in ("verdict", "summary", "result", "trace", "seconds")})


@app.get("/")
def index():
    return FileResponse(ROOT / "public" / "index.html")


if not os.getenv("VERCEL"):
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=ROOT / "public"), name="public")
