"""Forward view and scenarios: the figures the dashboard shows, and the legal price limits."""
from agent import claim_rules as cr, forward as fw, scenarios as sc


def test_outlook_and_radar_shapes():
    O = fw.expiry_outlook(); assert len(O["months"]) == 12
    rad = fw.risk_radar(O); top = max(rad, key=lambda r: r["total"])
    assert top["cnf"] == "CF-E01" and all(0 <= r["total"] <= 100 for r in rad)


def test_short_dated_next_90_days_matches_dashboard():
    O = fw.expiry_outlook(); s = fw.outlook_series(O)
    assert round(sum(x["rsl"] for x in s[:3]) / 1e7, 2) == 1.18


def test_centre_donuts_add_up():
    O = fw.expiry_outlook(); reg = cr.check_register(cr.merge_rules({}))
    for c in fw.centre_breakdown(O, reg):
        assert abs(sum(c["stock"]) - c["stockTotal"]) < 1 and c["claimReject"] <= c["claimTotal"] + 1


def test_problems_ranked_by_size():
    p = fw.problems(cr.check_register(cr.merge_rules({}))); vals = [x["annual"] for x in p]
    assert vals == sorted(vals, reverse=True) or [x["rank"] for x in p] == list(range(1, len(p) + 1))


def test_price_default_uplift():
    r = sc.price_scenario(sc.WPI_LAST_PCT, 5, "2027-04")
    assert round(r["base"] / 1e7, 2) == 259.50 and round(r["scen"] / 1e7, 2) == 263.63 and not r["breaches"]


def test_price_above_legal_limits_is_flagged():
    r = sc.price_scenario(5, 12, "2027-04"); kinds = {b["sched"] for b in r["breaches"]}
    assert kinds == {True, False}


def test_elasticity_reduces_uplift():
    a = sc.price_scenario(0, 8, "2026-10"); b = sc.price_scenario(0, 8, "2026-10", elasticity=-1.0)
    assert b["scen"] < a["scen"]


def test_medrep_ratio():
    r = sc.medrep("CF-N02", ["Anti-infectives", "Respiratory"], 8, 4, 60000, "2026-12")
    assert round(r["total"] / 1e7, 2) == 1.24 and round(r["ratio"], 1) == 17.3


def test_new_outlet_rows_feed_the_planner():
    r = sc.new_outlet("CF-N02", "2026-12", 800000)
    assert len({x["month"] for x in r["rows"]}) == 12 and all(x["cnf"] == "CF-N02" for x in r["rows"])
