# Database Schema

PostgreSQL, accessed via SQLAlchemy 2.0 ORM (`src/models.py`). Schema bootstrap via `scripts/init_db.py` (`Base.metadata.create_all()`) — see README Limitations regarding Alembic.

## Tables

### meetings
| Column | Type | Notes |
|---|---|---|
| id | string (uuid) | PK |
| source | string | `"zoom"` \| `"manual"` |
| external_meeting_id | string, nullable, indexed | Zoom UUID or caller-supplied id |
| content_hash | string, unique, indexed | `sha256(external_meeting_id + transcript_text)` — idempotency key |
| title | string, nullable | |
| transcript_text | text | |
| transcript_source | string | `"zoom_transcript"` \| `"whisper"` \| `"manual"` |
| status | enum | `received, transcribing, processing, needs_review, pending_approval, completed, failed` |
| executive_summary | text, nullable | Populated after successful AI extraction |
| key_decisions | JSON, nullable | List of strings |
| ai_confidence | float, nullable | |
| notion_page_url | string, nullable | |
| created_at / processed_at | datetime | |

### action_items
| Column | Type | Notes |
|---|---|---|
| id | string (uuid) | PK |
| meeting_id | string | FK → meetings.id |
| item_hash | string | `sha256(description+owner)`, unique per meeting — dedup key |
| description | text | |
| owner | string, nullable | Only set if explicitly named in transcript |
| due_date | string, nullable | |
| priority | string | `low` \| `medium` \| `high` |
| external_task_system | enum | `jira` \| `asana` \| `none` |
| external_task_id / external_task_url | string, nullable | Set once task creation succeeds |

### approval_requests
| Column | Type | Notes |
|---|---|---|
| id | string (uuid) | PK |
| meeting_id | string | FK → meetings.id |
| status | enum | `pending, approved, rejected, expired` |
| slack_message_ts / slack_channel | string, nullable | For correlating the Slack interaction |
| requested_at / resolved_at | datetime | |
| resolved_by | string, nullable | Slack username or `decided_by` from the API |

### processing_logs
| Column | Type | Notes |
|---|---|---|
| id | string (uuid) | PK |
| meeting_id | string | FK → meetings.id |
| step | string | e.g. `ai_extraction`, `notion_push`, `slack_approval_request`, `task_creation`, `slack_completion` |
| status | string | `success` \| `failed` \| `flagged` \| `rejected` |
| detail | text, nullable | Truncated to 2000 chars |
| created_at | datetime | |

## Key relationships
- One `Meeting` → many `ActionItem`, many `ApprovalRequest` (typically one, but modeled as many for auditability), many `ProcessingLog`.

## Important queries
```sql
-- Meetings currently awaiting human approval
SELECT * FROM meetings WHERE status = 'pending_approval';

-- Full audit trail for a meeting
SELECT * FROM processing_logs WHERE meeting_id = :id ORDER BY created_at;

-- Action items never turned into tasks after approval (potential integration failures)
SELECT ai.* FROM action_items ai
JOIN approval_requests ar ON ar.meeting_id = ai.meeting_id
WHERE ar.status = 'approved' AND ai.external_task_id IS NULL;
```
