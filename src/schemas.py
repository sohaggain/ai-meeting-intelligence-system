"""
Pydantic schemas.

`MeetingAnalysis` is the CRITICAL trust boundary of the system: it is the
only shape Claude's output is allowed to take. The AI processor requests
this exact JSON schema from Claude and re-validates the response through
this model before anything downstream is allowed to touch it. If validation
fails, the pipeline fails closed (status -> needs_review) rather than
guessing or passing through malformed data.
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

# ---------- AI structured output (untrusted until validated) ----------

class ActionItemExtract(BaseModel):
    description: str = Field(..., min_length=3, max_length=1000)
    owner: str | None = Field(default=None, max_length=256)
    due_date: str | None = Field(default=None, max_length=32)
    priority: Literal["low", "medium", "high"] = "medium"

    @field_validator("description")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class MeetingAnalysis(BaseModel):
    title: str = Field(..., min_length=1, max_length=512)
    executive_summary: str = Field(..., min_length=1, max_length=4000)
    key_decisions: list[str] = Field(default_factory=list, max_length=50)
    action_items: list[ActionItemExtract] = Field(default_factory=list, max_length=100)
    confidence: float = Field(..., ge=0.0, le=1.0)
    flagged_for_review: bool = False


# ---------- API request/response schemas ----------

class ManualMeetingUpload(BaseModel):
    title: str | None = None
    transcript_text: str = Field(..., min_length=20)
    external_meeting_id: str | None = None


class ActionItemOut(BaseModel):
    id: str
    description: str
    owner: str | None
    due_date: str | None
    priority: str
    external_task_system: str
    external_task_id: str | None
    external_task_url: str | None

    model_config = {"from_attributes": True}


class MeetingOut(BaseModel):
    id: str
    source: str
    title: str | None
    status: str
    executive_summary: str | None
    key_decisions: list | None = None
    ai_confidence: float | None
    notion_page_url: str | None
    created_at: datetime
    processed_at: datetime | None
    action_items: list[ActionItemOut] = []

    model_config = {"from_attributes": True}


class ApprovalDecision(BaseModel):
    decided_by: str = Field(..., description="Identifier of the human approving/rejecting")


class ZoomWebhookEvent(BaseModel):
    event: str
    payload: dict
