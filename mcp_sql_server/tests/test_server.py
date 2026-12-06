import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).parents[2]


async def _session_calls():
    params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_sql_server.server"], cwd=str(ROOT))
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = await s.list_tools()
            names = sorted(t.name for t in tools.tools)
            tables = await s.call_tool("list_tables", {})
            ok = await s.call_tool("run_query", {"sql": "SELECT region, COUNT(*) AS n FROM orders GROUP BY region"})
            bad = await s.call_tool("run_query", {"sql": "SELECT email FROM customers"})
            drop = await s.call_tool("run_query", {"sql": "DROP TABLE orders"})
            desc = await s.call_tool("describe_table", {"table": "customers"})
            res = await s.read_resource("schema://shop")
            return names, tables, ok, bad, drop, desc, res


def _json(result):
    return json.loads(result.content[0].text)


def test_mcp_roundtrip_over_stdio():
    names, tables, ok, bad, drop, desc, res = asyncio.run(_session_calls())
    assert names == ["describe_table", "list_tables", "run_query"]
    assert "orders" in " ".join(c.text for c in tables.content)
    okj = _json(ok)
    assert okj["status"] == "ok" and len(okj["rows"]) == 3
    assert _json(bad)["status"] == "blocked"
    assert _json(drop)["status"] == "blocked"
    assert "email" not in _json(desc)["columns"]
    assert "Revenue" in res.contents[0].text
