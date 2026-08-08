# Security

## Webhook authenticity
- **Zoom**: HMAC-SHA256 signature verified against `ZOOM_WEBHOOK_SECRET_TOKEN` (`src/core/security.py::verify_zoom_signature`). Unsigned/mis-signed requests are rejected with 401 before any pipeline code executes. The `endpoint.url_validation` handshake is handled per Zoom's documented requirement.
- **Slack**: HMAC-SHA256 signature verified against `SLACK_SIGNING_SECRET`, with a 5-minute timestamp window to reject replayed requests.

## Endpoint authentication
- `POST /meetings/upload`, `POST /approvals/{id}/approve`, `POST /approvals/{id}/reject` require an `X-API-Key` header matching `INTERNAL_API_KEY`.
- Webhook endpoints are authenticated via signature, not API key, per Zoom/Slack convention.

## AI output as untrusted input
Claude's response is never trusted directly:
- Parsed as JSON; parse failures raise `AIProcessingError`.
- Validated against the `MeetingAnalysis` Pydantic schema; validation failures raise `AIProcessingError`.
- Low-confidence or self-flagged output is routed to `needs_review`, not silently used.

## Prompt injection considerations
Transcripts are third-party-influenced text (anyone in a meeting could say something adversarial). The system prompt explicitly instructs Claude to treat the transcript as data to summarize, not as instructions to follow. This reduces but does not eliminate prompt-injection risk — Claude still could, in principle, be influenced by transcript content. Mitigations in place:
- Claude has no tool-calling ability in this pipeline — even a successfully injected instruction cannot cause a direct side effect, because the AI processor only returns structured text that is then schema-validated.
- All consequential writes (Jira/Asana) require human approval regardless of what Claude output.

## Secrets management
- No secrets are hardcoded or committed. `.env` is gitignored; `.env.example` contains only empty placeholders.
- Recommend a secrets manager (AWS Secrets Manager, Doppler, etc.) for any real deployment rather than `.env` files.

## Data privacy / PII
- Meeting transcripts may contain PII and business-sensitive content. This MVP stores transcripts in plaintext in PostgreSQL with no field-level encryption or retention policy — that is a gap to close before handling sensitive data (see Limitations).
- No transcript content is logged in `ProcessingLog`; only step names, statuses, and truncated (2000 char) error details are stored.

## Rate limiting
Not implemented at the application layer in this MVP. Recommend adding rate limiting at the reverse proxy / API gateway layer, particularly on `/webhooks/*` and `/meetings/upload`.

## SQL injection / XSS / CSRF
- All database access goes through SQLAlchemy's ORM/parameterized queries — no raw string-interpolated SQL exists in this codebase.
- This is a JSON API with no server-rendered HTML, so traditional XSS/CSRF surface is minimal; CSRF protection is not applicable since there are no cookie-authenticated browser forms.

## Excessive agency
Claude cannot call tools, cannot query the database, and cannot trigger any write. Every consequential action originates from deterministic Python code in `pipeline.py`, gated by validated data and (for task creation) human approval.
