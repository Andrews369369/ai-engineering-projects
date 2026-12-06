# Doc Q&A with citations, abstention and handoff

Ask questions about a folder of policy documents (`.md`, `.txt`, `.pdf`). Answers carry numbered citations to the
source document and heading. When the evidence is weak the service says so and queues a human handoff
instead of guessing.

**Pipeline:** load -> split by heading -> TF-IDF (1-2 grams) index -> top-3 retrieval -> answer -> abstain gate.
The gate requires both a similarity floor (0.12) and that 60% of the question's content words appear in the best chunk.

* Offline answerer: extractive (picks the best sentences, cites them).
* Live answerer: prompts an LLM with the numbered context, requires `[n]` citations, and treats `NOT_FOUND` as a handoff.

```powershell
.\.venv\Scripts\python -m uvicorn rag_docqa.app:app --port 8001   # UI at http://127.0.0.1:8001
```
Endpoints: `POST /api/ask`, `POST /api/upload`, `GET /api/docs`, `GET /api/handoffs`, `GET /api/health`.

## Evaluation (offline, 29 questions I wrote over 6 synthetic documents)
See [`eval/report.md`](eval/report.md). Retrieval hit@3 is 100%; answers contain the expected fact 75% of the time;
every unanswerable question was handed off.

**Known limits:** lexical retrieval struggles with paraphrases ("time off" vs "leave") and the abstain gate then
hands off too eagerly; the extractive answerer can pick the wrong sentence from the right chunk. Swapping in
embeddings and the live LLM answerer is the intended fix, and is not yet measured.
