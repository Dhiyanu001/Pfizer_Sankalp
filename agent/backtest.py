"""Back-test the hard rules over the claims register, using the SAME rule functions the
live claim path runs (rules.chk_duplicate, rules.chk_window). No model, no graph.

    python -m agent.backtest

Hard rules (each claim counted once):
  - same stockist, batch and quantity already claimed (earlier, not rejected)
  - raised over 90 days after the batch expired (any claim type)
  - breakage or short supply raised over 7 days after the referenced invoice

Verified figures (Final Plan, "Outcome and money"), reproduced with fix_prefix=False:
  credited Oct 2025 - Sep 2026 breaking a hard rule: 181 claims, Rs 21.9 L
  pending claims breaking a hard rule:                38 claims, Rs 7.25 L
  credited twice over the full 30 months:              61 claims, Rs 11.2 L
With fix_prefix=True (INV- refs read as INV/), 4 more credited and 3 more pending claims
are caught: Rs 22.12 L and Rs 7.37 L. That is the live behaviour.
"""
from dataclasses import dataclass
from datetime import date

import pandas as pd

from agent import rules
from agent.tools import cite, norm_invoice, table

HARD_CHECKS = (rules.chk_duplicate, rules.chk_window)


@dataclass
class BacktestResult:
    claims: pd.DataFrame  # one row per claim: claim_no, status, value, failed checks, details

    def total(self, status: str, start: date | None = None, end: date | None = None) -> tuple[int, float]:
        df = self.claims[(self.claims["status"] == status) & self.claims["hard_fail"]]
        if start:
            df = df[df["claim_date"] >= pd.Timestamp(start)]
        if end:
            df = df[df["claim_date"] <= pd.Timestamp(end)]
        return len(df), float(df["claim_value_inr"].sum())


def _index(df: pd.DataFrame, keys: list[str], cols: list[str]) -> dict:
    """Plain-dict index: key -> list of row dicts (much faster than pandas groupby here)."""
    out: dict = {}
    for row in df[cols].to_dict("records"):
        k = tuple(row[c] for c in keys) if len(keys) > 1 else row[keys[0]]
        out.setdefault(k, []).append(row)
    return out


def _records_index(fix_prefix: bool):
    claims = table("expiry_claims.csv")
    by_pair = _index(claims, ["stockist_code", "batch_no"],
                     ["src_line", "claim_no", "claim_date", "stockist_code", "batch_no", "qty_claimed", "status"])
    batches = _index(table("batch_master.csv"), ["batch_no"], ["src_line", "batch_no", "sku_code", "mfg_date", "expiry_date"])
    invoices = _index(table("primary_sales.csv"), ["invoice_no"],
                      ["src_line", "invoice_no", "invoice_date", "stockist_code", "batch_no"])

    missing = {"found": False, "rows": [], "citation": None}
    cache: dict = {}

    def rec(file: str, index: dict, key) -> dict:
        """Same shape tools.* returns, built once per key."""
        if (file, key) not in cache:
            rows = index.get(key)
            cache[file, key] = missing if not rows else {
                "found": True, "rows": rows, "citation": cite(file, pd.DataFrame({"src_line": [r["src_line"] for r in rows]}))}
        return cache[file, key]

    def records(row: dict) -> dict:
        ref = norm_invoice(row["original_invoice_ref"], fix_prefix) if row["original_invoice_ref"] else None
        return {
            "prior_claims": rec("expiry_claims.csv", by_pair, (row["stockist_code"], row["batch_no"])),
            "batch": rec("batch_master.csv", batches, row["batch_no"]),
            "invoice": rec("primary_sales.csv", invoices, ref),
        }

    return claims, records


def run_backtest(fix_prefix: bool = True) -> BacktestResult:
    claims, records = _records_index(fix_prefix)
    out = []
    for row in claims.to_dict("records"):
        claim = {**row, "invoice_ref": row["original_invoice_ref"]}
        results = [check(claim, records(row)) for check in HARD_CHECKS]
        failed = [r for r in results if r["outcome"] == "fail" and r["on_fail"] == "reject"]
        out.append({"claim_no": row["claim_no"], "claim_date": row["claim_date"], "status": row["status"],
                    "stockist_code": row["stockist_code"], "src_line": row["src_line"],
                    "claim_value_inr": float(row["claim_value_inr"] or 0),
                    "hard_fail": bool(failed), "failed": ",".join(r["check"] for r in failed),
                    "detail": "; ".join(r["detail"] for r in failed)})
    return BacktestResult(pd.DataFrame(out))


def credited_twice() -> tuple[int, float, pd.DataFrame]:
    """Credited claims that repeat an earlier non-rejected claim, over the full 30 months."""
    c = table("expiry_claims.csv").sort_values(["claim_date", "claim_no"])
    live = c[c["status"] != rules.REJECTED]
    dup = live[live.duplicated(["stockist_code", "batch_no", "qty_claimed"], keep="first")]
    dup = dup[dup["status"] == "Credited"]
    return len(dup), float(dup["claim_value_inr"].astype(float).sum()), dup


