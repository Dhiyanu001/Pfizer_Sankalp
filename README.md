# Project Sankalp – LangGraph pilot

Two LangGraph workflows behind a dashboard-style app: the planning graph (`agent/graph.py`, four branches) and the claims desk graph (`agent/claims_graph.py`). Every number comes from the data extracts through plain Python; the model only reads text and explains, and is checked.

| Tab | User | Decision | Graph branch | Problem (discovery note) |
|---|---|---|---|---|
| **Outlook** | Leadership, monthly | *The year ahead*: revenue, short-dated stock, write-off and lost orders. *Diagnosis*: the four problems sized, with the evidence charts | forward | all four |
| **Claims desk** | Commercial Finance, daily | Pending register claims and mailbox emails in one inbox; new claims by email or form, numbered and tracked to the credit note; eight checks, a recommendation and the source rows; a person approves or rejects | claims graph | #4 unchecked claims |
| **Planner** | Demand Planning, monthly | Forecast, C&F shares, dispatch; scheme choice vs expiry; scenarios added from Growth | plan | #2 frozen shares, #1 schemes |
| **Expiry radar** | Supply Chain | Six-axis risk per C&F, donuts (stock by shelf life, claims, demand), distributors per centre, batches crossing 60% shelf life | forward | #1, #3 Kolkata FEFO |
| **Revenue & growth** | Sales, Finance | Price rise within DPCO limits, seasonal plan, new stockist / hospital / medical store, e-pharmacy, medical rep | scenario | revenue |
| **Monthly actions** | Supply Chain, Sales, Finance | Six action lists with CSVs | monthly | #1–#4 |

## The planning graph (`agent/graph.py`)
```
START ─ route(mode) ─┬─ plan:    plan_parse (MODEL, only if a question is typed) → plan_validate → ┬ plan_run → plan_explain (MODEL, number-checked) → END
                     │                                                                             └ plan_refuse → END
                     ├─ monthly: monthly_start → m_dispatch | m_hold | m_expiry | m_fefo | m_scheme | m_claims (parallel) → m_assemble → END
                     ├─ forward: f_outlook → f_radar | f_centres | f_revenue | f_suggest | f_health (parallel) → f_assemble → END
                     └─ scenario: s_start → ┬ s_price | s_outlet | s_epharmacy | s_medrep → s_explain → END
                                            └ s_refuse → END
```

| Node | Code or model | Why |
|---|---|---|
| route(mode) | code | The tab decides the branch; no model needed |
| plan_parse | **model**, structured output (`PlanParams`) – skipped when the form is used | Free-text question → fixed settings |
| plan_validate | code | Unknown SKU, off-topic or unreadable question → "Needs a person"; out-of-range numbers clamped and flagged |
| plan_run | code | Seasonal forecast × C&F shares; dispatch per Sch.2 §2.2; expected expiry by scheme choice |
| plan_explain | **model**, then a code check | 3 sentences from FACTS only; any number not in FACTS → replaced by a template |
| m_* (6 nodes) | code, in parallel | Independent checks, one state key each |
| f_* (7 nodes) | code, parallel after f_outlook | Batch-level expiry outlook at outward rate (newest-first where FEFO is broken), radar, centre donuts, revenue, suggestions, health |
| s_* | code, template summary | Price (DPCO para 16(2) WPI 0.64956% / para 20 10% cap), outlet analogue, e-pharmacy, medical rep |

Model calls per request: planner 0–2; monthly, forward, scenario 0. Shown on screen with tokens and seconds.

## Claims desk (`agent/claims_graph.py`, tab "Claims desk")
Copied from the Project Sankalp claims pilot (its ADRs 0002, 0004, 0006, 0007, 0012, 0013); the page is the
React `ClaimsDesk` component, built from `frontend/` into `public/claims/` and mounted in this page's tab.
- **Pending claims** from the register, and **claim emails** from the mailbox.
- **New claims** can be pasted as an email or entered on a form. They get a claim number and are
  tracked through to the credit note.
- Each claim shows the eight checks, the recommendation, the clause behind it and the source rows.
- **Approve / Reject.** Going against the recommendation needs a written reason.

All eight checks run on every claim line (`agent/rules.py`, thresholds in `agent/policy.py`):

| # | Check | Rule | On failure |
|---|---|---|---|
| 1 | duplicate | same stockist, batch and quantity already claimed (CF 2.6.3) | reject |
| 2 | window | expiry claims within 90 days after expiry; breakage or short within 7 days of invoice (RP 5.2); near-expiry over 90 days before expiry | reject if late; a person if early |
| 3 | supplied | batch billed to this stockist before the claim (RP 5.5) | reject |
| 4 | quantity | total claimed ≤ packs supplied, including free goods (RP 5.5) | a person |
| 5 | invoice_ref | present, and shows this batch to this stockist (RP 5.3, 5.4) | a person |
| 6 | batch | exists; product and expiry match; batches before Oct 2023 can't be verified | a person |
| 7 | value | value = quantity × PTS (RP 5.7) | a person |
| 8 | cfa | returned to the C&F that billed the stock (CO-POL-014 5.1) | a person |

