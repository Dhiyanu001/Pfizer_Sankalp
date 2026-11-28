# Evidence log: Discovery Note (Project Sankalp)

This log maps every number in `discovery_note.pdf` to its source data and the script that produced it. Run each script from `Claude-Output/analysis/` with `../.venv/bin/python <script>`. Every script loads data through `clean.py`.

**Conventions**
- `_row` is the 1-based data row in the raw CSV. The header is line 1, so the file line is `_row + 1`.
- FY quarters follow the Indian financial year (Apr–Mar). For example, FY27Q2 is Jul–Sep 2026.
- All ₹ figures are at PTS. Claims are valued at `claim_value_inr`.

## Cleaning (clean.py)

| Item | Value |
|---|---|
| primary_sales rows after cleaning | 93,063 (746 exact duplicates dropped: 745 raw + 1 after normalisation) |
| expiry_claims rows after cleaning | 4,503 (23 duplicates dropped) |
| Normalised | three date formats; code variants (PFL-1301, CFE01, INV-…); comma-formatted numbers; blank, NA and "-" scheme codes |

## Reconciliation to the QBR (doc 06 p1): recon2.py, recon3.py

The data totals tie to the QBR on primary sales by quarter, FOC %, NE claims (FY27Q1 ₹1.415 cr), fill rate and CFA inventory at Sep-26 (₹17.49/15.35/13.89/13.14/14.05 cr).

## Headline: claims as % of primary sales

Source: expiry_claims (by claim quarter) ÷ primary_sales (by invoice quarter).

| Quarter | Claims % of sales |
|---|---|
| FY25Q3 | 0.52 |
| FY25Q4 | 0.99 |
| FY26Q1 | 1.16 |
| FY26Q2 | 1.64 |
| FY26Q3 | 2.36 |
| FY26Q4 | 2.26 |
| FY27Q1 | 2.66 |
| FY27Q2 | 3.31 |

These are all claim types; breakage is about 0.01–0.02%. The calculation was run inline and is reproducible with a groupby on `fy_q(claim_date)`.

## P1: Stock-outs and allocation (alloc.py, alloc2.py, alloc3.py, supply.py, supply2.py, ps_lines.pkl)

**Unfilled value.** Unfilled = (ordered − invoiced − free) × PTS, computed per invoice + SKU line.

| Measure | Value |
|---|---|
| L4Q (FY26Q3–FY27Q2) | ₹33.31 cr |
| L4Q, conservative (largest single line per stockist-SKU-month, so repeat orders count once) | ₹30.77 cr |
| FY27H1 | ₹18.30 cr (Q1 5.99, Q2 12.31); conservative ₹16.79 cr |

| CFA | FY27H1 unfilled (₹ cr) |
|---|---|
| N02 | 6.23 |
| N01 | 3.37 |
| S01 | 3.37 |
| S02 | 2.63 |
| W01 | 1.63 |
| E01 | 1.07 |

**Fill definition.** ordered_qty includes the free packs: invoiced + free = ordered on 98.9% of supplied scheme lines, and invoiced = ordered on 0%. Fill = (invoiced + free) ÷ ordered: FY26Q1 99.5% → FY27Q2 84.8%. Non-scheme SKUs: 100% → 98.8% (FY27Q2).

**Scheme SKUs**
- ₹17.47 cr of the FY27H1 unfilled is on Tier A SKUs.
- Tier A fill went from 98.8% (FY26Q1) to 66.8% (FY27Q2).
- In FY27, Tier A fill was 56.9% in the last 9 days of the quarter vs 90.5% on other days.

**Demand shift** (share of ordered packs, FY26Q2 → FY27Q2)

| CFA | FY26Q2 | FY27Q2 |
|---|---|---|
| N02 | 15.3% | 21.3% |
| E01 | 17.8% | 12.7% |

