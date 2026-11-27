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
