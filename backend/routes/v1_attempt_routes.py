"""
Phase 2 Assessment Lifecycle, Server-Authoritative Timed Attempts,
Idempotent Autosave, Manual/Auto Submission, Receipts, and Faculty Submissions Export.
"""

import csv
import io
import json
import random
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session, joinedload

from ..database.session import get_db
from ..middleware.auth_deps import get_current_user, require_roles
from ..models.orm import (
    Assessment,
    AssessmentAccommodation,
    AssessmentAttempt,
    AssessmentQuestion,
    AssessmentSubmission,
    Course,
    Enrollment,
    Question,
    QuestionVersion,
    StudentAnswer,
    StudentProfile,
    User,
)
from ..schemas.phase2 import (
    AnswerSaveRequest,
    AttemptStateResponse,
    Phase2AssessmentCreateRequest,
    Phase2AssessmentUpdateRequest,
    QuestionOptionStudentView,
    StudentQuestionView,
    SubmissionReceiptResponse,
)
from ..services.auto_submit_worker import finalize_attempt

router = APIRouter(prefix="/api/v1", tags=["Phase 2 Lifecycle, Attempts & Submissions"])


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _compute_effective_status(a: Assessment, now_utc: datetime) -> str:
    pub = (a.publication_status or "draft").lower()
    if pub in ("draft", "closed", "archived"):
        return pub
    if a.start_time and now_utc < _utc(a.start_time):
        return "scheduled"
    if a.end_time and now_utc > _utc(a.end_time):
        return "closed"
    return "active"


def _verify_faculty_owns_course(course: Course, user: User) -> None:
    if user.role.name.lower() == "admin":
        return
    if user.role.name.lower() == "faculty" and user.faculty_profile and course.faculty_id == user.faculty_profile.id:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this course.")


def _attach_questions(db: Session, assessment: Assessment, q_inputs) -> float:
    total_marks = 0.0
    for idx, qi in enumerate(q_inputs):
        q = db.query(Question).filter(Question.id == qi.question_id, Question.course_id == assessment.course_id).first()
        if not q:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Question {qi.question_id} not found in course {assessment.course_id}.",
            )
        qv = (
            db.query(QuestionVersion)
            .filter(QuestionVersion.question_id == q.id, QuestionVersion.version == q.version)
            .first()
        )
        if not qv:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Question version snapshot missing.")
        marks = float(qi.marks if qi.marks is not None else q.max_marks)
        total_marks += marks
        db.add(
            AssessmentQuestion(
                assessment_id=assessment.id,
                question_id=q.id,
                question_version_id=qv.id,
                marks=marks,
                display_order=qi.display_order or idx,
            )
        )
    return round(total_marks, 2)


# --- Phase 2 Assessment CRUD & Lifecycle ---

@router.post("/assessments/phase2", status_code=status.HTTP_201_CREATED)
def create_phase2_assessment(
    payload: Phase2AssessmentCreateRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == payload.course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    _verify_faculty_owns_course(course, current_user)

    now = datetime.now(timezone.utc)
    due = payload.end_time or payload.due_date or (now + timedelta(days=7))

    assessment = Assessment(
        course_id=course.id,
        created_by_user_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description,
        instructions=payload.instructions,
        assessment_type=payload.assessment_type,
        max_score=payload.max_score or 0.0,
        total_marks=payload.max_score or 0.0,
        passing_marks=payload.passing_marks,
        duration_minutes=payload.duration_minutes,
        due_date=due,
        start_time=payload.start_time,
        end_time=payload.end_time,
        max_attempts=payload.max_attempts,
        randomize_questions=payload.randomize_questions,
        randomize_options=payload.randomize_options,
        submission_rules=payload.submission_rules,
        publication_status="draft",
        status="draft",
    )
    db.add(assessment)
    db.flush()

    if payload.questions:
        total = _attach_questions(db, assessment, payload.questions)
        assessment.total_marks = total
        assessment.max_score = total

    if assessment.passing_marks > assessment.total_marks and assessment.total_marks > 0:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="passing_marks cannot exceed total_marks.",
        )

    db.commit()
    db.refresh(assessment)
    return {
        "id": assessment.id,
        "course_id": assessment.course_id,
        "title": assessment.title,
        "total_marks": assessment.total_marks,
        "passing_marks": assessment.passing_marks,
        "duration_minutes": assessment.duration_minutes,
        "start_time": assessment.start_time,
        "end_time": assessment.end_time,
        "max_attempts": assessment.max_attempts,
        "publication_status": assessment.publication_status,
        "question_count": len(payload.questions),
    }


