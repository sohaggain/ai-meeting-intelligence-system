"""FastAPI application entrypoint."""
import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from src.core.logging_config import configure_logging
from src.routers import approvals, meetings, webhooks

configure_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="AI Meeting Intelligence System",
    description="Zoom -> Transcript -> Claude -> Notion/Jira/Asana -> Slack, with human-in-the-loop approval.",
    version="1.0.0",
)

app.include_router(meetings.router)
app.include_router(webhooks.router)
app.include_router(approvals.router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc):
    logger.exception("Unhandled exception on %s: %s", request.url.path, exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
