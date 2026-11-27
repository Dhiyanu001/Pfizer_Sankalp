"""Run the check set. Default uses the live model (needs OPENROUTER_API_KEY); --offline uses the pattern reader.
python checks/run_checks.py [--offline]"""
import csv, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent import data, nodes

offline = "--offline" in sys.argv
if offline:
    run = lambda e: nodes.run_without_graph(e)
else:
    from agent.graph import run_email as run
emails = {e["email_id"]: e for e in data.emails()}
rows = list(csv.DictReader(open(Path(__file__).parent / "check_set.csv", encoding="utf-8")))
ok = 0
for r in rows:
    s = run(emails[r["email_id"]])
    text = " ".join([s.get("draft_reply") or ""] + s["flags"] + [c["detail"] for l in (s.get("lines") or []) for c in l["checks"]])
    good = s["verdict"] == r["expected_verdict"] and r["must_mention"].lower() in text.lower()
    ok += good
    print(f"{'PASS' if good else 'FAIL'}  {r['email_id']}  expected={r['expected_verdict']:<20} got={s['verdict']:<20} by={s.get('extracted_by')}")
print(f"\n{ok}/{len(rows)} correct ({'offline pattern reader' if offline else 'model'})")
sys.exit(0 if ok == len(rows) else 1)