**Sep-26 snapshot (cnf_stock_snapshot)**
- Months of cover (stock value ÷ avg monthly outward value, one outward figure per CFA-SKU): E01 3.31, N02 0.32, national 1.74. On packs it is E01 3.80, N02 0.24, national 1.90. v1 of the note used 5.07 / 0.85, a different averaging; it has been replaced.
- N02 has 23 of 36 SKUs at zero.
- E01 holds ₹1.66 cr above 3 months of cover.
- 209 CFA-SKU stock-outs coincide with more than 3 months of cover at another CFA. In 114 of them, E01 holds the excess.

**Production vs orders (batch_master batch_qty_packs by mfg quarter ÷ ordered packs)**
- Ratio went from 1.11 (FY25Q1) to 0.74 (FY27Q2).
- Tier A SKUs: 0.42–0.73 (e.g. PFL1105 0.42, PFL1002 0.57).

**Other P1 evidence**
- **New stockists:** STK0151–0156, appointed 1 Nov 2025 – 9 Feb 2026, all on CF-N02 (stockist_master).
- **Re-orders:** 448 of 2,628 unsupplied lines were re-ordered within 7 days.
- **Documents:**
  - WA0003: MAPE ~14; allocation "still on the FY25 split".
  - doc 04 p1: Kavita, allocation shares.
  - doc 04 p3: Vaishali, allocation tab.
  - doc 06 p2: "national stock is sufficient".
  - CALL_REC_9935, WA0004, WA0011.

## P2: Scheme loading → expiry claims (schemes2.py, schemes3.py; inline shelf-life check)

**Share of sales vs claims.** The 15 scheme SKUs carry 62.5% of primary sales but 95.9% of NE/Expired claim ₹.

**Claim rates (NE + Expired claims ÷ sales)**

| Period | Scheme SKUs | Non-scheme SKUs |
|---|---|---|
| L4Q | 4.25% (₹5.186 cr on ₹122.05 cr sales) | 0.35% (₹0.276 cr on ₹79.37 cr) |
| FY25Q1–Q2 (before 10+2) | 0.35% | 0.30% |

**Excess claims, L4Q.** ₹122.05 cr × (4.25% − 0.35%) = ₹4.76 cr.

**Shelf-life control (L4Q)**
- 24-month SKUs: scheme 3.42% vs non-scheme 0.71%.
- 18-month SKUs are scheme-only: 6.73%.
- 36-month SKUs: 0.04% vs 0.03%.

**Traceable claims.** 88.2% of traceable claim ₹ falls on stockist-batch pairs that were supplied under a scheme (evidence_scheme_orders.csv).

**Quarter-end share (last 9 days of the quarter)**
- FY25Q1–Q2: 20.5–21.0%.
- FY25Q3, FY25Q4, FY26Q1: 33.8%, 32.5%, 33.4%.
- FY27Q1: 29.2%.

**FOC over the 3% cap (₹ cr)**

| Quarter | Over cap |
|---|---|
| FY25Q3 | 1.103 |
| FY25Q4 | 0.897 |
| FY26Q1 | 0.885 |
| FY26Q2 | 0.387 |
| FY26Q3 | 0.235 |
| FY26Q4 | 0.094 |
| FY27Q1 | 0.354 |
| **Total** | **3.954** |

FY27Q2 came in at 2.82%. The circular planned 4.1% (doc 05 p3).

**STK0140 (New Enterprises, Guntur).** About ₹11.8 lakh bought on 20–30 Sep 2026, including ₹4.54 lakh on 26 Sep with 1,314 free packs (primary_sales; WA0011).

**Other documents**
- WA0004: Monte LC loading.
- doc 04 p2: Arjun; Neha on the cap.
- doc 05 p4: CFO exception approval.
- doc 02 p3: §4.5 stock norm.

## P3: Hooghly FEFO (fefo.py, fefo2.py, fefo3.py, ps_fefo.pkl)

**FEFO inversion.** This is the share of packs shipped from a batch newer than another batch of the same SKU that the same CFA shipped later (within 90 days).

| E01 period | Inversion |
|---|---|
| Jan-26 | 17.4% |
| Feb-26 | 42.4% |
| Mar-26 | 71.8% |
| Apr-26 | 77.9% |
| Jun-26 | 81.3% |
| FY27Q1 | 77.7% |
| FY27Q2 | 70.7% |

