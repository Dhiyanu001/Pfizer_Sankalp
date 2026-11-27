"""Submitted-claim rules (claim branch): one test per rule, plus rule editing and input checks."""
from agent import claim_rules as cr

R = cr.merge_rules({})
OK = {"claim_date": "2026-10-16", "stockist_code": "STK0117", "batch_no": "L2400579", "claim_type": "Near expiry", "qty_claimed": 38, "original_invoice_ref": "INV/S01/2507/044588"}


def check(**over):
    c, problems = cr.normalise_input({**OK, **over}); assert not problems, problems
    return cr.check_new([c], R)[0]


def status(r, rule):
    return [x["status"] for x in r["checks"] if x["rule"] == rule]


def test_clean_claim_qualifies():
    r = check(); assert r["verdict"] == "Pass"
    assert status(r, "window") == ["pass"] and status(r, "qty") == ["pass"] and status(r, "invoice") == ["pass"]
    assert round(r["value"]) == 5749 and r["supplied"] == 276


def test_window_too_early_rejects():
    r = check(claim_date="2026-03-01"); assert "reject" in status(r, "window") and r["verdict"] == "Reject"


def test_window_too_late_rejects():
    r = check(claim_date="2026-10-16", stockist_code="STK0074", batch_no="E2400458", claim_type="Expired", qty_claimed=66, original_invoice_ref="INV/E01/2411/020064")
    assert status(r, "window") == ["reject"]


def test_quantity_above_supplied_rejects():
    r = check(qty_claimed=500); assert status(r, "qty") == ["reject"]


def test_duplicate_of_earlier_claim_rejects():
    r = check(claim_date="2026-10-15", stockist_code="STK0025", batch_no="F2440122", qty_claimed=272, original_invoice_ref="")
    assert status(r, "duplicate") == ["reject"] and r["prior_qty"] > 0


def test_no_invoice_goes_to_person_by_default_and_rejects_when_edited():
    assert status(check(original_invoice_ref=""), "invoice") == ["person"]
    c, _ = cr.normalise_input({**OK, "original_invoice_ref": ""})
    r = cr.check_new([c], cr.merge_rules({"no_invoice_action": {"value": "reject"}}))[0]
    assert status(r, "invoice") == ["reject"] and r["verdict"] == "Reject"


def test_invoice_billed_to_someone_else_rejects():
    r = check(stockist_code="STK0001"); assert "reject" in status(r, "invoice")


def test_unknown_batch_needs_a_person():
    r = check(batch_no="ZZ999"); assert status(r, "batch") == ["person"] and r["verdict"] != "Pass"


def test_expiry_mismatch_needs_a_person():
    r = check(expiry_date_as_claimed="2030-01-01"); assert status(r, "expiry") == ["person"]


def test_high_value_control_and_switching_it_off():
    c, _ = cr.normalise_input(OK)
    low = cr.merge_rules({"high_value": {"value": 1000}}); assert "person" in status(cr.check_new([c], low)[0], "high_value")
    off = cr.merge_rules({"high_value": {"value": 1000, "on": False}}); assert status(cr.check_new([c], off)[0], "high_value") == []


def test_two_new_claims_in_one_batch_catch_each_other():
    c, _ = cr.normalise_input(OK); r = cr.check_new([c, {**c, "claim_no": "NEW2"}], R)
    assert r[0]["verdict"] == "Pass" and status(r[1], "duplicate") == ["reject"]


def test_merge_rules_ignores_bad_values():
    m = cr.merge_rules({"ne_window_days": {"value": "abc"}, "duplicate_match": {"value": "nonsense"}, "unknown": {"value": 1}, "ne_window_days_x": 5})
    assert m["ne_window_days"]["value"] == 90 and m["duplicate_match"]["value"] == "batch+qty" and "unknown" not in m
    assert cr.merge_rules({"ne_window_days": {"value": -5}})["ne_window_days"]["value"] == 0


def test_normalise_input_lists_problems_and_cleans_refs():
    c, p = cr.normalise_input({"claim_date": "16/10/2026", "qty_claimed": "x", "stockist_code": "stk-0117", "original_invoice_ref": "inv-s01/2507/044588"})
    assert any("date" in x for x in p) and any("Quantity" in x for x in p) and c["stk"] == "STK0117" and c["inv_ref"] == "INV/S01/2507/044588"


def test_register_totals_match_the_dashboard():
    reg = cr.check_register(R); n = lambda v: sum(1 for c in reg if c["verdict"] == v)
    assert (n("Pass"), n("Needs a person"), n("Reject")) == (1251, 2670, 582)
