# MCP server: guarded shop database

Exposes the text-to-SQL guard as an MCP server (tools `list_tables`, `describe_table`, `run_query`; resource
`schema://shop`) so any MCP client can query the database without being able to write, read PII, or run unbounded queries.

```powershell
.\.venv\Scripts\python -m mcp_sql_server.server     # stdio transport
```
Claude Desktop config: `{"mcpServers": {"shop-sql": {"command": "<path to .venv python>", "args": ["-m", "mcp_sql_server.server"], "cwd": "<path to this repo>"}}}`

Tested with the official `mcp` Python client over stdio (tool discovery, a valid query, a blocked PII query,
a blocked DROP, schema resource). Not yet tried from Claude Desktop itself.
