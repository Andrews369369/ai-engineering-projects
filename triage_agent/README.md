# Incident triage agent (LangGraph)

Reads an IT/data-ops ticket, calls tools to gather evidence, and either proposes a resolution from a runbook or
escalates to a human, with a full trace of every tool call.

```
plan -> tools -> plan ... -> draft -> decide -> END      (max 6 tool calls)
```
Tools: `check_job_status`, `query_logs`, `search_tickets` (TF-IDF over past tickets), `lookup_runbook`.
Planner: an LLM when a key is set, otherwise a deterministic policy. Confidence is computed in code:
runbook found (0.5) + a similar past ticket pointing at the same runbook (0.3) + job/log evidence (0.2).
Escalation is forced when a runbook says `escalate: yes` (access requests, security), when confidence < 0.6,
or when nothing matches. Ticket text cannot override these rules (tested with a prompt-injection case).

```powershell
.\.venv\Scripts\python -m triage_agent.run "JOB-2210 timed out on the warehouse"
.\.venv\Scripts\python -m triage_agent.eval.run_eval
```
## Evaluation
12 hand-written tickets (including 2 out-of-scope ones): runbook 12/12, escalation decision 12/12, 0 tickets that
needed a human were auto-resolved. Small and written by me, so read it as a regression suite, not a benchmark.
While writing the tests I found and fixed a real bug: a weak similarity match for an unknown job had been trusted.
