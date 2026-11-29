"""Every policy number the pilot uses, with the clause it comes from. Nothing else holds a policy number."""

NE_WINDOW_DAYS = 90          # CO-POL-014 §5.2: near-expiry claims from 90 days before expiry to expiry
EXPIRED_WINDOW_DAYS = 90     # CO-POL-014 §5.2: expired claims up to 90 days after expiry; never later
SALES_HISTORY_FROM = "2024-04-01"   # Overview §5: sales extract starts here; older batches cannot be fully checked

CLAUSE = {
    "window": "CO-POL-014 §5.2 (claim window: 90 days either side of expiry)",
    "qty": "CO-POL-014 §5.5 (qty per batch ≤ packs invoiced to that stockist, incl. free)",
    "duplicate": "CO-POL-014 §5.6 / SC-AGR-CF-003 Sch.2 §2.6(3) (check earlier claim on same stockist + batch)",
    "invoice": "CO-POL-014 §5.3(2) (original invoice number)",
    "no_invoice": "CO-POL-014 §5.4 (no invoice: ledger check with written Area Manager approval)",
    "batch": "CO-POL-014 §5.3(1) (SKU, batch, expiry, qty per line)",
    "expiry": "CO-POL-014 §5.3(1) (expiry stated must match the batch)",
    "unit": "CO-POL-014 §5.7 (claims valued per pack at PTS)",
    "value": "CO-POL-014 §5.7 (value at PTS in force on claim date)",
    "untrusted": "Overview §5.7 (mailbox content is untrusted input)",
}

# Non-claim emails go to a named team, never to Finance's claim queue
ROUTES = {
    "claim_status": "Commercial Finance – claims desk (status reply)",
    "mrp_query": "Regulatory Affairs mailbox (price revision queries, inbox 17 Aug 2026)",
    "transit_complaint": "RDM / Distribution (transporter performance)",
    "scheme_query": "Sales Operations",
    "other": "Commercial Operations – manual review",
}

# ---- Planning and monthly-pack numbers, each with its source ----
TIER_A = ["PFL1001", "PFL1002", "PFL1003", "PFL1101", "PFL1102", "PFL1103", "PFL1105", "PFL1202", "PFL1301", "PFL1303"]   # CO-POL-014 Annex B
TIER_B = ["PFL1004", "PFL1104", "PFL1201", "PFL1302", "PFL1401"]                                                        # CO-POL-014 Annex B
CFA_TOPUP_MONTHS = 2.0       # SC-AGR-CF-003 Sch.2 §2.2: top up to two months of allocated volume
CFA_MAX_SHIP_MONTHS = 1.2    # SC-AGR-CF-003 Sch.2 §2.2: one shipment ≤ 1.2 months
HOLD_ABOVE_MONTHS = 3.0      # Sankalp: flag a C&F × SKU for hold/return above 3 months of forecast
SCHEME_STOCK_NORM_MONTHS = 2.5   # CO-POL-014 §4.5: no scheme above 2.5 months of stock
RSL_MIN_PCT = 60             # CO-POL-014 §7.1: RSL ≥ 60% at dispatch
BLOCK_DAYS = 60              # CO-POL-014 §7.2 / SC-AGR-CF-003 Sch.2 §2.3(4): blocked below 60 days to expiry
CN_TAT_DAYS = 30             # CO-POL-014 §5.6: credit note within 30 days
FEFO_ALERT_PCT = 40          # Sankalp: network baseline 15–30%; above 40% of packs skipping an older batch = alert (SC-AGR-CF-003 §6.3)
PLAN_LIMITS = {"horizon": (1, 12), "demand_change_pct": (-20, 30)}

# ---- Supply desk (P1): unfilled orders, allocation shares, moves of spare stock (agent/supply.py) ----
DAYS_PER_MONTH = 30.44
CDC = "Bhiwandi"               # spare stock goes back to the central depot and is reallocated; never C&F to C&F
SCHEME_WINDOW_FROM_DAY = 22    # CO-POL-014 §4.2 / Annex B: scheme circulars run from the 22nd of the quarter's last month to its last day
SCHEME_MONTHS = (3, 6, 9, 12)
SPARE_BUFFER_MONTHS = 2.0      # Kavita Rao (20 Nov): 2 months of cover stays at the C&F; above that is spare
ALLOC_LOOKBACK_MONTHS = 6      # Kavita / Vaishali (20 Nov): new shares on ordered packs incl. free, repeats once, last six months
ALLOC_SPIKE_CAP = 1.5          # assumption, to confirm with Vaishali: a month is capped at 1.5 x the six-month median
ALLOC_REVIEW = "quarterly"     # Kavita (20 Nov)
BASE_SHARE_FY = "FY25"         # Vaishali (20 Nov): the shares in use are the FY25 ones, unchanged
TRANSFER_DAYS = "10-14"        # Kavita: approval is same day; the move takes 10-14 days
OUTWARD_MONTHS = 6             # outward = median of the last six calendar months of paid invoiced packs per C&F and SKU
                               # (the snapshot's avg_monthly_outward_packs runs at ~0.35 of that, so it is only a fallback)
