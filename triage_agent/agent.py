"""Incident triage agent built as a LangGraph state machine.

        +------+  tool call   +-------+
 START->| plan |------------->| tools |--+
        +------+<-------------+-------+  |  (loop, max MAX_STEPS)
           | finish                       |
           v
        +-------+     +--------+
        | draft |---->| decide |--> END   (auto-resolve suggestion or escalate)
        +-------+     +--------+

The planner is an LLM when a key is configured and a deterministic policy
otherwise; the tools, loop limits, confidence scoring and escalation rules are
code, not prompts.
"""
from __future__ import annotations

import json
import re
from typing import Any, TypedDict

from langgraph.graph import StateGraph, END

from common.llm import LLM
from triage_agent.tools import Toolbox

MAX_STEPS = 6
ESCALATE_BELOW = 0.6
MIN_MATCH = 0.3   # similarity needed before a past ticket is trusted
JOB_RE = re.compile(r"\bJOB-\d{3,6}\b", re.I)
SECURITY_RE = re.compile(r"phish|malware|breach|ransom|compromis|leaked? (credential|password)", re.I)


class State(TypedDict, total=False):
    ticket: str
    steps: list          # [{tool, args, observation}]
    notes: dict          # job_status, logs, matches, runbook
    next: dict           # planner decision
    result: dict


def build_agent(llm: LLM | None = None, tools: Toolbox | None = None):
    llm = llm or LLM()
    tb = tools or Toolbox()

    # ---------------- planner ----------------
    def offline_policy(st: State) -> dict:
        t, n = st["ticket"], st.get("notes", {})
        job = (JOB_RE.findall(t) or [None])[0]
        if SECURITY_RE.search(t) and "runbook" not in n:
            return {"tool": "lookup_runbook", "args": {"key": "RB-007"}}
        if job and "job_status" not in n:
            return {"tool": "check_job_status", "args": {"job_id": job}}
        if job and "logs" not in n:
            return {"tool": "query_logs", "args": {"job_id": job}}
        if "matches" not in n:
            return {"tool": "search_tickets", "args": {"text": t}}
        if "runbook" not in n:
            code = (n.get("job_status") or {}).get("error_code")
            if code:
                return {"tool": "lookup_runbook", "args": {"key": code}}
            matches = n["matches"]["matches"]
            if matches and matches[0]["score"] >= MIN_MATCH:
                return {"tool": "lookup_runbook", "args": {"key": matches[0]["runbook"]}}
        return {"tool": "finish", "args": {}}

    def plan(st: State) -> State:
        steps = st.get("steps", [])
        if len(steps) >= MAX_STEPS:
            return {"next": {"tool": "finish", "args": {}}}
        if llm.available:
            try:
                prompt = (f"Ticket: {st['ticket']}\nTools: {json.dumps(tb.SPEC)}\n"
                          f"Observations so far: {json.dumps(steps)[:3000]}\n"
                          'Reply with JSON only: {"tool": <name or "finish">, "args": {...}}')
                raw = llm.chat("You are an IT incident triage planner. Pick ONE next tool or finish when you "
                               "have a runbook and evidence.", prompt, max_tokens=150).text
                d = json.loads(re.search(r"\{.*\}", raw, re.S).group(0))
                if d.get("tool") in tb.SPEC or d.get("tool") == "finish":
                    return {"next": d}
            except Exception:
                pass  # fall back to the deterministic policy
        return {"next": offline_policy(st)}

    def route(st: State) -> str:
        return "draft" if st["next"]["tool"] == "finish" else "tools"

    # ---------------- tool executor ----------------
    def run_tool(st: State) -> State:
        d = st["next"]
        obs = tb.call(d["tool"], d.get("args", {}))
        notes = dict(st.get("notes", {}))
        key = {"check_job_status": "job_status", "query_logs": "logs", "search_tickets": "matches",
               "lookup_runbook": "runbook"}[d["tool"]] if d["tool"] in tb.SPEC else None
        if key:
            notes[key] = obs
        step = {"tool": d["tool"], "args": d.get("args", {}), "observation": obs}
        return {"steps": st.get("steps", []) + [step], "notes": notes}

    # ---------------- drafting ----------------
    def draft(st: State) -> State:
        n = st.get("notes", {})
        rb = n.get("runbook") or {}
        match = ((n.get("matches") or {}).get("matches") or [None])[0]
        if rb.get("runbook"):
            steps_txt = [l for l in rb["text"].splitlines() if re.match(r"^\d+\.", l)]
            notes = f"Follow {rb['runbook']} ({rb['title']}):\n" + "\n".join(steps_txt)
            if match and match["runbook"] == rb["runbook"]:
                notes += f"\nSimilar past ticket {match['id']}: {match['resolution']}"
        else:
            notes = "No matching runbook found."
        if llm.available and rb.get("runbook"):
            try:
                notes = llm.chat("Write concise resolution notes for an IT ticket from the evidence. "
                                 "Use only the evidence given.",
                                 json.dumps({"ticket": st["ticket"], "evidence": n})[:4000], max_tokens=300).text
            except Exception:
                pass
        return {"result": {"resolution_notes": notes}}

    # ---------------- decision ----------------
    def decide(st: State) -> State:
        n, res = st.get("notes", {}), dict(st["result"])
        rb = n.get("runbook") or {}
        match = ((n.get("matches") or {}).get("matches") or [None])[0]
        status = n.get("job_status") or {}
        conf = 0.0
        if rb.get("runbook"):
            conf += 0.5
        if match and rb.get("runbook") and match["runbook"] == rb["runbook"] and match["score"] >= MIN_MATCH:
            conf += 0.3
        if status.get("error_code") or (n.get("logs") or {}).get("lines"):
            conf += 0.2
        conf = round(min(conf, 1.0), 2)
        must_escalate = rb.get("escalate") == "yes" or bool(SECURITY_RE.search(st["ticket"]))
        escalate = must_escalate or conf < ESCALATE_BELOW or not rb.get("runbook")
        res.update({
            "runbook": rb.get("runbook"),
            "category": rb.get("category", "Unclassified"),
            "assignment_group": rb.get("assignment_group", "Service Desk (human triage)"),
            "priority": "P1" if SECURITY_RE.search(st["ticket"]) else ("P2" if status.get("status") == "FAILED" else "P3"),
            "confidence": conf,
            "escalate": escalate,
            "escalation_reason": ("policy: runbook requires human approval" if must_escalate else
                                  "low confidence or no runbook" if escalate else ""),
            "steps_taken": len(st.get("steps", [])),
        })
        return {"result": res}

    g = StateGraph(State)
    g.add_node("plan", plan)
    g.add_node("tools", run_tool)
    g.add_node("draft", draft)
    g.add_node("decide", decide)
    g.set_entry_point("plan")
    g.add_conditional_edges("plan", route, {"tools": "tools", "draft": "draft"})
    g.add_edge("tools", "plan")
    g.add_edge("draft", "decide")
    g.add_edge("decide", END)
    graph = g.compile()

    def triage(ticket: str) -> dict:
        out = graph.invoke({"ticket": ticket, "steps": [], "notes": {}}, {"recursion_limit": 40})
        return {"ticket": ticket, "trace": out["steps"], **out["result"]}

    return triage