Other CFAs: 9–28%.

**E01 stock with RSL under 60% (share of value)**
- Sep-25 0.3% → Mar-26 12.1% → Sep-26 30.2%.
- Sep-26 value ₹117.9 lakh: cardio 39.6, gastro 30.1, pain 23.1.
- Other CFAs: ≤6.6%.

**Short-dated dispatches.** 194 invoice lines with RSL under 60% since Feb-26, worth ₹94.8 lakh. In FY27Q2, 5.0% of E01 lines vs 1–2.7% at other CFAs.

**Write-off risk.** The nearest expiry at E01 is 182 days away. Projected write-off is ₹0 under FEFO and ₹6.7 lakh under LIFO.

**Documents**
- WA0007: aisle 14.
- doc 05 p1: STK0061 PFL1404 E2540483, mixed batches.
- doc 05 p2: 96% pallet capacity.
- doc 03 p4: FEFO self-declaration; §4.3 notice.
- doc 04 p2: Kavita on Hooghly.

## P4: Credit-note turnaround (claims.py, claims2.py)

- Time from claim to credit note: median 42 days, mean 45.2. 75.8% of claims take over 30 days.
- Pending: 360 claims, ₹95.9 lakh. 129 of them are over 30 days (₹33.3 lakh).
- Matrix Medicos: CLM-2607-02627 = expiry_claims row 4059 (STK0143, ₹68,004.30, Pending). See CALL_REC_8662 and doc 05 p5.

## P5: Leakage (claims3.py, claims4.py, claims5.py, leakage.py)

**Double credits (evidence_double_credits.csv)**
- 61 claims, ₹11,14,437. Each repeats the same stockist, batch and quantity, and both claims were credited.
- 35 of the 61 have no invoice reference. 95% have claim_no sequence ≥4380, vs 2.8% of all claims.
- Example: row 3595 (CLM-2605-04488, CN/N01/2606/92434) duplicates row 3268 (CLM-2603-01616, CN/N01/2604/17941). Both are STK0025, PFL1401, F2440122, 272 packs, ₹26,846.40.

**§5.2 breakage / short supply lodged more than 7 days after the invoice (breakage_window.py, evidence_breakage_late.csv)**
- 232 claims. 215 were credited, ₹9.25 lakh (L4Q ₹3.50 lakh); 17 are pending, ₹0.56 lakh. Median 15 days after the invoice. None overlap with the union below.

**Pending repeats of already-credited claims.** 8 claims, ₹2,52,609: CLM-2608-04501, CLM-2609-04391, CLM-2605-01769, CLM-2608-04447, CLM-2608-04484, CLM-2609-04401, CLM-2608-04485, CLM-2609-04495.

**§5.5 over-quantity (evidence_qty_limit_breaches.csv)**
- 44 claims across 36 stockist-batch pairs. Excess ₹1,82,214, of which ₹1,79,438 was credited.
- Example: row 3205 (CLM-2603-02697, STK0126, J2410392), 2,388 claimed vs 2,049 supplied.

**§5.2 window (evidence_window_breaches.csv)**
- Late (more than 90 days after expiry): 81 claims, ₹14.5 lakh. 64 were credited, ₹10.69 lakh.
- Example: row 3800 (CLM-2512-01707), ₹1,10,670, 137 days after expiry.
- Early (more than 90 days before expiry): 161 claims, 148 credited, ₹24.25 lakh. This is not counted in the headline.

**Union of hard credited breaches (duplicate + quantity + late; evidence_credited_rule_breaches.csv)**
- 158 claims, ₹23.91 lakh. ₹19.23 lakh of it is in L4Q.
- Pending claims that hit a rule: 33, ₹13.86 lakh.
- **Headline in the note (v2):** union + late breakage = 373 claims, ₹33.17 lakh credited (L4Q ₹22.73 lakh).

**No invoice reference.** 19.5% of claims: 804 NE/Expired claims, ₹1.50 cr, of which ₹1.30 cr was credited (doc 05 p5 says 19%; doc 04 p2).

