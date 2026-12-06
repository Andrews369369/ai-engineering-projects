"""Tools the triage agent can call. All read-only, all over local synthetic data."""
from __future__ import annotations

import json
import re
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

DATA = Path(__file__).parent / "data"
STOP = set("a an the of to in on for and or is are was were be do does did can could should would will with at by from as "
           "it this that there user users failed again today please".split())


def _toks(t: str):
    return [w for w in re.findall(r"[a-z0-9_]+", t.lower()) if w not in STOP and len(w) > 1]


class Toolbox:
    def __init__(self):
        self.jobs = json.loads((DATA / "jobs.json").read_text())
        self.logs = json.loads((DATA / "logs.json").read_text())
        self.tickets = json.loads((DATA / "tickets.json").read_text())
        self.runbooks = {}
        for p in sorted((DATA / "runbooks").glob("RB-*.md")):
            self.runbooks[p.stem] = p.read_text(encoding="utf-8")
        self.vec = TfidfVectorizer(tokenizer=_toks, lowercase=False, ngram_range=(1, 2), sublinear_tf=True,
                                   token_pattern=None)
        self.mat = self.vec.fit_transform([t["summary"] for t in self.tickets])

    # --- tools -------------------------------------------------------
    def check_job_status(self, job_id: str) -> dict:
        j = self.jobs.get(job_id.upper())
        return {"job_id": job_id.upper(), **j} if j else {"job_id": job_id.upper(), "status": "UNKNOWN"}

    def query_logs(self, job_id: str, n: int = 5) -> dict:
        return {"job_id": job_id.upper(), "lines": self.logs.get(job_id.upper(), [])[-n:]}

    def search_tickets(self, text: str, k: int = 3) -> dict:
        sims = linear_kernel(self.vec.transform([text]), self.mat).ravel()
        order = sims.argsort()[::-1][:k]
        return {"matches": [{**self.tickets[i], "score": round(float(sims[i]), 3)} for i in order if sims[i] > 0]}

    def lookup_runbook(self, key: str) -> dict:
        """`key` is a runbook id (RB-001) or an error code (SRC_FILE_MISSING)."""
        for rid, body in self.runbooks.items():
            if key.upper() == rid or key.upper() in body.split("\n")[0]:
                meta = dict(re.findall(r"^(category|escalate|assignment_group): (.+)$", body, flags=re.M))
                return {"runbook": rid, "title": body.split("\n")[0].lstrip("# "), "text": body, **meta}
        return {"runbook": None}

    SPEC = {
        "check_job_status": "args: job_id",
        "query_logs": "args: job_id",
        "search_tickets": "args: text",
        "lookup_runbook": "args: key (runbook id or error code)",
    }

    def call(self, name: str, args: dict) -> dict:
        if name not in self.SPEC:
            return {"error": f"unknown tool {name}"}
        return getattr(self, name)(**args)
