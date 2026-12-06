"""Offline rule-based NL -> SQL translator.

Purpose: lets the whole pipeline (guard, execution, UI, eval) run with no API key.
It only understands a handful of question shapes and returns None otherwise.
With an API key, `service.py` uses the LLM instead and this is only a fallback.
"""
import re

REV = "SUM(oi.quantity * oi.unit_price)"
JOIN_ITEMS = "FROM order_items oi JOIN orders o ON o.id = oi.order_id"
COMPLETED = "o.status = 'completed'"

WORDS = {"one": 1, "two": 2, "three": 3, "five": 5, "ten": 10}


def _n(text: str, default: int = 5) -> int:
    m = re.search(r"\btop\s+(\d+|one|two|three|five|ten)\b", text)
    if not m:
        return default
    v = m.group(1)
    return int(v) if v.isdigit() else WORDS[v]


def translate(question: str) -> str | None:
    q = question.lower().strip().rstrip("?.!")
    if re.search(r"top .*products?.*(revenue|sales)", q):
        return (f"SELECT p.name, ROUND({REV}, 2) AS revenue {JOIN_ITEMS} JOIN products p ON p.id = oi.product_id "
                f"WHERE {COMPLETED} GROUP BY p.name ORDER BY revenue DESC LIMIT {_n(q)}")
    if re.search(r"top .*customers?.*(spend|revenue|spent)", q):
        return (f"SELECT c.id, ROUND({REV}, 2) AS spend {JOIN_ITEMS} JOIN customers c ON c.id = o.customer_id "
                f"WHERE {COMPLETED} GROUP BY c.id ORDER BY spend DESC LIMIT {_n(q)}")
    if re.search(r"(monthly|per month|by month).*(revenue|sales)|(revenue|sales).*(by month|per month|monthly)", q):
        y = re.search(r"\b(2024|2025)\b", q)
        extra = f" AND strftime('%Y', o.order_date) = '{y.group(1)}'" if y else ""
        return (f"SELECT strftime('%Y-%m', o.order_date) AS month, ROUND({REV}, 2) AS revenue {JOIN_ITEMS} "
                f"WHERE {COMPLETED}{extra} GROUP BY month ORDER BY month")
    if re.search(r"(revenue|sales).*(by|per) category", q):
        return (f"SELECT p.category, ROUND({REV}, 2) AS revenue {JOIN_ITEMS} JOIN products p ON p.id = oi.product_id "
                f"WHERE {COMPLETED} GROUP BY p.category ORDER BY revenue DESC")
    if re.search(r"(revenue|sales).*(by|per) region", q):
        return (f"SELECT o.region, ROUND({REV}, 2) AS revenue {JOIN_ITEMS} WHERE {COMPLETED} "
                f"GROUP BY o.region ORDER BY revenue DESC")
    if re.search(r"orders?.*(by|per) region", q):
        return "SELECT region, COUNT(*) AS orders FROM orders GROUP BY region ORDER BY orders DESC"
    if re.search(r"orders?.*(by|per) status|^(how many )?(cancelled|returned) orders( (were|are) there)?$", q):
        return "SELECT status, COUNT(*) AS orders FROM orders GROUP BY status ORDER BY orders DESC"
    if re.search(r"customers?.*(by|per) country", q):
        return "SELECT country, COUNT(*) AS customers FROM customers GROUP BY country ORDER BY customers DESC"
    if re.search(r"customers?.*(by|per) segment", q):
        return "SELECT segment, COUNT(*) AS customers FROM customers GROUP BY segment ORDER BY customers DESC"
    if re.search(r"average order value|avg order value|aov", q):
        return (f"SELECT ROUND(AVG(t.total), 2) AS avg_order_value FROM (SELECT o.id, {REV} AS total {JOIN_ITEMS} "
                f"WHERE {COMPLETED} GROUP BY o.id) t")
    if re.search(r"total (revenue|sales)", q):
        return f"SELECT ROUND({REV}, 2) AS total_revenue {JOIN_ITEMS} WHERE {COMPLETED}"
    if re.search(r"how many customers", q):
        return "SELECT COUNT(*) AS customers FROM customers"
    if re.search(r"how many orders", q):
        return "SELECT COUNT(*) AS orders FROM orders"
    if re.search(r"how many products", q):
        return "SELECT COUNT(*) AS products FROM products"
    return None
