<<<<<<< HEAD
# Project Sankalp – LangGraph pilot

One LangGraph workflow with six branches behind a dashboard-style app. Every number comes from the data extracts through plain Python; the model only reads text and explains, and is checked.

| Tab | User | Decision | Graph branch | Problem (discovery note) |
|---|---|---|---|---|
| **Outlook** | Leadership, monthly | *The year ahead*: revenue, short-dated stock, write-off and lost orders. *Diagnosis*: the four problems sized, with the evidence charts | forward | all four |
| **Claim check** | Claims desk, daily | Submit a claim → instant verdict under CO-POL-014; read a mailbox email; check a CSV batch; whole register re-checked | claim, claims | #4 unchecked claims |
| **Planner** | Demand Planning, monthly | Forecast, C&F shares, dispatch; scheme choice vs expiry; scenarios added from Growth | plan | #2 frozen shares, #1 schemes |
| **Expiry radar** | Supply Chain | Six-axis risk per C&F, donuts (stock by shelf life, claims, demand), distributors per centre, batches crossing 60% shelf life | forward | #1, #3 Kolkata FEFO |
| **Revenue & growth** | Sales, Finance | Price rise within DPCO limits, seasonal plan, new stockist / hospital / medical store, e-pharmacy, medical rep | scenario | revenue |
| **Monthly actions** | Supply Chain, Sales, Finance | Six action lists with CSVs | monthly | #1–#4 |

## The graph (`agent/graph.py`)
```
START ─ route(mode) ─┬─ claims:  intake → extract (MODEL) → verify_extraction → route ─┬ check_claim ─┐
                     │                                                               ├ claim_status ┼→ decide → END
                     │                                                               └ not_a_claim ─┘
                     ├─ plan:    plan_parse (MODEL, only if a question is typed) → plan_validate → ┬ plan_run → plan_explain (MODEL, number-checked) → END
                     │                                                                             └ plan_refuse → END
                     ├─ monthly: monthly_start → m_dispatch | m_hold | m_expiry | m_fefo | m_scheme | m_claims (parallel) → m_assemble → END
                     ├─ claim:   c_validate → ┬ c_rules → c_decide → END          (one submitted claim, instant verdict)
                     │                        └ c_refuse → END                     (missing date / qty / batch / type)
                     ├─ forward: f_outlook → f_radar | f_centres | f_revenue | f_suggest | f_health (parallel) → f_assemble → END
                     └─ scenario: s_start → ┬ s_price | s_outlet | s_epharmacy | s_medrep → s_explain → END
                                            └ s_refuse → END
```

| Node | Code or model | Why |
|---|---|---|
| route(mode) | code | The tab decides the branch; no model needed |
| extract | **model**, structured output (`EmailFields`) | Messy, multilingual emails → fields |
| verify_extraction | code | Any batch/invoice the model returns must appear in the email, or it is removed |
| check_claim / decide | code | Window §5.2, expiry, duplicate §5.6, qty §5.5, invoice §5.3/5.4 |
| plan_parse | **model**, structured output (`PlanParams`) – skipped when the form is used | Free-text question → fixed settings |
| plan_validate | code | Unknown SKU, off-topic or unreadable question → "Needs a person"; out-of-range numbers clamped and flagged |
| plan_run | code | Seasonal forecast × C&F shares; dispatch per Sch.2 §2.2; expected expiry by scheme choice |
| plan_explain | **model**, then a code check | 3 sentences from FACTS only; any number not in FACTS → replaced by a template |
| m_* (6 nodes) | code, in parallel | Independent checks, one state key each |
| c_validate / c_rules / c_decide | code | Form → claim; checked against the whole register (duplicates, qty supplied, invoice, windows) plus four Sankalp controls you can switch off |
| f_* (7 nodes) | code, parallel after f_outlook | Batch-level expiry outlook at outward rate (newest-first where FEFO is broken), radar, centre donuts, revenue, suggestions, health |
| s_* | code, template summary | Price (DPCO para 16(2) WPI 0.64956% / para 20 10% cap), outlet analogue, e-pharmacy, medical rep |

Model calls per request: claims 1; planner 0–2; monthly, claim, forward, scenario 0. Shown on screen with tokens and seconds.

## Accuracy bar
- **Every number has a source**: claim checks list the clause and CSV lines; monthly rows carry their snapshot or register line; the planner states its snapshot date and method.
- **Nothing invented**: unknown batch/SKU/claim → "Needs a person" or "not found"; a model output that is not in the email, or a summary number not produced by code, is removed.
- **Check sets**: `checks/check_set.csv` – 20 mailbox emails with hand-agreed verdicts (offline 20/20). `checks/plan_questions.csv` – 7 planner questions with the expected settings (run with the live model).

## Run locally
```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt uvicorn pytest httpx
cp .env.example .env                     # add your OpenRouter key
pytest -q                                # 85 tests (graph tests need langgraph installed)
python checks/run_checks.py --offline    # claims check set, no key
python checks/run_checks.py              # claims check set, live model
python checks/run_plan_checks.py         # planner question set, live model
uvicorn app:app --reload                 # http://127.0.0.1:8000
```

## Deploy (Vercel)
Private repo under your own GitHub account → vercel.com → Add New → Project → import → Framework preset **FastAPI** → environment variables `OPENROUTER_API_KEY`, `MODEL` → Deploy → open `/api/health` (expect `"ok": true, "model_key_set": true`) → Settings → Functions → region **bom1** → redeploy. Hobby plan: only the owner's commits deploy; fallback `vercel --prod`.

## Files
```
app.py              API routes only: /api/claim, /api/claims/batch, /api/register, /api/check, /api/plan, /api/monthly,
                    /api/forward, /api/distributors, /api/scenario, /api/meta, /api/emails, /api/health
agent/config.py     every policy number, with its clause
agent/data.py       loads and cleans the CSVs once; typed lookups with source lines
agent/rules.py      claim rules
agent/planning.py   forecast, shares, dispatch rule, expected expiry
agent/monthly.py    the six monthly lists
agent/nodes.py      claims-branch nodes
agent/plan_nodes.py planner and monthly nodes
agent/claim_rules.py submitted-claim rules (policy + editable controls), register re-check
agent/forward.py    expiry outlook, radar, centres, distributors, health, problems
agent/scenarios.py  price, seasons, new outlet, e-pharmacy, medical rep, suggestions
agent/branch_nodes.py claim, forward and scenario nodes
agent/schemas.py    EmailFields, PlanParams (what the model fills)
agent/prompts.py    every prompt
agent/extract.py    the three model calls
agent/graph.py      the LangGraph wiring
public/             index.html, app.js, style.css (no build step)
tests/              rules, pipeline, planning, monthly, claim_rules, forward, graph, branches
checks/             check sets and runners
data/               the extracts
```
Data: fictional teaching case (FDE Academy).
=======
# Pfizer_Sankalp
Pfizer LangGraph Pilot
>>>>>>> origin/main