def over_invoiced() -> pd.DataFrame:
    """Packs claimed above what was invoiced (CO-POL-014 5.5), the way the live quantity check
    counts them: per stockist and batch, in claim-date order, supplies (invoiced + free) before the
    claim date against all earlier non-rejected claims. Each claim carries only the packs IT pushes
    over the limit, valued at the claim's own value per pack (quantity x PTS, 5.7).
    Claims with NO supply on record are left out: the batch predates the sales data (escalated,
    client 26 Nov) or was never billed (chk_supplied), so there is no invoiced quantity to exceed."""
    c = table("expiry_claims.csv").copy()
    c = c[c["status"] != rules.REJECTED].sort_values(["claim_date", "claim_no"])
    c["qty"] = pd.to_numeric(c["qty_claimed"], errors="coerce").fillna(0)
    c["value"] = pd.to_numeric(c["claim_value_inr"], errors="coerce").fillna(0)
    s = table("primary_sales.csv")
    s = s[s["batch_no"] != ""].assign(packs=pd.to_numeric(s["invoiced_qty"], errors="coerce").fillna(0)
                                      + pd.to_numeric(s["free_qty"], errors="coerce").fillna(0))
    sales = _index(s, ["stockist_code", "batch_no"], ["stockist_code", "batch_no", "invoice_date", "packs"])
    out, claimed = [], {}
    for r in c.to_dict("records"):
        key = (r["stockist_code"], r["batch_no"])
        supplied = sum(x["packs"] for x in sales.get(key, []) if x["invoice_date"] < r["claim_date"])
        before = claimed.get(key, 0.0)
        excess = min(r["qty"], max(0.0, before + r["qty"] - supplied))
        claimed[key] = before + r["qty"]
        if excess > 0 and supplied > 0:  # no supply on record = batch predates the data or never billed: other rules
            out.append({"claim_no": r["claim_no"], "claim_date": r["claim_date"], "status": r["status"],
                        "stockist_code": r["stockist_code"], "batch_no": r["batch_no"], "src_line": r["src_line"],
                        "qty_claimed": r["qty"], "supplied_before": supplied, "excess_packs": excess,
                        "excess_inr": round(r["value"] / r["qty"] * excess, 2) if r["qty"] else 0.0})
    return pd.DataFrame(out)


def annual_leakage(start: date = date(2025, 10, 1), end: date = date(2026, 9, 30)) -> dict:
    """ONE yearly figure (client, 26 Nov 2026: quote one annual figure, name the rules, state the
    period, and include claims for more than was invoiced). Credited claims dated in the period:
    the whole value of claims breaking a hard rule (live rules, INV- refs read as INV/), plus the
    excess packs of over-invoiced claims that break no hard rule (so nothing is counted twice)."""
    bt = run_backtest(fix_prefix=True)
    cl = bt.claims
    in_year = (cl["claim_date"] >= pd.Timestamp(start)) & (cl["claim_date"] <= pd.Timestamp(end))
    hard = cl[in_year & (cl["status"] == "Credited") & cl["hard_fail"]]
    ov = over_invoiced()
    ov_year = ov[(ov["claim_date"] >= pd.Timestamp(start)) & (ov["claim_date"] <= pd.Timestamp(end))
                 & (ov["status"] == "Credited")]
    extra = ov_year[~ov_year["claim_no"].isin(hard["claim_no"])]
    return {"period": f"{start:%d %b %Y} to {end:%d %b %Y}", "basis": "credited claims, by claim date",
            "rules": ["same stockist, batch and quantity already claimed (CF Sch 2 2.6.3)",
                      "raised over 90 days after expiry (CO-POL-014 5.2)",
                      "breakage or short supply raised over 7 days after invoice (CO-POL-014 5.2)",
                      "packs claimed above what was invoiced, free packs included (CO-POL-014 5.5)"],
            "hard_rule_claims": len(hard), "hard_rule_inr": round(float(hard["claim_value_inr"].sum()), 2),
            "over_invoiced_claims": len(extra), "over_invoiced_excess_inr": round(float(extra["excess_inr"].sum()), 2),
            "over_invoiced_also_hard": int(ov_year["claim_no"].isin(hard["claim_no"]).sum()),
            "total_inr": round(float(hard["claim_value_inr"].sum() + extra["excess_inr"].sum()), 2)}


def main() -> None:
    year = (date(2025, 10, 1), date(2026, 9, 30))
    for fix in (False, True):
        bt = run_backtest(fix_prefix=fix)
        n, v = bt.total("Credited", *year)
        pn, pv = bt.total("Pending")
        label = "INV- refs fixed (live)" if fix else "refs as written (verified)"
        print(f"{label:28} credited last 4 quarters: {n} claims Rs {v / 1e5:.2f} L | pending: {pn} claims Rs {pv / 1e5:.2f} L")
    n, v, _ = credited_twice()
    print(f"{'credited twice, 30 months':28} {n} claims Rs {v / 1e5:.2f} L")
    ov = over_invoiced()
    print(f"{'over invoiced, 30 months':28} {len(ov)} claims, excess Rs {ov['excess_inr'].sum() / 1e5:.2f} L "
          f"(credited Rs {ov.loc[ov['status'] == 'Credited', 'excess_inr'].sum() / 1e5:.2f} L)")
    a = annual_leakage()
    print(f"\nOne yearly figure, {a['period']} ({a['basis']}): Rs {a['total_inr'] / 1e5:.2f} L")
    print(f"  hard rules: {a['hard_rule_claims']} claims Rs {a['hard_rule_inr'] / 1e5:.2f} L; over invoiced, not already "
          f"counted: {a['over_invoiced_claims']} claims, excess Rs {a['over_invoiced_excess_inr'] / 1e5:.2f} L")


if __name__ == "__main__":
    main()
