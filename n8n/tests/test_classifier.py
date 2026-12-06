from fastapi.testclient import TestClient
from n8n.classifier_service import app

c = TestClient(app)


def post(subject, body=""):
    return c.post("/classify", json={"from": "a@b.com", "subject": subject, "body": body}).json()


def test_sales_lead():
    r = post("Pricing and demo request", "We are interested in a proposal for 200 seats")
    assert r["category"] == "sales_lead"


def test_urgent_support_is_p1():
    r = post("Production down", "Dashboard not working, urgent, error 500")
    assert r["category"] == "support" and r["priority"] == "P1"


def test_invoice_and_spam_and_other():
    assert post("Invoice 4412 overdue", "payment reminder")["category"] == "invoice"
    assert post("You are a winner", "click here for free money")["category"] == "spam"
    r = post("Hello", "Just saying hi")
    assert r["category"] == "other" and r["confidence"] < 0.5


def test_health():
    assert c.get("/health").json()["ok"]
