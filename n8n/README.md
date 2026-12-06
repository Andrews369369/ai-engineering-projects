# n8n: inbound email triage

`classifier_service.py` is a small FastAPI webhook that classifies an email (sales lead / support / invoice /
spam / other), sets a priority and suggests an action. Rules offline, LLM when a key is set.
`email_triage.workflow.json` is an n8n workflow: Webhook -> HTTP Request (classifier) -> Switch by category ->
route (CRM lead / support ticket / finance / manual review) -> Respond.

```powershell
.\.venv\Scripts\python -m uvicorn n8n.classifier_service:app --port 8004
```
Import the JSON via n8n -> Workflows -> Import from file, then POST an email to the webhook.

**Status:** the classifier is unit-tested. The workflow JSON was written by hand and **has not been imported into a
running n8n instance**, so node settings may need small adjustments. The routing nodes only set fields; connecting
real CRM/Slack/ticket nodes requires your credentials.
