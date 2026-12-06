"""Evaluate the RAG service against a golden set.

Usage (from the projects/ folder):  python -m rag_docqa.eval.run_eval
Writes rag_docqa/eval/report.md and report.json.
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

from common.llm import LLM
from rag_docqa.rag import RagService

HERE = Path(__file__).parent
DOCS = HERE.parent / "data" / "docs"


def pct(x, n):
    return f"{100 * x / n:.1f}%" if n else "n/a"


def run(llm: LLM | None = None) -> dict:
    llm = llm or LLM()
    svc = RagService(DOCS, llm=llm, handoff_log=None)
    golden = json.loads((HERE / "golden.json").read_text(encoding="utf-8"))
    rows, lat = [], []
    hit = ans_ok = cite_ok = answerable = 0
    abst_ok = unanswerable = 0
    in_tok = out_tok = 0
    for g in golden:
        a = svc.ask(g["q"])
        lat.append(a.latency_ms)
        in_tok += a.input_tokens
        out_tok += a.output_tokens
        if g["doc"]:
            answerable += 1
            top_docs = [c.doc for c, _ in svc.search(g["q"], 3)]
            h = g["doc"] in top_docs
            correct = (not a.handoff) and all(e.lower() in a.answer.lower() for e in g["expect"])
            cited = (not a.handoff) and any(c.doc == g["doc"] for c in a.citations)
            hit += h
            ans_ok += correct
            cite_ok += cited
            rows.append((g["q"], "answerable", h, correct, cited, a.answer[:90]))
        else:
            unanswerable += 1
            ok = a.handoff
            abst_ok += ok
            rows.append((g["q"], "unanswerable", None, ok, None, a.answer[:90]))
    result = {
        "mode": llm.provider,
        "n_answerable": answerable,
        "n_unanswerable": unanswerable,
        "retrieval_hit_at_3": hit / answerable,
        "answer_correct": ans_ok / answerable,
        "citation_correct": cite_ok / answerable,
        "abstain_correct": abst_ok / unanswerable,
        "latency_ms_p50": statistics.median(lat),
        "latency_ms_p95": sorted(lat)[max(0, int(len(lat) * 0.95) - 1)],
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "failures": [r for r in rows if (r[3] is False)],
    }
    lines = [
        f"# RAG evaluation ({llm.provider} mode)",
        "",
        f"Golden set: {answerable} answerable + {unanswerable} unanswerable questions over {len(svc.chunks)} chunks.",
        "",
        "| Metric | Value |", "|---|---|",
        f"| Retrieval hit@3 | {pct(hit, answerable)} |",
        f"| Answer contains expected fact | {pct(ans_ok, answerable)} |",
        f"| Cites the right document | {pct(cite_ok, answerable)} |",
        f"| Correctly abstains (hands off) on unanswerable | {pct(abst_ok, unanswerable)} |",
        f"| Latency p50 / p95 | {result['latency_ms_p50']:.1f} ms / {result['latency_ms_p95']:.1f} ms |",
        f"| Tokens in / out | {in_tok} / {out_tok} |",
        "",
        "## Failures",
    ]
    fails = result["failures"]
    lines += [f"- `{r[0]}` -> {r[5]}" for r in fails] or ["- none"]
    (HERE / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (HERE / "report.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    return result


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: v for k, v in r.items() if k != "failures"}, indent=2))
    print("failures:", len(r["failures"]))
    for f in r["failures"]:
        print(" -", f[0], "=>", f[5])
    sys.exit(0)
