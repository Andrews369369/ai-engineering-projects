"""FastAPI service + tiny web UI.   Run: uvicorn rag_docqa.app:app --port 8001"""
from pathlib import Path

from fastapi import FastAPI, UploadFile, File
from fastapi.responses import FileResponse
from pydantic import BaseModel

from common.llm import LLM
from rag_docqa.rag import RagService

BASE = Path(__file__).parent
DOCS = BASE / "data" / "docs"
app = FastAPI(title="Doc Q&A with citations")
svc = RagService(DOCS, LLM(), handoff_log=BASE / "data" / "handoffs.jsonl")


class Q(BaseModel):
    question: str


@app.get("/")
def home():
    return FileResponse(BASE / "static" / "index.html")


@app.get("/api/health")
def health():
    return {"ok": True, "mode": svc.llm.provider, "chunks": len(svc.chunks)}


@app.post("/api/ask")
def ask(q: Q):
    return svc.ask(q.question).to_dict()


@app.get("/api/docs")
def docs():
    names = sorted({c.doc for c in svc.chunks})
    return {"documents": names, "chunks": len(svc.chunks)}


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    name = Path(file.filename).name
    if Path(name).suffix.lower() not in {".md", ".txt", ".pdf"}:
        return {"ok": False, "error": "Only .md, .txt and .pdf are supported"}
    (DOCS / name).write_bytes(await file.read())
    svc.reindex()
    return {"ok": True, "chunks": len(svc.chunks)}


@app.get("/api/handoffs")
def handoffs():
    p = BASE / "data" / "handoffs.jsonl"
    return {"count": len(p.read_text().splitlines()) if p.exists() else 0}