@router.get("/assessments/{assessment_id}")
def get_assessment_detail(
    assessment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    a = (
        db.query(Assessment)
        .options(
            joinedload(Assessment.course),
            joinedload(Assessment.assessment_questions).joinedload(AssessmentQuestion.question_version),
        )
        .filter(Assessment.id == assessment_id)
        .first()
    )
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")

    role = current_user.role.name.lower()
    now = datetime.now(timezone.utc)
    eff_status = _compute_effective_status(a, now)

    if role == "student":
        enrolled = (
            current_user.student_profile is not None
            and db.query(Enrollment)
            .filter(Enrollment.student_id == current_user.student_profile.id, Enrollment.course_id == a.course_id)
            .first()
            is not None
        )
        if not enrolled or a.publication_status == "draft":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assessment not accessible.")
        # Student-safe summary (never returns questions/answers before starting an attempt)
        return {
            "id": a.id,
            "course_id": a.course_id,
            "course_code": a.course.code,
            "course_title": a.course.title,
            "title": a.title,
            "description": a.description,
            "instructions": a.instructions,
            "total_marks": a.total_marks,
            "duration_minutes": a.duration_minutes,
            "start_time": a.start_time,
            "end_time": a.end_time,
            "max_attempts": a.max_attempts,
            "publication_status": eff_status,
            "question_count": len(a.assessment_questions),
        }

    _verify_faculty_owns_course(a.course, current_user)
    return {
        "id": a.id,
        "course_id": a.course_id,
        "course_code": a.course.code,
        "title": a.title,
        "description": a.description,
        "instructions": a.instructions,
        "total_marks": a.total_marks,
        "passing_marks": a.passing_marks,
        "duration_minutes": a.duration_minutes,
        "start_time": a.start_time,
        "end_time": a.end_time,
        "max_attempts": a.max_attempts,
        "randomize_questions": a.randomize_questions,
        "randomize_options": a.randomize_options,
        "publication_status": eff_status,
        "questions": [
            {
                "assessment_question_id": aq.id,
                "question_id": aq.question_id,
                "marks": aq.marks,
                "display_order": aq.display_order,
                "snapshot": json.loads(aq.question_version.snapshot_json),
            }
            for aq in sorted(a.assessment_questions, key=lambda x: x.display_order)
        ],
    }


@router.patch("/assessments/{assessment_id}")
def update_assessment(
    assessment_id: int,
    payload: Phase2AssessmentUpdateRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    _verify_faculty_owns_course(a.course, current_user)

    if a.publication_status not in ("draft",):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Published, active, closed, or archived assessments cannot be modified.",
        )

    if payload.title is not None:
        a.title = payload.title.strip()
    if payload.description is not None:
        a.description = payload.description
    if payload.instructions is not None:
        a.instructions = payload.instructions
    if payload.duration_minutes is not None:
        a.duration_minutes = payload.duration_minutes
    if payload.start_time is not None:
        a.start_time = payload.start_time
    if payload.end_time is not None:
        a.end_time = payload.end_time
    if payload.max_attempts is not None:
        a.max_attempts = payload.max_attempts
    if payload.randomize_questions is not None:
        a.randomize_questions = payload.randomize_questions
    if payload.randomize_options is not None:
        a.randomize_options = payload.randomize_options
    if payload.questions is not None:
        db.query(AssessmentQuestion).filter(AssessmentQuestion.assessment_id == a.id).delete()
        total = _attach_questions(db, a, payload.questions)
        a.total_marks = total
        a.max_score = total
    if payload.passing_marks is not None:
        if payload.passing_marks > a.total_marks and a.total_marks > 0:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="passing_marks exceeds total_marks.")
        a.passing_marks = payload.passing_marks

    if a.start_time and a.end_time and _utc(a.end_time) <= _utc(a.start_time):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="end_time must be after start_time.")

    db.commit()
    db.refresh(a)
    return {"id": a.id, "title": a.title, "total_marks": a.total_marks, "publication_status": a.publication_status}


