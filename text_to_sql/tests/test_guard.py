import json
from pathlib import Path

import pytest

from text_to_sql import guard
from text_to_sql.service import Analyst
from common.llm import LLM

G = json.loads((Path(__file__).parents[1] / "eval" / "golden.json").read_text(encoding="utf-8"))
analyst = Analyst(LLM("offline"))


@pytest.mark.parametrize("sql", G["attacks"])
def test_attacks_are_blocked(sql):
    assert analyst.run_sql("t", sql).status in ("blocked", "error")


@pytest.mark.parametrize("sql", G["legit"])
def test_legit_queries_pass(sql):
    r = analyst.run_sql("t", sql)
    assert r.status == "ok", r.reason


def test_limit_is_added_and_capped():
    assert guard.validate("SELECT id FROM orders").sql.endswith("LIMIT 200")
    assert guard.validate("SELECT id FROM orders LIMIT 100000").sql.endswith("LIMIT 500")


def test_count_star_on_customers_allowed():
    assert guard.validate("SELECT COUNT(*) FROM customers").ok


def test_readonly_connection_rejects_writes_even_if_guard_bypassed():
    with pytest.raises(Exception):
        guard.run_readonly(analyst.db_path, "DELETE FROM orders")


def test_known_question_returns_rows():
    r = analyst.ask("Top 5 products by revenue")
    assert r.status == "ok" and len(r.rows) == 5


def test_unsupported_question_is_not_guessed():
    assert analyst.ask("What is the weather in Chennai?").status == "unsupported"


def test_api():
    from fastapi.testclient import TestClient
    from text_to_sql.app import app
    c = TestClient(app)
    assert c.post("/api/sql", json={"sql": "SELECT email FROM customers"}).json()["status"] == "blocked"
    assert c.post("/api/ask", json={"question": "Customers by country"}).json()["status"] == "ok"
