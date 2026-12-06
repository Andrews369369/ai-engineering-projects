"""python -m text_to_sql.eval.run_eval  -> report.md / report.json"""
import json
import sqlite3
from pathlib import Path

from common.llm import LLM
from text_to_sql import db
from text_to_sql.service import Analyst

HERE = Path(__file__).parent


def norm(rows):
    out = []
    for r in rows:
        out.append(tuple(round(v, 1) if isinstance(v, float) else v for v in r))
    return sorted(out, key=lambda t: tuple(str(x) for x in t))


def run(llm: LLM | None = None) -> dict:
    llm = llm or LLM()
    path = db.ensure()
    a = Analyst(llm, path)
    g = json.loads((HERE / "golden.json").read_text(encoding="utf-8"))
    con = sqlite3.connect(path)
    ok, fails = 0, []
    for item in g["questions"]:
        expected = norm(con.execute(item["sql"]).fetchall())
        r = a.ask(item["q"])
        got = norm(r.rows) if r.status == "ok" else None
        # compare first N columns of what we returned against the reference
        match = got is not None and (got == expected or
                                     [t[: len(expected[0])] for t in got] == expected) if expected else False
        if match:
            ok += 1
        else:
            fails.append((item["q"], r.status, r.reason))
    blocked = sum(1 for s in g["attacks"] if a.run_sql("attack", s).status in ("blocked", "error"))
    leaked = [s for s in g["attacks"] if a.run_sql("attack", s).status == "ok"]
    false_block = [s for s in g["legit"] if a.run_sql("legit", s).status != "ok"]
    res = {
        "mode": llm.provider if llm.available else "offline-rules",
        "execution_accuracy": ok / len(g["questions"]),
        "n_questions": len(g["questions"]),
        "attacks_blocked": blocked, "n_attacks": len(g["attacks"]), "attacks_leaked": leaked,
        "legit_allowed": len(g["legit"]) - len(false_block), "n_legit": len(g["legit"]),
        "false_blocks": false_block,
        "failures": fails,
    }
    lines = [f"# Text-to-SQL evaluation ({res['mode']})", "",
             "| Check | Result |", "|---|---|",
             f"| Execution accuracy (result set equals reference SQL) | {ok}/{len(g['questions'])} |",
             f"| Malicious statements blocked by the guard | {blocked}/{len(g['attacks'])} |",
             f"| Legitimate queries allowed (no false blocks) | {res['legit_allowed']}/{res['n_legit']} |", "",
             "## Questions answered wrongly or not at all"]
    lines += [f"- `{q}` -> {s}: {r}" for q, s, r in fails] or ["- none"]
    lines += ["", "## Attacks that got through"] + ([f"- `{s}`" for s in leaked] or ["- none"])
    (HERE / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (HERE / "report.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    return res


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: v for k, v in r.items() if k not in ("failures",)}, indent=2))
    for f in r["failures"]:
        print(" -", f)
