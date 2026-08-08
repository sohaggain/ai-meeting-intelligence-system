"""
ORM models.

Design notes:
- Meeting.content_hash has a unique constraint used for idempotency: the
  same Zoom recording (or the same manually-uploaded transcript) processed
  twice must not create duplicate downstream side effects.
- ProcessingLog gives a per-step audit trail (observability) so failures in
  one integration (e.g. Notion) are visible without hiding failures in
  others (e.g. Slack) — steps are logged and fail independently.
- ApprovalRequest implements the human-in-the-loop gate before any task is
  created in an external PM tool (Jira/Asana).
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class MeetingStatus(str, enum.Enum):
    RECEIVED = "received"
    TRANSCRIBING = "transcribing"
    PROCESSING = "processing"
    NEEDS_REVIEW = "needs_review"          # AI extraction failed / low confidence -> fail closed
    PENDING_APPROVAL = "pending_approval"  # AI succeeded, awaiting human approval for task creation
    COMPLETED = "completed"
    FAILED = "failed"


class ApprovalStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class TaskSystem(str, enum.Enum):
    JIRA = "jira"
    ASANA = "asana"
    NONE = "none"


class Meeting(Base):
    __tablename__ = "meetings"
    __table_args__ = (UniqueConstraint("content_hash", name="uq_meetings_content_hash"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    source: Mapped[str] = mapped_column(String(32))  # "zoom" | "manual"
    external_meeting_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)  # idempotency key
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    transcript_text: Mapped[str] = mapped_column(Text)
    transcript_source: Mapped[str] = mapped_column(String(32))  # "zoom_transcript" | "whisper" | "manual"
    status: Mapped[MeetingStatus] = mapped_column(Enum(MeetingStatus), default=MeetingStatus.RECEIVED)
    executive_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_decisions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    ai_confidence: Mapped[float | None] = mapped_column(nullable=True)
    notion_page_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    action_items: Mapped[list["ActionItem"]] = relationship(back_populates="meeting", cascade="all, delete-orphan")
    logs: Mapped[list["ProcessingLog"]] = relationship(back_populates="meeting", cascade="all, delete-orphan")
    approval_requests: Mapped[list["ApprovalRequest"]] = relationship(
        back_populates="meeting", cascade="all, delete-orphan"
    )


class ActionItem(Base):
    __tablename__ = "action_items"
    __table_args__ = (UniqueConstraint("meeting_id", "item_hash", name="uq_action_item_dedup"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(String(36), ForeignKey("meetings.id"))
    item_hash: Mapped[str] = mapped_column(String(64))  # dedup key: hash(description+owner)
    description: Mapped[str] = mapped_column(Text)
    owner: Mapped[str | None] = mapped_column(String(256), nullable=True)
    due_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    priority: Mapped[str] = mapped_column(String(16), default="medium")
    external_task_system: Mapped[TaskSystem] = mapped_column(Enum(TaskSystem), default=TaskSystem.NONE)
    external_task_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    external_task_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    meeting: Mapped["Meeting"] = relationship(back_populates="action_items")


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(String(36), ForeignKey("meetings.id"))
    status: Mapped[ApprovalStatus] = mapped_column(Enum(ApprovalStatus), default=ApprovalStatus.PENDING)
    slack_message_ts: Mapped[str | None] = mapped_column(String(64), nullable=True)
    slack_channel: Mapped[str | None] = mapped_column(String(128), nullable=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(256), nullable=True)

    meeting: Mapped["Meeting"] = relationship(back_populates="approval_requests")


class ProcessingLog(Base):
    __tablename__ = "processing_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    meeting_id: Mapped[str] = mapped_column(String(36), ForeignKey("meetings.id"))
    step: Mapped[str] = mapped_column(String(64))     # e.g. "ai_extraction", "notion_push", "slack_notify"
    status: Mapped[str] = mapped_column(String(16))   # "success" | "failed" | "skipped"
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    meeting: Mapped["Meeting"] = relationship(back_populates="logs")
