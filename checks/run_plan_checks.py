"""Live-model check set for the planner's question reader. python checks/run_plan_checks.py (needs OPENROUTER_API_KEY)."""
import csv, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent.extract import plan_parser

rows = list(csv.DictReader(open(Path(__file__).parent / "plan_questions.csv", encoding="utf-8"))); ok = 0
for r in rows:
    p, _ = plan_parser(r["question"])
    if not r["expected_cfa"]:
        good = not p.understood
    else:
        good = (p.cfa, p.sku, str(p.horizon_months), p.scheme, p.share_basis) == (r["expected_cfa"], r["expected_sku"], r["expected_horizon"], r["expected_scheme"], r["expected_share_basis"])
    ok += good
    print(f"{'PASS' if good else 'FAIL'}  {r['question'][:60]:<60}  got cfa={p.cfa} sku={p.sku} h={p.horizon_months} scheme={p.scheme} shares={p.share_basis} understood={p.understood}")
print(f"\n{ok}/{len(rows)} correct")
