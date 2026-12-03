"""
Phase 4 Versioned REST APIs:
- Student Analytics (/api/v1/analytics/students/me/*)
- Faculty Analytics (/api/v1/analytics/courses/*, /api/v1/analytics/assessments/*)
- Admin Aggregate Analytics (/api/v1/analytics/admin/overview)
- Competency Management & Question Mappings (/api/v1/competencies*, /api/v1/questions/{id}/competencies)
- Learning Resources (/api/v1/resources)
- LangGraph Recommendations & Learning Plans (/api/v1/recommendations/*, /api/v1/learning-plans/*)
- PDF Reports & Formula-Safe CSV Exports (/api/v1/reports/*, /api/v1/exports/*)
"""

import csv
import io
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from langgraph.types import Command
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from ..ai.coordinator_graph import create_checkpointer
from ..ai.recommendation_graph import build_recommendation_graph
from ..database.session import get_db
from ..middleware.auth_deps import get_current_user, require_roles
from ..models.ai_orm import AIEvaluation, AIWorkflow
from ..models.analytics_orm import (
    Competency,
    CompetencyPrerequisite,
    LearningPlan,
    LearningPlanItem,
    LearningProgress,
    LearningRecommendation,
    LearningResource,
    QuestionCompetencyMapping,
    ReportExport,
    ReportJob,
)
from ..models.orm import (
    Assessment,
    AssessmentSubmission,
    AuditLog,
    Course,
    Enrollment,
    FacultyProfile,
    Question,
    StudentProfile,
    User,
)
from ..services.analytics_service import (
    compute_assessment_question_analytics,
    compute_course_analytics,
    compute_student_competencies_and_gaps,
    compute_student_overview,
    has_circular_prerequisite,
    invalidate_analytics_cache,
    sanitize_csv_cell,
)
from ..services.phase4_report_service import (
    build_faculty_class_pdf,
    build_student_performance_pdf,
    write_pdf_file,
)

router = APIRouter(prefix="/api/v1", tags=["Phase 4 Analytics, Competencies & Reports"])

BASE_DIR = Path(__file__).resolve().parent.parent.parent
REPORTS_DIR = BASE_DIR / "reports" / "phase-4"
_rec_checkpointer = create_checkpointer()
_rec_graph = build_recommendation_graph(_rec_checkpointer)


def _verify_faculty_owns_course(course: Course, user: User) -> None:
    if user.role.name.lower() == "admin":
        return
    if user.role.name.lower() == "faculty" and user.faculty_profile and course.faculty_id == user.faculty_profile.id:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this course.")


# --- Schemas ---

class CompetencyCreateRequest(BaseModel):
    course_id: int = Field(..., gt=0)
    name: str = Field(..., min_length=2, max_length=120)
    description: Optional[str] = None
    topic: str = Field(default="General", min_length=1, max_length=120)
    learning_objective: Optional[str] = None
    target_mastery_level: float = Field(default=75.0, gt=0.0, le=100.0)
    min_evidence_questions: int = Field(default=1, ge=1, le=20)


class CompetencyUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    description: Optional[str] = None
    topic: Optional[str] = None
    target_mastery_level: Optional[float] = Field(default=None, gt=0.0, le=100.0)
    min_evidence_questions: Optional[int] = Field(default=None, ge=1, le=20)


class PrerequisiteAddRequest(BaseModel):
    prerequisite_id: int = Field(..., gt=0)


class QuestionCompetencyItem(BaseModel):
    competency_id: int = Field(..., gt=0)
    weight: float = Field(..., gt=0.0, le=1.0)


class QuestionCompetencyMapRequest(BaseModel):
    mappings: List[QuestionCompetencyItem] = Field(..., min_length=1)


class LearningResourceCreateRequest(BaseModel):
    course_id: int = Field(..., gt=0)
    competency_id: Optional[int] = Field(default=None, gt=0)
    title: str = Field(..., min_length=3, max_length=180)
    description: Optional[str] = None
    resource_type: str = Field(default="article", pattern="^(documentation|article|video|exercise|coding|notes|material)$")
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")
    estimated_minutes: int = Field(default=30, ge=5, le=600)
    url: Optional[str] = Field(default=None, max_length=500)
    is_approved: bool = True


