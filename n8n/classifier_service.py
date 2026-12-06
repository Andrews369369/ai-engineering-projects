"""Webhook service that n8n calls to classify inbound emails.

POST /classify {"from": "...", "subject": "...", "body": "..."} ->
{"category", "priority", "summary", "suggested_action", "confidence", "source"}

Offline mode uses keyword scoring; with an API key the LLM classifies instead and the
keyword result is the fallback if the model output is not valid JSON.
Run: uvicorn n8n.classifier_service:app --port 8004
"""
import json
import re

from fastapi import FastAPI
from pydantic import BaseModel

from common.llm import LLM

app = FastAPI(title="Email classifier for n8n")
llm = LLM()

RULES = {
    "sales_lead": (["quote", "pricing", "proposal", "demo", "interested in", "buy", "purchase", "budget"], "P2",
                   "Create CRM lead and notify sales"),
    "support": (["error", "not working", "broken", "bug", "cannot", "can't", "failed", "issue", "help"], "P2",
                "Open a support ticket"),
    "invoice": (["invoice", "payment", "receipt", "overdue", "billing", "refund"], "P3", "Forward to finance"),
    "spam": (["winner", "lottery", "crypto giveaway", "click here", "free money", "limited offer"], "P4",
             "Archive as spam"),
}
URGENT = re.compile(r"urgent|asap|immediately|outage|down|production", re.I)


class Mail(BaseModel):
    from_: str = ""
    subject: str = ""
    body: str = ""

    model_config = {"populate_by_name": True, "extra": "ignore"}


def rule_classify(m: Mail) -> dict:
    text = f"{m.subject} {m.body}".lower()
    scores = {k: sum(1 for w in v[0] if w in text) for k, v in RULES.items()}
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        cat, prio, action, conf = "other", "P4", "Leave for manual review", 0.3
    else:
        cat, (_, prio, action) = best, RULES[best]
        conf = round(min(0.5 + 0.15 * scores[best], 0.95), 2)
    if URGENT.search(text) and cat != "spam":
        prio = "P1" if cat == "support" else "P2"
    summary = (m.subject or m.body)[:120]
    return {"category": cat, "priority": prio, "summary": summary, "suggested_action": action,
            "confidence": conf, "source": "rules"}


@app.post("/classify")
def classify(payload: dict):
    m = Mail(from_=payload.get("from", ""), subject=payload.get("subject", ""), body=payload.get("body", ""))
    if llm.available:
        try:
            raw = llm.chat("Classify the email. Reply JSON only with keys category (sales_lead|support|invoice|spam|other), "
                           "priority (P1-P4), summary (<=120 chars), suggested_action.",
                           f"Subject: {m.subject}\n\n{m.body}"[:4000], max_tokens=200).text
            d = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
            if d.get("category") in {"sales_lead", "support", "invoice", "spam", "other"}:
                d.update({"confidence": 0.8, "source": llm.provider})
                return d
        except Exception:
            pass
    return rule_classify(m)


@app.get("/health")
def health():
    return {"ok": True}
