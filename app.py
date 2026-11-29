"""FastAPI entrypoint. Routes only; logic lives in agent/.
Local: uvicorn app:app --reload   →  http://127.0.0.1:8000

Planning tabs (agent/graph.py): /api/plan, /api/monthly, /api/forward, /api/distributors, /api/scenario.
Supply desk (P1, agent/supply_graph.py): /api/supply-desk (unfilled orders, allocation shares, proposed moves; no model).
Weekly digest: /api/digest (read-only, one section per owner), /api/data-log, and the append-only action log /api/action, /api/actions.
Claims desk (agent/claims_graph.py; ADR 0002, 0012, 0013): /api/claims, /api/emails, /api/claim/register,
/api/claim/email, /api/stockists, /api/intake/*, /api/decision, /api/source, /api/watch.
New claims and the audit log: Postgres when DATABASE_URL is set (agent/pg.py), else data/*.jsonl."""
import json
import os
import uuid
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, BeforeValidator, Field

from agent import claim_rules as cr, claims_graph, data, forward as fw, monthly as mo, planning, store, tools
from agent.audit import decision_lock, decisions_on, find_recommendation, log_kept, record_decision, subject_of
from agent.claim_nodes import _letter
from agent.graph import run as _plan_run
from agent import actionlog
from agent.digest import build_digest, data_fixes
from agent.supply_graph import run_supply
from agent.watch import TAB_VIEWS

app = FastAPI(title="Project Sankalp pilot")
ROOT = Path(__file__).resolve().parent
PLAN_MODES = ("plan", "monthly", "forward", "scenario")


def run(mode: str, *args, **payload):
    """Both graphs are called `run`: planning modes go to agent/graph.py, claims entries
    (register, email, form, watch) to agent/claims_graph.py. Keeps both sets of routes as written."""
    return _plan_run(mode, **payload) if mode in PLAN_MODES else claims_graph.run(mode, *args, **payload)


# Text from a person is trimmed BEFORE its length is checked, so "    " is empty, not a name (QA B5, B6).
Text = Annotated[str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v)]


SECURITY_HEADERS = {  # QA 21 Nov 2026 (D-01). vercel.json sets the same for files the CDN serves.
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    # This repo's page loads Hanken Grotesk from Google Fonts: its stylesheet and font files are allowed, nothing else.
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                               "font-src 'self' https://fonts.gstatic.com; "
                               "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
}


@app.middleware("http")
async def limit_body(request: Request, call_next):
    size = request.headers.get("content-length")
    if size and size.isdigit() and int(size) > MAX_BODY_BYTES:
        response = JSONResponse({"error": f"Request over {MAX_BODY_BYTES // 1024} KB"}, status_code=413)
    else:
        response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    return response

OUTPUT_KEYS = ("route", "lines", "explanation", "reply", "status_facts", "digest", "watch",
               "citations", "errors", "usage", "audit_id", "read_by")
MAX_BODY_BYTES = 64 * 1024  # a claim request is a claim number or an email id; nothing near this


def _out(state: dict) -> dict:
    """What the page sees. Records stay server-side; dates become strings."""
    return json.loads(json.dumps({k: state.get(k) for k in OUTPUT_KEYS}, default=str))


def _guard(fn, *args):
    try:
        return _out(fn(*args))
    except ValueError as err:  # missing key or bad input: say so instead of a bare 500
        return JSONResponse({"error": str(err)}, status_code=503)
    except FileNotFoundError as err:
        return JSONResponse({"error": str(err)}, status_code=500)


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


class PlanReq(BaseModel):
    question: str = ""
    form: dict = {}
    extra: list = []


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


@app.post("/api/plan")
def plan(req: PlanReq):
    out = run("plan", question=req.question, form=req.form, extra=req.extra)
    return clean({k: out.get(k) for k in ("verdict", "summary", "params", "parsed_by", "explained_by", "flags", "problems", "facts", "table", "history", "by_cfa",
                                          "snapshot", "rates", "usage", "trace", "seconds")})


@app.post("/api/monthly")
def monthly_pack():
    out = run("monthly")
    return clean({k: out.get(k) for k in ("verdict", "summary", "as_of", "for_month", "dispatch", "hold", "expiry", "scheme", "claims", "fefo", "trace", "seconds")})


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


# --- Supply desk (P1) ----------------------------------------------------------------
@app.get("/api/supply-desk")
def supply_desk():
    """P1: unfilled orders, allocation shares vs what stockists order, and proposed moves of spare stock through the CDC.
    Plain code, no model. Proposals only: Kavita Rao approves any move or change of shares."""
    return JSONResponse(jsonable_encoder(run_supply()))


