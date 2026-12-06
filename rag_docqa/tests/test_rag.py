from pathlib import Path
from fastapi.testclient import TestClient
from common.llm import LLM
from rag_docqa.rag import RagService

DOCS = Path(__file__).parents[1] / "data" / "docs"
svc = RagService(DOCS, LLM("offline"))


def test_retrieves_right_doc():
    top = svc.search("How long must passwords be?")[0][0]
    assert top.doc == "it_security.md"


def test_answers_with_citation():
    a = svc.ask("How many days of annual leave do full-time employees get?")
    assert not a.handoff and "24" in a.answer
    assert a.citations and a.citations[0].doc == "leave_policy.md"


def test_abstains_and_hands_off():
    a = svc.ask("What is the CEO's salary?")
    assert a.handoff and not a.citations


def test_api_ask_and_health():
    from rag_docqa.app import app
    c = TestClient(app)
    assert c.get("/api/health").json()["ok"]
    r = c.post("/api/ask", json={"question": "How long is the probation period?"}).json()
    assert "6 months" in r["answer"]
    assert c.get("/").status_code == 200
