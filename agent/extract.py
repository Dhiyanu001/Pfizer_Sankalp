"""The model call: read one email into EmailFields with structured output."""
from langchain_core.messages import HumanMessage, SystemMessage

from agent.llm import get_llm
from agent.prompts import EXTRACT
from agent.schemas import EmailFields


def model_extractor(email: dict):
    llm = get_llm().with_structured_output(EmailFields, method="function_calling", include_raw=True)
    msg = f"Subject: {email.get('subject','')}\nFrom: {email.get('from_name','')}\n\n<email>\n{email['body']}\n</email>"
    out = llm.invoke([SystemMessage(EXTRACT), HumanMessage(msg)])
    if out.get("parsing_error") or out.get("parsed") is None:
        raise ValueError(f"Model output did not match the form: {out.get('parsing_error')}")
    usage = getattr(out["raw"], "usage_metadata", None) or {}
    return out["parsed"], {"calls": 1, "tokens": usage.get("total_tokens", 0)}


def plan_parser(question: str):
    """Model call 1 of the planner: question -> PlanParams (structured output)."""
    import json
    from agent import data
    from agent.prompts import PLAN_PARSE
    from agent.schemas import PlanParams
    skus = data.tables()["sku"][["sku_code", "product_description"]].values.tolist()
    listing = "\n".join(f"{c}: {d}" for c, d in skus)
    llm = get_llm().with_structured_output(PlanParams, method="function_calling", include_raw=True)
    out = llm.invoke([SystemMessage(PLAN_PARSE + "\n\nSKUs:\n" + listing), HumanMessage(f"<question>\n{question}\n</question>")])
    if out.get("parsing_error") or out.get("parsed") is None:
        raise ValueError(f"Model output did not match the form: {out.get('parsing_error')}")
    usage = getattr(out["raw"], "usage_metadata", None) or {}
    return out["parsed"], {"calls": 1, "tokens": usage.get("total_tokens", 0)}


def plan_explainer(facts: dict):
    """Model call 2 of the planner: FACTS -> 3 plain sentences. plan_nodes.numbers_ok() checks every number."""
    import json
    from agent.prompts import PLAN_EXPLAIN
    msg = get_llm().invoke([SystemMessage(PLAN_EXPLAIN), HumanMessage("FACTS:\n" + json.dumps(facts, ensure_ascii=False, indent=1))])
    usage = getattr(msg, "usage_metadata", None) or {}
    return str(msg.content).strip(), {"calls": 1, "tokens": usage.get("total_tokens", 0)}