**Mailbox checks (claim_emails × primary_sales × expiry_claims)**
- EML-017 (STK0110, K2430146): 705 strips claimed; 441 supplied (INV/S01/2502/029631 325 + INV/S01/2503/033110 116).
- EML-014 (STK0119, M2400719): 693 strips claimed; 462 invoiced (INV/S01/2506/041964).
- EML-019 (STK0143, A2530386, 206 strips): already credited as CLM-2607-02943.
- EML-015 (STK0064, G2630157): batch exists but was never sold to STK0064.

**Prompt injection.** claim_emails row 27 (EML-017, STK0110). Related emails: EML-018 has no stockist code (row 6); EML-011 is from a personal address (row 19).

## Checked after peer review (v2)

- **Wrong-CFA claims (§5.1):** 0 in the cleaned data. In every claim, the claim CFA = the stockist's home CFA = the CFA that billed the batch = the invoice-reference prefix.
- **Claim number used twice:** 23 raw rows are exact duplicates (same CN number). They are dropped in clean.py and are not leakage.
- **QBR NE claims FY27Q1:** claim_value sum ₹1.354 cr. 18 rows have a blank value; at qty × PTS the total is ₹1.415 cr = QBR.

## Added in v3 (after comparing with Mohit's Final Plan)

**Allocation vs scheme windows** (`alloc_window_split.py`, `ps_lines.pkl`)
- Unfilled value = (ordered − invoiced − free, floored at 0) × PTS.
- The scheme window runs from the 22nd to month-end in Mar, Jun, Sep and Dec.

| Period | Unfilled | In the windows | Outside the windows |
|---|---|---|---|
| FY27H1 | ₹18.3 cr | ₹14.76 cr | ₹3.54 cr |
| L4Q | ₹33.31 cr | ₹28.16 cr | ₹5.15 cr |