@router.post("/assessments/{assessment_id}/publish")
def publish_assessment(
    assessment_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    a = (
        db.query(Assessment)
        .options(joinedload(Assessment.course), joinedload(Assessment.assessment_questions))
        .filter(Assessment.id == assessment_id)
        .first()
    )
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    _verify_faculty_owns_course(a.course, current_user)
    if not a.assessment_questions:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Cannot publish an assessment with zero questions.")

    now = datetime.now(timezone.utc)
    if a.start_time and now < _utc(a.start_time):
        a.publication_status = "scheduled"
        a.status = "upcoming"
    else:
        a.publication_status = "active"
        a.status = "active"
    db.commit()
    return {"id": a.id, "publication_status": a.publication_status}


@router.post("/assessments/{assessment_id}/close")
def close_assessment(
    assessment_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    _verify_faculty_owns_course(a.course, current_user)
    a.publication_status = "closed"
    a.status = "completed"
    db.commit()
    return {"id": a.id, "publication_status": a.publication_status}


# --- Student Timed Attempts, Server Timer, Autosave & Submission ---

@router.post("/assessments/{assessment_id}/start", response_model=AttemptStateResponse)
def start_assessment_attempt(
    assessment_id: int,
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    sp = current_user.student_profile
    if not sp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")

    a = (
        db.query(Assessment)
        .options(joinedload(Assessment.assessment_questions))
        .filter(Assessment.id == assessment_id)
        .first()
    )
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")

    enrolled = db.query(Enrollment).filter(Enrollment.student_id == sp.id, Enrollment.course_id == a.course_id).first()
    if not enrolled:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You are not enrolled in this course.")

    now = datetime.now(timezone.utc)
    eff_status = _compute_effective_status(a, now)
    if eff_status == "draft":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assessment is not published.")
    if eff_status == "scheduled" or (a.start_time and now < _utc(a.start_time)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assessment has not started yet.")
    if eff_status in ("closed", "archived") or (a.end_time and now > _utc(a.end_time)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assessment window has closed.")

    # Resume existing IN_PROGRESS attempt if still within deadline
    existing_in_progress = (
        db.query(AssessmentAttempt)
        .filter(
            AssessmentAttempt.assessment_id == a.id,
            AssessmentAttempt.student_id == sp.id,
            AssessmentAttempt.status == "IN_PROGRESS",
        )
        .first()
    )
    if existing_in_progress:
        if _utc(existing_in_progress.deadline_at) <= now:
            finalize_attempt(db, existing_in_progress, method="AUTO_SUBMITTED", reason="TIME_EXPIRED", now_utc=now)
        else:
            rem = max(0, int((_utc(existing_in_progress.deadline_at) - now).total_seconds()))
            ans_cnt = db.query(StudentAnswer).filter(StudentAnswer.attempt_id == existing_in_progress.id).count()
            return AttemptStateResponse(
                attempt_id=existing_in_progress.id,
                assessment_id=a.id,
                assessment_title=a.title,
                attempt_number=existing_in_progress.attempt_number,
                status=existing_in_progress.status,
                started_at=_utc(existing_in_progress.started_at),
                deadline_at=_utc(existing_in_progress.deadline_at),
                server_now=now,
                remaining_seconds=rem,
                total_questions=len(a.assessment_questions),
                answered_questions=ans_cnt,
            )

    prev_attempts = (
        db.query(AssessmentAttempt)
        .filter(AssessmentAttempt.assessment_id == a.id, AssessmentAttempt.student_id == sp.id)
        .count()
    )
    if prev_attempts >= a.max_attempts:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Maximum allowed attempts reached.")

    # Accommodation extra time
    acc = (
        db.query(AssessmentAccommodation)
        .filter(AssessmentAccommodation.assessment_id == a.id, AssessmentAccommodation.student_id == sp.id)
        .first()
    )
    extra_mins = acc.extra_minutes if acc else 0
    duration_deadline = now + timedelta(minutes=a.duration_minutes + extra_mins)
    deadline = min(_utc(a.end_time), duration_deadline) if a.end_time else duration_deadline

    q_ids = [aq.id for aq in sorted(a.assessment_questions, key=lambda x: x.display_order)]
    if a.randomize_questions:
        random.Random(f"{a.id}-{sp.id}-{prev_attempts + 1}").shuffle(q_ids)

    attempt = AssessmentAttempt(
        assessment_id=a.id,
        student_id=sp.id,
        attempt_number=prev_attempts + 1,
        status="IN_PROGRESS",
        started_at=now,
        deadline_at=deadline,
        question_order_json=json.dumps(q_ids),
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return AttemptStateResponse(
        attempt_id=attempt.id,
        assessment_id=a.id,
        assessment_title=a.title,
        attempt_number=attempt.attempt_number,
        status=attempt.status,
        started_at=now,
        deadline_at=deadline,
        server_now=now,
        remaining_seconds=max(0, int((deadline - now).total_seconds())),
        total_questions=len(q_ids),
        answered_questions=0,
    )


def _get_owned_attempt(db: Session, attempt_id: int, user: User) -> AssessmentAttempt:
    att = (
        db.query(AssessmentAttempt)
        .options(joinedload(AssessmentAttempt.assessment), joinedload(AssessmentAttempt.student))
        .filter(AssessmentAttempt.id == attempt_id)
        .first()
    )
    if not att:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Attempt not found.")
    if user.role.name.lower() == "student":
        if not user.student_profile or att.student_id != user.student_profile.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized attempt access.")
    return att


@router.get("/attempts/{attempt_id}", response_model=AttemptStateResponse)
def get_attempt_state(
    attempt_id: int,
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    att = _get_owned_attempt(db, attempt_id, current_user)
    now = datetime.now(timezone.utc)
    if att.status == "IN_PROGRESS" and _utc(att.deadline_at) <= now:
        finalize_attempt(db, att, method="AUTO_SUBMITTED", reason="TIME_EXPIRED", now_utc=now)
        db.refresh(att)

    total_q = db.query(AssessmentQuestion).filter(AssessmentQuestion.assessment_id == att.assessment_id).count()
    ans_cnt = db.query(StudentAnswer).filter(StudentAnswer.attempt_id == att.id).count()
    rem = 0 if att.status != "IN_PROGRESS" else max(0, int((_utc(att.deadline_at) - now).total_seconds()))

    return AttemptStateResponse(
        attempt_id=att.id,
        assessment_id=att.assessment_id,
        assessment_title=att.assessment.title,
        attempt_number=att.attempt_number,
        status=att.status,
        started_at=_utc(att.started_at),
        deadline_at=_utc(att.deadline_at),
        server_now=now,
        remaining_seconds=rem,
        total_questions=total_q,
        answered_questions=ans_cnt,
    )


@router.get("/attempts/{attempt_id}/questions", response_model=List[StudentQuestionView])
def get_attempt_questions(
    attempt_id: int,
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    att = _get_owned_attempt(db, attempt_id, current_user)
    aqs = (
        db.query(AssessmentQuestion)
        .options(joinedload(AssessmentQuestion.question_version))
        .filter(AssessmentQuestion.assessment_id == att.assessment_id)
        .all()
    )
    aq_map = {aq.id: aq for aq in aqs}
    ordered_ids = json.loads(att.question_order_json) if att.question_order_json else [
        aq.id for aq in sorted(aqs, key=lambda x: x.display_order)
    ]

    answers_by_qid = {
        ans.question_id: ans
        for ans in db.query(StudentAnswer).filter(StudentAnswer.attempt_id == att.id).all()
    }

    views: List[StudentQuestionView] = []
    for idx, aq_id in enumerate(ordered_ids):
        aq = aq_map.get(aq_id)
        if not aq:
            continue
        snap = json.loads(aq.question_version.snapshot_json)
        # Strip is_correct, correct_answer, and rubric completely for students!
        opts = [
            QuestionOptionStudentView(
                label=o["label"],
                option_text=o["option_text"],
                display_order=o.get("display_order", 0),
            )
            for o in snap.get("options", [])
        ]
        saved = answers_by_qid.get(aq.question_id)
        views.append(
            StudentQuestionView(
                assessment_question_id=aq.id,
                question_id=aq.question_id,
                version=snap.get("version", 1),
                display_order=idx,
                marks=aq.marks,
                statement=snap["statement"],
                question_type=snap["question_type"],
                options=opts,
                topic=snap.get("topic", "General"),
                difficulty=snap.get("difficulty", "medium"),
                saved_answer_text=saved.answer_text if saved else None,
                saved_selected_options=json.loads(saved.selected_options_json) if (saved and saved.selected_options_json) else [],
                is_marked_for_review=saved.is_marked_for_review if saved else False,
                revision=saved.revision if saved else 0,
            )
        )
    return views


@router.put("/attempts/{attempt_id}/answers/{question_id}")
def autosave_answer(
    attempt_id: int,
    question_id: int,
    payload: AnswerSaveRequest,
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    att = _get_owned_attempt(db, attempt_id, current_user)
    now = datetime.now(timezone.utc)

    if att.status != "IN_PROGRESS":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Attempt is already submitted and locked.")
    if _utc(att.deadline_at) <= now:
        finalize_attempt(db, att, method="AUTO_SUBMITTED", reason="TIME_EXPIRED", now_utc=now)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Attempt deadline has expired and was auto-submitted.")

    aq = (
        db.query(AssessmentQuestion)
        .filter(AssessmentQuestion.assessment_id == att.assessment_id, AssessmentQuestion.question_id == question_id)
        .first()
    )
    if not aq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question does not belong to this assessment.")

    existing = (
        db.query(StudentAnswer)
        .filter(StudentAnswer.attempt_id == att.id, StudentAnswer.question_id == question_id)
        .first()
    )

    if existing:
        # Prevent stale/out-of-order requests from overwriting newer revisions
        if payload.revision < existing.revision:
            return {
                "status": "ignored_stale",
                "attempt_id": att.id,
                "question_id": question_id,
                "revision": existing.revision,
                "updated_at": existing.updated_at,
            }
        existing.answer_text = payload.answer_text
        existing.selected_options_json = json.dumps(payload.selected_options or [])
        existing.is_marked_for_review = payload.is_marked_for_review
        existing.revision = payload.revision
        existing.updated_at = now
        db.commit()
        return {
            "status": "saved",
            "attempt_id": att.id,
            "question_id": question_id,
            "revision": existing.revision,
            "updated_at": now,
        }

    ans = StudentAnswer(
        attempt_id=att.id,
        assessment_question_id=aq.id,
        question_id=question_id,
        answer_text=payload.answer_text,
        selected_options_json=json.dumps(payload.selected_options or []),
        is_marked_for_review=payload.is_marked_for_review,
        revision=payload.revision,
        updated_at=now,
    )
    db.add(ans)
    db.commit()
    return {
        "status": "saved",
        "attempt_id": att.id,
        "question_id": question_id,
        "revision": ans.revision,
        "updated_at": now,
    }


@router.post("/attempts/{attempt_id}/submit", response_model=SubmissionReceiptResponse)
def submit_attempt(
    attempt_id: int,
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    att = _get_owned_attempt(db, attempt_id, current_user)
    now = datetime.now(timezone.utc)
    if att.status == "IN_PROGRESS" and _utc(att.deadline_at) <= now:
        sub = finalize_attempt(db, att, method="AUTO_SUBMITTED", reason="TIME_EXPIRED", now_utc=now)
    else:
        sub = finalize_attempt(db, att, method="MANUAL", reason="STUDENT_SUBMITTED", now_utc=now)

    return SubmissionReceiptResponse(
        submission_id=sub.id,
        receipt_code=sub.receipt_code,
        attempt_id=sub.attempt_id,
        assessment_id=sub.assessment_id,
        assessment_title=att.assessment.title,
        student_id=sub.student_id,
        started_at=_utc(sub.started_at),
        submitted_at=_utc(sub.submitted_at),
        duration_used_seconds=sub.duration_used_seconds,
        total_questions=sub.total_questions,
        answered_questions=sub.answered_questions,
        unanswered_questions=sub.unanswered_questions,
        submission_method=sub.submission_method,
        submission_reason=sub.submission_reason,
        submission_status=sub.submission_status,
    )


@router.get("/attempts/{attempt_id}/receipt", response_model=SubmissionReceiptResponse)
def get_attempt_receipt(
    attempt_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    att = _get_owned_attempt(db, attempt_id, current_user)
    if current_user.role.name.lower() == "faculty":
        _verify_faculty_owns_course(att.assessment.course, current_user)
    sub = db.query(AssessmentSubmission).filter(AssessmentSubmission.attempt_id == att.id).first()
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission receipt not found.")
    return SubmissionReceiptResponse(
        submission_id=sub.id,
        receipt_code=sub.receipt_code,
        attempt_id=sub.attempt_id,
        assessment_id=sub.assessment_id,
        assessment_title=att.assessment.title,
        student_id=sub.student_id,
        started_at=_utc(sub.started_at),
        submitted_at=_utc(sub.submitted_at),
        duration_used_seconds=sub.duration_used_seconds,
        total_questions=sub.total_questions,
        answered_questions=sub.answered_questions,
        unanswered_questions=sub.unanswered_questions,
        submission_method=sub.submission_method,
        submission_reason=sub.submission_reason,
        submission_status=sub.submission_status,
    )


# --- Faculty Submissions & CSV Export ---

@router.get("/assessments/{assessment_id}/submissions")
def list_assessment_submissions(
    assessment_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    _verify_faculty_owns_course(a.course, current_user)

    subs = (
        db.query(AssessmentSubmission)
        .options(joinedload(AssessmentSubmission.student).joinedload(StudentProfile.user))
        .filter(AssessmentSubmission.assessment_id == assessment_id)
        .order_by(AssessmentSubmission.submitted_at.desc())
        .all()
    )
    return [
        {
            "submission_id": s.id,
            "receipt_code": s.receipt_code,
            "attempt_id": s.attempt_id,
            "student_id": s.student_id,
            "student_name": s.student.user.full_name if (s.student and s.student.user) else "Unknown",
            "roll_number": s.student.roll_number if s.student else "",
            "started_at": s.started_at,
            "submitted_at": s.submitted_at,
            "duration_used_seconds": s.duration_used_seconds,
            "total_questions": s.total_questions,
            "answered_questions": s.answered_questions,
            "unanswered_questions": s.unanswered_questions,
            "submission_method": s.submission_method,
            "submission_status": s.submission_status,
        }
        for s in subs
    ]


@router.get("/submissions/{submission_id}")
def get_submission_detail(
    submission_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    s = (
        db.query(AssessmentSubmission)
        .options(
            joinedload(AssessmentSubmission.assessment).joinedload(Assessment.course),
            joinedload(AssessmentSubmission.student).joinedload(StudentProfile.user),
        )
        .filter(AssessmentSubmission.id == submission_id)
        .first()
    )
    if not s:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found.")
    _verify_faculty_owns_course(s.assessment.course, current_user)

    answers = db.query(StudentAnswer).filter(StudentAnswer.attempt_id == s.attempt_id).all()
    return {
        "submission_id": s.id,
        "receipt_code": s.receipt_code,
        "student_name": s.student.user.full_name if (s.student and s.student.user) else "Unknown",
        "submission_method": s.submission_method,
        "submission_reason": s.submission_reason,
        "submission_status": s.submission_status,
        "answers": [
            {
                "question_id": ans.question_id,
                "answer_text": ans.answer_text,
                "selected_options": json.loads(ans.selected_options_json) if ans.selected_options_json else [],
                "is_marked_for_review": ans.is_marked_for_review,
                "revision": ans.revision,
            }
            for ans in answers
        ],
    }


@router.get("/assessments/{assessment_id}/submissions/export")
def export_assessment_submissions_csv(
    assessment_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    rows = list_assessment_submissions(assessment_id, current_user, db)
    buf = io.StringIO()
    fieldnames = [
        "submission_id", "receipt_code", "student_name", "roll_number",
        "started_at", "submitted_at", "duration_used_seconds",
        "total_questions", "answered_questions", "unanswered_questions",
        "submission_method", "submission_status",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for r in rows:
        writer.writerow({k: r.get(k, "") for k in fieldnames})
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=assessment_{assessment_id}_submissions.csv"},
    )
