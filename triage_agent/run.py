"""python -m triage_agent.run "JOB-1042 failed, source file not found"  (prints the full trace)"""
import json
import sys

from triage_agent.agent import build_agent

if __name__ == "__main__":
    ticket = " ".join(sys.argv[1:]) or "Nightly sales load JOB-1042 failed, source file not found"
    out = build_agent()(ticket)
    for i, s in enumerate(out["trace"], 1):
        print(f"step {i}: {s['tool']}({json.dumps(s['args'])})")
    print(json.dumps({k: v for k, v in out.items() if k != "trace"}, indent=2))
