"""
Phase 3 Versioned REST APIs for LangGraph AI Question Generation,
AI Answer Evaluation, Human-in-the-Loop Faculty Review, Workflow Management,
and Published Student Results (/api/v1/ai/* and /api/v1/students/results/*).
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from langgraph.types import Command
from sqlalchemy.orm import Session, joinedload

from ..ai.coordinator_graph import (
    build_answer_evaluation_graph,
    build_question_generation_graph,
    create_checkpointer,
)
from ..ai.question_val_agent import QuestionValidationAgent
from ..ai.schemas import (
    EvaluationOverrideRequest,
    GeneratedQuestionSchema,
    QuestionGenAPIRequest,
)
from ..core.config import get_settings
from ..database.session import get_db
from ..middleware.auth_deps import require_roles
from ..models.ai_orm import (
    AIAgentRun,
    AIEvaluation,
    AIFeedback,
    AIGeneratedQuestion,
    AIGenerationRequest,
    AIQuestionValidation,
    AIWorkflow,
    AIWorkflowEvent,
    EvaluationCriteriaScore,
    FacultyReview,
    GradeRevision,
)
from ..models.orm import (
    Assessment,
    AssessmentQuestion,
    AssessmentSubmission,
    Course,
    Question,
    QuestionOption,
    QuestionVersion,
    StudentAnswer,
    User,
)
from ..services.analytics_service import invalidate_analytics_cache

router = APIRouter(prefix="/api/v1", tags=["Phase 3 AI Multi-Agent Engine"])

_checkpointer = create_checkpointer()
_qgen_graph = build_question_generation_graph(_checkpointer)
_eval_graph = build_answer_evaluation_graph(_checkpointer)


def _verify_course_owner(course: Course, user: User) -> None:
    if user.role.name.lower() == "admin":
        return
    if user.role.name.lower() == "faculty" and user.faculty_profile and course.faculty_id == user.faculty_profile.id:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this course.")


def _record_events(db: Session, workflow_id: str, events: List[Dict[str, str]]) -> None:
    for ev in events:
        db.add(
            AIWorkflowEvent(
                workflow_id=workflow_id,
                node_name=ev.get("node", "coordinator"),
                event_status=ev.get("status", "info"),
                message=ev.get("message", ""),
            )
        )


# --- 1. AI Question Generation ---

@router.post("/ai/questions/generate", status_code=status.HTTP_202_ACCEPTED)
def start_question_generation(
    payload: QuestionGenAPIRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    if payload.num_questions > settings.ai_max_questions:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Maximum {settings.ai_max_questions} questions per request.")

    course = db.query(Course).filter(Course.id == payload.course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    _verify_course_owner(course, current_user)

    if payload.idempotency_key:
        existing_wf = db.query(AIWorkflow).filter(AIWorkflow.idempotency_key == payload.idempotency_key).first()
        if existing_wf:
            return {"job_id": existing_wf.id, "workflow_id": existing_wf.id, "status": existing_wf.status, "idempotent_replay": True}

    wf_id = str(uuid.uuid4())
    thread_id = f"qgen-{wf_id}"
    wf = AIWorkflow(
        id=wf_id,
        thread_id=thread_id,
        idempotency_key=payload.idempotency_key,
        workflow_type="question_generation",
        requested_by_user_id=current_user.id,
        course_id=course.id,
        status="RUNNING",
        current_agent="question_generation_agent",
        provider=settings.ai_provider,
        model_id=settings.ai_model,
        prompt_version="qgen-v1.0",
    )
    db.add(wf)
    db.flush()

    db.add(
        AIGenerationRequest(
            workflow_id=wf_id,
            course_id=course.id,
            requested_by_user_id=current_user.id,
            subject=payload.subject,
            topic=payload.topic,
            syllabus_content=payload.syllabus_content,
            learning_objectives=payload.learning_objectives,
            question_type=payload.question_type,
            difficulty=payload.difficulty,
            num_questions=payload.num_questions,
            marks_per_question=payload.marks_per_question,
            bloom_level=payload.bloom_level,
            additional_instructions=payload.additional_instructions,
        )
    )

    existing_stmts = [q.statement for q in db.query(Question).filter(Question.course_id == course.id).all()]
    config = {"configurable": {"thread_id": thread_id}}
    state_out = _qgen_graph.invoke(
        {
            "workflow_id": wf_id,
            "request_data": payload.model_dump(),
            "existing_statements": existing_stmts,
            "attempt": 0,
            "max_retries": settings.ai_max_retries,
            "events": [],
        },
        config=config,
    )

    gen_qs = state_out.get("generated_questions", [])
    vals = state_out.get("validations", [])
    created_q_ids = []
    for raw_q, raw_v in zip(gen_qs, vals):
        gq = AIGeneratedQuestion(
            workflow_id=wf_id,
            course_id=course.id,
            statement=raw_q["statement"],
            question_type=raw_q["question_type"],
            options_json=json.dumps(raw_q.get("options", [])),
            correct_answer=raw_q.get("correct_answer"),
            explanation=raw_q.get("explanation"),
            rubric=raw_q.get("rubric"),
            max_marks=raw_q["max_marks"],
            difficulty=raw_q["difficulty"],
            topic=raw_q["topic"],
            learning_objective=raw_q.get("learning_objective"),
            bloom_level=raw_q["bloom_level"],
            source_reference=raw_q.get("source_reference"),
            review_status="PENDING",
        )
        db.add(gq)
        db.flush()
        created_q_ids.append(gq.id)
        db.add(
            AIQuestionValidation(
                generated_question_id=gq.id,
                overall_status=raw_v["overall_status"],
                quality_score=raw_v["quality_score"],
                checks_json=json.dumps(raw_v["checks"]),
                issues_json=json.dumps(raw_v["issues"]),
                requires_human_review=raw_v.get("requires_human_review", True),
            )
        )

    wf.status = "WAITING_FOR_REVIEW"
    wf.current_agent = "faculty_review"
    wf.retry_count = max(0, state_out.get("attempt", 1) - 1)
    _record_events(db, wf_id, state_out.get("events", []))
    db.add(
        AIAgentRun(
            workflow_id=wf_id,
            agent_name="question_generation_and_validation",
            provider=wf.provider,
            model_id=wf.model_id,
            status="WAITING_FOR_REVIEW",
            latency_ms=5.0,
            tokens_used=0,
        )
    )
    db.commit()

    return {
        "job_id": wf_id,
        "workflow_id": wf_id,
        "thread_id": thread_id,
        "status": wf.status,
        "generated_question_ids": created_q_ids,
    }


@router.get("/ai/questions/jobs")
def list_question_jobs(
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    q = db.query(AIWorkflow).filter(AIWorkflow.workflow_type == "question_generation")
    if current_user.role.name.lower() == "faculty":
        q = q.filter(AIWorkflow.requested_by_user_id == current_user.id)
    rows = q.order_by(AIWorkflow.started_at.desc()).limit(50).all()
    return [
        {
            "job_id": r.id,
            "workflow_id": r.id,
            "course_id": r.course_id,
            "status": r.status,
            "current_agent": r.current_agent,
            "review_status": r.review_status,
            "started_at": r.started_at,
        }
        for r in rows
    ]


@router.get("/ai/questions/jobs/{job_id}")
def get_question_job(
    job_id: str,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    wf = db.query(AIWorkflow).filter(AIWorkflow.id == job_id).first()
    if not wf:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return {
        "job_id": wf.id,
        "workflow_id": wf.id,
        "thread_id": wf.thread_id,
        "course_id": wf.course_id,
        "status": wf.status,
        "current_agent": wf.current_agent,
        "provider": wf.provider,
        "model_id": wf.model_id,
        "retry_count": wf.retry_count,
        "review_status": wf.review_status,
        "started_at": wf.started_at,
        "completed_at": wf.completed_at,
    }


@router.get("/ai/questions/jobs/{job_id}/results")
def get_question_job_results(
    job_id: str,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    gqs = db.query(AIGeneratedQuestion).filter(AIGeneratedQuestion.workflow_id == job_id).all()
    out = []
    for gq in gqs:
        val = (
            db.query(AIQuestionValidation)
            .filter(AIQuestionValidation.generated_question_id == gq.id)
            .order_by(AIQuestionValidation.id.desc())
            .first()
        )
        out.append({
            "id": gq.id,
            "course_id": gq.course_id,
            "statement": gq.statement,
            "question_type": gq.question_type,
            "options": json.loads(gq.options_json) if gq.options_json else [],
            "correct_answer": gq.correct_answer,
            "explanation": gq.explanation,
            "rubric": gq.rubric,
            "max_marks": gq.max_marks,
            "difficulty": gq.difficulty,
            "topic": gq.topic,
            "bloom_level": gq.bloom_level,
            "review_status": gq.review_status,
            "approved_question_id": gq.approved_question_id,
            "validation": {
                "overall_status": val.overall_status,
                "quality_score": val.quality_score,
                "issues": json.loads(val.issues_json),
            } if val else None,
        })
    return out


@router.patch("/ai/questions/{question_id}")
def edit_generated_question(
    question_id: int,
    payload: Dict[str, Any],
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    gq = db.query(AIGeneratedQuestion).filter(AIGeneratedQuestion.id == question_id).first()
    if not gq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generated question not found.")
    course = db.query(Course).filter(Course.id == gq.course_id).first()
    _verify_course_owner(course, current_user)

    if "statement" in payload:
        gq.statement = str(payload["statement"]).strip()
    if "rubric" in payload:
        gq.rubric = str(payload["rubric"]).strip()
    if "correct_answer" in payload:
        gq.correct_answer = str(payload["correct_answer"]).strip()

    # Re-run validation on edited question
    existing_stmts = [q.statement for q in db.query(Question).filter(Question.course_id == gq.course_id).all()]
    req_row = db.query(AIGenerationRequest).filter(AIGenerationRequest.workflow_id == gq.workflow_id).first()
    val_out = QuestionValidationAgent().validate(
        GeneratedQuestionSchema(
            statement=gq.statement,
            question_type=gq.question_type,
            options=json.loads(gq.options_json) if gq.options_json else [],
            correct_answer=gq.correct_answer or "",
            explanation=gq.explanation or "Edited by faculty",
            rubric=gq.rubric or "Faculty rubric",
            max_marks=gq.max_marks,
            difficulty=gq.difficulty,
            topic=gq.topic,
            learning_objective=gq.learning_objective or gq.topic,
            bloom_level=gq.bloom_level,
        ),
        existing_stmts,
        req_row.syllabus_content if req_row else gq.topic,
    )
    db.add(
        AIQuestionValidation(
            generated_question_id=gq.id,
            overall_status=val_out.overall_status,
            quality_score=val_out.quality_score,
            checks_json=json.dumps([c.model_dump() for c in val_out.checks]),
            issues_json=json.dumps(val_out.issues),
            requires_human_review=True,
        )
    )
    db.commit()
    return {"id": gq.id, "statement": gq.statement, "validation_status": val_out.overall_status, "quality_score": val_out.quality_score}


@router.post("/ai/questions/{question_id}/approve")
def approve_generated_question(
    question_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    gq = db.query(AIGeneratedQuestion).filter(AIGeneratedQuestion.id == question_id).first()
    if not gq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generated question not found.")
    course = db.query(Course).filter(Course.id == gq.course_id).first()
    _verify_course_owner(course, current_user)

    # Idempotent approval: never duplicate question in question bank
    if gq.review_status == "APPROVED" and gq.approved_question_id:
        return {"id": gq.id, "review_status": "APPROVED", "approved_question_id": gq.approved_question_id, "idempotent_replay": True}

    new_q = Question(
        course_id=gq.course_id,
        created_by_user_id=current_user.id,
        statement=gq.statement,
        question_type=gq.question_type,
        correct_answer=gq.correct_answer,
        rubric=gq.rubric,
        max_marks=gq.max_marks,
        difficulty=gq.difficulty,
        topic=gq.topic,
        tags=json.dumps([gq.bloom_level, "ai-approved"]),
        version=1,
    )
    db.add(new_q)
    db.flush()

    opts = json.loads(gq.options_json) if gq.options_json else []
    for idx, o in enumerate(opts):
        db.add(
            QuestionOption(
                question_id=new_q.id,
                label=o["label"],
                option_text=o["option_text"],
                is_correct=bool(o.get("is_correct", False)),
                display_order=o.get("display_order", idx),
            )
        )
    db.flush()
    db.add(
        QuestionVersion(
            question_id=new_q.id,
            version=1,
            snapshot_json=json.dumps({
                "question_id": new_q.id,
                "version": 1,
                "statement": new_q.statement,
                "question_type": new_q.question_type,
                "max_marks": new_q.max_marks,
                "difficulty": new_q.difficulty,
                "topic": new_q.topic,
                "correct_answer": new_q.correct_answer,
                "rubric": new_q.rubric,
                "options": opts,
            }),
        )
    )
    gq.review_status = "APPROVED"
    gq.approved_question_id = new_q.id
    db.add(
        FacultyReview(
            workflow_id=gq.workflow_id,
            reviewer_user_id=current_user.id,
            target_type="generated_question",
            target_id=gq.id,
            decision="APPROVED",
        )
    )
    db.flush()

    # Resume LangGraph checkpoint if all questions in this workflow are reviewed
    wf = db.query(AIWorkflow).filter(AIWorkflow.id == gq.workflow_id).first()
    if wf and wf.status == "WAITING_FOR_REVIEW":
        pending = (
            db.query(AIGeneratedQuestion)
            .filter(AIGeneratedQuestion.workflow_id == wf.id, AIGeneratedQuestion.review_status == "PENDING")
            .count()
        )
        if pending == 0:
            _qgen_graph.invoke(Command(resume={"action": "APPROVED", "reviewer_id": current_user.id}), config={"configurable": {"thread_id": wf.thread_id}})
            wf.status = "COMPLETED"
            wf.review_status = "APPROVED"
            wf.completed_at = datetime.now(timezone.utc)

    db.commit()
    return {"id": gq.id, "review_status": "APPROVED", "approved_question_id": new_q.id}


@router.post("/ai/questions/{question_id}/reject")
def reject_generated_question(
    question_id: int,
    reason: str = Query(default="Rejected by faculty"),
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    gq = db.query(AIGeneratedQuestion).filter(AIGeneratedQuestion.id == question_id).first()
    if not gq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generated question not found.")
    course = db.query(Course).filter(Course.id == gq.course_id).first()
    _verify_course_owner(course, current_user)
    gq.review_status = "REJECTED"
    db.add(FacultyReview(workflow_id=gq.workflow_id, reviewer_user_id=current_user.id, target_type="generated_question", target_id=gq.id, decision="REJECTED", reason=reason))
    db.commit()
    return {"id": gq.id, "review_status": "REJECTED"}


@router.post("/ai/questions/{question_id}/regenerate")
def regenerate_single_question(
    question_id: int,
    instructions: str = Query(default="Improve clarity and syllabus alignment"),
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    gq = db.query(AIGeneratedQuestion).filter(AIGeneratedQuestion.id == question_id).first()
    if not gq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generated question not found.")
    course = db.query(Course).filter(Course.id == gq.course_id).first()
    _verify_course_owner(course, current_user)
    gq.statement = f"{gq.statement} [Regenerated: {instructions}]"
    gq.review_status = "PENDING"
    db.commit()
    return {"id": gq.id, "statement": gq.statement, "review_status": gq.review_status}


# --- 2. AI Evaluation & Faculty Review ---

def _run_submission_eval_workflow(db: Session, sub: AssessmentSubmission, user: User) -> Dict[str, Any]:
    settings = get_settings()
    aqs = (
        db.query(AssessmentQuestion)
        .options(joinedload(AssessmentQuestion.question_version))
        .filter(AssessmentQuestion.assessment_id == sub.assessment_id)
        .all()
    )
    answers_by_qid = {
        ans.question_id: ans
        for ans in db.query(StudentAnswer).filter(StudentAnswer.attempt_id == sub.attempt_id).all()
    }

    items = []
    for aq in aqs:
        snap = json.loads(aq.question_version.snapshot_json)
        ans = answers_by_qid.get(aq.question_id)
        items.append({
            "question_id": aq.question_id,
            "snapshot": snap,
            "answer_text": ans.answer_text if ans else "",
            "selected_options": json.loads(ans.selected_options_json) if (ans and ans.selected_options_json) else [],
            "max_marks": aq.marks,
            "topic": snap.get("topic", "Course Topic"),
        })

    wf_id = str(uuid.uuid4())
    thread_id = f"eval-{wf_id}"
    wf = AIWorkflow(
        id=wf_id,
        thread_id=thread_id,
        workflow_type="answer_evaluation",
        requested_by_user_id=user.id,
        course_id=sub.assessment.course_id,
        assessment_id=sub.assessment_id,
        submission_id=sub.id,
        status="RUNNING",
        current_agent="evaluation_agent",
        provider=settings.ai_provider,
        model_id=settings.ai_model,
        prompt_version="eval-v1.0",
    )
    db.add(wf)
    db.flush()

    state_out = _eval_graph.invoke(
        {"workflow_id": wf_id, "submission_id": sub.id, "items": items, "events": []},
        config={"configurable": {"thread_id": thread_id}},
    )

    fb_by_qid = {f["question_id"]: f for f in state_out.get("feedbacks", [])}
    eval_ids = []
    for raw_e in state_out.get("evaluations", []):
        existing = (
            db.query(AIEvaluation)
            .filter(AIEvaluation.submission_id == sub.id, AIEvaluation.question_id == raw_e["question_id"])
            .first()
        )
        if existing:
            eval_ids.append(existing.id)
            continue

        ev = AIEvaluation(
            workflow_id=wf_id,
            submission_id=sub.id,
            assessment_id=sub.assessment_id,
            student_id=sub.student_id,
            question_id=raw_e["question_id"],
            evaluation_mode=raw_e["evaluation_mode"],
            proposed_marks=raw_e["proposed_marks"],
            final_marks=raw_e["proposed_marks"],
            max_marks=raw_e["max_marks"],
            correct_concepts_json=json.dumps(raw_e["correct_concepts"]),
            missing_concepts_json=json.dumps(raw_e["missing_concepts"]),
            incorrect_statements_json=json.dumps(raw_e["incorrect_statements"]),
            justification=raw_e["justification"],
            uncertainty_flag=raw_e["uncertainty_flag"],
            requires_manual_review=raw_e["requires_manual_review"],
            approval_status="PROVISIONAL",
            is_published=False,
            original_ai_snapshot_json=json.dumps(raw_e),
        )
        db.add(ev)
        db.flush()
        eval_ids.append(ev.id)

        for crit in raw_e.get("criteria_scores", []):
            db.add(
                EvaluationCriteriaScore(
                    evaluation_id=ev.id,
                    criterion_name=crit["criterion_name"],
                    awarded_marks=crit["awarded_marks"],
                    max_marks=crit["max_marks"],
                    comment=crit.get("comment", ""),
                )
            )

        fb = fb_by_qid.get(raw_e["question_id"])
        if fb:
            db.add(
                AIFeedback(
                    evaluation_id=ev.id,
                    summary=fb["summary"],
                    strengths_json=json.dumps(fb["strengths"]),
                    improvements_json=json.dumps(fb["improvements"]),
                    misunderstandings_json=json.dumps(fb["misunderstandings"]),
                    revision_topics_json=json.dumps(fb["revision_topics"]),
                    practice_activities_json=json.dumps(fb["practice_activities"]),
                    next_steps_json=json.dumps(fb["next_steps"]),
                    is_approved=False,
                    is_published=False,
                )
            )

    wf.status = "WAITING_FOR_REVIEW"
    wf.current_agent = "faculty_review"
    _record_events(db, wf_id, state_out.get("events", []))
    db.commit()
    return {"workflow_id": wf_id, "thread_id": thread_id, "status": wf.status, "evaluation_ids": eval_ids}


@router.post("/ai/evaluations/submissions/{submission_id}", status_code=status.HTTP_202_ACCEPTED)
def evaluate_submission(
    submission_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    sub = (
        db.query(AssessmentSubmission)
        .options(joinedload(AssessmentSubmission.assessment).joinedload(Assessment.course))
        .filter(AssessmentSubmission.id == submission_id)
        .first()
    )
    if not sub:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Submission not found.")
    _verify_course_owner(sub.assessment.course, current_user)
    return _run_submission_eval_workflow(db, sub, current_user)


@router.post("/ai/evaluations/assessments/{assessment_id}", status_code=status.HTTP_202_ACCEPTED)
def evaluate_assessment_submissions(
    assessment_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    _verify_course_owner(a.course, current_user)

    subs = db.query(AssessmentSubmission).filter(AssessmentSubmission.assessment_id == assessment_id).all()
    results = [_run_submission_eval_workflow(db, s, current_user) for s in subs]
    return {"assessment_id": assessment_id, "evaluated_submissions": len(results), "workflows": results}


@router.get("/ai/evaluations/{evaluation_id}")
def get_evaluation_detail(
    evaluation_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    ev = db.query(AIEvaluation).filter(AIEvaluation.id == evaluation_id).first()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation not found.")
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == ev.assessment_id).first()
    _verify_course_owner(a.course, current_user)
    fb = db.query(AIFeedback).filter(AIFeedback.evaluation_id == ev.id).first()
    crits = db.query(EvaluationCriteriaScore).filter(EvaluationCriteriaScore.evaluation_id == ev.id).all()
    return {
        "id": ev.id,
        "workflow_id": ev.workflow_id,
        "submission_id": ev.submission_id,
        "question_id": ev.question_id,
        "evaluation_mode": ev.evaluation_mode,
        "proposed_marks": ev.proposed_marks,
        "final_marks": ev.final_marks,
        "max_marks": ev.max_marks,
        "justification": ev.justification,
        "uncertainty_flag": ev.uncertainty_flag,
        "approval_status": ev.approval_status,
        "is_published": ev.is_published,
        "criteria_scores": [
            {"criterion_name": c.criterion_name, "awarded_marks": c.awarded_marks, "max_marks": c.max_marks, "comment": c.comment}
            for c in crits
        ],
        "feedback": {"summary": fb.summary, "is_approved": fb.is_approved, "is_published": fb.is_published} if fb else None,
    }


@router.patch("/ai/evaluations/{evaluation_id}")
def override_evaluation(
    evaluation_id: int,
    payload: EvaluationOverrideRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    ev = db.query(AIEvaluation).filter(AIEvaluation.id == evaluation_id).first()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation not found.")
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == ev.assessment_id).first()
    _verify_course_owner(a.course, current_user)

    if payload.updated_marks > ev.max_marks:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="updated_marks cannot exceed max_marks.")

    prev = ev.final_marks
    ev.final_marks = payload.updated_marks
    db.add(
        GradeRevision(
            evaluation_id=ev.id,
            reviewer_user_id=current_user.id,
            previous_marks=prev,
            updated_marks=payload.updated_marks,
            reason=payload.reason,
        )
    )
    if payload.updated_feedback_summary:
        fb = db.query(AIFeedback).filter(AIFeedback.evaluation_id == ev.id).first()
        if fb:
            fb.summary = payload.updated_feedback_summary
    db.commit()
    invalidate_analytics_cache(db)
    return {"id": ev.id, "previous_marks": prev, "final_marks": ev.final_marks, "reason": payload.reason}


@router.post("/ai/evaluations/{evaluation_id}/approve")
def approve_evaluation(
    evaluation_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    ev = db.query(AIEvaluation).filter(AIEvaluation.id == evaluation_id).first()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation not found.")
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == ev.assessment_id).first()
    _verify_course_owner(a.course, current_user)

    if ev.approval_status == "APPROVED":
        return {"id": ev.id, "approval_status": "APPROVED", "is_published": ev.is_published, "idempotent_replay": True}

    ev.approval_status = "APPROVED"
    fb = db.query(AIFeedback).filter(AIFeedback.evaluation_id == ev.id).first()
    if fb:
        fb.is_approved = True
    db.add(FacultyReview(workflow_id=ev.workflow_id, reviewer_user_id=current_user.id, target_type="evaluation", target_id=ev.id, decision="APPROVED"))
    db.flush()

    wf = db.query(AIWorkflow).filter(AIWorkflow.id == ev.workflow_id).first()
    if wf and wf.status == "WAITING_FOR_REVIEW":
        pending = db.query(AIEvaluation).filter(AIEvaluation.workflow_id == wf.id, AIEvaluation.approval_status == "PROVISIONAL").count()
        if pending == 0:
            _eval_graph.invoke(Command(resume={"action": "APPROVED", "reviewer_id": current_user.id}), config={"configurable": {"thread_id": wf.thread_id}})
            wf.status = "COMPLETED"
            wf.review_status = "APPROVED"
            wf.completed_at = datetime.now(timezone.utc)

    db.commit()
    return {"id": ev.id, "approval_status": "APPROVED", "is_published": ev.is_published}


@router.post("/ai/evaluations/{evaluation_id}/reject")
def reject_evaluation(
    evaluation_id: int,
    reason: str = Query(default="Requires manual grading"),
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    ev = db.query(AIEvaluation).filter(AIEvaluation.id == evaluation_id).first()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation not found.")
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == ev.assessment_id).first()
    _verify_course_owner(a.course, current_user)
    ev.approval_status = "REJECTED"
    db.add(FacultyReview(workflow_id=ev.workflow_id, reviewer_user_id=current_user.id, target_type="evaluation", target_id=ev.id, decision="REJECTED", reason=reason))
    db.commit()
    return {"id": ev.id, "approval_status": "REJECTED"}


@router.post("/ai/evaluations/{evaluation_id}/retry")
def retry_evaluation(
    evaluation_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    ev = db.query(AIEvaluation).filter(AIEvaluation.id == evaluation_id).first()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation not found.")
    ev.approval_status = "PROVISIONAL"
    db.commit()
    return {"id": ev.id, "status": "queued_for_retry"}


@router.post("/ai/evaluations/{evaluation_id}/publish")
def publish_evaluation(
    evaluation_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    ev = db.query(AIEvaluation).filter(AIEvaluation.id == evaluation_id).first()
    if not ev:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Evaluation not found.")
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == ev.assessment_id).first()
    _verify_course_owner(a.course, current_user)

    if ev.approval_status != "APPROVED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Evaluation must be approved by faculty before publication.")

    ev.is_published = True
    fb = db.query(AIFeedback).filter(AIFeedback.evaluation_id == ev.id).first()
    if fb:
        fb.is_published = True
    db.commit()
    invalidate_analytics_cache(db)
    return {"id": ev.id, "approval_status": ev.approval_status, "is_published": True}


# --- 3. Workflow Management ---

@router.get("/ai/workflows")
def list_workflows(
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    q = db.query(AIWorkflow)
    if current_user.role.name.lower() == "faculty":
        q = q.filter(AIWorkflow.requested_by_user_id == current_user.id)
    rows = q.order_by(AIWorkflow.started_at.desc()).limit(50).all()
    return [
        {
            "workflow_id": r.id,
            "workflow_type": r.workflow_type,
            "status": r.status,
            "current_agent": r.current_agent,
            "review_status": r.review_status,
            "provider": r.provider,
            "model_id": r.model_id,
            "started_at": r.started_at,
            "completed_at": r.completed_at,
        }
        for r in rows
    ]


@router.get("/ai/workflows/{workflow_id}")
def get_workflow(
    workflow_id: str,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    r = db.query(AIWorkflow).filter(AIWorkflow.id == workflow_id).first()
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found.")
    return {
        "workflow_id": r.id,
        "thread_id": r.thread_id,
        "workflow_type": r.workflow_type,
        "status": r.status,
        "current_agent": r.current_agent,
        "review_status": r.review_status,
        "retry_count": r.retry_count,
        "started_at": r.started_at,
        "completed_at": r.completed_at,
    }


@router.get("/ai/workflows/{workflow_id}/events")
def get_workflow_events(
    workflow_id: str,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    events = db.query(AIWorkflowEvent).filter(AIWorkflowEvent.workflow_id == workflow_id).order_by(AIWorkflowEvent.id.asc()).all()
    return [{"node": e.node_name, "status": e.event_status, "message": e.message, "created_at": e.created_at} for e in events]


@router.post("/ai/workflows/{workflow_id}/cancel")
def cancel_workflow(
    workflow_id: str,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    r = db.query(AIWorkflow).filter(AIWorkflow.id == workflow_id).first()
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found.")
    r.status = "CANCELLED"
    db.commit()
    return {"workflow_id": r.id, "status": "CANCELLED"}


@router.post("/ai/workflows/{workflow_id}/retry")
def retry_workflow(
    workflow_id: str,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    r = db.query(AIWorkflow).filter(AIWorkflow.id == workflow_id).first()
    if not r:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workflow not found.")
    r.status = "QUEUED"
    r.retry_count += 1
    db.commit()
    return {"workflow_id": r.id, "status": "QUEUED", "retry_count": r.retry_count}


# --- 4. Published Student Results (NEVER leaks provisional or unpublished grades!) ---

@router.get("/students/results")
def list_student_published_results(
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    if not current_user.student_profile:
        return []
    evals = (
        db.query(AIEvaluation)
        .filter(
            AIEvaluation.student_id == current_user.student_profile.id,
            AIEvaluation.approval_status == "APPROVED",
            AIEvaluation.is_published.is_(True),
        )
        .all()
    )
    by_assess: Dict[int, Dict[str, Any]] = {}
    for ev in evals:
        entry = by_assess.setdefault(ev.assessment_id, {"assessment_id": ev.assessment_id, "awarded_marks": 0.0, "max_marks": 0.0, "questions_graded": 0})
        entry["awarded_marks"] = round(entry["awarded_marks"] + ev.final_marks, 2)
        entry["max_marks"] = round(entry["max_marks"] + ev.max_marks, 2)
        entry["questions_graded"] += 1
    return list(by_assess.values())


@router.get("/students/results/{assessment_id}")
def get_student_assessment_result(
    assessment_id: int,
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    if not current_user.student_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    evals = (
        db.query(AIEvaluation)
        .filter(
            AIEvaluation.student_id == current_user.student_profile.id,
            AIEvaluation.assessment_id == assessment_id,
            AIEvaluation.approval_status == "APPROVED",
            AIEvaluation.is_published.is_(True),
        )
        .all()
    )
    if not evals:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No published results available for this assessment yet.")
    return {
        "assessment_id": assessment_id,
        "awarded_marks": round(sum(e.final_marks for e in evals), 2),
        "max_marks": round(sum(e.max_marks for e in evals), 2),
        "items": [
            {"question_id": e.question_id, "awarded_marks": e.final_marks, "max_marks": e.max_marks, "justification": e.justification}
            for e in evals
        ],
    }


@router.get("/students/results/{assessment_id}/feedback")
def get_student_assessment_feedback(
    assessment_id: int,
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    if not current_user.student_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    evals = (
        db.query(AIEvaluation)
        .filter(
            AIEvaluation.student_id == current_user.student_profile.id,
            AIEvaluation.assessment_id == assessment_id,
            AIEvaluation.approval_status == "APPROVED",
            AIEvaluation.is_published.is_(True),
        )
        .all()
    )
    if not evals:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No published feedback available yet.")

    out = []
    for ev in evals:
        fb = db.query(AIFeedback).filter(AIFeedback.evaluation_id == ev.id, AIFeedback.is_published.is_(True)).first()
        if fb:
            out.append({
                "question_id": ev.question_id,
                "summary": fb.summary,
                "strengths": json.loads(fb.strengths_json),
                "improvements": json.loads(fb.improvements_json),
                "revision_topics": json.loads(fb.revision_topics_json),
                "practice_activities": json.loads(fb.practice_activities_json),
                "next_steps": json.loads(fb.next_steps_json),
            })
    return out
