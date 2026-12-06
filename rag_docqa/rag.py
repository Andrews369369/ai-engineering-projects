"""Document Q&A with citations, abstention and human handoff.

Pipeline: load -> chunk by heading -> TF-IDF index -> retrieve top-k ->
answer (LLM if configured, otherwise a deterministic extractive answerer) ->
abstain + hand off to a human when evidence is weak.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from common.llm import LLM

STOP = set("""a an the of to in on for and or is are was were be been do does did can could should would will may might
what which who whom whose when where why how i you we they it my our your their this that these those there here
with without at by from as about into than then so if not no any all some per each me us""".split())

MIN_SCORE = 0.12      # cosine similarity floor for the best chunk
MIN_COVERAGE = 0.60   # share of question content words that must appear in the best chunk


def stem(w: str) -> str:
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def content_tokens(text: str) -> list[str]:
    return [stem(t) for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP and len(t) > 1]


@dataclass
class Chunk:
    id: int
    doc: str
    heading: str
    text: str


@dataclass
class Citation:
    n: int
    doc: str
    heading: str
    snippet: str


@dataclass
class Answer:
    question: str
    answer: str
    citations: list[Citation] = field(default_factory=list)
    confidence: float = 0.0
    handoff: bool = False
    mode: str = "offline-extractive"
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0

    def to_dict(self):
        return asdict(self)


def split_markdown(name: str, text: str, start_id: int) -> list[Chunk]:
    chunks, heading, buf = [], name, []

    def flush():
        body = " ".join(" ".join(buf).split())
        if body:
            chunks.append(Chunk(start_id + len(chunks), name, heading, body))

    for line in text.splitlines():
        if line.startswith("#"):
            flush()
            buf.clear()
            heading = line.lstrip("#").strip()
        else:
            buf.append(line)
    flush()
    return chunks


def read_file(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        import pymupdf
        with pymupdf.open(path) as d:
            return "\n".join(p.get_text() for p in d)
    return path.read_text(encoding="utf-8")


def load_chunks(folder: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for p in sorted(folder.glob("*")):
        if p.suffix.lower() in {".md", ".txt", ".pdf"}:
            text = read_file(p)
            if p.suffix.lower() == ".pdf":  # no markdown headings: chunk by paragraph blocks
                paras = [x.strip() for x in re.split(r"\n\s*\n", text) if x.strip()]
                for para in paras:
                    chunks.append(Chunk(len(chunks), p.name, para.split("\n")[0][:60], " ".join(para.split())))
            else:
                chunks.extend(split_markdown(p.name, text, len(chunks)))
    for i, c in enumerate(chunks):
        c.id = i
    return chunks


class RagService:
    def __init__(self, docs_dir: Path, llm: LLM | None = None, handoff_log: Path | None = None, top_k: int = 3):
        self.docs_dir = Path(docs_dir)
        self.llm = llm or LLM()
        self.top_k = top_k
        self.handoff_log = handoff_log
        self.reindex()

    # ---------- indexing ----------
    def reindex(self):
        self.chunks = load_chunks(self.docs_dir)
        self.vec = TfidfVectorizer(tokenizer=content_tokens, lowercase=False, ngram_range=(1, 2),
                                   sublinear_tf=True, token_pattern=None)
        self.matrix = self.vec.fit_transform([c.heading + ". " + c.text for c in self.chunks])

    def search(self, question: str, k: int | None = None) -> list[tuple[Chunk, float]]:
        q = self.vec.transform([question])
        sims = linear_kernel(q, self.matrix).ravel()
        order = sims.argsort()[::-1][: k or self.top_k]
        return [(self.chunks[i], float(sims[i])) for i in order]

    # ---------- answering ----------
    def ask(self, question: str) -> Answer:
        t0 = time.perf_counter()
        hits = self.search(question)
        best, score = hits[0]
        q_tokens = set(content_tokens(question))
        coverage = len(q_tokens & set(content_tokens(best.heading + " " + best.text))) / max(1, len(q_tokens))
        confident = score >= MIN_SCORE and coverage >= MIN_COVERAGE
        if not confident:
            ans = Answer(question, "I couldn't find this in the documents, so I'm passing it to a human teammate.",
                         [], round(score * coverage, 3), True,
                         "llm-skipped" if self.llm.available else "offline-extractive")
            self._log_handoff(ans)
        elif self.llm.available:
            ans = self._answer_llm(question, hits, score * coverage)
        else:
            ans = self._answer_extractive(question, hits, score * coverage)
        ans.latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return ans

    def _answer_extractive(self, question: str, hits, conf: float) -> Answer:
        q = set(content_tokens(question))
        scored = []
        for rank, (chunk, _) in enumerate(hits):
            for s in re.split(r"(?<=[.!?])\s+", chunk.text):
                toks = set(content_tokens(s))
                if toks:
                    scored.append((len(q & toks) / (len(q) ** 0.5) - 0.05 * rank, rank, s))
        scored.sort(reverse=True)
        best_s = scored[0][0]
        picked = [x for x in scored[:2] if x[0] >= 0.75 * best_s]
        picked.sort(key=lambda x: (x[1], x[2]))
        used_ranks = sorted({r for _, r, _ in picked})
        cites, num = [], {}
        for r in used_ranks:
            chunk = hits[r][0]
            num[r] = len(cites) + 1
            cites.append(Citation(num[r], chunk.doc, chunk.heading, chunk.text[:160]))
        text = " ".join(f"{s.strip()} [{num[r]}]" for _, r, s in picked)
        return Answer(question, text, cites, round(conf, 3), False, "offline-extractive")

    def _answer_llm(self, question: str, hits, conf: float) -> Answer:
        ctx = "\n\n".join(f"[{i + 1}] ({c.doc} / {c.heading}) {c.text}" for i, (c, _) in enumerate(hits))
        system = ("Answer ONLY from the numbered context. Cite sources like [1] after each claim. "
                  "If the context does not contain the answer, reply exactly NOT_FOUND.")
        res = self.llm.chat(system, f"Context:\n{ctx}\n\nQuestion: {question}", max_tokens=400)
        text = res.text.strip()
        if text.startswith("NOT_FOUND"):
            ans = Answer(question, "I couldn't find this in the documents, so I'm passing it to a human teammate.",
                         [], round(conf, 3), True, res.provider, 0, res.input_tokens, res.output_tokens)
            self._log_handoff(ans)
            return ans
        cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", text) if 1 <= int(n) <= len(hits)})
        cites = [Citation(n, hits[n - 1][0].doc, hits[n - 1][0].heading, hits[n - 1][0].text[:160]) for n in cited]
        return Answer(question, text, cites, round(conf, 3), False, res.provider, 0,
                      res.input_tokens, res.output_tokens)

    def _log_handoff(self, ans: Answer):
        if self.handoff_log:
            self.handoff_log.parent.mkdir(parents=True, exist_ok=True)
            with self.handoff_log.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"ts": time.time(), "question": ans.question}) + "\n")
