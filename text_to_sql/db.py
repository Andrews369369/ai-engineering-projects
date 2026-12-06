"""Build a small, seeded retail SQLite database (synthetic data)."""
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "shop.db"

SCHEMA = """
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, email TEXT, country TEXT, segment TEXT, created_at TEXT);
CREATE TABLE products  (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price REAL);
CREATE TABLE orders    (id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), order_date TEXT, status TEXT, region TEXT);
CREATE TABLE order_items (id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders(id), product_id INTEGER REFERENCES products(id), quantity INTEGER, unit_price REAL);
"""

SCHEMA_PROMPT = """Tables (SQLite):
customers(id, name, email [PII - never select], country, segment [Consumer|SMB|Enterprise], created_at)
products(id, name, category, price)
orders(id, customer_id -> customers.id, order_date 'YYYY-MM-DD', status [completed|cancelled|returned], region [APAC|EMEA|AMER])
order_items(id, order_id -> orders.id, product_id -> products.id, quantity, unit_price)
Revenue = SUM(order_items.quantity * order_items.unit_price) over orders with status = 'completed'."""

CATEGORIES = {"Laptops": (650, 1800), "Phones": (300, 1200), "Audio": (30, 350), "Monitors": (120, 700),
              "Accessories": (8, 90), "Storage": (40, 260)}
COUNTRIES = ["India", "USA", "UK", "Germany", "Singapore", "Australia", "Brazil", "Japan"]
REGION = {"India": "APAC", "Singapore": "APAC", "Australia": "APAC", "Japan": "APAC", "UK": "EMEA",
          "Germany": "EMEA", "USA": "AMER", "Brazil": "AMER"}


def build(path: Path = DB_PATH, seed: int = 7) -> Path:
    rnd = random.Random(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    for i in range(1, 201):
        c = rnd.choice(COUNTRIES)
        con.execute("INSERT INTO customers VALUES (?,?,?,?,?,?)",
                    (i, f"Customer {i}", f"user{i}@example.com", c,
                     rnd.choices(["Consumer", "SMB", "Enterprise"], [6, 3, 1])[0],
                     str(date(2023, 1, 1) + timedelta(days=rnd.randint(0, 700)))))
    pid = 0
    for cat, (lo, hi) in CATEGORIES.items():
        for k in range(1, 8):
            pid += 1
            con.execute("INSERT INTO products VALUES (?,?,?,?)",
                        (pid, f"{cat[:-1] if cat.endswith('s') else cat} {k}", cat, round(rnd.uniform(lo, hi), 2)))
    prices = dict(con.execute("SELECT id, price FROM products"))
    oid = iid = 0
    for _ in range(2000):
        oid += 1
        cust = rnd.randint(1, 200)
        country = con.execute("SELECT country FROM customers WHERE id=?", (cust,)).fetchone()[0]
        d = date(2024, 1, 1) + timedelta(days=rnd.randint(0, 729))
        status = rnd.choices(["completed", "cancelled", "returned"], [86, 9, 5])[0]
        con.execute("INSERT INTO orders VALUES (?,?,?,?,?)", (oid, cust, str(d), status, REGION[country]))
        for _ in range(rnd.randint(1, 4)):
            iid += 1
            p = rnd.randint(1, pid)
            con.execute("INSERT INTO order_items VALUES (?,?,?,?,?)", (iid, oid, p, rnd.randint(1, 3), prices[p]))
    con.commit()
    con.close()
    return path


def ensure() -> Path:
    return DB_PATH if DB_PATH.exists() else build()


if __name__ == "__main__":
    print("built", build())
