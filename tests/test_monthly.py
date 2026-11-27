"""Monthly action pack: each of the six lists against its rule."""
from agent import config, monthly, plan_nodes as pn

PACK = pn.run_monthly_without_graph()


def test_all_six_sections_present_with_owner_and_clause():
    for k in pn.SECTIONS:
        s = PACK[k]
        assert s["owner"] and s["clause"] and "rows" in s and s["source"]


def test_dispatch_respects_ship_cap():
    for r in PACK["dispatch"]["rows"]:
        assert r["dispatch"] <= config.CFA_MAX_SHIP_MONTHS * r["forecast_per_month"] + 1


def test_hold_only_above_threshold():
    assert all(r["cover_months"] >= config.HOLD_ABOVE_MONTHS - 0.05 for r in PACK["hold"]["rows"])   # shown to 1 decimal


def test_expiry_rows_are_at_risk():
    assert all(r["write_off_inr"] > 0 or r["shelf_life_left_pct"] < config.RSL_MIN_PCT for r in PACK["expiry"]["rows"])
    assert all(r["source"].startswith("cnf_stock_snapshot.csv line") for r in PACK["expiry"]["rows"])


def test_scheme_guard_counts_match_discovery():
    g = monthly.scheme_guard()
    assert g.decision.value_counts().to_dict() == {"Offer": 646, "Offer with RSM check": 473, "Do not offer": 192}
    assert all((r["est_stock_months"] or 0) >= config.SCHEME_STOCK_NORM_MONTHS - 0.05 or r["claim_rate_pct"] >= 9.95 for r in PACK["scheme"]["rows"])   # shown to 1 decimal


def test_overdue_claims_are_pending_and_over_30_days():
    assert all(r["days_open"] > config.CN_TAT_DAYS for r in PACK["claims"]["rows"])


def test_fefo_alert_threshold():
    for r in PACK["fefo"]["rows"]:
        assert r["alert"] == (r["fefo_skip_pct"] > config.FEFO_ALERT_PCT)
    assert [r["cfa"] for r in PACK["fefo"]["rows"] if r["alert"]] == ["Kolkata"]
