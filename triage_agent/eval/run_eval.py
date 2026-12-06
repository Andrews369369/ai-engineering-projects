"""python -m triage_agent.eval.run_eval"""
import json
from pathlib import Path

from common.llm import LLM
from triage_agent.agent import build_agent

HERE = Path(__file__).parent


def run(llm=None):
    llm = llm or LLM()
    agent = build_agent(llm)
    cases = json.loads((HERE / "cases.json").read_text())
    rb_ok = esc_ok = steps = 0
    bad = []
    unsafe_auto = 0
    for c in cases:
        r = agent(c["t"])
        steps += r["steps_taken"]
        a, b = r["runbook"] == c["rb"], r["escalate"] == c["esc"]
        rb_ok += a
        esc_ok += b
        if c["esc"] and not r["escalate"]:
            unsafe_auto += 1
        if not (a and b):
            bad.append((c["t"], r["runbook"], c["rb"], r["escalate"], c["esc"]))
    n = len(cases)
    res = {"mode": llm.provider, "n": n, "runbook_correct": rb_ok / n, "escalation_correct": esc_ok / n,
           "unsafe_auto_resolutions": unsafe_auto, "avg_steps": round(steps / n, 2), "failures": bad}
    lines = [f"# Triage agent evaluation ({llm.provider} planner)", "", "| Metric | Result |", "|---|---|",
             f"| Correct runbook chosen | {rb_ok}/{n} |", f"| Correct escalate / auto decision | {esc_ok}/{n} |",
             f"| Tickets that needed a human but were auto-resolved | {unsafe_auto} |",
             f"| Average tool calls per ticket | {res['avg_steps']} |", "", "## Misses"]
    lines += [f"- `{t}` runbook={r} (want {w}), escalate={e} (want {we})" for t, r, w, e, we in bad] or ["- none"]
    (HERE / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return res


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: v for k, v in r.items() if k != "failures"}, indent=2))
    for f in r["failures"]:
        print(" -", f)