# --- Weekly digest and action log ----------------------------------------------------
@app.get("/api/digest")
def digest_api():
    """One short section per owner from the Supply desk and Monthly actions results. Read-only; nothing is stored or sent."""
    return JSONResponse(jsonable_encoder(build_digest()))


@app.get("/api/data-log")
def data_log():
    """What the loader fixes in the raw extracts, counted per file and kind of fix."""
    return JSONResponse(jsonable_encoder(data_fixes()))


class Step(BaseModel):
    desk: str                           # claim | stock | schemes | supply
    step: str                           # one of actionlog.STEPS[desk]
    by: Text = Field(min_length=1, max_length=80)
    ref: Text = Field("", max_length=200)   # what it is about: a batch, SKU, stockist, move or claim number
    note: Text = Field("", max_length=1000)


@app.post("/api/action")
def record_action(body: Step):
    """Record a step a person took. Append-only; the tool never takes the step itself. Stored in a plain file (on Vercel /tmp: lost on a cold start)."""
    try:
        e = actionlog.append(body.desk, body.step, body.by, body.ref, body.note)
    except ValueError as err:
        return JSONResponse({"error": str(err)}, status_code=422)
    except OSError as err:
        return JSONResponse({"error": f"action log not writable: {err.__class__.__name__}"}, status_code=503)
    return {"recorded": True, "entry": e, "durable": actionlog.durable()}


@app.get("/api/actions")
def actions(limit: int = Query(100, ge=1, le=500), desk: str | None = None):
    """The latest steps first, a check that the hash chain is unbroken, and the allowed steps per desk."""
    return {"entries": actionlog.read(limit, desk), "chain": actionlog.verify(), "durable": actionlog.durable(), "steps": actionlog.STEPS}


# --- Claims desk ---------------------------------------------------------------------
@app.get("/api/claims")
def list_claims(status: str = "Pending", limit: int = Query(100, ge=1, le=1000)):
    df = tools.table("expiry_claims.csv")
    df = df[df["status"] == status].sort_values("claim_date").head(limit).copy()
    df["stockist_name"] = df["stockist_code"].map(_names("stockist_master.csv", "stockist_code", "stockist_name"))
    df["product"] = df["sku_code"].map(_names("sku_master.csv", "sku_code", "product_description"))
    for col in ("claim_date", "expiry_date_as_claimed"):
        df[col] = df[col].dt.strftime("%Y-%m-%d").fillna("")
    return json.loads(df[["claim_no", "claim_date", "stockist_code", "stockist_name", "sku_code", "product",
                          "batch_no", "qty_claimed", "claim_value_inr", "claim_type", "cnf_code",
                          "original_invoice_ref", "expiry_date_as_claimed"]].to_json(orient="records", date_format="iso"))


def _names(file: str, key: str, name: str) -> dict:
    t = tools.table(file)
    return dict(zip(t[key], t[name]))


@app.get("/api/emails")
def list_emails():
    """The mailbox, newest first, with the body so the page can show the email beside the result."""
    df = tools.table("claim_emails.csv").sort_values(["received_date", "email_id"], ascending=[False, True]).copy()
    df["received_date"] = df["received_date"].dt.strftime("%Y-%m-%d")
    return json.loads(df[["email_id", "received_date", "from_name", "stockist_code_by_mailbox_rule", "subject",
                          "body"]].to_json(orient="records"))


class RegisterClaim(BaseModel):
    claim_no: str


@app.post("/api/claim/register")
def claim_register(body: RegisterClaim):
    df = tools.table("expiry_claims.csv")
    hit = df[df["claim_no"] == body.claim_no.strip()]
    if hit.empty:
        raise HTTPException(404, f"Claim {body.claim_no} not in the register")
    return _guard(run, "register", hit.iloc[0].to_dict())


class EmailClaim(BaseModel):
    email_id: str


@app.post("/api/claim/email")
def claim_email(body: EmailClaim):
    df = tools.table("claim_emails.csv")
    hit = df[df["email_id"] == body.email_id.strip()]
    if hit.empty:
        raise HTTPException(404, f"Email {body.email_id} not found")
    return _guard(run, "email", hit.iloc[0].to_dict())


# --- New claims (ADR 0013) ------------------------------------------------------------
@app.get("/api/stockists")
def stockists():
    """For the New claim screens: the person picks the account; it is never read from text."""
    df = tools.table("stockist_master.csv")
    return json.loads(df[["stockist_code", "stockist_name", "city", "cnf_code"]].to_json(orient="records"))


