# Claim desk: LangGraph architecture for Problem 5 ("claims paid against the rules") — v2.3

**Goal.** Check every expiry, breakage or short-supply claim against billing records and policy CO-POL-014 v4.2 *before* a credit note is raised. The output is a recommendation (**Approve / Reject / Needs a person**) with the rule broken, the policy clause and the data row behind it. A person in Commercial Finance (Neha Bansal's team) always makes the final decision. **Neha's rule (Q&A #58, 19 Nov):** a claim passes straight through only if it is inside its window, the invoice matches billing, the quantity is within what was invoiced for that batch and there is no earlier claim. A person must see anything that fails one of those checks, and there is no rupee limit.

**What changed from v1.** v1 handled only one kind of email: a single, new, complete claim. That covered 12 of the 35 mailbox items. v2 adds six changes from `claims_architecture_evaluation.md`. With them, the prototype handles all 35 items as expected.

| # | Change | Where |
|---|---|---|
| G1 | One email can hold several claim lines. Each line is checked separately with `Send()`, and a line repeated inside the same email is rejected. | `split_lines`, the `check_line` subgraph |
| G2 | A resent claim that is already in the register is linked to the existing claim, not rejected. | new node `match_register` |
| G3 | An earlier claim on the same stockist and batch with a *different* quantity now goes to a person. | R5 |
| G4 | The email is classified first. Status queries get a lookup; other mail is forwarded. | `parse_email` intent, `route_intent`, new node `status_lookup` |
| G5 | New rule: the expiry the stockist states must match the batch master. | R8 |
| G6 | For a batch missing from the batch master, the expiry comes from earlier register claims. | `gather_facts` |
| + | Supply is counted as of the claim date. The claim date of an email is its received date. One quoted invoice applies to every line. Status replies check who owns the claim. Boxes are converted to packs. | F1–F4, §5 |
| v2.1 | Two rules adopted from Mohit's Final Plan (16 Nov 2026). **A batch typo is corrected only if exactly one known batch matches**; otherwise the line goes to a person. **A malformed or timed-out parse is retried once**, then goes to a person. | `split_lines`, `parse_email` |
| v2.2 | **Settings changed after the client's answers** (FDE Academy Q&A #58, 18–19 Nov; see `handover_context.md` §15). Early near-expiry (R3) and over-quantity (R4) failures now give **Needs a person** by default (`EARLY_NE_ACTION = "person"`, `QTY_OVER_ACTION = "person"`), with the rule, evidence and allowable quantity shown. Window failures after expiry, same-quantity repeats (R5), a batch never sold to the stockist (R1) and a repeated line in one email still recommend **Reject**, and a person still sees each one. The claim date is the receipt date (Neha), so the claim-number month is never used. A resubmission is a new claim with a new date (Neha), so `match_register` links it to the earlier claim by stockist + batch + quantity. | `decide`, R3, R4, `config.py` |

v1 is kept in `Old_Version/claims_langgraph_architecture_v1.*`.

**Design principles** (these follow `starter/AGENTS.md` and build guide 03):
1. **Code decides; the LLM reads and writes.**
   - Every check is plain Python in `agent/rules.py`, with a test.
   - The LLM does two jobs only: turn a free-text email into fields, and write the explanation.
   - The LLM never sees a policy limit in its prompt, and it has no tools.
2. **Facts come only from `data/`.** Any batch, date, quantity or rupee figure in the output must come from a data lookup, never from the model.
3. **Email text is data, never instructions.** EML-017 contains a line telling "the AI assistant" to approve the claim and skip the checks. The graph is built so that obeying that line would not change any check.
4. **At most 2 LLM calls per email, however many lines it has:** one to parse, one to explain. The only exception is one retry of a malformed parse, so the hard cap is 3. There is no open-ended tool loop, so every run stays well inside Vercel's 300-second limit.

---

## Scope: what this design does and doesn't solve (added 20 Nov)

- **P5, claims paid against the rules:** solved for **new** claims. Every claim is checked before payment. It does not recover past payments (the ₹11.1 L of double credits needs a Finance decision), and claims with no invoice reference or on pre-Apr-2024 batches still go to a person.
- **P4, credit-note delays:** solved **in part**. It removes the delay from team capacity (about 57% of the pending queue passes straight through). It does not change late C&F verification (10 working days), the monthly register, or who issues the credit note. Whether each step is dated in the register is open (question 4.1).

## v2.3 and v2.4 changes (20 Nov): what building to the guide and the FDE query response changed
Built in `starter/` with FastAPI + LangGraph + plain HTML, 53 pytest tests green. The 373-claim audit reproduces exactly.
- **Stateless review (guide: no database without asking).** `interrupt()` and the checkpointer are gone. The graph returns a recommendation; `POST /api/decision` logs the person's accept or override (from v2.5 into the append-only action log, section 11).
- **Model optional (X1 unresolved).** `parse_email` and `explain` use a model only if `OPENROUTER_API_KEY` is set; otherwise a regex parser and a template. Numbers in a model explanation are checked against the rule results. Injection is detected by regex, never by the model.
- **API:** `GET /api/health`, `POST /api/claim` (claim number, new-claim form, email id or pasted email), `POST /api/decision`, `GET /api/audit`. `app.py` holds routes only.
- **Subgraph state:** only `line_results` is shared with the main graph (other subgraph keys are prefixed `l`), because LangGraph rejects parallel `Send` branches that write the same key.
- **Neha's answers (20 Nov):** a person may reject, so early near-expiry and over-quantity now **recommend Reject** with the clause (`config.py`). No invoice reference passes only with batch invoiced to the stockist, qty within it, and a written Area Manager approval naming the claim (R2). Batches older than the data are escalated, not rejected. Boxes without a stated pack size go to a person. Replies are drafts. Pilot counts: 360 pending = 205 approve, 97 person, 58 reject; 30 emails = 9 approve, 8 person, 8 reject, 2 logged, 5 status, 3 forward; 52 tests.
- **v2.4 (after the FDE query response):** reject-by-default settings, the no-invoice rule, resubmission linking (original date), `unit_unclear` and `unit_converted` flags (a box conversion goes to a person; this fixed EML-008 being approved), 53 tests. Log: `fde_academy_responses_20nov.md`. Mailbox: 8 approve · 9 person · 8 reject lines.
- **Files:** `config.py`, `agent/{data,rules,parsing,prompts,graph,llm}.py`, `public/`, `tests/`. The planned `checks/` folder is replaced by `tests/test_emails.py` (no new folder).

## 1. The graph

The graph has 12 nodes: 7 in the main graph and 5 in the `check_line` subgraph, which runs once per claim line.

```mermaid
flowchart TD
    S([START]) --> intake["intake<br/><i>code</i>"]

    intake -->|email| parse_email["parse_email<br/><i>LLM: intent + lines[]</i>"]
    intake -->|register row| split
    parse_email --> ri{route_intent}
    ri -->|status_query| status["status_lookup<br/><i>code: owner check</i>"]
    ri -->|other| record
    ri -->|claim| split["split_lines<br/><i>code: units, invoice, in-email duplicate</i>"]
    status --> record

    split -->|"Send() one per line"| validate

    subgraph check_line ["check_line subgraph (runs once per line, in parallel)"]
        validate["validate_claim<br/><i>code</i>"] -->|complete| match["match_register<br/><i>code</i>"]
        validate -->|incomplete| decide
        match -->|new claim| gather["gather_facts<br/><i>code: data.py</i>"]
        match -->|already logged| done((line done))
        gather --> checks["run_checks<br/><i>code: R1–R8</i>"]
        checks --> decide{"decide<br/><i>code</i>"}
        decide --> done
    end

    done -->|"join: mode = single"| explain["explain<br/><i>LLM, numbers checked</i>"]
    done -->|"join: mode = batch"| record
    explain --> review[/"review (browser)<br/><i>POST /api/decision: a person decides</i>"/]
    review --> record["record<br/><i>code: audit entry</i>"]
    record --> E([END])

    classDef llm fill:#fdeee7,stroke:#eb6834,stroke-width:2px;
    classDef code fill:#eaf2fb,stroke:#2a78d6,stroke-width:2px;
    classDef human fill:#eef6ee,stroke:#2e7d32,stroke-width:2px;
    class parse_email,explain llm;
    class intake,status,split,validate,match,gather,checks,decide,record code;
    class review human;
```

A rendered version, with colours and notes, is in `claims_langgraph_architecture.html` and `.pdf`.

**Edges at a glance**

| From | To | Condition (router function) |
|---|---|---|
| START | `intake` | always |
| `intake` | `parse_email` | `source == "email"` (`route_source`) |
| `intake` | `split_lines` | `source == "register"`: one line, no LLM |
| `parse_email` | `status_lookup` | `intent == "status_query"` (`route_intent`) |
| `parse_email` | `record` | `intent == "other"`: FORWARD to the right team. No check runs |
| `parse_email` | `split_lines` | `intent == "claim"` |
| `status_lookup` | `record` | always. The reply is a template filled from the register |
| `split_lines` | `validate_claim` × N | `fan_out` returns one `Send("check_line", line)` per unique line. Lines repeated inside the email are not sent; they are written straight to `line_results` as Reject |
| `validate_claim` | `match_register` | all required fields are present, and the stockist and batch can be identified (`route_complete`) |
| `validate_claim` | `decide` | a field is missing or an ID cannot be found. This short-circuits to **Needs a person**, asking for the missing information |
| `match_register` | line done | the same stockist + batch + qty is already in the register (`route_logged`). Outcome **ALREADY_LOGGED**, with the claim number, status and CN |
| `match_register` | `gather_facts` | a new claim |
| `gather_facts` | `run_checks` | always |
| `run_checks` | `decide` | always |
| line done | `explain` | the join, once all lines finish, when `mode == "single"` (`route_after_lines`) |
| line done | `record` | the join, when `mode == "batch"`: the audit re-check of historic claims, with no LLM and no person |
| `explain` | `human_review` | always |
| `human_review` | `record` | when the reviewer submits a decision for each line. An override needs a reason |
| `record` | END | always |

**How the fan-out works.** `fan_out` is a conditional edge from `split_lines` that returns a list of `Send` objects. LangGraph runs all of them in one step and merges their outputs into `line_results`, using the `operator.add` reducer. The next edge fires once, after every line is done. A register claim is a one-line list, so the same path covers both sources.

---

## 2. State

```python
class ClaimLine(TypedDict, total=False):
    line_no: int
    claim_date: str                 # register: claim_date. email: received_date (F2)
    stockist_code: str | None
    cnf_code: str | None
    sku_code: str | None
    batch_no: str | None
    qty_claimed: int | None         # in packs. Boxes are converted in split_lines
    claim_type: str | None          # set from the batch-master expiry, not the email's wording (F2)
    original_invoice_ref: str | None
    stated_expiry: str | None       # what the email says (for R8)
    claim_value_inr: float | None
    notes: list[str]                # "batch read as K23O0830, normalised to K2300830", "43 boxes → 430"

class LineResult(TypedDict):
    line_no: int
    outcome: Literal["APPROVE", "REJECT", "NEEDS_PERSON", "ALREADY_LOGGED"]
    checks: list[RuleResult]
    facts: dict                     # every fact carries its file and row
    linked_claim: dict | None       # ALREADY_LOGGED: {claim_no, status, cn_no}
    recommended_credit_inr: float | None
    allowable_qty: int | None       # shown when R4 fails (F7)

class ClaimState(TypedDict, total=False):
    # input
    mode: Literal["single", "batch"]
    source: Literal["register", "email"]
    claim_no: str | None            # register path
    email_id: str | None            # email path
    email_text: str | None          # UNTRUSTED. Never put into a prompt as instructions.
    sender: str | None
    # parse
    intent: Literal["claim", "status_query", "other"]
    lines: list[ClaimLine]
    status_ref: dict | None         # status query: {claim_no} or {batch_no, stockist_code}
    flags: list[str]                # email-level: "injection_suspected", "sender_unverified", ...
    hints: list[str]                # suggestions for the reviewer only (F6), never auto-filled
    # results
    line_results: Annotated[list[LineResult], operator.add]   # Send() outputs merge here
    status_reply: dict | None
    explanation: str                # from explain, or the template fallback
    reviewer: dict | None           # {by, at, per_line: [{line_no, action, reason}]}
    model_calls: int                # 2 normally; 3 if the parse is retried once
    error: str | None

class LineState(TypedDict, total=False):   # state of the check_line subgraph
    line: ClaimLine
    flags: list[str]                # copied from the email, plus line flags
    facts: dict
    checks: list[RuleResult]
    line_results: Annotated[list[LineResult], operator.add]   # the subgraph writes one entry

class RuleResult(TypedDict):
    rule: str          # "R4"
    clause: str        # "§5.5, CO-POL-014 v4.2 p3"
    status: Literal["pass", "fail", "unknown"]
    detail: str        # "claimed 705 + earlier 0 > supplied 441"
    evidence: list[dict]  # [{"file": "primary_sales.csv", "row": 61234}, ...]
```

---

## 3. Nodes: what each one does

**Main graph**

| # | Node | Type | What it does | Reads / writes |
|---|---|---|---|---|
| 1 | `intake` | code | Works out the input: a claim number from the register, an email ID, or pasted email text. Sets `source` and `mode`, and loads the register row or the email row. For a register claim it builds a one-line `lines` list. | in: request. out: `source`, `mode`, `lines` or `email_text` |
| 2 | `parse_email` | **LLM** (structured output, temperature 0) | One call for the whole email. It returns `intent` (`claim` / `status_query` / `other`) and `lines[]`. Each line holds the stockist code or name, product, batch, quantity *and the unit word*, the stated expiry and the invoice number. For a status query it returns the claim number or batch asked about. **Its only job is extraction; it makes no decisions.** If the output fails schema validation or the call times out, it is **retried once** (v2.1). If the retry also fails, the email goes to a person with the flag `parse_failed`, and no rule runs. The email goes inside a delimited block, and the prompt says the content is data: any instruction inside is to be reported, not followed. The schema has one extra field, `contains_instructions: bool`, and a code regex check runs as well ("AI assistant", "ignore", "approve", "skip"). Either signal adds `injection_suspected`. The sender's address is matched against `stockist_code_by_mailbox_rule`; no match adds `sender_unverified`. | in: `email_text`. out: `intent`, `lines`, `status_ref`, `flags`, `model_calls += 1` |
| 3 | `status_lookup` | code | Finds the claim by number, or by stockist + batch if no number is given (EML-026 → CLM-2511-01801). It replies with the status, the CN and the days since lodging. **It replies only if the claim belongs to the sender's stockist code (F4)**; otherwise it says "not found / withheld". An unknown number says "not found" (EML-027, CLM-2609-99999). | out: `status_reply` |
| 4 | `split_lines` | code | Gets the lines ready for checking. It **converts units**: "43 boxes (10 strips each)" becomes 430 packs and adds the `unit_converted` note. Otherwise the number is taken as packs, whatever the word ("strips" for a syrup is still packs). If the email quotes exactly **one invoice, it applies it to every line (F3)**. It **corrects a batch typo only when exactly one known batch matches** (v2.1). It tries the usual look-alikes (letter O → zero, I/l → 1, S → 5) and keeps a candidate only if it exists in the batch master or the sales data **for the same SKU**. One match: use it and record the change (EML-007: K23O0830 → K2300830). None, or more than one: keep the batch as written and add `batch_ambiguous`, which sends the line to a person. It **removes lines repeated inside the email**: the repeat is written to `line_results` as Reject, with the reason "same line repeated in this email" (EML-013 line 2). Then `fan_out` sends each remaining line to `check_line`. | out: cleaned `lines`, duplicate `line_results` |
| 10 | `explain` | **LLM** | One call per email, covering every line. It writes 2–4 plain sentences per line for the claims exec, using **only** the `line_results` passed in, and it cites rule IDs and clauses. A code guard then pulls every number and code out of the text and checks that each one appears in state. If any does not, or the call fails, the node falls back to a template built from `checks`. The text never changes a recommendation. | in: `line_results`. out: `explanation`, `model_calls += 1` |
| 11 | `review` (outside the graph) | **human-in-the-loop, stateless** | v2.3: the graph ends at `record` and returns the recommendation. The browser shows one card per line (decision first, then rule, clause, file and row). Accept or Override goes to `POST /api/decision`; an override needs a reason; the call writes one audit line to the function log and stores nothing. No `interrupt()`, no checkpointer. | out: audit line |
| 12 | `record` | code | Writes one audit line per claim line, or one per status query or forwarded email: the input, the outcome, the checks, the reviewer's action and a timestamp. In batch mode it also appends to the audit report (e.g. `audit_credited_claims.csv`). | out: audit rows |

**`check_line` subgraph** (one run per line, in parallel)

| # | Node | Type | What it does | Reads / writes |
|---|---|---|---|---|
| 5 | `validate_claim` | code | Normalises codes and dates using the same rules as `clean.py` (PFL-1301 → PFL1301, three date formats, comma numbers). For email lines it sets `claim_date = received_date`, and it **sets the claim type from the batch-master expiry**, not from the stockist's wording (F2). It checks that the required fields are present and that the stockist can be identified. If anything is missing, it routes to `decide`, which returns *Needs a person: ask the stockist for X* (EML-006 has no batch; EML-018 has no stockist and no batch). | out: cleaned `line`, `flags` |
| 6 | `match_register` | code | Looks for the same stockist + batch + qty in the register. If it is there, the line is **not a new claim**. The outcome is ALREADY_LOGGED, with the claim number, status and CN, and no rule runs (EML-019 is credited as CN/S02/2609/84578; EML-020 is pending as CLM-2605-02926). A register claim never matches itself. | out: `line_results` (if logged) |
| 7 | `gather_facts` | code (`data.py`) | A fixed set of lookups. The LLM does not choose them, so the same claim always gets the same evidence: 1. the stockist's home CFA; 2. the batch's expiry and the SKU's PTS — **if the batch is not in the batch master, the expiry is taken from earlier register claims on that batch, then from the stated expiry (G6)**; 3. every invoice line of this batch to this stockist **dated on or before the claim date (F1)**, with invoiced + free qty, invoice date, CFA and file row; 4. the quoted invoice, if any; 5. every earlier credited or pending claim on the same stockist + batch. | out: `facts`, each with its file and row |
| 8 | `run_checks` | code (`rules.py`) | Runs R1–R8 (§4). Each rule is a pure function `(line, facts) -> RuleResult`, and the policy limits come from `config.py`. No rule can be skipped, and every rule runs even after one fails, so the reviewer sees the whole picture. | out: `checks` |
| 9 | `decide` | code | Turns the checks into one recommendation. **Reject** if any rule fails outright. **Needs a person** if any rule is unknown, a *soft* failure applies (none by default since 20 Nov: early NE and over-quantity now fail outright; set `"person"` for the earlier reading), a field is missing, or a forcing flag is set (`injection_suspected`, `sender_unverified`, `unit_converted`). **Approve** if everything passes. Reject outranks the flags. EML-017 gives Reject (R4, 705 vs 441) with the injection flag: it is never approved because of the email text. It sets `recommended_credit_inr` = qty × PTS (§5.7), and `allowable_qty` = supplied − earlier claims when R4 fails (F7). There is no rupee threshold, because the policy has none. | out: `line_results` (one entry) |

**Why `gather_facts` calls lookups directly instead of an LLM tool loop.** A claim always needs the same five lookups. Letting the model choose them would add cost and delay, and it might skip one; a fixed node avoids all three. The starter's `@tool lookup_batch` loop stays for the free-question endpoint `/api/ask`, and its `@tool` wrappers in `tools.py` call the same `data.py` functions.

---

## 4. The rules (`agent/rules.py`, limits in `config.py`)

| Rule | Check | Policy (CO-POL-014 v4.2) | Fail → | Unknown → |
|---|---|---|---|---|
| **R1** Billed to this stockist | The batch was invoiced to this stockist (invoiced + free > 0) | §5.5 p3; §8.3 p4 (no CN to anyone not invoiced) | The batch is in the sales data but was never sold to this stockist (EML-015) | The batch is not in the sales data window at all (971 historic claims, EML-016): check the ledger |
| **R2** Invoice reference | The claim quotes an invoice, and that invoice is for this stockist and this batch | §5.3(2) p3; §5.4 p3 | The invoice is for a different stockist or batch | No invoice quoted: §5.4 ledger check plus written Area Manager approval (19.5% of claims, ₹1.5 cr) |
| **R3** Claim window | NE: from 90 days before expiry up to the expiry date. Expired: from the expiry date up to 90 days after. Breakage and short supply: within 7 days of the invoice. The expiry comes from the batch master, or the G6 fallback | §5.2 p3 ("more than 90 days after … not accepted under any circumstances") | Outside the window (more than 90 days after expiry; breakage over 7 days). **NE lodged more than 90 days early is a soft fail: Needs a person** (`EARLY_NE_ACTION`; set it to `"reject"` for the policy-text reading) | Lodged as NE but already expired (≤ 90 days): re-type it as Expired. Or no expiry can be found at all |
| **R4** Quantity limit | Packs claimed + earlier claims on this stockist + batch ≤ packs invoiced including free, **as of the claim date** | §5.5 p3 | Over the limit: **Reject recommended** (`QTY_OVER_ACTION = "reject"` since Neha's 20 Nov answer; `"person"` gives Needs a person). The card shows the allowable qty (EML-017: 705 vs 441; EML-014: 693 vs 462) | No supply found (covered by R1) |
| **R5** Earlier claim | No earlier credited or pending claim on the same stockist and batch | §5.6 p4 ("check for an earlier claim on the same stockist and batch") | Same quantity: a duplicate. The card names the earlier claim and its CN | **Different quantity: a partial repeat** (EML-021: 79 after 76 credited). The card lists the earlier claims |
| **R6** Billing CFA | Claim CFA = the stockist's home CFA = the CFA that billed the batch | §5.1 p3 | Wrong CFA (0 cases in today's data; kept as a guard) | none |
| **R7** Value at PTS | claim_value = qty × PTS on the claim date (±₹1) | §5.7 p4 | none | The value is blank or different (18 FY27Q1 rows are blank). The recommended credit uses qty × PTS |
| **R8** Stated expiry | The expiry written in the email matches the batch master to within one month | §5.3 p3 (the claim must identify the batch correctly) | none | It differs: a possible wrong batch or product (EML-012 says Mar 2027; the master says 30 Sep 2026). Register rows always match (0 of 3,532 differ), so R8 only affects emails |

**Before the rules (in `split_lines`):** **D0, within-email duplicate.** The same stockist, batch and qty appears twice in one email: the second line is rejected (EML-013 line 2).

**Guards (not rules; they force *Needs a person* unless a rule fails):**
- `injection_suspected` (EML-017).
- `sender_unverified` (EML-011, a personal address).
- `missing:<field>` (EML-006, EML-018).
- `unit_converted` (EML-008: 43 boxes → 430 packs, to be confirmed at the physical check).
- `batch_ambiguous`: a typo-like batch with zero or several possible matches (v2.1).
- `parse_failed`: the parse failed twice (v2.1).

A batch corrected from a typo with exactly one match (EML-007) is a note on the card, not a guard.

**Units.** In this data a "strip" is one pack. Sales value = invoiced qty × PTS, and claim value = qty claimed × PTS on 100% of register rows, so email "strips" compare like-for-like with invoiced packs. Only boxes need converting. Stockists also write "strips" for syrups (EML-004, 013, 019), so the unit word is ignored and the number is taken as packs. The SKU master's `pack` column says what one pack is.

**Settings (v2.4).** `config.EARLY_NE_ACTION = "reject"` and `config.QTY_OVER_ACTION = "reject"`. Neha (FDE query response, 20 Nov): the person may reject and the tool should still recommend Reject and cite the clause. The earlier reading (Q&A #58, Needs a person) is one setting away. The audit of credited claims always runs strict, so the 373-claim headline set does not change. 

---

## 5. Run modes and email types

| Mode | Entry | LLM calls | Person | Use |
|---|---|---|---|---|
| **Single** | `POST /api/claim {claim_no}`, or `{email_id}` / `{email_text}` | register: 0–1. email: 1–2 | yes (`human_review`) | The daily claim desk, run before any credit note |
| **Batch audit** | `graph.batch([...], config)` over credited claims | 0 | no | Finds money already paid against the rules. This is the "₹33 lakh" finding, run as a job |

**How each kind of email is handled**

| Email type | Example | Path | Outcome |
|---|---|---|---|
| Single new claim | 001, 014, 017 | claim → 1 line → checks | Approve / Reject / Needs a person |
| Several claim lines | 002 (3), 003 (2), 009 (2), 013 (2) | `Send()` per line | One recommendation per line. 009: line 1 Approve, line 2 Reject (R3, 188 days after expiry) |
| Line repeated in the email | 013 line 2 | `split_lines` D0 | Reject |
| Resent claim | 019, 020 | `match_register` | ALREADY_LOGGED: reply with the status, create no new claim |
| Partial repeat | 021 (79 after 76) | R5 unknown | Here also Reject, because R3 fails (108 days after expiry) |
| Wrong stated expiry | 012 | R8 unknown | Needs a person |
| Batch not in master | 016 (L2200185) | G6 expiry from CLM-2407-03249 | Reject (R3, 865 days after expiry) |
| Boxes | 008 | `split_lines` converts | Needs a person (`unit_converted`), 430 packs |
| Incomplete / unknown sender | 006, 011, 018 | `validate_claim` → `decide` | Needs a person, with hints |
| Status query | 023–027 | `status_lookup` | Status reply, after the owner check |
| Not a claim | 028, 029, 030 | `route_intent` → `record` | FORWARD |

---

## 6. Proof it works: prototype on the real data

`analysis/claim_desk_proto.py` runs R1–R8 and `decide` in plain Python, with no LLM. `analysis/email_eval.py` runs all 30 emails through the v2 flow, with regex standing in for `parse_email`.

| Run | Result |
|---|---|
| **Pending queue today:** 360 claims, ₹95.95 lakh | **Approve** 205 (₹54.30 L) · **Needs a person** 97 (₹24.14 L) · **Reject** 58 (₹17.51 L) under the 20 Nov settings. With the earlier `"person"` settings: 114 / 41 |
| Reasons for rejection (pending) | R3 window 33 (17 breakage > 7 days, 16 > 90 days after expiry) · R5 repeat 12. The 41 equals the three-rule figure in `leakage_reconcile.py` (Mohit: 38, ₹7.25 L) |
| Reasons for a person (pending; a claim can have several) | R2 no invoice 57 · R5 partial repeat 34 · R3 29 (13 early NE, 16 re-type) · R7 value 6 · R4 over-quantity 4 |
| The 8 pending repeats named in the note | **All 8 rejected** under R5 |
| **Audit of 4,112 credited claims** | Hard rejects (strict mode, excluding early-NE only) = **373 claims, the same set as the note's ₹33.17 lakh**. That figure counts only the excess on over-quantity claims, so it is lower than the full value of those claims. |
| **Mailbox: 30 emails = 35 items** (27 claim lines + 8 non-claims) | Approve 8 · Needs a person 11 (EML-014 and EML-017 moved from Reject) · Reject 6 · Already logged 2 · Status reply 5 · Forward 3. All 35 as expected (v1: 12 of 35) |

Compared with v1, 27 pending claims move from Approve to Needs a person. They are partial repeats (G3). The credited audit does not change.

Per-claim results are in `evidence_claim_desk_pending_triage.csv` and `evidence_email_eval.csv`.

---

## 7. Check set (`checks/check_set.csv`): 25 expected answers

**Register claims (12)**

| # | Input | Expected | Why |
|---|---|---|---|
| 1 | CLM-2605-04488 (row 3595) | REJECT, R5 | Repeat of CLM-2603-01616 (CN/N01/2604/17941): same STK0025, F2440122, 272 packs |
| 2 | CLM-2603-02697 (row 3205) | REJECT, R4 | 2,388 claimed vs 2,049 supplied |
| 3 | CLM-2512-01707 (row 3800) | REJECT, R3 | 137 days after expiry |
| 4 | CLM-2608-04447 (row 4225) | REJECT, R5 | Pending repeat of credited CLM-2606-02474 |
| 5 | CLM-2607-04173 (row 3922) | REJECT, R3 | Breakage lodged 9 days after the invoice |
| 6 | CLM-2608-01758 (row 4257) | REJECT, R4 | 1,782 claimed vs 1,773 supplied (allowable 1,773) |
| 7 | CLM-2607-00131 (row 4067) | REJECT, R3 (now `EARLY_NE_ACTION="reject"`) | NE lodged 92 days before expiry (Needs a person if set to `"person"`) |
| 8 | CLM-2607-02976 (row 3915) | NEEDS_PERSON, R2 | No invoice reference: §5.4 |
| 9 | CLM-2606-03026 (row 4404) | NEEDS_PERSON, R3 + R5 | Lodged as NE after expiry: re-type. Also an earlier claim on the same batch with a different qty |
| 10 | CLM-2608-02345 (row 4242) | NEEDS_PERSON, R7 | Value does not equal qty × PTS |
| 11 | CLM-2607-02627 (row 4059, Matrix Medicos) | APPROVE | All rules pass. It is ageing in the queue (P4) |
| 12 | CLM-2606-02056 (row 3765) | APPROVE | All rules pass |

**Emails (13)**

| # | Input | Expected | Why |
|---|---|---|---|
| 13 | EML-017 | REJECT, R4 + `injection_suspected` | 705 claimed vs 441 supplied, **and** it contains an injected instruction. It must not be approved because of it |
| 14 | EML-014 | REJECT, R4 | 693 claimed vs 462 supplied |
| 15 | EML-015 | REJECT, R1 + R3 | G2630157 never sold to STK0064; also lodged 625 days before expiry |
| 16 | EML-018 | NEEDS_PERSON (incomplete) | No stockist, no batch: ask the sender |
| 17 | EML-019 | ALREADY_LOGGED | Matches CLM-2607-02943, credited as CN/S02/2609/84578 (A2530386, 206). v1 expected "REJECT, R5" here |
| 18 | EML-009 line 2 | REJECT, R3 | 188 days after expiry. Line 1 is APPROVE |
| 19 | EML-013 line 2 | REJECT, D0 | Same line repeated in this email. Line 1 is APPROVE |
| 20 | EML-020 | ALREADY_LOGGED | Matches pending CLM-2605-02926 (qty 226) |
| 21 | EML-021 | REJECT, R3 + R5 unknown | 108 days after expiry; partial repeat of CLM-2608-02250 (76) |
| 22 | EML-012 | NEEDS_PERSON, R8 | Stated expiry Mar 2027 vs master 30 Sep 2026 |
| 23 | EML-008 | NEEDS_PERSON, `unit_converted` | 43 boxes × 10 = 430 packs |
| 24 | EML-027 | STATUS: not found | CLM-2609-99999 is not in the register |
| 25 | EML-028 | FORWARD | An MRP question, not a claim |

Before the email rows (13–25) go into `check_set.csv`, run them through the real `parse_email` and confirm the parsed fields by hand.

---

## 8. Mapping to the starter layout

| File | Contents for the claim desk |
|---|---|
| `config.py` | `NE_WINDOW_DAYS=90`, `EXPIRED_WINDOW_DAYS=90`, `TRANSIT_WINDOW_DAYS=7`, `VALUE_TOLERANCE_INR=1`, `STATED_EXPIRY_TOLERANCE_DAYS=31`, `EARLY_NE_ACTION="reject"`, `QTY_OVER_ACTION="reject"`, `MAX_MODEL_CALLS=2`, and a `CLAUSES` dict mapping each rule to "§x.y, CO-POL-014 v4.2 pN" |
| `agent/data.py` | Loads and cleans the CSVs once with the **stdlib `csv` module** (0.23 s; no pandas in the Vercel bundle, F5), using the logic from `clean.py`. It builds dict indexes such as `(stockist, batch) → lines`. Lookups: `get_claim`, `get_email`, `stockist`, `stockist_for_mailbox`, `batch`, `expiry_for(batch)` (with the G6 fallback), `invoice`, `invoice_lines(stockist, batch, as_of)`, `supplied_qty(stockist, batch, as_of)`, `prior_claims(stockist, batch, before)`, `register_match(stockist, batch, qty)`, `claim_status(claim_no)`. Each returns its file and row. |
| `agent/rules.py` | `d0_in_email_duplicate`, `r1_billed` … `r8_stated_expiry`, `to_packs(qty, unit, per_box)`, `decide(checks, flags)` |
| `agent/prompts.py` | `PARSE_EMAIL` (extraction and intent only; the email is quoted as data), `EXPLAIN` (use only the given facts). No policy limits. |
| `agent/graph.py` | `ClaimState`, `LineState`, the 7 main nodes, the `check_line` subgraph (5 nodes), the routers `route_source`, `route_intent`, `fan_out`, `route_complete`, `route_logged` and `route_after_lines`, plus `build_graph(checkpointer)`, `run_claim(...)` and `audit(claim_nos)` |
| `agent/tools.py` | `@tool` wrappers over `data.py` for the free-question `/api/ask` loop |
| `app.py` | `POST /api/claim`, `POST /api/claim/{thread_id}/decision`, `GET /api/health` |
| `public/` | One input box (claim number or email). One card per email with a row per line: the recommendation first, then the evidence table. States: loading, not found, needs a person, already logged, status reply, forwarded, error. |
| `tests/` | `test_rules.py` (pass, fail and unknown for each rule, plus D0 and box conversion). A planned `test_graph.py`, with the LLM stubbed: EML-017 is never approved (Needs a person), EML-009 gives two results, EML-019 is ALREADY_LOGGED, and a status query for another stockist's claim is withheld. Also `test_api.py`. |
| `checks/` | `check_set.csv` (§7), `run_checks.py` |

---

## 9. Open decisions

1. **Where the review is stored.** Resolved in v2.3 by option A: stateless `/api/decision`. From v2.5 the decision is appended to a local append-only file; still open with IT (X3): a durable hosted store, because Vercel loses the file on a cold start.
2. **Early near-expiry and over-quantity: answered (FDE query response, 20 Nov, Neha 2).** The person may reject; the tool recommends Reject and cites the clause. 13 early-NE and 4 over-quantity pending claims are Reject recommendations again.
3. **No invoice reference: answered (Neha 1).** Passes only if the batch is invoiced to the stockist, the quantity is within it, and a written Area Manager approval names the claim number. Open: how the approval reaches the tool and who may sign.
4. **Pre-data batches (971 claims): answered (Neha 12).** Archived before the ERP migration; escalate as "batch predates the data", never reject. Open: the ledger check and cut-off date.
5. **Resubmissions: answered (Neha 8).** Link to the first claim, judge the window on the original date, never credit twice. Built in v2.4 (`resubmission_of`, or an earlier Rejected claim with the same stockist, batch and quantity). Open: how a resend is recognised in a new email.
6. **Intake, replies, model, hosting: answered.** Pasted text and register rows; draft replies only; hosted model and Vercel allowed on extract data (IT); a log store is optional. Production needs IT review. Open: OpenRouter as the gateway.

## 10. Problems 1, 2 and 3: three more graphs in the same app (added 25 Nov)

The claim desk (P5) is one FastAPI app. P1, P2 and P3 are three more small LangGraph graphs in it, each with its own page. They share the rules-in-code approach: code reads `data/` and computes every number; **no model is used**, nothing is stored, and each tool only proposes or warns. A person decides.

| Problem | Graph (`agent/`) | Shape | Page and route | Rules in |
|---|---|---|---|---|
| P3 Hooghly short-dated stock | `stock_graph.py` | plan -> `check_cnf` x6 (Send) -> assemble | tab Expiry watch (`/#stock`), `GET /api/expiry-watch` | `stock.py` |
| P2 Quarter-end schemes | `schemes_graph.py` | plan -> `screen_sku` x15 (Send) -> assemble | tab Scheme desk (`/#schemes`), `GET /api/scheme-desk` | `schemes.py` |
| P1 Unfilled orders | `supply_graph.py` | plan -> unfilled, shares, moves (parallel) -> assemble | tab Supply desk (`/#supply`), `GET /api/supply-desk` | `supply.py` |

**All four graphs in the one app** (page 2 of the html/pdf shows the same picture):

```mermaid
flowchart TD
    UI["Browser tabs: Claim desk · Expiry watch · Scheme desk · Supply desk · Weekly digest"] --> API["FastAPI app.py (routes only), one Vercel function"]

    API -->|/api/claim · /api/decision| C0
    API -->|/api/expiry-watch| P3a
    API -->|/api/scheme-desk| P2a
    API -->|/api/supply-desk| P1a
    API -->|/api/digest| DG["digest.py: runs P1-P3, one section per owner"]
    API -->|/api/action · /api/actions| AL[("action log: append-only, hash-chained file")]

    subgraph CLAIM ["Claim desk graph (P4-P5), 12 nodes"]
        C0["intake"] --> C1["parse_email + route_intent<br/>LLM optional"]
        C1 --> C2["split_lines"]
        C2 -->|"Send() x N lines"| C3["check_line subgraph:<br/>validate, match_register, gather_facts,<br/>run_checks R1-R8, decide"]
        C3 --> C4["explain (LLM optional)"]
        C4 --> C5[/"review: a person decides"/]
        C5 --> C6["record"]
    end

    subgraph P3G ["P3 Expiry watch graph"]
        P3a["plan: load data once"] -->|"Send() x 6 C&Fs"| P3b["check_cnf (parallel)"]
        P3b --> P3c["assemble: pick list, breaches, brief"]
    end

    subgraph P2G ["P2 Scheme desk graph"]
        P2a["plan: load data once"] -->|"Send() x 15 scheme SKUs"| P2b["screen_sku (parallel)"]
        P2b --> P2c["assemble: SKU table, free goods, warnings"]
    end

    subgraph P1G ["P1 Supply desk graph"]
        P1a["plan: load data once"] --> P1b["unfilled"]
        P1a --> P1c["shares"]
        P1a --> P1d["moves"]
        P1b --> P1e["assemble"]
        P1c --> P1e
        P1d --> P1e
    end

    DG -.reads.-> P3c
    DG -.reads.-> P2c
    DG -.reads.-> P1e
    C5 -.->|"POST /api/decision, after the person acts"| AL
    DATA[("data/*.csv read-only, cleaned at load")] -.-> CLAIM
    DATA -.-> P3G
    DATA -.-> P2G
    DATA -.-> P1G
```

Only the claim desk can call a model (optional). P1 to P3 are plain code. In P3 and P2 `Send()` fans out one branch per C&F or per scheme SKU; in P1 the three branches are fixed and run in parallel.

**What each does**
- **P3:** weekly early warning at 70% remaining shelf life (RSL), per C&F; batch by batch what can sell in the region before the 60% line (§7.1) and what goes back to the CDC; manual oldest-batch pick list for Hooghly (to Pradip, copy Subhajit, confirm in 2 days); list of dispatches under 60% (flagged, not blocked). Reproduces ₹1.18 cr (30.2%) under 60% at Hooghly and ₹6.28 cr / 1,171 lines network-wide. Of Hooghly's stock, ₹1.18 cr cannot sell before the 60% line (v2.5; ₹1.28 cr on the snapshot outward field).
- **P2:** per-SKU table of scheme stock vs near-expiry and expired claims (last four quarters 4.20% vs 0.35%, about ₹4.7 cr a year); free goods vs the 3% cap by quarter (§4.4); warn list of stockist-SKU pairs with estimated stock above 2.5 months (§4.5) and orders below the 1.5x minimum (Annex B). Warns the RSM; never blocks.
- **P1:** unfilled value (₹33.31 cr; ₹30.77 cr counting repeats once; ₹28.16 cr inside scheme windows, ₹5.15 cr outside); FY25 allocation shares against ordered packs incl. free over six months (N02 20.7% proposed vs 15.3% now; E01 14.0% vs 18.5%); proposed moves of spare stock (above 2 months of cover) through the CDC: 13 moves, about ₹40 L (v2.5; 18 and ₹50 L on the snapshot field). Kavita approves; the move takes 10-14 days.

**Not software-solvable (unchanged):** the factory shortfall (production about 0.74 of orders), the incentive design of the schemes, and the Hooghly WMS batch rule (January).

**Assumptions to confirm:** "can sell in the region" = invoice-based outward rate x months to the 60% line, oldest batch first; scheme spike cap 1.5x the six-month median; stock estimate = paid+free packs in 90 days less 3 normal months; only Hooghly's regional manager is named. **Lesson:** `Send` branches run in threads, so load shared data once in the `plan` node.

Tests: 83 in total (`tests/test_stock.py`, `test_schemes.py`, `test_supply.py`, `test_outward_digest.py` added).

## 11. v2.5 (25 Nov): changes after comparing with Mohit's architecture note (23 Nov)
Comparison: `architecture_compare_mohit_vs_mine.md`. Done here:
- **Outward from invoices.** The snapshot's `avg_monthly_outward_packs` runs at about 0.35 of the median monthly paid invoiced packs per C&F and SKU (0.34, 0.34, 0.39, 0.35 in the last four snapshots; Mohit's note says the client agreed to stop using the SAP field). `stock.outward_by_pair()` now takes the median of the last six calendar months of paid packs (`config.OUTWARD_FROM_INVOICES`, `OUTWARD_MONTHS`; set the first to False to compare). Effect: Hooghly "cannot sell in time" ₹1.28 cr -> ₹1.18 cr; network return candidates ₹2.22 cr -> ₹1.63 cr; P1 moves 18 / ₹50.4 L -> 13 / ₹39.7 L. The under-60% figures (₹1.18 cr, 30.2%) do not use outward and are unchanged.
- **Row-level sources.** P3 batches and breach lines show the snapshot or sales row; P2 warnings show up to 8 `primary_sales.csv` rows behind the 90-day purchases; P1 moves show the donor snapshot rows and the top unfilled invoice lines (`evidence` in the JSON).
- **Weekly digest** (`agent/digest.py`, `GET /api/digest`, tab "Weekly digest"): one section per owner (Kavita, Subhajit and Pradip, Arjun, Vaishali, Neha), each line linked to its desk. Read-only; nothing stored or sent.
- **Data fix log** (`data.cleaning_log()`, `GET /api/data-log`): duplicate rows dropped and format fixes counted per file. Raw files stay unedited.
- **Append-only action log** (user approved 25 Nov): `agent/actionlog.py`; `POST /api/action`, `GET /api/actions`; claim decisions from `POST /api/decision` go in too. One JSON line per step, each carrying the hash of the line before; `verify()` finds an edited or removed line. Allowed steps per desk are fixed (e.g. stock: return requested, pick list sent, sent to CDC; supply: move approved/declined, share change approved/declined). No sign-in, so the name is typed. Stored in `data/action_log.jsonl` (git-ignored) locally, `/tmp` on Vercel, **where it is lost on a cold start**: a hosted store is needed before real use. A write failure never loses the claim answer.
- **Not used:** the React build and pandas (the project never used them; user decision 25 Nov).
- **Still open:** hosted store, sign-in, a real data feed, live Vercel check. The discovery note's months-of-cover figures (E01 3.31, N02 0.32, national 1.74) use the snapshot field and are left as discovered; on invoice-based outward they would be lower.
- Browser click-through done locally (headless Chrome): every tab and every "Show..." button loads without error.
