"""The live rule functions reproduce the verified back-test (Final Plan, "Outcome and money").
Needs data/clean/. No key."""
from datetime import date

import pytest

from agent.backtest import credited_twice, run_backtest

YEAR = (date(2025, 10, 1), date(2026, 9, 30))


@pytest.fixture(scope="module")
def verified():
    return run_backtest(fix_prefix=False)  # invoice refs matched as written, as in the verified analysis


@pytest.fixture(scope="module")
def live():
    return run_backtest(fix_prefix=True)


def test_credited_against_hard_rules_last_four_quarters_is_21_9_lakh(verified):
    n, value = verified.total("Credited", *YEAR)
    assert n == 181
    assert value / 1e5 == pytest.approx(21.9, abs=0.05)


def test_pending_claims_rejected_now_is_7_25_lakh(verified):
    n, value = verified.total("Pending")
    assert n == 38
    assert value / 1e5 == pytest.approx(7.25, abs=0.01)


def test_credited_twice_over_30_months_is_11_2_lakh():
    n, value, dup = credited_twice()
    assert n == 61
    assert value / 1e5 == pytest.approx(11.2, abs=0.01)
    assert "STK0025" in set(dup["stockist_code"])  # the double credit named in the plan


def test_reading_inv_dash_refs_only_adds_claims(verified, live):
    """Live behaviour reads INV-W01/... as INV/W01/...: 4 more credited, 3 more pending caught."""
    assert live.total("Credited", *YEAR)[0] - verified.total("Credited", *YEAR)[0] == 4
    assert live.total("Pending")[0] - verified.total("Pending")[0] == 3
    v = verified.claims.set_index("claim_no")["hard_fail"]
    lv = live.claims.set_index("claim_no")["hard_fail"]
    assert not (v & ~lv).any()  # nothing the verified run caught is lost


def test_first_claim_of_a_duplicate_pair_is_not_flagged(verified):
    _, _, dup = credited_twice()
    flagged = verified.claims.set_index("claim_no")
    for claim_no in dup["claim_no"].head(5):
        assert "duplicate" in flagged.loc[claim_no, "failed"]


def test_over_invoiced_reproduces_the_discovery_figure():
    """44 claims took a stockist's total on a batch above what was invoiced: Rs 1.82 L excess,
    Rs 1.79 L of it credited (discovery note). Claims with no supply on record are left out."""
    from agent.backtest import over_invoiced
    ov = over_invoiced()
    assert len(ov) == 44
    assert round(ov["excess_inr"].sum() / 1e5, 2) == 1.82
    assert round(ov.loc[ov["status"] == "Credited", "excess_inr"].sum() / 1e5, 2) == 1.79
    assert (ov["supplied_before"] > 0).all() and (ov["excess_packs"] <= ov["qty_claimed"]).all()


def test_one_annual_leakage_figure_names_rules_and_period():
    """Client, 26 Nov: one yearly figure, rules named, period stated, over-invoiced claims included."""
    from agent.backtest import annual_leakage
    a = annual_leakage()
    assert a["period"] == "01 Oct 2025 to 30 Sep 2026" and len(a["rules"]) == 4
    assert (a["hard_rule_claims"], round(a["hard_rule_inr"] / 1e5, 2)) == (185, 22.12)
    assert (a["over_invoiced_claims"], round(a["over_invoiced_excess_inr"] / 1e5, 2)) == (17, 0.68)
    assert round(a["total_inr"] / 1e5, 2) == 22.80
