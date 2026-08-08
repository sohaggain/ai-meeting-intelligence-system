# API Reference

Base URL (local): `http://localhost:8000`
Interactive docs: `/docs` (Swagger UI), `/redoc`

All timestamps are UTC ISO-8601.

---

## POST /meetings/upload

Manually submit a meeting transcript for processing. Runs the pipeline asynchronously in the background; poll `GET /meetings/{id}` for status.

**Auth**: `X-API-Key: <INTERNAL_API_KEY>`

**Request body**
```json
{
  "title": "Weekly Sync",
  "transcript_text": "Alice: Let's ship v2 by Friday. Bob: I'll handle the changelog...",
  "external_meeting_id": "optional-external-id-for-dedup"
}
```

**Response 200**
```json
{
  "id": "b1e...",
  "source": "manual",
  "title": "Weekly Sync",
  "status": "received",
  "executive_summary": null,
  "key_decisions": null,
  "ai_confidence": null,
  "notion_page_url": null,
  "created_at": "2026-08-08T10:00:00",
  "processed_at": null,
  "action_items": []
}
```

**Errors**
- `401` — missing/invalid `X-API-Key`
- `422` — `transcript_text` too short (min 20 chars) or malformed body

**Idempotency**: submitting the same `transcript_text` + `external_meeting_id` twice returns the existing meeting rather than creating a duplicate.

---

## GET /meetings/{id}

Fetch a meeting and its action items.

**Response 200**: same shape as above, with `action_items` populated once processing completes.

**Errors**: `404` if not found.

---

## GET /meetings

List recent meetings, most recent first.

**Query params**: `limit` (default 50)

---

## POST /webhooks/zoom

Zoom `recording.completed` event receiver. Also handles the `endpoint.url_validation` handshake Zoom requires when you first configure the webhook.

**Auth**: HMAC signature via `x-zm-signature` / `x-zm-request-timestamp` headers, verified against `ZOOM_WEBHOOK_SECRET_TOKEN`.

**Behavior**: ignores events without a `TRANSCRIPT` recording file; ignores duplicate deliveries (by content hash); otherwise creates a `Meeting` and processes it in the background.

---

## POST /webhooks/slack/interactions

Receives Slack interactive-component payloads (Approve/Reject button clicks).

**Auth**: HMAC signature via `x-slack-signature` / `x-slack-request-timestamp`, verified against `SLACK_SIGNING_SECRET`. Requests older than 5 minutes are rejected (replay protection).

---

## POST /approvals/{meeting_id}/approve

Approve pending action items for task creation (alternative to Slack button).

**Auth**: `X-API-Key`

**Request body**
```json
{ "decided_by": "manager1" }
```

**Errors**: `404` if meeting not found; `409` if meeting is not currently `pending_approval`.

---

## POST /approvals/{meeting_id}/reject

Same shape as approve, but marks the meeting `completed` without creating any external tasks.

---

## GET /health

Liveness check. Returns `{"status": "ok"}`.