class IntakeEmail(BaseModel):
    from_name: Text = Field("", max_length=120)
    stockist_code: Text | None = Field(None, max_length=20)  # from the mailbox the email came to; None = unknown
    subject: Text = Field("", max_length=300)
    body: Text = Field(min_length=1, max_length=20000)
    received_date: str | None = None


class FormLine(BaseModel):
    sku_text: str | None = Field(None, max_length=120)
    batch_no: str | None = Field(None, max_length=20)
    qty_claimed: float | None = None  # checked by rules.input_problems, so a bad value reaches a person with a reason
    claim_type: str | None = None
    invoice_ref: str | None = Field(None, max_length=40)
    expiry_text: str | None = Field(None, max_length=20)


class IntakeForm(BaseModel):
    stockist_code: str = Field(min_length=3, max_length=20)
    received_date: str | None = None
    entered_by: Text = Field(min_length=2, max_length=80)
    lines: list[FormLine] = Field(min_length=1, max_length=20)


def _stockist(code: str | None) -> dict | None:
    if not code:
        return None
    hit = tools.get_stockist(code)
    return hit["rows"][0] if hit["found"] else None


def _received(value: str | None) -> str:
    try:
        day = date.fromisoformat(value) if value else date.today()
    except ValueError:
        raise HTTPException(422, f"Date {value!r} is not YYYY-MM-DD")
    if day > date.today():
        raise HTTPException(422, "The received date cannot be in the future")
    return day.isoformat()


def _intake(entry: str, raw: dict, source: str, by: str) -> dict:
    """Check first (against the register and earlier new claims), then log every claim line
    with a claim number, then write the acknowledgement with those numbers."""
    state = run(entry, raw)
    lines = state.get("lines") or []
    numbers = []
    if state.get("email_kind") == "claim" and lines:
        for ln in lines:
            ln["audit_id"] = state.get("audit_id")
        numbers = store.register(lines, source=source, intake_ref=raw["email_id"], by=by,
                                 intake={k: raw.get(k) for k in ("from_name", "subject", "body") if raw.get(k)})
        for ln, no in zip(lines, numbers):
            ln["claim"]["claim_no"] = no
        state["reply"] = _letter(state)
    out = _out(state)
    out["registered"] = numbers
    return out


@app.post("/api/intake/email")
def intake_email(body: IntakeEmail):
    """A new email to the claims mailbox. The sender's account comes from the mailbox, not the text."""
    account = _stockist(body.stockist_code)
    if body.stockist_code and not account:
        raise HTTPException(422, f"Stockist {body.stockist_code} is not in the stockist master")
    raw = {"email_id": f"NEW-{uuid.uuid4().hex[:6].upper()}", "received_date": _received(body.received_date),
           "from_name": body.from_name or (account or {}).get("stockist_name", ""),
           "stockist_code_by_mailbox_rule": account["stockist_code"] if account else "",
           "subject": body.subject, "body": body.body}
    return _intake("email", raw, "email", "rules reader")


@app.post("/api/intake/form")
def intake_form(body: IntakeForm):
    """A new claim typed in by the claims desk or the C&F from the stockist's claim form (CO-POL-014 5.3)."""
    account = _stockist(body.stockist_code)
    if not account:
        raise HTTPException(422, f"Stockist {body.stockist_code} is not in the stockist master")
    raw = {"email_id": f"FORM-{uuid.uuid4().hex[:6].upper()}", "received_date": _received(body.received_date),
           "from_name": account["stockist_name"], "stockist_code_by_mailbox_rule": account["stockist_code"],
           "lines": [ln.model_dump() for ln in body.lines]}
    return _intake("form", raw, "form", body.entered_by.strip())


@app.get("/api/intake")
def intake_list():
    """New claims with their current status, history and due dates (10 working days to verify,
    30 days to the credit note, CO-POL-014 5.6)."""
    return json.loads(json.dumps(store.snapshot(), default=str))  # serialised copy; the cache is not changed


class StatusMove(BaseModel):
    claim_no: str
    status: Literal["Received", "Awaiting info", "Verified", "On hold", "Credit note raised", "Closed"]
    by: Text = Field(min_length=2, max_length=80)
    note: Text = Field("", max_length=1000)
    credit_note_no: Text | None = Field(None, max_length=40)


@app.post("/api/intake/status")
def intake_status(body: StatusMove):
    """Move a new claim along: verified at the CFA, credit note raised, closed. Approve and reject
    go through POST /api/decision, so they carry the recommendation and any override reason."""
    try:
        return store.move(body.claim_no, body.status, body.by.strip(), body.note, body.credit_note_no)
    except store.StoreError as err:
        raise HTTPException(409, str(err))


