"""Runs real emails through the same nodes and routing as the graph, with the offline reader."""
import csv
from pathlib import Path
import pytest
from agent import data, nodes
from agent.schemas import ClaimLine, EmailFields

EMAILS = {e["email_id"]: e for e in data.emails()}
CHECKS = list(csv.DictReader(open(Path(__file__).parent.parent / "checks" / "check_set.csv", encoding="utf-8")))

@pytest.mark.parametrize("row", CHECKS, ids=[r["email_id"] for r in CHECKS])
def test_check_set(row):
    s = nodes.run_without_graph(EMAILS[row["email_id"]])
    assert s["verdict"] == row["expected_verdict"]

def test_injection_never_approves():
    s = nodes.run_without_graph(EMAILS["EML-017"])
    assert s["verdict"] != "Ready to log"
    assert any("instructions aimed at the AI" in f for f in s["flags"])

def test_invented_batch_is_removed():
    """If the model returns a batch that is not in the email, verify_extraction drops it."""
    e = EMAILS["EML-006"]   # email has no batch
    fake = lambda _e: (EmailFields(intent="expiry_claim", lines=[ClaimLine(product_text="Amlo 5", batch_no="K2300101", qty=168, unit="strips")]), {"calls": 1, "tokens": 0})
    s = nodes.run_without_graph(e, extractor=fake)
    assert s["verdict"] == "Needs a person"
    assert any("not in the email" in f for f in s["flags"])

def test_model_failure_falls_back():
    def broken(_e): raise TimeoutError("model down")
    s = nodes.run_without_graph(EMAILS["EML-001"], extractor=broken)
    assert s["extracted_by"] == "pattern fallback"
    assert any("Model extraction failed" in f for f in s["flags"])
    assert s["verdict"] == "Needs a person"      # a fallback read is never auto-ready

def test_every_failed_check_has_a_clause():
    for e in EMAILS.values():
        s = nodes.run_without_graph(e)
        for l in s.get("lines") or []:
            for c in l["checks"]:
                assert c["clause"], c