The rules read `data/clean/` (built from `data/raw/` by `scripts/build_tables.py`); the planning tabs read `data/*.csv`.
Model calls: 0 for every register claim and all 30 mailbox emails; the model is only a fallback reader.

**Where new claims and decisions are kept.** With `DATABASE_URL` (or `POSTGRES_URL`) set, in Postgres
(`agent/pg.py`), in two append-only tables that hold the same JSON records as the files, one per row:
- `claim_events` (`agent/store.py`): `registered`, `checked`, `status`, `decision`
- `audit_log` (`agent/audit.py`): every `recommendation` and every person's `decision`

Rows are never updated or deleted. "One decision per claim" and "one status move at a time" hold across
servers through transactions with `pg_advisory_xact_lock`. Without `DATABASE_URL`: `data/claims_store.jsonl`
and `data/audit_log.jsonl` (gitignored), with file locks, as in the source.

## Accuracy bar
- **Every number has a source**: claim checks list the clause and CSV lines; monthly rows carry their snapshot or register line; the planner states its snapshot date and method.
- **Nothing invented**: unknown batch/SKU/claim → "Needs a person" or "not found"; a model output that is not in the email, or a summary number not produced by code, is removed.
- **Check sets**: `tests/check_set.json` – agreed answers for all 30 mailbox emails and 8 register claims; any rule change must keep `pytest -q tests/test_check_set.py` green. `checks/plan_questions.csv` – 7 planner questions with the expected settings (run with the live model).
- **Claims figures** (`python -m agent.backtest`): back-test Rs 21.9 L, Rs 22.12 L live, Rs 7.37 L pending, Rs 11.2 L credited twice; one yearly leakage figure Rs 22.80 L.

## Run locally
```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                     # add your OpenRouter key
python scripts/build_tables.py           # data/raw -> data/clean (committed; re-run after raw changes)
pytest -q                                # offline; live model tests: pytest -q -m live
python checks/run_plan_checks.py         # planner question set, live model
uvicorn app:app --reload                 # http://127.0.0.1:8000
cd frontend && npm install && npm run build   # after a claims-desk frontend change; commit public/claims/

# Postgres tests, against a throwaway database whose name contains "test":
TEST_DATABASE_URL=postgresql://.../sankalp_test pytest -q tests/test_postgres.py
CLAIMS_TEST_BACKEND=postgres TEST_DATABASE_URL=... pytest -q tests/test_intake.py tests/test_api.py tests/test_qa_fixes.py
```

## Deploy (Vercel)
Private repo under your own GitHub account → vercel.com → Add New → Project → import → Framework preset **FastAPI** → environment variables `OPENROUTER_API_KEY`, `MODEL` → Storage → Postgres (e.g. Neon) connected to the project, which sets `DATABASE_URL`; the claims desk creates `claim_events` and `audit_log` on first use → Deploy → open `/api/health` (expect `"ok": true, "model_key_set": true`) → Settings → Functions → region **bom1** → redeploy. Hobby plan: only the owner's commits deploy; fallback `vercel --prod`.

## Files
```
app.py              API routes only. Planning: /api/plan, /api/monthly, /api/forward, /api/distributors, /api/scenario,
                    /api/meta, /api/health. Claims desk: /api/claims, /api/emails, /api/claim/register, /api/claim/email,
                    /api/stockists, /api/intake/*, /api/decision, /api/source, /api/watch
agent/config.py     every policy number, with its clause
agent/data.py       loads and cleans the CSVs once; typed lookups with source lines
agent/claims_graph.py the claims desk graph; claim_nodes.py, rules.py (eight checks), policy.py (clauses),
                    reader.py (rules email reader), tools.py (data/clean lookups), guard.py, watch.py, backtest.py, state.py
agent/store.py      new claims; agent/audit.py recommendations and decisions; agent/pg.py their Postgres tables
agent/planning.py   forecast, shares, dispatch rule, expected expiry
agent/monthly.py    the six monthly lists
agent/plan_nodes.py planner and monthly nodes
agent/claim_rules.py register re-check used by the Outlook and Expiry radar figures
agent/forward.py    expiry outlook, radar, centres, distributors, health, problems
agent/scenarios.py  price, seasons, new outlet, e-pharmacy, medical rep, suggestions
agent/branch_nodes.py forward and scenario nodes
agent/schemas.py    PlanParams (what the planner model fills)
agent/prompts.py    every prompt
agent/extract.py    the planner's two model calls
agent/graph.py      the planning LangGraph wiring
public/             index.html, app.js, style.css (no build step); public/claims/ is built from frontend/
tests/              planning, monthly, claim_rules, forward, graph, branches; claims desk: rules, reader, check set,
                    intake, guard, backtest, data, api, qa fixes, postgres
checks/             planner question set and runner
frontend/           the claims desk (React, Vite): npm run build -> public/claims/
scripts/            build_tables.py: data/raw -> data/clean
data/               the extracts (*.csv, planning); raw/ and clean/ (claims desk)
```
Data: fictional teaching case (FDE Academy).