# --- Watch tabs ------------------------------------------------------------------------
class Watch(BaseModel):
    tab: Literal["watch", "allocation", "weekly"] = "weekly"


@app.post("/api/watch")
def watch(body: Watch):
    return _guard(run, "watch", {"views": TAB_VIEWS[body.tab]})


# --- Source-row viewer ---------------------------------------------------------------
class Source(BaseModel):
    file: str
    rows: list[int]
    offset: int = Field(0, ge=0)


@app.post("/api/source")
def source(body: Source):
    """The rows a citation points at, so a reviewer can see the record behind a number."""
    try:
        return json.loads(json.dumps(tools.source_rows(body.file, body.rows, body.offset), default=str))
    except ValueError as err:
        raise HTTPException(400, str(err))


# --- Human decision --------------------------------------------------------------------
Route = Literal["clean", "to_person", "reject", "needs_person", "already_decided", "reply"]
OVERRIDES = {("reject", "approve"), ("needs_person", "approve"), ("clean", "reject")}
MIN_REASON = 10


class Decision(BaseModel):
    audit_id: str = Field(min_length=6, max_length=64)
    decided_by: Text = Field(min_length=2, max_length=80)
    decision: Literal["approve", "reject", "hold"]
    note: Text = Field("", max_length=1000)
    recommended: Route | None = None  # used only when the server did not keep the recommendation
    claim_no: str | None = None  # a new claim in the store: its status follows the decision


@app.post("/api/decision")
def decision(body: Decision):
    with decision_lock():
        return _decide(body)


def _decide(body: Decision):
    """Every credit note is signed by a person. Nothing is auto-approved in v1.
    - An already settled claim cannot be approved: that would be a second credit.
    - Going against the recommendation (approving a reject, rejecting a clean claim) needs a
      written reason, logged as an override.
    The recommendation is taken from the server's log when it has one, not from the page.
    One decision per claim (QA B1, B2):
    - Where the server keeps its log, the audit id must be one it issued (404 otherwise).
    - A claim or email already decided, under any audit id, cannot get the same decision again
      (409). Changing the decision needs a written reason and is logged with what it changes."""
    if len(body.decided_by) < 2:
        raise HTTPException(422, "Enter the name of the person deciding")
    logged = find_recommendation(body.audit_id)
    if logged is None and log_kept() and not body.claim_no:
        raise HTTPException(404, f"No recommendation {body.audit_id} on this server; check the claim again")
    recommended = logged.get("route") if logged else body.recommended
    subject = body.claim_no or (subject_of(logged) if logged else None)
    changes = None
    if subject and not body.claim_no:
        earlier = decisions_on(subject)
        if earlier:
            last = earlier[-1]
            when = str(last.get("at", ""))[:10]
            if last["decision"] == body.decision:
                raise HTTPException(409, f"Already {last['decision']}d by {last['decided_by']} on {when}; "
                                         "a second decision would count it twice")
            if len(body.note) < MIN_REASON:
                raise HTTPException(422, f"Already {last['decision']}d by {last['decided_by']} on {when}. To change "
                                         f"it, give the reason (at least {MIN_REASON} characters)")
            changes = {"decision": last["decision"], "decided_by": last["decided_by"], "at": last.get("at")}
    if recommended == "already_decided" and body.decision == "approve":
        raise HTTPException(409, "This claim is already settled; approving it would credit it twice")
    override = (recommended, body.decision) in OVERRIDES
    if override and len(body.note) < MIN_REASON:
        raise HTTPException(422, f"Going against the recommendation ({recommended}) needs a reason of at least "
                                 f"{MIN_REASON} characters")
    if body.claim_no:
        stored = store.get(body.claim_no)
        if stored is None:
            raise HTTPException(404, f"{body.claim_no} is not a new claim in the store")
        recommended = stored.get("route") or recommended
        override = (recommended, body.decision) in OVERRIDES
        if override and len(body.note) < MIN_REASON:
            raise HTTPException(422, f"Going against the recommendation ({recommended}) needs a reason of at least "
                                     f"{MIN_REASON} characters")
        try:
            store.decide(body.claim_no, body.decision, body.decided_by, body.note, override)
        except store.StoreError as err:
            raise HTTPException(409, str(err))
    return record_decision(body.audit_id, body.decided_by, body.decision, body.note, recommended, override,
                           subject, changes)


@app.get("/")
def index():
    return FileResponse(ROOT / "public" / "index.html")


if not os.getenv("VERCEL"):
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=ROOT / "public"), name="public")
