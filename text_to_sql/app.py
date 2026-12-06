"""Run: uvicorn text_to_sql.app:app --port 8002"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from text_to_sql.service import Analyst
from text_to_sql import db

app = FastAPI(title="Guarded text-to-SQL analyst")
analyst = Analyst()
STATIC = Path(__file__).parent / "static"


class Q(BaseModel):
    question: str


class S(BaseModel):
    sql: str


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {"ok": True, "mode": analyst.llm.provider}


@app.get("/api/schema")
def schema():
    return {"schema": db.SCHEMA_PROMPT}


@app.post("/api/ask")
def ask(q: Q):
    return analyst.ask(q.question).to_dict()


@app.post("/api/sql")
def raw_sql(s: S):
    """Lets you try your own SQL against the same guard."""
    return analyst.run_sql("(raw sql)", s.sql).to_dict()