- Outside the windows in H1, other CFAs' spare stock could have covered ₹1.76 cr (50%). Spare stock = previous month-end closing stock − 2 × average monthly outward, × PTS, capped at the need.
- ×2 gave ~₹3.5 cr/yr on the snapshot `avg_monthly_outward_packs` field (matched Mohit's ₹3.5 cr). **Corrected 28 Nov:** that field is only about 0.35 of invoiced paid packs, so spare stock was overstated. With outward taken from invoices (median of the last 6 months, as the app does), other C&Fs' spare stock covers ₹0.32 cr of the ₹3.54 cr (9%) in H1; ×2 = **~₹0.6 cr/yr** (`alloc_recoverable.py`, `dump_outward.py`). The old basis reproduces ₹1.76 cr, so the method is unchanged. Sensitivity: buffer 1 month → ₹5.1 cr/yr; 0 months → ₹7.1 cr/yr (all of it). The result depends on the 2-month cover Kavita said stays at the C&F. The monthly snapshots exist only from Apr 2026, so H1 ×2 is the only basis.

**Short-dated dispatch, all CFAs** (`short_dated_network.py`)
- Basis: L4Q (FY26Q3–FY27Q2) lines with RSL < 60%.
  - RSL = (expiry − invoice date) / (shelf_life_months × 30.44).
  - Value = (invoiced + free) × PTS.
- Result: **₹6.28 cr on 1,171 lines**.
- By CFA: E01 1.25, N01 1.08, N02 0.70, S01 1.33, S02 0.84, W01 1.07 (₹ cr).
- This matches Mohit exactly. The E01-since-Feb-26 figure (₹94.8 L, 194 lines) is unchanged.

**Leakage reconciliation** (`leakage_reconcile.py`)
- Credited claims in L4Q that break the three rules (duplicate, late expiry over 90 days, late breakage): **185 claims, ₹22.05 L**. This is close to Mohit's ₹21.9 L.
- Adding the quantity-over-supply excess (₹0.68 L) gives ₹22.73 L, the "₹22.7 L L4Q" in the note.
- All four rules over 30 months: ₹33.17 L, 373 claims.
- Pending queue on the same three rules:
  - On the register-flag basis: 33 claims, ₹4.28 L.
  - On the prototype triage basis: **41 claims, ₹7.37 L** (Mohit: 38 claims, ₹7.25 L; not exact).
- Mohit's "69% over 30 days" is still not reproduced. The closest figures are 74.9% (L4Q credited) and 66.2% (FY27Q2).

## Added in v4 (FDE Academy Q&A thread #58, 18–19 Nov 2026)

Client answers used as references (full table in `handover_context.md` §15):
- **Neha Bansal:** any failed check goes to a person, with no value limit; the claim date is the receipt date; a resubmission is a new claim with a new date (the cause of the 61 double credits); P4 delay comes from late C&F verification, the monthly register and a two-person team (~4,000 lines a year).
- **Arjun Sethi:** the December scheme goes ahead, and the SKU list is due about a month before the 22 Dec window; "too much" stock = 2.5 months per SKU; he claims FOC was above 3% every quarter since Dec 2024. **Unresolved:** our data shows FY27Q2 at 2.82% (table above), so the FY27Q2 basis needs rechecking.
- **Kavita Rao:** returns are approved the same day and the move takes 10–14 days. Direct C&F-to-C&F transfers are not allowed. Shares change from the next cycle.
- **Rohan Mehta:** no order system. One pilot on existing data.

**Prototype re-run with the answers** (`claim_desk_proto.py`: `EARLY_NE_ACTION = QTY_OVER_ACTION = "person"`, soft failures go to a person)
- Pending queue (360 claims): **205 approve (₹54.30 L), 114 person (₹34.28 L), 41 reject (₹7.37 L)**. The 41 / ₹7.37 L equals the three-rule figure in `leakage_reconcile.py`.
- The credited-claims audit runs strict and still reproduces the 373-claim headline.
- Mailbox (`email_eval.py`): Approve 8, Needs person 11, Reject 6, Already logged 2, Status 5, Forward 3.

## Not material

- Breakage claims are 0.01–0.02% of sales.
- No scheme lines fall outside their validity, SKU list or terms (schemes3.py; checked with ceil rounding).

## Excluded

971 claims are on pre-FY25 batches whose invoices fall before the data window. They are excluded from the breach tests and listed as an open question.


## 20 Nov: FDE Academy replies (adityaagarwal-fde)
Full list in `fde_academy_responses_20nov.md`. Key evidence changes: register holds only claim and credit dates (P4 per-step delay not measurable); pre-Apr-2024 batches archived (971 claims escalate, not reject); person may reject, tool recommends; no-invoice rule needs batch invoiced + qty within + written AM approval naming the claim; Arjun withdrew "every quarter above 3%" (above until June; FY27Q2 2.82% confirmed); Mohit: quote 75.8%, one annual leakage figure with rules and period; hosted model and Vercel approved for extract data.

Claim-desk effect (v2.4, pytest 53): Reject recommended for early NE and over-quantity; pending queue 205 approve (₹54.30 L) / 97 person (₹24.14 L) / 58 reject (₹17.51 L); mailbox lines 8 / 9 / 8 plus 2 logged, 5 status, 3 forward; audit of credited claims still 373. A box conversion now flags `unit_converted` (EML-008 goes to a person; it was wrongly approved before the fix). Scripts: `starter/tests/test_emails.py`, `starter/agent/graph.py::audit_credited`.


## P2 reconciliation (25 Nov, `starter/agent/schemes.py`)
The app recomputes the scheme table from the starter data: scheme SKUs 4.20% vs 0.35% (₹5.131 cr on ₹122.05 cr sales), extra ₹4.71 cr a year. The ₹4.76 cr above (4.25%, ₹5.186 cr) also counted the 31 rejected claims (₹5.5 L), which are not a cost. Use "about ₹4.7 cr" going forward; the note and deck say "about ₹4.8 cr" and are within rounding.
P1 numbers reproduced by `agent/supply.py`: ₹33.31 cr, ₹30.77 cr conservative, ₹28.16 cr in window, ₹5.15 cr outside. P3 by `agent/stock.py`: 30.2% / ₹1.18 cr, ₹94.8 L since Feb-26, ₹6.28 cr and 1,171 lines.
