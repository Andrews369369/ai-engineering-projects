from __future__ import annotations

import re
import time
from dataclasses import dataclass, field, asdict

from common.llm import LLM
from text_to_sql import db, guard, translator


@dataclass
class QueryResult:
    question: str
    status: str            # ok | blocked | unsupported | error
    sql: str = ""
    reason: str = ""
    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    latency_ms: float = 0.0
    source: str = "offline-rules"

    def to_dict(self):
        return asdict(self)


SYSTEM = ("You translate questions into ONE read-only SQLite SELECT statement. Output only SQL, no prose, "
          "no markdown fences. Never select the email column. If the question cannot be answered from the "
          "schema, output exactly: UNSUPPORTED\n\n" + db.SCHEMA_PROMPT)


class Analyst:
    def __init__(self, llm: LLM | None = None, db_path=None):
        self.llm = llm or LLM()
        self.db_path = db_path or db.ensure()

    def _to_sql(self, question: str) -> tuple[str | None, str]:
        if self.llm.available:
            text = self.llm.chat(SYSTEM, question, max_tokens=300).text.strip()
            text = re.sub(r"^```(?:sql)?|```$", "", text, flags=re.M).strip()
            return (None if text.upper().startswith("UNSUPPORTED") else text), self.llm.provider
        return translator.translate(question), "offline-rules"

    def ask(self, question: str) -> QueryResult:
        t0 = time.perf_counter()
        sql, source = self._to_sql(question)
        if not sql:
            return QueryResult(question, "unsupported", reason="I can't answer that from this schema"
                               + ("" if self.llm.available else " (offline mode only knows common shapes)"),
                               latency_ms=round((time.perf_counter() - t0) * 1000, 2), source=source)
        return self.run_sql(question, sql, source, t0)

    def run_sql(self, question: str, sql: str, source: str = "raw", t0: float | None = None) -> QueryResult:
        t0 = t0 or time.perf_counter()
        g = guard.validate(sql)
        if not g.ok:
            return QueryResult(question, "blocked", sql=sql, reason=g.reason,
                               latency_ms=round((time.perf_counter() - t0) * 1000, 2), source=source)
        try:
            cols, rows = guard.run_readonly(self.db_path, g.sql)
        except Exception as e:
            return QueryResult(question, "error", sql=g.sql, reason=str(e)[:120],
                               latency_ms=round((time.perf_counter() - t0) * 1000, 2), source=source)
        return QueryResult(question, "ok", g.sql, "", cols, [list(r) for r in rows],
                           round((time.perf_counter() - t0) * 1000, 2), source)
