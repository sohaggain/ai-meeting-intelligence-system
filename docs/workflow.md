# Automation Workflow (n8n Reference)

This project runs standalone as a FastAPI service and does not require n8n. This document is for teams who want n8n as an additional trigger/routing layer in front of it.

## Reference flow

```text
Trigger: Zoom Recording Completed (Zoom node or Webhook node)
  ↓
Validate Input (Function node: check transcript file exists)
  ↓
HTTP Request node → POST https://<host>/meetings/upload
    Headers: X-API-Key: {{$env.INTERNAL_API_KEY}}
    Body: { "title": "...", "transcript_text": "...", "external_meeting_id": "..." }
  ↓
Wait / Poll: GET /meetings/{id} until status != "processing"
  ↓
IF status == "needs_review" → Slack node: notify reviewer channel
IF status == "pending_approval" → (handled natively by this service's own Slack integration)
  ↓
Error workflow: on HTTP Request failure, retry with n8n's built-in retry-on-fail, then alert via Slack
```

## Node-by-node notes
- **Trigger**: n8n's Zoom node can poll for recordings, or a Webhook node can receive Zoom's `recording.completed` event directly (in which case this service's own `/webhooks/zoom` receiver becomes redundant — pick one ingestion path, not both, to avoid double-processing).
- **Credentials**: store `INTERNAL_API_KEY` as an n8n credential/environment variable, never hardcoded in the workflow JSON.
- **Error workflow**: configure n8n's workflow-level "Error Workflow" to post to a dedicated `#automation-errors` Slack channel, separate from the meeting-notification channel this service posts to.
- **Idempotency**: n8n's own retry-on-fail is safe to use here — this service's `content_hash` dedup means a retried `POST /meetings/upload` with identical content returns the existing meeting rather than creating a duplicate.

## Exported workflow JSON
Not included in this repository — no credentials or account-specific node configuration exist to export yet. If you build this out in your own n8n instance, export via n8n's UI (Download) and store it under `workflows/` with credentials stripped.
