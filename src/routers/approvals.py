"""Programmatic approval endpoints (alternative to Slack button interaction)."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from src.core.security import require_internal_api_key
from src.database import get_db
from src.models import Meeting, MeetingStatus
from src.schemas import ApprovalDecision, MeetingOut
from src.services.pipeline import apply_approval

router = APIRouter(prefix="/approvals", tags=["approvals"], dependencies=[Depends(require_internal_api_key)])


@router.post("/{meeting_id}/approve", response_model=MeetingOut)
def approve(meeting_id: str, decision: ApprovalDecision, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    meeting = db.get(Meeting, meeting_id)
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if meeting.status != MeetingStatus.PENDING_APPROVAL:
        raise HTTPException(status_code=409, detail=f"Meeting is not pending approval (status={meeting.status})")
    return apply_approval(db, meeting, approved=True, decided_by=decision.decided_by)


@router.post("/{meeting_id}/reject", response_model=MeetingOut)
def reject(meeting_id: str, decision: ApprovalDecision, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    meeting = db.get(Meeting, meeting_id)
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if meeting.status != MeetingStatus.PENDING_APPROVAL:
        raise HTTPException(status_code=409, detail=f"Meeting is not pending approval (status={meeting.status})")
    return apply_approval(db, meeting, approved=False, decided_by=decision.decided_by)
