"""Meeting endpoints: manual upload, retrieval."""
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from src.core.idempotency import content_hash
from src.core.security import require_internal_api_key
from src.database import get_db
from src.models import Meeting, MeetingStatus
from src.schemas import ManualMeetingUpload, MeetingOut
from src.services.pipeline import process_meeting

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/meetings", tags=["meetings"])


@router.post("/upload", response_model=MeetingOut, dependencies=[Depends(require_internal_api_key)])
def upload_meeting(payload: ManualMeetingUpload, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    chash = content_hash(payload.external_meeting_id, payload.transcript_text)
    existing = db.query(Meeting).filter_by(content_hash=chash).first()
    if existing:
        # Idempotent: return the existing record instead of reprocessing
        return existing

    meeting = Meeting(
        source="manual",
        external_meeting_id=payload.external_meeting_id,
        content_hash=chash,
        title=payload.title,
        transcript_text=payload.transcript_text,
        transcript_source="manual",
        status=MeetingStatus.RECEIVED,
    )
    db.add(meeting)
    db.commit()
    db.refresh(meeting)

    background_tasks.add_task(_process_in_background, meeting.id)
    return meeting


def _process_in_background(meeting_id: str) -> None:
    from src.database import SessionLocal
    db = SessionLocal()
    try:
        meeting = db.get(Meeting, meeting_id)
        if meeting:
            process_meeting(db, meeting)
    finally:
        db.close()


@router.get("/{meeting_id}", response_model=MeetingOut)
def get_meeting(meeting_id: str, db: Session = Depends(get_db)):
    meeting = db.get(Meeting, meeting_id)
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    return meeting


@router.get("", response_model=list[MeetingOut])
def list_meetings(db: Session = Depends(get_db), limit: int = 50):
    return db.query(Meeting).order_by(Meeting.created_at.desc()).limit(limit).all()
