"""
Centralized application configuration.

All configuration is sourced from environment variables (see .env.example).
No secrets are hardcoded. Settings are validated at startup via Pydantic —
the app will fail fast with a clear error if required config is missing,
rather than failing silently later mid-pipeline.
"""
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    app_env: Literal["development", "staging", "production"] = "development"
    log_level: str = "INFO"
    api_base_url: str = "http://localhost:8000"

    # --- Database ---
    database_url: str = Field(..., description="PostgreSQL connection string")

    # --- AI (Anthropic Claude) ---
    anthropic_api_key: str = Field(..., description="Claude API key used for summarization/extraction")
    claude_model: str = "claude-sonnet-4-6"
    ai_max_retries: int = 2
    ai_request_timeout_seconds: int = 60

    # --- Transcription fallback (used only when Zoom does not provide a transcript) ---
    transcription_provider: Literal["none", "openai_whisper"] = "none"
    openai_api_key: str | None = None

    # --- Zoom ---
    zoom_webhook_secret_token: str | None = Field(
        default=None, description="Used to verify Zoom webhook signatures"
    )
    zoom_account_id: str | None = None
    zoom_client_id: str | None = None
    zoom_client_secret: str | None = None

    # --- Notion ---
    notion_api_key: str | None = None
    notion_database_id: str | None = None

    # --- Task system (pluggable: jira | asana | none) ---
    task_system: Literal["jira", "asana", "none"] = "none"
    jira_base_url: str | None = None
    jira_email: str | None = None
    jira_api_token: str | None = None
    jira_project_key: str | None = None
    asana_access_token: str | None = None
    asana_project_gid: str | None = None
    asana_workspace_gid: str | None = None

    # --- Slack ---
    slack_bot_token: str | None = None
    slack_signing_secret: str | None = None
    slack_notification_channel: str = "#meeting-intelligence"

    # --- Human-in-the-loop ---
    # Action items are never pushed to Jira/Asana without approval by default.
    # This is a deliberate safety boundary: Claude's output is untrusted and
    # task creation in external systems is a consequential, hard-to-reverse action.
    require_approval_for_task_creation: bool = True
    approval_timeout_hours: int = 48

    # --- Security ---
    internal_api_key: str | None = Field(
        default=None, description="Optional API key required on manual-upload / approval endpoints"
    )

    @field_validator("database_url")
    @classmethod
    def _validate_db_url(cls, v: str) -> str:
        if not v:
            raise ValueError("DATABASE_URL is required")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
