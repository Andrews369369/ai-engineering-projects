"""MCP server exposing the guarded shop database to any MCP client (Claude Desktop, IDEs, agents).

Run over stdio:   python -m mcp_sql_server.server
Claude Desktop config:
  {"mcpServers": {"shop-sql": {"command": "<path to python>", "args": ["-m", "mcp_sql_server.server"],
                               "cwd": "<path to projects folder>"}}}
Every query goes through text_to_sql.guard: SELECT-only, allow-listed tables, email column blocked,
row cap, read-only connection with a timeout.
"""
from mcp.server.mcpserver import MCPServer

from text_to_sql import db, guard
from text_to_sql.service import Analyst
from common.llm import LLM

mcp = MCPServer("shop-sql")
_analyst = Analyst(LLM("offline"))  # we only use run_sql here; no LLM needed
TABLES = {
    "customers": ["id", "name", "country", "segment", "created_at"],  # email intentionally not listed
    "products": ["id", "name", "category", "price"],
    "orders": ["id", "customer_id", "order_date", "status", "region"],
    "order_items": ["id", "order_id", "product_id", "quantity", "unit_price"],
}


@mcp.tool()
def list_tables() -> list[str]:
    """List the tables you can query."""
    return sorted(TABLES)


@mcp.tool()
def describe_table(table: str) -> dict:
    """Return the queryable columns of a table."""
    t = table.lower()
    if t not in TABLES:
        return {"error": f"unknown table '{table}'", "tables": sorted(TABLES)}
    return {"table": t, "columns": TABLES[t]}


@mcp.tool()
def run_query(sql: str) -> dict:
    """Run one read-only SELECT. Blocked: writes, multiple statements, PII (email), unknown tables.
    Results are capped at 500 rows."""
    r = _analyst.run_sql("mcp", sql, "mcp")
    if r.status != "ok":
        return {"status": r.status, "reason": r.reason}
    return {"status": "ok", "columns": r.columns, "rows": r.rows, "sql_executed": r.sql}


@mcp.resource("schema://shop")
def schema() -> str:
    """Human-readable schema and business definitions."""
    return db.SCHEMA_PROMPT


if __name__ == "__main__":
    mcp.run()
