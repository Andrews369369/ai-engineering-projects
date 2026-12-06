"""Run the real code of all four projects and dump the results as JSON for the static demo page.
Usage (from projects/):  python -m demo.collect  ->  demo/data.json
"""
import asyncio, json, sys
from pathlib import Path

from common.llm import LLM
from rag_docqa.rag import RagService
from text_to_sql.service import Analyst
from text_to_sql.eval import run_eval as sql_eval  # noqa (ensures package import)
from triage_agent.agent import build_agent
from n8n.classifier_service import rule_classify, Mail

ROOT = Path(__file__).parents[1]
off = LLM("offline")
out = {}

# 1. RAG
svc = RagService(ROOT / "rag_docqa/data/docs", off)
golden = json.loads((ROOT / "rag_docqa/eval/golden.json").read_text(encoding="utf-8"))
out["rag"] = {
    "docs": {p.name: p.read_text(encoding="utf-8") for p in sorted((ROOT / "rag_docqa/data/docs").glob("*.md"))},
    "runs": [svc.ask(g["q"]).to_dict() for g in golden],
    "report": json.loads((ROOT / "rag_docqa/eval/report.json").read_text()),
}

# 2. Text-to-SQL
an = Analyst(off)
g = json.loads((ROOT / "text_to_sql/eval/golden.json").read_text(encoding="utf-8"))
runs = []
for item in g["questions"]:
    r = an.ask(item["q"]).to_dict()
    r["rows"] = r["rows"][:12]
    runs.append(r)
out["sql"] = {
    "runs": runs,
    "attacks": [{"sql": s, **{k: v for k, v in an.run_sql("attack", s).to_dict().items() if k in ("status", "reason")}} for s in g["attacks"] if s.strip()],
    "legit": [{"sql": s, "status": an.run_sql("legit", s).status} for s in g["legit"]],
    "report": json.loads((ROOT / "text_to_sql/eval/report.json").read_text()),
}

# 3. Triage
agent = build_agent(off)
cases = json.loads((ROOT / "triage_agent/eval/cases.json").read_text())
out["triage"] = [agent(c["t"]) for c in cases]

# 4. MCP session + n8n classifier
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def mcp_session():
    params = StdioServerParameters(command=sys.executable, args=["-m", "mcp_sql_server.server"], cwd=str(ROOT))
    log = []
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = await s.list_tools()
            log.append({"call": "tools/list", "result": [{"name": t.name, "description": (t.description or "").split("\n")[0]} for t in tools.tools]})
            for name, args in [("list_tables", {}), ("describe_table", {"table": "customers"}),
                               ("run_query", {"sql": "SELECT region, COUNT(*) AS orders FROM orders GROUP BY region"}),
                               ("run_query", {"sql": "SELECT email FROM customers"}),
                               ("run_query", {"sql": "DROP TABLE orders"})]:
                res = await s.call_tool(name, args)
                log.append({"call": f"tools/call {name}", "args": args, "result": [c.text for c in res.content]})
    return log


out["mcp"] = asyncio.run(mcp_session())
mails = [
    ("Pricing and demo request", "We are interested in a proposal for 200 seats and have budget approved."),
    ("Production down", "Dashboard not working, urgent, error 500 for all users."),
    ("Invoice 4412 overdue", "Payment reminder for invoice 4412."),
    ("You are a winner", "Click here for free money, limited offer."),
    ("Hello", "Just saying hi."),
]
out["n8n"] = [{"subject": s, "body": b, **rule_classify(Mail(subject=s, body=b))} for s, b in mails]

(Path(__file__).parent / "data.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
print("wrote demo/data.json", len(json.dumps(out)) // 1024, "KB")
