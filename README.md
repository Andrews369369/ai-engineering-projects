# AI engineering projects

Four small, tested projects that show how I build AI systems that are safe to run: grounded answers,
guarded database access, tool-calling agents with escalation rules, and MCP/n8n integrations.

Every project runs **offline with no API key** (deterministic fallbacks, so tests and evals are reproducible)
and switches to a real LLM when `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` is set (`LLM_PROVIDER` overrides).

> **Honest status:** the live LLM paths (`common/llm.py`) are plain HTTPS calls and have **not** been exercised
> against the real APIs yet. All numbers below are from the offline mode on small synthetic datasets I wrote
> myself, so they show the pipeline and guardrails work, not how well a live model performs.

| # | Project | What it shows | Offline eval (synthetic data) |
|---|---|---|---|
| 1 | [`rag_docqa`](rag_docqa) | RAG over policy docs with citations, abstention and human handoff | hit@3 100%, answer 75%, handoff on 5/5 unanswerable |
| 2 | [`text_to_sql`](text_to_sql) | Natural language to SQL behind a parser-based guard | 20/20 attacks blocked, 8/8 legit queries allowed, 14/20 questions answered (rule-based translator) |
| 3 | [`triage_agent`](triage_agent) | LangGraph tool-calling agent for IT tickets with escalation policy | runbook 12/12, escalation 12/12 (12 hand-written tickets) |
| 4 | [`mcp_sql_server`](mcp_sql_server), [`n8n`](n8n) | MCP server over the guarded DB; webhook classifier + n8n workflow | MCP round-trip over stdio tested; n8n workflow **not imported into n8n** |

## Run it
```powershell
python -m venv .venv ; .\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -q                        # 59 tests
.\.venv\Scripts\python -m rag_docqa.eval.run_eval          # writes rag_docqa/eval/report.md
.\.venv\Scripts\python -m text_to_sql.eval.run_eval
.\.venv\Scripts\python -m triage_agent.eval.run_eval
.\.venv\Scripts\python -m uvicorn rag_docqa.app:app --port 8001      # web UI
.\.venv\Scripts\python -m uvicorn text_to_sql.app:app --port 8002    # web UI
.\.venv\Scripts\python -m triage_agent.run "JOB-1042 failed, source file not found"
```

## Design choices worth reading
* **Guardrails are code, not prompts.** SQL goes through a `sqlglot` parse, a table/column allow-list, a PII block,
  a row cap and a read-only connection with a timeout. The agent's escalation rules and step budget are plain Python.
* **Abstain instead of guess.** The RAG service hands off when evidence is weak; the SQL analyst says "unsupported";
  the triage agent escalates on low confidence or an unknown job.
* **Evals ship with the code.** Each project has a golden set, a report, and failures listed rather than hidden.

All data is synthetic. Nothing here comes from any employer.
