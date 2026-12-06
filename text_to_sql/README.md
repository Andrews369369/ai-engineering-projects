# Guarded text-to-SQL analyst

Plain-English questions in, a table (and bar chart) out, on a synthetic retail SQLite database.
The point of the project is the **guard** that every statement must pass, whether it came from an LLM,
the offline translator, or a person typing raw SQL.

**Guard (`guard.py`):** parse with `sqlglot` -> exactly one statement -> SELECT/UNION only -> table allow-list ->
function allow-list (blocks `load_extension`, `readfile`...) -> `email` column blocked (PII) and `SELECT *` on
`customers` blocked -> `LIMIT` added (200) or capped (500) -> executed on a `mode=ro` connection with `query_only`
and a 2 s timeout.

```powershell
.\.venv\Scripts\python -m uvicorn text_to_sql.app:app --port 8002   # UI at http://127.0.0.1:8002
.\.venv\Scripts\python -m text_to_sql.eval.run_eval
```

## Evaluation (offline rule-based translator)
* 20/20 malicious statements blocked (DROP, DELETE, UPDATE, stacked statements, `sqlite_master`, PRAGMA, ATTACH,
  `load_extension`, PII via CTE/join, UNION to unknown table...).
* 8/8 legitimate queries allowed (no false blocks).
* 14/20 questions answered correctly; the other 6 return "unsupported" because the offline translator only knows a
  few question shapes. With an API key the LLM generates the SQL and the same guard applies; that mode is not measured yet.
