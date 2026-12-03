"""
Server-authoritative automatic submission worker for expired assessment attempts.
Finalizes IN_PROGRESS attempts whose server-side deadline_at <= now_utc,
locks answers, records TIME_EXPIRED, and generates unique submission receipts.
"""

import json
import time
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from ..core.logging_config import setup_logging
from ..database.session import SessionLocal
from ..models.orm import (
    AssessmentAttempt,
    AssessmentQuestion,
    AssessmentSubmission,
    AuditLog,
    StudentAnswer,
)

logger = setup_logging()


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _count_answered(answers: List[StudentAnswer]) -> int:
    count = 0
    for ans in answers:
        has_text = bool(ans.answer_text and ans.answer_text.strip())
        has_opts = False
        if ans.selected_options_json:
            try:
                opts = json.loads(ans.selected_options_json)
                has_opts = isinstance(opts, list) and len(opts) > 0
            except Exception:
                has_opts = False
        if has_text or has_opts:
            count += 1
    return count


def finalize_attempt(
    db: Session,
    attempt: AssessmentAttempt,
    method: str = "MANUAL",
    reason: str = "STUDENT_SUBMITTED",
    now_utc: Optional[datetime] = None,
) -> AssessmentSubmission:
    """
    Idempotently finalizes an attempt inside a transaction.
    If already submitted, returns the existing AssessmentSubmission without duplicating.
    """
    existing = (
        db.query(AssessmentSubmission)
        .filter(AssessmentSubmission.attempt_id == attempt.id)
        .first()
    )
    if existing is not None:
        return existing

    submitted_at = _ensure_utc(now_utc or datetime.now(timezone.utc))
    started_at = _ensure_utc(attempt.started_at)
    duration_used = max(0, int((submitted_at - started_at).total_seconds()))

    total_q = db.query(AssessmentQuestion).filter(AssessmentQuestion.assessment_id == attempt.assessment_id).count()
    answers = db.query(StudentAnswer).filter(StudentAnswer.attempt_id == attempt.id).all()
    answered_q = _count_answered(answers)
    unanswered_q = max(0, total_q - answered_q)

    final_status = "AUTO_SUBMITTED" if method == "AUTO_SUBMITTED" else "SUBMITTED"
    attempt.status = final_status
    attempt.submitted_at = submitted_at

    submission = AssessmentSubmission(
        receipt_code=f"RCPT-{attempt.assessment_id}-{attempt.id}-{uuid.uuid4().hex[:8].upper()}",
        attempt_id=attempt.id,
        assessment_id=attempt.assessment_id,
        student_id=attempt.student_id,
        started_at=started_at,
        submitted_at=submitted_at,
        duration_used_seconds=duration_used,
        total_questions=total_q,
        answered_questions=answered_q,
        unanswered_questions=unanswered_q,
        submission_method=method,
        submission_reason=reason,
        submission_status=final_status,
    )
    db.add(submission)
    db.add(
        AuditLog(
            user_id=attempt.student.user_id if attempt.student else None,
            event_type=f"assessment.{final_status.lower()}",
            status="success",
            details=f"attempt_id={attempt.id}, assessment_id={attempt.assessment_id}, reason={reason}",
        )
    )
    db.commit()
    db.refresh(submission)
    return submission


def finalize_expired_attempts(db: Session, now_utc: Optional[datetime] = None) -> int:
    """
    Scans all IN_PROGRESS attempts whose deadline_at <= now_utc and finalizes them as AUTO_SUBMITTED.
    Accepts an explicit `now_utc` clock for deterministic testing.
    """
    current = _ensure_utc(now_utc or datetime.now(timezone.utc))
    in_progress = (
        db.query(AssessmentAttempt)
        .filter(AssessmentAttempt.status == "IN_PROGRESS")
        .all()
    )
    finalized_count = 0
    for att in in_progress:
        if _ensure_utc(att.deadline_at) <= current:
            finalize_attempt(
                db=db,
                attempt=att,
                method="AUTO_SUBMITTED",
                reason="TIME_EXPIRED",
                now_utc=current,
            )
            finalized_count += 1
    return finalized_count


if __name__ == "__main__":
    logger.info("Starting automatic submission background worker...")
    while True:
        with SessionLocal() as session:
            count = finalize_expired_attempts(session)
            if count:
                logger.info(f"Auto-submitted {count} expired attempt(s).")
        time.sleep(15)
