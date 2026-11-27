"""Planner rules: trend cap, dispatch rule, shares, back-test regression, validation, and the number check on the model's summary."""
import pytest
from agent import config, planning, plan_nodes as pn


def test_trend_cap():
    assert planning.trend_factor(100, 100) == 1.0
    assert planning.trend_factor(200, 100) == 1.3      # capped at +30%
    assert planning.trend_factor(50, 100) == 0.7       # capped at -30%
    assert planning.trend_factor(120, 100) == pytest.approx(1.2)
    assert planning.trend_factor(100, 0) == 1.0        # no history: no trend


def test_dispatch_rule_boundaries():
    # empty C&F: ship is capped at 1.2 months of allocated volume
    ship, close, short = planning.dispatch_step(0, 100, 100)
    assert ship == pytest.approx(config.CFA_MAX_SHIP_MONTHS * 100) and close == pytest.approx(20) and short == 0
    # already at 2 months: ship nothing
    assert planning.dispatch_step(200, 100, 100)[0] == 0
    # above 2 months: never negative
    assert planning.dispatch_step(500, 100, 100)[0] == 0
    # top-up to exactly 2 months when the gap is under 1.2 months
    assert planning.dispatch_step(150, 100, 100)[0] == pytest.approx(50)
    # quarter-end spike above what was shipped shows as a shortfall
    ship, close, short = planning.dispatch_step(0, 100, 300)
    assert short == pytest.approx(300 - 120) and close == 0


def test_shares_sum_to_one_per_sku():
    sh = planning.shares(planning.full_quarters()[-2:])
    sums = sh.groupby(level=0).sum()
    assert ((sums - 1).abs() < 1e-9).all()


def test_backtest_regression():
    """Same figures as the discovery note: national ~4-6%, FY25 split 14-16%, refreshed split 7.5-9%."""
    bt = planning.backtest()
    assert [b["quarter"] for b in bt] == ["Q1 FY27", "Q2 FY27"]
    assert bt[-1]["national_wape"] == pytest.approx(4.28, abs=0.01)
    assert bt[-1]["fy25_shares_wape"] == pytest.approx(16.26, abs=0.01)
    assert bt[-1]["refreshed_shares_wape"] == pytest.approx(7.51, abs=0.01)


def test_scheme_choice_lowers_expected_claims():
    from agent import monthly
    g = monthly.scheme_guard()
    keep = planning.plan(6, "last_2_quarters", "keep", 0, g)["expected_claims"]
    guard = planning.plan(6, "last_2_quarters", "guard", 0, g)["expected_claims"]
    stop = planning.plan(6, "last_2_quarters", "stop", 0, g)["expected_claims"]
    assert keep > guard > stop > 0


def test_validate_refuses_unknown_sku_and_off_topic():
    s = pn.run_plan_without_graph(form={"sku": "PFL9999"})
    assert s["verdict"] == "Needs a person" and "not in the SKU master" in s["summary"]
    s = pn.run_plan_without_graph(question="what is the weather", parser=lambda q: (pn.PlanParams(understood=False), {"calls": 1, "tokens": 0}))
    assert s["verdict"] == "Needs a person"


def test_failed_question_is_refused_not_guessed():
    def broken(q): raise TimeoutError("model down")
    s = pn.run_plan_without_graph(question="stop the scheme in Lucknow", parser=broken)
    assert s["verdict"] == "Needs a person" and "could not be read" in s["summary"]


def test_out_of_range_settings_are_clamped_and_flagged():
    s = pn.run_plan_without_graph(form={"horizon_months": 40, "demand_change_pct": 90})
    assert s["params"]["horizon_months"] == 12 and s["params"]["demand_change_pct"] == 30
    assert any("outside" in f for f in s["flags"])


def test_number_check_on_model_summary():
    facts = {"forecast_packs": "1,38,740", "gap": "32%", "claims": "₹3.81 cr", "months": "2026-10 to 2027-03"}
    assert pn.numbers_ok("Forecast is 1,38,740 packs, 32% above FY25; claims ₹3.81 cr from 2026-10.", facts)
    assert not pn.numbers_ok("Forecast is 1,40,000 packs.", facts)
    assert not pn.numbers_ok("Claims could reach ₹4.2 cr.", facts)


def test_invented_number_falls_back_to_template():
    s = pn.run_plan_without_graph(form={"cfa": "CF-N02", "sku": "PFL1002"}, explainer=lambda f: ("Demand will grow 47% next year.", {"calls": 1, "tokens": 10}))
    assert s["explained_by"] == "template" and any("not produced by the code" in f for f in s["flags"])
    good = lambda f: (f"Forecast {f['forecast_packs']} packs; FY25 shares are {f['fy25_gap_pct']} off.", {"calls": 1, "tokens": 10})
    s = pn.run_plan_without_graph(form={"cfa": "CF-N02", "sku": "PFL1002"}, explainer=good)
    assert s["explained_by"] == "model"


def test_indian_grouping():
    assert pn.ind(1475718) == "14,75,718" and pn.ind(138740) == "1,38,740" and pn.ind(999) == "999" and pn.ind(0) == "0"
