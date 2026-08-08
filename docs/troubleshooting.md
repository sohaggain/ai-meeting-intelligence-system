# Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Zoom webhook returns 401 | Wrong/missing `ZOOM_WEBHOOK_SECRET_TOKEN`, or `endpoint.url_validation` not completed | Verify the token matches Zoom App config; re-trigger the validation handshake |
| Meeting stuck in `needs_review` | AI extraction failed or was low-confidence — this is intentional fail-safe behavior | Check `ProcessingLog` for the `ai_extraction` entry's detail message |
| Notion page missing but meeting reached `pending_approval` | Notion push failed independently (expected non-blocking behavior) | Check `ProcessingLog` `notion_push` entry; verify `NOTION_API_KEY`/`NOTION_DATABASE_ID` and that the integration is shared with the database |
| Slack buttons don't respond | Wrong `SLACK_SIGNING_SECRET`, or Interactivity Request URL not publicly reachable | Verify secret; use a tunnel (ngrok) for local dev; check Slack app's Interactivity settings |
| `401` on `/meetings/upload` or `/approvals/*` | Missing/incorrect `X-API-Key` header | Set header to match `INTERNAL_API_KEY` |
| `409` on approve/reject | Meeting is not currently `pending_approval` (already completed, still processing, or needs_review) | Check `GET /meetings/{id}` for current status first |
| Duplicate meetings not being deduped | Different `external_meeting_id` or transcript text between attempts | `content_hash` is `sha256(external_meeting_id + transcript_text)` — any difference in either produces a new hash by design |
| Tests fail locally with a Postgres connection error | `DATABASE_URL` in `.env` points at a real Postgres that isn't running | Tests use SQLite in-memory by default via `tests/conftest.py`; unset/ignore `DATABASE_URL` when just running `pytest`, or run `docker compose up db` if you intend to hit real Postgres |
| Jira/Asana task creation fails silently | `TASK_SYSTEM` not set, or credentials incomplete | Check `ProcessingLog` `task_creation` entries; adapters raise `RuntimeError` on missing config, which is caught and logged rather than crashing the pipeline |
