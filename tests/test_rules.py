from datetime import date
from agent import rules

EXP = date(2026, 9, 30)

def test_window_boundaries():
    assert rules.check_window(date(2026, 7, 2), EXP, []).status == "pass"      # exactly 90 days before
    assert rules.check_window(date(2026, 7, 1), EXP, []).status == "fail"      # 91 days before
    assert rules.check_window(date(2026, 12, 29), EXP, []).status == "pass"    # 90 days after
    assert rules.check_window(date(2026, 12, 30), EXP, []).status == "fail"    # 91 days after

def test_parse_expiry_formats():
    for t, ym in [("Sep 2026", (2026, 9)), ("Oct-26", (2026, 10)), ("09/2026", (2026, 9)), ("31-10-2026", (2026, 10)), ("30-06-2028", (2028, 6)), ("11/2026", (2026, 11))]:
        assert rules.parse_expiry(t) == ym, t
    assert rules.parse_expiry("soon") is None

def test_stated_expiry_mismatch():
    assert rules.check_stated_expiry("Mar 2027", EXP, []).status == "fail"
    assert rules.check_stated_expiry("09/2026", EXP, []).status == "pass"
    assert rules.check_stated_expiry(None, EXP, []).status == "pass"
    assert rules.check_stated_expiry("next year", EXP, []).status == "person"

def test_qty_limit_boundaries():
    assert rules.check_qty(100, "strips", 100, 0, True, []).status == "pass"   # at the limit
    assert rules.check_qty(101, "strips", 100, 0, True, []).status == "fail"   # one over
    assert rules.check_qty(60, "strips", 100, 41, True, []).status == "fail"   # cumulative over
    assert rules.check_qty(10, "strips", 0, 0, True, []).status == "fail"      # never supplied
    assert rules.check_qty(10, "strips", 0, 0, False, []).status == "person"   # history incomplete
    assert rules.check_qty(43, "boxes", 500, 0, True, []).status == "person"   # unit not packs
    assert rules.check_qty(None, None, 500, 0, True, []).status == "person"

def test_duplicate():
    assert rules.check_duplicate([]).status == "pass"
    assert rules.check_duplicate([{"claim_no": "CLM-1", "date": "2026-01-01", "qty": 5, "status": "Credited", "source": "x"}]).status == "fail"

def test_invoice():
    inv = {"found": True, "invoice_no": "INV/A", "date": "2025-01-01", "stockist_code": "STK0001", "batches": ["B1"], "source": "s"}
    assert rules.check_invoice(inv, "STK0001", "B1").status == "pass"
    assert rules.check_invoice(inv, "STK0002", "B1").status == "fail"
    assert rules.check_invoice(inv, "STK0001", "B2").status == "fail"
    assert rules.check_invoice({"found": False, "invoice_no": "INV/X"}, "STK0001", "B1").status == "fail"
    assert rules.check_invoice(None, "STK0001", "B1").status == "person"

def test_batch_typo():
    assert rules.fix_batch_typo("K23O0830") == "K2300830"
    assert rules.fix_batch_typo("K2300830") is None

def test_verdicts():
    C = rules.Check
    assert rules.line_verdict([C("a", "pass", "", "", []), C("b", "fail", "", "", [])]) == "Reject"
    assert rules.line_verdict([C("a", "person", "", "", [])]) == "Needs a person"
    assert rules.email_verdict(["Ready to log"], []) == "Ready to log"
    assert rules.email_verdict(["Ready to log"], ["flag"]) == "Needs a person"
    assert rules.email_verdict([], []) == "Needs a person"
