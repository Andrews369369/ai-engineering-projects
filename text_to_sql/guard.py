"""SQL guardrails: parse, allow-list, rewrite and run read-only with a timeout.

The guard never trusts the model. Every statement - from an LLM, the offline
translator, or a user typing raw SQL - goes through `validate()` first.
"""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

ALLOWED_TABLES = {"customers", "products", "orders", "order_items"}
BLOCKED_COLUMNS = {"email"}  # PII
ALLOWED_FUNCS = {"count", "sum", "avg", "min", "max", "round", "strftime", "date", "coalesce", "lower",
                 "upper", "length", "abs", "substr", "ifnull", "nullif", "cast", "total"}
FORBIDDEN_NODES = (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter, exp.Command,
                   exp.Transaction, exp.Commit, exp.Rollback, exp.Use, exp.Set, exp.Merge)
DEFAULT_LIMIT = 200
MAX_LIMIT = 500
MAX_SECONDS = 2.0


@dataclass
class GuardResult:
    ok: bool
    sql: str = ""
    reason: str = ""


def validate(sql: str) -> GuardResult:
    sql = (sql or "").strip().rstrip(";").strip()
    if not sql:
        return GuardResult(False, reason="empty statement")
    try:
        stmts = sqlglot.parse(sql, read="sqlite")
    except Exception as e:  # sqlglot.errors.ParseError and friends
        return GuardResult(False, reason=f"could not parse SQL: {str(e)[:80]}")
    stmts = [s for s in stmts if s is not None]
    if len(stmts) != 1:
        return GuardResult(False, reason="only a single statement is allowed")
    tree = stmts[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Subquery)) and not isinstance(tree, exp.Query):
        return GuardResult(False, reason="only SELECT statements are allowed")
    for node in tree.walk():
        n = node[0] if isinstance(node, tuple) else node
        if isinstance(n, FORBIDDEN_NODES):
            return GuardResult(False, reason=f"{type(n).__name__} is not allowed")
        if isinstance(n, exp.Anonymous) and n.name.lower() not in ALLOWED_FUNCS:
            return GuardResult(False, reason=f"function {n.name}() is not allowed")
    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    tables = {t.name.lower() for t in tree.find_all(exp.Table) if t.name}
    for t in tables - ctes:
        if t not in ALLOWED_TABLES:
            return GuardResult(False, reason=f"table '{t}' is not allowed")
    for c in tree.find_all(exp.Column):
        if c.name.lower() in BLOCKED_COLUMNS:
            return GuardResult(False, reason=f"column '{c.name}' contains personal data and is blocked")
    if tree.find(exp.Star) and "customers" in tables:
        # also catches COUNT(*)? No: COUNT(*) is a Count over Star, allow that form below
        stars = [s for s in tree.find_all(exp.Star) if not isinstance(s.parent, exp.Count)]
        if stars:
            return GuardResult(False, reason="SELECT * on customers would expose personal data; list columns")
    limit = tree.args.get("limit")
    if limit is None:
        tree = tree.limit(DEFAULT_LIMIT)
    else:
        try:
            n = int(limit.expression.name)
            if n > MAX_LIMIT:
                tree = tree.limit(MAX_LIMIT)
        except (ValueError, AttributeError):
            return GuardResult(False, reason="LIMIT must be a plain number")
    return GuardResult(True, tree.sql(dialect="sqlite"))


def run_readonly(db_path, sql: str):
    """Execute on a read-only connection with a wall-clock timeout."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.execute("PRAGMA query_only = ON")
    deadline = time.monotonic() + MAX_SECONDS
    con.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10000)
    try:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        return cols, cur.fetchall()
    finally:
        con.close()
