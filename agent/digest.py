"""Weekly digest: one short section per owner, put together from the Supply desk and the Monthly actions results. Read-only: nothing is
stored or sent; a person opens the tab, or a scheduler can call the endpoint later. Every line is code-made text from numbers already
computed by the card or desk it points to (`tab`), so the line and the table behind it cannot disagree."""
from agent import config, tools
from agent.graph import run
from agent.supply_graph import run_supply

L = lambda v: f"₹{v / 1e5:.1f} L"
CR = lambda v: f"₹{v / 1e7:.2f} cr"
KOLKATA = "Kolkata"


def build_digest() -> dict:
    mo, su = run("monthly"), run_supply()
    u, m = su["unfilled"], su["moves"]
    gaps = sorted(su["shares"]["by_cnf"].values(), key=lambda g: -abs(g["gap"]))[:2]
    disp, hold, exp, sch, clm, fefo = (mo[k] for k in ("dispatch", "hold", "expiry", "scheme", "claims", "fefo"))
    kol_fefo = next((r for r in fefo["rows"] if r["cfa"] == KOLKATA), None)
    kol_under60 = next((c["value"] for c in exp.get("chart", []) if c["label"] == KOLKATA), 0)
    kol_batches = sum(1 for r in exp["rows"] if r["cfa"] == KOLKATA)
    top_scheme = sch["chart"][0] if sch.get("chart") else None
    ec = tools.table("expiry_claims.csv")
    pend = ec[ec["status"] == "Pending"]
    pend_value = float(pend["claim_value_inr"].replace("", "0").astype(float).sum())
    sections = [
        dict(owner="Kavita Rao", role="Supply Chain", items=[
            dict(tab="supply", text=f"{len(m['moves'])} proposed moves through {config.CDC} could cover {L(m['covered_value'])} of {CR(m['unmet_value'])} a month of unmet need. Your approval is needed."),
            dict(tab="supply", text=f"{CR(u['outside_window'])} of the last four quarters' unfilled orders fell outside the scheme windows, where re-allocation can help."),
            dict(tab="monthly", text=f"{hold['count']} C&F-SKU pairs hold more than {config.HOLD_ABOVE_MONTHS:.0f} months of forecast ({L(hold['value_inr'])} above the 2-month norm): hold replenishment or return to the CDC."),
        ]),
        dict(owner="Subhajit Banerjee and Pradip Ghosh", role="Kolkata (CF-E01)", items=[
            dict(tab="fefo", text=(f"Kolkata picked {kol_fefo['fefo_skip_pct']}% of packs past an older batch last month" + (f", above the {config.FEFO_ALERT_PCT}% alert line (SC-AGR-CF-003 §6.3)." if kol_fefo["alert"] else ".")) if kol_fefo else "No Kolkata dispatch in the latest month."),
            dict(tab="radar", text=f"{kol_batches} Kolkata batches are at risk; {CR(kol_under60)} of Kolkata stock is already under 60% shelf life. Oldest-first picking is on the Monthly actions and Expiry radar tabs."),
        ]),
        dict(owner="Arjun Sethi", role="Sales", items=[
            dict(tab="monthly", text=f"{sch['count']} stockist-SKU pairs are flagged to leave out of the next quarter-end scheme" + (f" (most at {top_scheme['label']}: {top_scheme['value']})" if top_scheme else "") + f"; {sch['rsm_check']} more need an RSM check (CO-POL-014 §4.5)."),
        ]),
        dict(owner="Vaishali Kapoor", role="Demand Planning", items=[
            dict(tab="monthly", text=f"{mo['for_month']} dispatch from the CDC: {disp['count']} lines ({CR(disp['value_inr'])}); {disp['from_zero']} go to C&Fs at zero stock."),
            dict(tab="supply", text="Largest gaps between the FY25 share and the proposed share: " + "; ".join(f"{g['cnf']} {g['current']:.1%} to {g['proposed']:.1%}" for g in gaps) + ". Review is quarterly."),
        ]),
        dict(owner="Neha Bansal", role="Commercial Finance", items=[
            dict(tab="monthly", text=f"{clm['count']} pending claims are past the {config.CN_TAT_DAYS}-day credit-note limit ({L(clm['value_inr'])})."),
            dict(tab="claims", text=f"{len(pend)} claims are pending in the register ({CR(pend_value)}). Run them on the Claims desk tab; a person decides each."),
        ]),
    ]
    return dict(as_of=su["as_of"], sections=sections, note="Read-only. Nothing is stored or sent; each line comes from the card or desk named by its link.")


def data_fixes() -> dict:
    """What the loader fixed in the raw extracts, counted per file and kind of fix (raw files are never edited)."""
    log = tools.table("fix_log.csv")
    rows = [dict(file=f, fix=x, field=fd, count=int(n)) for (f, x, fd), n in log.groupby(["file", "fix", "field"]).size().items()]
    return dict(total=len(log), rows=rows, note="Counts of cell fixes made when data/clean/ is built from data/raw/ (scripts/build_tables.py). Raw files are not edited.")