class RecommendationGenerateRequest(BaseModel):
    student_id: Optional[int] = None
    course_id: Optional[int] = None
    require_faculty_approval: bool = False


class PlanItemUpdateRequest(BaseModel):
    is_completed: bool
    note: Optional[str] = None


class ReportGenerateRequest(BaseModel):
    report_type: str = Field(..., pattern="^(student_performance|faculty_class|assessment_result)$")
    target_id: Optional[int] = None


# --- 1. Student Analytics ---

@router.get("/analytics/students/me/overview")
def student_analytics_overview(
    course_id: Optional[int] = Query(default=None),
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    if not current_user.student_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    return compute_student_overview(db, current_user.student_profile.id, course_id=course_id)


@router.get("/analytics/students/me/performance")
def student_analytics_performance(
    course_id: Optional[int] = Query(default=None),
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    if not current_user.student_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    sp_id = current_user.student_profile.id
    q = db.query(AIEvaluation).filter(
        AIEvaluation.student_id == sp_id,
        AIEvaluation.approval_status == "APPROVED",
        AIEvaluation.is_published.is_(True),
    )
    evals = q.order_by(AIEvaluation.created_at.asc()).all()
    by_assess: Dict[int, Dict[str, Any]] = {}
    for ev in evals:
        a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == ev.assessment_id).first()
        if not a or (course_id is not None and a.course_id != course_id):
            continue
        entry = by_assess.setdefault(a.id, {
            "assessment_id": a.id,
            "assessment_title": a.title,
            "course_code": a.course.code if a.course else "",
            "awarded_marks": 0.0,
            "max_marks": 0.0,
            "date": ev.created_at.date().isoformat(),
        })
        entry["awarded_marks"] = round(entry["awarded_marks"] + ev.final_marks, 2)
        entry["max_marks"] = round(entry["max_marks"] + ev.max_marks, 2)

    series = []
    for item in by_assess.values():
        pct = round((item["awarded_marks"] / item["max_marks"]) * 100.0, 2) if item["max_marks"] > 0 else 0.0
        series.append({**item, "percentage": pct})
    return {"series": series}


@router.get("/analytics/students/me/competencies")
def student_analytics_competencies(
    course_id: Optional[int] = Query(default=None),
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    if not current_user.student_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    comps, _ = compute_student_competencies_and_gaps(db, current_user.student_profile.id, course_id=course_id, persist=False)
    return {"competencies": comps}


@router.get("/analytics/students/me/skill-gaps")
def student_analytics_skill_gaps(
    course_id: Optional[int] = Query(default=None),
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    if not current_user.student_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    _, gaps = compute_student_competencies_and_gaps(db, current_user.student_profile.id, course_id=course_id, persist=False)
    return {"skill_gaps": gaps}


@router.get("/analytics/students/me/recommendations")
def student_analytics_recommendations(
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    if not current_user.student_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    recs = (
        db.query(LearningRecommendation)
        .filter(
            LearningRecommendation.student_id == current_user.student_profile.id,
            LearningRecommendation.is_approved.is_(True),
        )
        .order_by(LearningRecommendation.id.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "competency_id": r.competency_id,
            "priority": r.priority,
            "reason": r.reason,
            "revision_topics": json.loads(r.revision_topics_json),
            "practice_activities": json.loads(r.practice_activities_json),
            "estimated_effort_hours": r.estimated_effort_hours,
            "measurable_objective": r.measurable_objective,
            "source_engine": r.source_engine,
        }
        for r in recs
    ]


# --- 2. Faculty & Admin Analytics ---

@router.get("/analytics/courses/{course_id}")
def faculty_course_analytics(
    course_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    _verify_faculty_owns_course(course, current_user)
    return compute_course_analytics(db, course_id)


@router.get("/analytics/courses/{course_id}/students")
def faculty_course_students_analytics(
    course_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    _verify_faculty_owns_course(course, current_user)

    enrs = (
        db.query(Enrollment)
        .options(joinedload(Enrollment.student).joinedload(StudentProfile.user))
        .filter(Enrollment.course_id == course_id)
        .all()
    )
    rows = []
    for e in enrs:
        if not e.student or not e.student.user:
            continue
        ov = compute_student_overview(db, e.student.id, course_id=course_id)
        rows.append({
            "student_id": e.student.id,
            "roll_number": e.student.roll_number,
            "full_name": e.student.user.full_name,
            "average_percentage": ov["average_percentage"],
            "assessments_evaluated": ov["assessments_evaluated"],
            "needs_academic_support": bool(ov["average_percentage"] is not None and ov["average_percentage"] < 60.0),
        })
    return {"course_id": course_id, "students": rows}


@router.get("/analytics/courses/{course_id}/competencies")
def faculty_course_competency_analytics(
    course_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    _verify_faculty_owns_course(course, current_user)

    enrs = db.query(Enrollment).filter(Enrollment.course_id == course_id).all()
    agg: Dict[int, List[float]] = {}
    names: Dict[int, str] = {}
    for e in enrs:
        comps, _ = compute_student_competencies_and_gaps(db, e.student_id, course_id=course_id, persist=False)
        for c in comps:
            names[c["competency_id"]] = c["competency_name"]
            if c["calculated_score"] is not None:
                agg.setdefault(c["competency_id"], []).append(c["calculated_score"])

    return {
        "course_id": course_id,
        "competencies": [
            {
                "competency_id": cid,
                "competency_name": cname,
                "students_with_evidence": len(agg.get(cid, [])),
                "average_score": round(sum(agg[cid]) / len(agg[cid]), 2) if agg.get(cid) else None,
            }
            for cid, cname in names.items()
        ],
    }


@router.get("/analytics/assessments/{assessment_id}")
def faculty_assessment_analytics(
    assessment_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    _verify_faculty_owns_course(a.course, current_user)

    eligible = db.query(Enrollment).filter(Enrollment.course_id == a.course_id).count()
    subs = db.query(AssessmentSubmission).filter(AssessmentSubmission.assessment_id == assessment_id).all()
    avg_dur = round(sum(s.duration_used_seconds for s in subs) / len(subs), 1) if subs else 0.0
    return {
        "assessment_id": assessment_id,
        "title": a.title,
        "eligible_students": eligible,
        "submitted_attempts": len(subs),
        "completion_percentage": round((len(subs) / eligible) * 100.0, 2) if eligible > 0 else 0.0,
        "average_completion_seconds": avg_dur,
    }


@router.get("/analytics/assessments/{assessment_id}/questions")
def faculty_assessment_question_analytics(
    assessment_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    _verify_faculty_owns_course(a.course, current_user)
    return {"assessment_id": assessment_id, "questions": compute_assessment_question_analytics(db, assessment_id)}


@router.get("/analytics/admin/overview")
def admin_institution_analytics(
    _: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    return {
        "total_active_students": db.query(StudentProfile).count(),
        "total_active_faculty": db.query(FacultyProfile).count(),
        "total_courses": db.query(Course).count(),
        "total_assessments": db.query(Assessment).count(),
        "total_submissions": db.query(AssessmentSubmission).count(),
        "total_ai_workflows": db.query(AIWorkflow).count(),
        "minimum_cohort_disclosure_threshold": 5,
    }


# --- 3. Competency & Resource Management ---

@router.get("/competencies")
def list_competencies(
    course_id: Optional[int] = Query(default=None),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Competency).filter(Competency.is_active.is_(True))
    if course_id is not None:
        q = q.filter(Competency.course_id == course_id)
    rows = q.all()
    return [
        {
            "id": c.id,
            "course_id": c.course_id,
            "name": c.name,
            "topic": c.topic,
            "target_mastery_level": c.target_mastery_level,
            "min_evidence_questions": c.min_evidence_questions,
        }
        for c in rows
    ]


@router.post("/competencies", status_code=status.HTTP_201_CREATED)
def create_competency(
    payload: CompetencyCreateRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == payload.course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    _verify_faculty_owns_course(course, current_user)

    comp = Competency(
        course_id=course.id,
        name=payload.name.strip(),
        description=payload.description,
        topic=payload.topic.strip(),
        learning_objective=payload.learning_objective,
        target_mastery_level=payload.target_mastery_level,
        min_evidence_questions=payload.min_evidence_questions,
    )
    db.add(comp)
    db.commit()
    db.refresh(comp)
    return {"id": comp.id, "course_id": comp.course_id, "name": comp.name, "target_mastery_level": comp.target_mastery_level}


@router.patch("/competencies/{competency_id}")
def update_competency(
    competency_id: int,
    payload: CompetencyUpdateRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    comp = db.query(Competency).filter(Competency.id == competency_id).first()
    if not comp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Competency not found.")
    course = db.query(Course).filter(Course.id == comp.course_id).first()
    _verify_faculty_owns_course(course, current_user)

    if payload.name is not None:
        comp.name = payload.name.strip()
    if payload.description is not None:
        comp.description = payload.description
    if payload.topic is not None:
        comp.topic = payload.topic.strip()
    if payload.target_mastery_level is not None:
        comp.target_mastery_level = payload.target_mastery_level
    if payload.min_evidence_questions is not None:
        comp.min_evidence_questions = payload.min_evidence_questions
    db.commit()
    invalidate_analytics_cache(db)
    return {"id": comp.id, "name": comp.name, "target_mastery_level": comp.target_mastery_level}


@router.post("/competencies/{competency_id}/archive")
def archive_competency(
    competency_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    comp = db.query(Competency).filter(Competency.id == competency_id).first()
    if not comp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Competency not found.")
    course = db.query(Course).filter(Course.id == comp.course_id).first()
    _verify_faculty_owns_course(course, current_user)
    comp.is_active = False
    db.commit()
    return {"id": comp.id, "is_active": False}


@router.post("/competencies/{competency_id}/prerequisites", status_code=status.HTTP_201_CREATED)
def add_competency_prerequisite(
    competency_id: int,
    payload: PrerequisiteAddRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    comp = db.query(Competency).filter(Competency.id == competency_id).first()
    prereq = db.query(Competency).filter(Competency.id == payload.prerequisite_id).first()
    if not comp or not prereq:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Competency or prerequisite not found.")
    course = db.query(Course).filter(Course.id == comp.course_id).first()
    _verify_faculty_owns_course(course, current_user)

    if has_circular_prerequisite(db, competency_id, payload.prerequisite_id):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Circular competency prerequisite detected.")

    edge = CompetencyPrerequisite(competency_id=competency_id, prerequisite_id=payload.prerequisite_id)
    db.add(edge)
    db.commit()
    return {"competency_id": competency_id, "prerequisite_id": payload.prerequisite_id}


@router.post("/questions/{question_id}/competencies")
def map_question_to_competencies(
    question_id: int,
    payload: QuestionCompetencyMapRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    q = db.query(Question).options(joinedload(Question.course)).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")
    _verify_faculty_owns_course(q.course, current_user)

    weight_sum = round(sum(m.weight for m in payload.mappings), 4)
    if abs(weight_sum - 1.0) > 0.01:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Competency weights for a question must sum to 1.0 (got {weight_sum}).",
        )

    db.query(QuestionCompetencyMapping).filter(QuestionCompetencyMapping.question_id == q.id).delete()
    for m in payload.mappings:
        db.add(QuestionCompetencyMapping(question_id=q.id, competency_id=m.competency_id, weight=m.weight))
    db.commit()
    invalidate_analytics_cache(db)
    return {"question_id": q.id, "mapped_count": len(payload.mappings)}


@router.post("/resources", status_code=status.HTTP_201_CREATED)
def create_learning_resource(
    payload: LearningResourceCreateRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == payload.course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    _verify_faculty_owns_course(course, current_user)

    if payload.url:
        parsed = urlparse(payload.url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Only valid http/https URLs are allowed.")

    res = LearningResource(
        course_id=course.id,
        competency_id=payload.competency_id,
        created_by_user_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description,
        resource_type=payload.resource_type,
        difficulty=payload.difficulty,
        estimated_minutes=payload.estimated_minutes,
        url=payload.url,
        is_approved=payload.is_approved,
    )
    db.add(res)
    db.commit()
    db.refresh(res)
    return {"id": res.id, "title": res.title, "is_approved": res.is_approved}


# --- 4. LangGraph Recommendations & Learning Plans ---

@router.post("/recommendations/generate", status_code=status.HTTP_202_ACCEPTED)
def generate_recommendations(
    payload: RecommendationGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = current_user.role.name.lower()
    if role == "student":
        if not current_user.student_profile:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
        target_student_id = current_user.student_profile.id
    else:
        if not payload.student_id:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="student_id is required.")
        target_student_id = payload.student_id

    comps, gaps = compute_student_competencies_and_gaps(db, target_student_id, course_id=payload.course_id, persist=True)
    approved_res = [
        {"competency_id": r.competency_id, "title": r.title, "url": r.url}
        for r in db.query(LearningResource).filter(LearningResource.is_approved.is_(True)).all()
    ]

    wf_id = str(uuid.uuid4())
    thread_id = f"rec-{wf_id}"
    state_out = _rec_graph.invoke(
        {
            "workflow_id": wf_id,
            "student_id": target_student_id,
            "competency_scores": comps,
            "skill_gaps": gaps,
            "approved_resources": approved_res,
            "require_faculty_approval": payload.require_faculty_approval,
        },
        config={"configurable": {"thread_id": thread_id}},
    )

    plan = LearningPlan(student_id=target_student_id, workflow_id=wf_id, status="ACTIVE")
    db.add(plan)
    db.flush()

    created_rec_ids = []
    for rec in state_out.get("recommendations", []):
        row = LearningRecommendation(
            workflow_id=wf_id,
            student_id=target_student_id,
            competency_id=rec["competency_id"],
            priority=rec["priority"],
            reason=rec["reason"],
            revision_topics_json=json.dumps(rec["revision_topics"]),
            practice_activities_json=json.dumps(rec["practice_activities"]),
            estimated_effort_hours=rec["estimated_effort_hours"],
            measurable_objective=rec["measurable_objective"],
            source_engine=rec["source_engine"],
            is_approved=not payload.require_faculty_approval,
        )
        db.add(row)
        db.flush()
        created_rec_ids.append(row.id)
        db.add(
            LearningPlanItem(
                plan_id=plan.id,
                recommendation_id=row.id,
                title=f"Master {rec['competency_name']}: {rec['revision_topics'][0]}",
                category="revision",
                priority=rec["priority"],
                is_completed=False,
            )
        )

    db.commit()
    return {
        "job_id": wf_id,
        "thread_id": thread_id,
        "status": "WAITING_FOR_REVIEW" if payload.require_faculty_approval else "COMPLETED",
        "recommendation_ids": created_rec_ids,
        "plan_id": plan.id,
    }


@router.get("/recommendations/jobs/{job_id}")
def get_recommendation_job(job_id: str, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    recs = db.query(LearningRecommendation).filter(LearningRecommendation.workflow_id == job_id).all()
    return {
        "job_id": job_id,
        "count": len(recs),
        "all_approved": all(r.is_approved for r in recs) if recs else True,
    }


@router.post("/recommendations/{recommendation_id}/approve")
def approve_recommendation(
    recommendation_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    rec = db.query(LearningRecommendation).filter(LearningRecommendation.id == recommendation_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recommendation not found.")
    rec.is_approved = True
    try:
        _rec_graph.invoke(Command(resume={"action": "APPROVED"}), config={"configurable": {"thread_id": f"rec-{rec.workflow_id}"}})
    except Exception:
        pass
    db.commit()
    return {"id": rec.id, "is_approved": True}


@router.get("/learning-plans/me")
def get_my_learning_plan(
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    if not current_user.student_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
    plan = (
        db.query(LearningPlan)
        .filter(LearningPlan.student_id == current_user.student_profile.id)
        .order_by(LearningPlan.id.desc())
        .first()
    )
    if not plan:
        return {"plan_id": None, "items": [], "progress_pct": 0.0}
    items = db.query(LearningPlanItem).filter(LearningPlanItem.plan_id == plan.id).all()
    done = sum(1 for i in items if i.is_completed)
    return {
        "plan_id": plan.id,
        "progress_pct": round((done / len(items)) * 100.0, 2) if items else 0.0,
        "items": [
            {
                "id": i.id,
                "title": i.title,
                "category": i.category,
                "priority": i.priority,
                "is_completed": i.is_completed,
                "completed_at": i.completed_at,
            }
            for i in items
        ],
    }


@router.patch("/learning-plans/items/{item_id}")
def update_learning_plan_item(
    item_id: int,
    payload: PlanItemUpdateRequest,
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    item = db.query(LearningPlanItem).filter(LearningPlanItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learning plan item not found.")
    plan = db.query(LearningPlan).filter(LearningPlan.id == item.plan_id).first()
    if not current_user.student_profile or not plan or plan.student_id != current_user.student_profile.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized learning plan access.")

    item.is_completed = payload.is_completed
    item.completed_at = datetime.now(timezone.utc) if payload.is_completed else None
    db.add(
        LearningProgress(
            student_id=current_user.student_profile.id,
            item_id=item.id,
            note=payload.note,
            self_reported_completed=payload.is_completed,
        )
    )
    db.commit()
    return {
        "id": item.id,
        "is_completed": item.is_completed,
        "note": "Self-reported activity completion recorded; competency scores update only after new approved assessments.",
    }


# --- 5. PDF Reports & Formula-Safe CSV Exports ---

@router.post("/reports/generate", status_code=status.HTTP_202_ACCEPTED)
def generate_report(
    payload: ReportGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = current_user.role.name.lower()
    report_id = str(uuid.uuid4())

    if payload.report_type == "student_performance":
        if role == "student":
            if not current_user.student_profile:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")
            target_id = current_user.student_profile.id
        else:
            if not payload.target_id:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="target_id (student_id) required.")
            target_id = payload.target_id
        sp = db.query(StudentProfile).options(joinedload(StudentProfile.user)).filter(StudentProfile.id == target_id).first()
        if not sp:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
        ov = compute_student_overview(db, sp.id)
        comps, gaps = compute_student_competencies_and_gaps(db, sp.id, persist=False)
        recs = [
            {"priority": r.priority, "measurable_objective": r.measurable_objective}
            for r in db.query(LearningRecommendation).filter(LearningRecommendation.student_id == sp.id, LearningRecommendation.is_approved.is_(True)).all()
        ]
        pdf_bytes = build_student_performance_pdf(report_id, sp.user.full_name, sp.roll_number, ov, comps, gaps, recs)
    else:
        if role == "student":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Students cannot generate faculty class reports.")
        if not payload.target_id:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="target_id (course_id) required.")
        target_id = payload.target_id
        course = db.query(Course).filter(Course.id == target_id).first()
        if not course:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
        _verify_faculty_owns_course(course, current_user)
        stats = compute_course_analytics(db, course.id)
        pdf_bytes = build_faculty_class_pdf(report_id, course.code, course.title, stats)

    file_path = write_pdf_file(pdf_bytes, REPORTS_DIR / f"{payload.report_type}_{report_id}.pdf")
    job = ReportJob(
        id=report_id,
        report_type=payload.report_type,
        requested_by_user_id=current_user.id,
        target_id=target_id,
        status="COMPLETED",
        file_path=str(file_path),
    )
    db.add(job)
    db.add(AuditLog(user_id=current_user.id, event_type="report.generate", status="success", details=f"report_id={report_id}, type={payload.report_type}"))
    db.commit()
    return {"job_id": report_id, "report_id": report_id, "status": "COMPLETED"}


@router.get("/reports/jobs/{job_id}")
def get_report_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(ReportJob).filter(ReportJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report job not found.")
    if current_user.role.name.lower() == "student" and job.requested_by_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized report access.")
    return {"job_id": job.id, "report_type": job.report_type, "status": job.status, "created_at": job.created_at}


@router.get("/reports/{report_id}/download")
def download_report_pdf(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(ReportJob).filter(ReportJob.id == report_id).first()
    if not job or not job.file_path or not Path(job.file_path).exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report file not found.")
    if current_user.role.name.lower() == "student" and job.requested_by_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unauthorized report download.")

    db.add(ReportExport(export_type="pdf_download", requested_by_user_id=current_user.id, target_id=job.target_id, row_count=1))
    db.commit()
    return Response(
        content=Path(job.file_path).read_bytes(),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={job.report_type}_{report_id[:8]}.pdf"},
    )


@router.get("/exports/assessments/{assessment_id}/csv")
def export_assessment_results_csv(
    assessment_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    a = db.query(Assessment).options(joinedload(Assessment.course)).filter(Assessment.id == assessment_id).first()
    if not a:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found.")
    _verify_faculty_owns_course(a.course, current_user)

    evals = (
        db.query(AIEvaluation)
        .filter(AIEvaluation.assessment_id == assessment_id, AIEvaluation.approval_status == "APPROVED", AIEvaluation.is_published.is_(True))
        .all()
    )
    by_student: Dict[int, List[AIEvaluation]] = {}
    for ev in evals:
        by_student.setdefault(ev.student_id, []).append(ev)

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["assessment_id", "student_id", "roll_number", "student_name", "awarded_marks", "max_marks", "percentage", "pass_status"])
    writer.writeheader()
    row_count = 0
    for sid, ev_list in by_student.items():
        sp = db.query(StudentProfile).options(joinedload(StudentProfile.user)).filter(StudentProfile.id == sid).first()
        aw = round(sum(e.final_marks for e in ev_list), 2)
        mx = round(sum(e.max_marks for e in ev_list), 2)
        pct = round((aw / mx) * 100.0, 2) if mx > 0 else 0.0
        writer.writerow({
            "assessment_id": assessment_id,
            "student_id": sid,
            "roll_number": sanitize_csv_cell(sp.roll_number if sp else ""),
            "student_name": sanitize_csv_cell(sp.user.full_name if (sp and sp.user) else ""),
            "awarded_marks": aw,
            "max_marks": mx,
            "percentage": pct,
            "pass_status": "PASS" if pct >= 40.0 else "NEEDS_SUPPORT",
        })
        row_count += 1

    db.add(ReportExport(export_type="assessment_csv", requested_by_user_id=current_user.id, target_id=assessment_id, row_count=row_count))
    db.add(AuditLog(user_id=current_user.id, event_type="export.assessment_csv", status="success", details=f"assessment_id={assessment_id}, rows={row_count}"))
    db.commit()
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=assessment_{assessment_id}_results.csv"},
    )


@router.get("/exports/courses/{course_id}/csv")
def export_course_performance_csv(
    course_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    _verify_faculty_owns_course(course, current_user)

    data = faculty_course_students_analytics(course_id, current_user, db)["students"]
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=["course_id", "student_id", "roll_number", "full_name", "assessments_evaluated", "average_percentage"])
    writer.writeheader()
    for row in data:
        writer.writerow({
            "course_id": course_id,
            "student_id": row["student_id"],
            "roll_number": sanitize_csv_cell(row["roll_number"]),
            "full_name": sanitize_csv_cell(row["full_name"]),
            "assessments_evaluated": row["assessments_evaluated"],
            "average_percentage": row["average_percentage"] if row["average_percentage"] is not None else "",
        })
    db.add(ReportExport(export_type="course_csv", requested_by_user_id=current_user.id, target_id=course_id, row_count=len(data)))
    db.commit()
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=course_{course_id}_performance.csv"},
    )
