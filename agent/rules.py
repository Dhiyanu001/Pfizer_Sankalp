"""Business rules: plain functions, no model, no I/O. Each returns a Check with the clause it applies.
status: "pass" | "fail" (a rule with a number failed → reject) | "person" (information missing → needs a person)."""
import re
from dataclasses import dataclass, asdict
from datetime import date

from agent import config


@dataclass
class Check:
    rule: str
    status: str
    detail: str
    clause: str
    evidence: list

    def dict(self):
        return asdict(self)


MON = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def parse_expiry(text: str | None):
    """'Sep 2026', 'Oct-26', '09/2026', '31-10-2026', '30-06-2028' → (year, month); None if unreadable."""
    if not text:
        return None
    t = text.strip().lower()
    m = re.fullmatch(r"(\d{1,2})[-/](\d{1,2})[-/](20\d{2})", t)
    if m:
        return int(m.group(3)), int(m.group(2))
    m = re.fullmatch(r"(\d{1,2})/(20\d{2}|\d{2})", t)
    if m:
        y = int(m.group(2)); return (y if y > 99 else 2000 + y), int(m.group(1))
    m = re.fullmatch(r"([a-z]{3})[a-z]*[\s\-']*(20\d{2}|\d{2})", t)
    if m and m.group(1) in MON:
        y = int(m.group(2)); return (y if y > 99 else 2000 + y), MON[m.group(1)]
    return None


def fix_batch_typo(batch_no: str) -> str | None:
    """Letter O typed for zero in the digit part (K23O0830 → K2300830). Returns the fix or None."""
    b = batch_no.strip().upper()
    if len(b) == 8 and b[0].isalpha() and "O" in b[1:]:
        fixed = b[0] + b[1:].replace("O", "0")
        return fixed if fixed[1:].isdigit() else None
    return None


def check_window(received: date, expiry: date, evidence) -> Check:
    days = (received - expiry).days
    if days < -config.NE_WINDOW_DAYS:
        return Check("window", "fail", f"Expiry {expiry:%d-%b-%Y} is {-days} days away: too early for a near-expiry claim (opens {config.NE_WINDOW_DAYS} days before).", config.CLAUSE["window"], evidence)
    if days > config.EXPIRED_WINDOW_DAYS:
        return Check("window", "fail", f"Expired {days} days ago: more than {config.EXPIRED_WINDOW_DAYS} days, not accepted under any circumstances.", config.CLAUSE["window"], evidence)
    kind = "near expiry" if days <= 0 else "expired"
    return Check("window", "pass", f"Within the window ({kind}, {abs(days)} days {'before' if days <= 0 else 'after'} expiry).", config.CLAUSE["window"], evidence)


def check_stated_expiry(stated: str | None, expiry: date, evidence) -> Check:
    ym = parse_expiry(stated)
    if stated and ym is None:
        return Check("expiry", "person", f"Stated expiry '{stated}' could not be read.", config.CLAUSE["expiry"], evidence)
    if ym is None:
        return Check("expiry", "pass", "No expiry stated; batch master expiry used.", config.CLAUSE["expiry"], evidence)
    if ym != (expiry.year, expiry.month):
        return Check("expiry", "fail", f"Stated expiry {ym[1]:02d}/{ym[0]} does not match batch master {expiry:%m/%Y}.", config.CLAUSE["expiry"], evidence)
    return Check("expiry", "pass", f"Stated expiry matches batch master ({expiry:%m/%Y}).", config.CLAUSE["expiry"], evidence)


def check_duplicate(earlier: list) -> Check:
    if not earlier:
        return Check("duplicate", "pass", "No earlier claim on this stockist + batch.", config.CLAUSE["duplicate"], [])
    e = earlier[-1]
    return Check("duplicate", "fail", f"Already claimed as {e['claim_no']} on {e['date']} ({e['qty']} packs, {e['status']}). Treat as a resend: reply with that claim's status.",
                 config.CLAUSE["duplicate"], [x["source"] for x in earlier])


def check_qty(qty: int | None, unit: str | None, supplied_packs: int, earlier_qty: int, history_complete: bool, evidence) -> Check:
    if qty is None:
        return Check("qty", "person", "No quantity stated.", config.CLAUSE["qty"], evidence)
    if unit and unit.lower() not in ("pack", "packs", "strip", "strips", "bottle", "bottles", "tube", "tubes", "unit", "units"):
        return Check("qty", "person", f"Quantity given as {qty} {unit}; confirm the number of packs.", config.CLAUSE["unit"], evidence)
    if supplied_packs == 0 and history_complete:
        return Check("qty", "fail", "This batch was never invoiced to this stockist.", config.CLAUSE["qty"], evidence)
    if not history_complete:
        return Check("qty", "person", f"Batch made before {config.SALES_HISTORY_FROM}: sales history incomplete ({supplied_packs} packs seen).", config.CLAUSE["qty"], evidence)
    if qty + earlier_qty > supplied_packs:
        return Check("qty", "fail", f"{qty} claimed + {earlier_qty} claimed before = {qty + earlier_qty}, above {supplied_packs} packs supplied.", config.CLAUSE["qty"], evidence)
    return Check("qty", "pass", f"{qty} packs ≤ {supplied_packs - earlier_qty} still claimable of {supplied_packs} supplied.", config.CLAUSE["qty"], evidence)


def check_invoice(inv: dict | None, stockist_code: str, batch_no: str) -> Check:
    if inv is None:
        return Check("invoice", "person", "No invoice number: ledger check and written Area Manager approval needed.", config.CLAUSE["no_invoice"], [])
    if not inv["found"]:
        return Check("invoice", "fail", f"Invoice {inv['invoice_no']} not found in sales.", config.CLAUSE["invoice"], [])
    if inv["stockist_code"] != stockist_code:
        return Check("invoice", "fail", f"Invoice {inv['invoice_no']} was billed to {inv['stockist_code']}, not {stockist_code}.", config.CLAUSE["invoice"], [inv["source"]])
    if batch_no not in inv["batches"]:
        return Check("invoice", "fail", f"Batch {batch_no} is not on invoice {inv['invoice_no']}.", config.CLAUSE["invoice"], [inv["source"]])
    return Check("invoice", "pass", f"Invoice {inv['invoice_no']} ({inv['date']}) is to this stockist and carries this batch.", config.CLAUSE["invoice"], [inv["source"]])


def line_verdict(checks: list) -> str:
    if any(c.status == "fail" for c in checks):
        return "Reject"
    if any(c.status == "person" for c in checks):
        return "Needs a person"
    return "Ready to log"


def email_verdict(line_verdicts: list, flags: list) -> str:
    if "Reject" in line_verdicts:
        return "Reject"
    if flags or "Needs a person" in line_verdicts or not line_verdicts:
        return "Needs a person"
    return "Ready to log"
