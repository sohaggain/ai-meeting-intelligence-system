"""
Webhook signature verification for Zoom and Slack.

Both webhook sources are treated as untrusted input. Requests that fail
signature verification are rejected (401) before any pipeline logic runs.
"""
import hashlib
import hmac
import time

from fastapi import Header, HTTPException, Request

from src.config import get_settings

settings = get_settings()


async def verify_zoom_signature(request: Request) -> bytes:
    """Verify Zoom webhook HMAC-SHA256 signature. Returns the raw body if valid."""
    body = await request.body()
    if not settings.zoom_webhook_secret_token:
        raise HTTPException(status_code=500, detail="Zoom webhook secret not configured")

    timestamp = request.headers.get("x-zm-request-timestamp", "")
    signature = request.headers.get("x-zm-signature", "")
    message = f"v0:{timestamp}:{body.decode('utf-8')}"
    computed = "v0=" + hmac.new(
        settings.zoom_webhook_secret_token.encode(), message.encode(), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(computed, signature):
        raise HTTPException(status_code=401, detail="Invalid Zoom webhook signature")
    return body


async def verify_slack_signature(request: Request) -> bytes:
    """Verify Slack request signature (HMAC-SHA256, replay-protected by timestamp)."""
    body = await request.body()
    if not settings.slack_signing_secret:
        raise HTTPException(status_code=500, detail="Slack signing secret not configured")

    timestamp = request.headers.get("x-slack-request-timestamp", "0")
    if abs(time.time() - int(timestamp)) > 60 * 5:
        raise HTTPException(status_code=401, detail="Slack request timestamp too old (possible replay)")

    signature = request.headers.get("x-slack-signature", "")
    basestring = f"v0:{timestamp}:{body.decode('utf-8')}"
    computed = "v0=" + hmac.new(
        settings.slack_signing_secret.encode(), basestring.encode(), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(computed, signature):
        raise HTTPException(status_code=401, detail="Invalid Slack signature")
    return body


def require_internal_api_key(x_api_key: str = Header(default=None)) -> None:
    """Simple API-key gate for manual/internal endpoints (upload, approvals)."""
    if settings.internal_api_key and x_api_key != settings.internal_api_key:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")
