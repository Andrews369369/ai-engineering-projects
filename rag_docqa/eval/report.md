# RAG evaluation (offline mode)

Golden set: 24 answerable + 5 unanswerable questions over 23 chunks.

| Metric | Value |
|---|---|
| Retrieval hit@3 | 100.0% |
| Answer contains expected fact | 75.0% |
| Cites the right document | 83.3% |
| Correctly abstains (hands off) on unanswerable | 100.0% |
| Latency p50 / p95 | 1.0 ms / 1.4 ms |
| Tokens in / out | 0 / 0 |

## Failures
- `Within what time must I report a lost device?` -> I couldn't find this in the documents, so I'm passing it to a human teammate.
- `How much time off do I get each year?` -> I couldn't find this in the documents, so I'm passing it to a human teammate.
- `Is alcohol covered when I travel for work?` -> I couldn't find this in the documents, so I'm passing it to a human teammate.
- `Who coordinates the response during an outage?` -> I couldn't find this in the documents, so I'm passing it to a human teammate.
- `Can I use a USB stick on my work laptop?` -> Company laptops must use full-disk encryption and lock automatically after 5 minutes of in
- `How soon will my manager respond to a leave request?` -> Submit leave requests in the HR portal at least 5 working days in advance for absences lon
