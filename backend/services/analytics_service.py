"""
Phase 4 Academic Analytics, Weighted Competency Scoring, Skill Gap Detection,
Circular Prerequisite Prevention, Cache Management, and CSV Formula-Injection Defense.

Strictly uses ONLY faculty-approved AND published evaluations (`approval_status == 'APPROVED'`
and `is_published == True`) for official student analytics.
"""

import statistics
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from ..models.ai_orm import AIEvaluation
from ..models.analytics_orm import (
    AnalyticsSnapshot,
    Competency,
    CompetencyEvidence,
    CompetencyPrerequisite,
    CompetencyScoreSnapshot,
    QuestionCompetencyMapping,
    SkillGapRecord,
)
from ..models.orm import (
    Assessment,
    AssessmentQuestion,
    AssessmentSubmission,
    Course,
    Enrollment,
    Question,
    StudentProfile,
)

# Role-aware, resource-aware in-memory analytics cache (invalidated on grade publish/correction)
_ANALYTICS_CACHE: Dict[str, Dict[str, Any]] = {}


def invalidate_analytics_cache(db: Optional[Session] = None) -> None:
    _ANALYTICS_CACHE.clear()
    if db is not None:
        db.query(AnalyticsSnapshot).filter(AnalyticsSnapshot.is_stale.is_(False)).update({"is_stale": True})
        db.commit()


def sanitize_csv_cell(value: Any) -> str:
    """Prevents CSV formula injection (=, +, -, @, tab, CR) in exported spreadsheets."""
    s = "" if value is None else str(value)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def classify_mastery(score: Optional[float]) -> str:
    if score is None:
        return "Insufficient Evidence"
    if score >= 80.0:
        return "Advanced"
    if score >= 60.0:
        return "Proficient"
    if score >= 40.0:
        return "Developing"
    return "Needs Improvement"


def classify_skill_gap_priority(gap: float, has_sufficient_evidence: bool) -> str:
    if not has_sufficient_evidence:
        return "Low"
    if gap >= 35.0:
        return "Critical"
    if gap >= 20.0:
        return "High"
    if gap >= 10.0:
        return "Medium"
    if gap > 0.0:
        return "Low"
    return "No significant gap"


def has_circular_prerequisite(db: Session, competency_id: int, new_prereq_id: int) -> bool:
    """DFS cycle detector preventing circular competency prerequisites."""
    if competency_id == new_prereq_id:
        return True
    edges = db.query(CompetencyPrerequisite).all()
    adj: Dict[int, List[int]] = defaultdict(list)
    for e in edges:
        adj[e.competency_id].append(e.prerequisite_id)
    adj[competency_id].append(new_prereq_id)

    visited: Set[int] = set()
    stack = [new_prereq_id]
    while stack:
        curr = stack.pop()
        if curr == competency_id:
            return True
        if curr not in visited:
            visited.add(curr)
            stack.extend(adj.get(curr, []))
    return False


def _published_student_evals(db: Session, student_id: int, course_id: Optional[int] = None) -> List[AIEvaluation]:
    q = db.query(AIEvaluation).filter(
        AIEvaluation.student_id == student_id,
        AIEvaluation.approval_status == "APPROVED",
        AIEvaluation.is_published.is_(True),
    )
    if course_id is not None:
        assess_ids = [a.id for a in db.query(Assessment).filter(Assessment.course_id == course_id).all()]
        if not assess_ids:
            return []
        q = q.filter(AIEvaluation.assessment_id.in_(assess_ids))
    return q.all()


def compute_student_overview(db: Session, student_id: int, course_id: Optional[int] = None) -> Dict[str, Any]:
    cache_key = f"student:{student_id}:course:{course_id}"
    if cache_key in _ANALYTICS_CACHE:
        return _ANALYTICS_CACHE[cache_key]

    evals = _published_student_evals(db, student_id, course_id=course_id)
    by_assess: Dict[int, Tuple[float, float]] = {}
    for ev in evals:
        aw, mx = by_assess.get(ev.assessment_id, (0.0, 0.0))
        by_assess[ev.assessment_id] = (aw + ev.final_marks, mx + ev.max_marks)

    percentages = [
        round((aw / mx) * 100.0, 2) for aw, mx in by_assess.values() if mx > 0.0
    ]

    if not percentages:
        result = {
            "student_id": student_id,
            "assessments_evaluated": 0,
            "average_percentage": None,
            "median_percentage": None,
            "highest_percentage": None,
            "lowest_percentage": None,
            "std_dev": None,
            "pass_percentage": None,
            "improvement_delta": None,
            "data_status": "Insufficient published assessment history",
            "calculated_at": datetime.now(timezone.utc).isoformat(),
        }
        _ANALYTICS_CACHE[cache_key] = result
        return result

    avg_pct = round(sum(percentages) / len(percentages), 2)
    med_pct = round(statistics.median(percentages), 2)
    std_pct = round(statistics.pstdev(percentages), 2) if len(percentages) > 1 else 0.0
    pass_cnt = sum(1 for p in percentages if p >= 40.0)
    pass_pct = round((pass_cnt / len(percentages)) * 100.0, 2)
    improvement = round(percentages[-1] - percentages[0], 2) if len(percentages) >= 2 else None

    result = {
        "student_id": student_id,
        "assessments_evaluated": len(percentages),
        "average_percentage": avg_pct,
        "median_percentage": med_pct,
        "highest_percentage": max(percentages),
        "lowest_percentage": min(percentages),
        "std_dev": std_pct,
        "pass_percentage": pass_pct,
        "improvement_delta": improvement,
        "data_status": "OK",
        "calculated_at": datetime.now(timezone.utc).isoformat(),
    }
    _ANALYTICS_CACHE[cache_key] = result
    return result


def compute_student_competencies_and_gaps(
    db: Session,
    student_id: int,
    course_id: Optional[int] = None,
    persist: bool = True,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Competency Score = 100 * Sum(weight * awarded_marks) / Sum(weight * max_marks)
    Skill Gap = max(0, target_score - current_score)
    Displays 'Insufficient Evidence' instead of 0% when evidence < min_evidence_questions.
    """
    enrolled_course_ids = [
        e.course_id for e in db.query(Enrollment).filter(Enrollment.student_id == student_id).all()
    ]
    if course_id is not None:
        target_courses = [course_id] if course_id in enrolled_course_ids else [course_id]
    else:
        target_courses = enrolled_course_ids

    if not target_courses:
        return [], []

    comps = (
        db.query(Competency)
        .filter(Competency.course_id.in_(target_courses), Competency.is_active.is_(True))
        .all()
    )
    evals = _published_student_evals(db, student_id, course_id=course_id)
    eval_by_qid: Dict[int, List[AIEvaluation]] = defaultdict(list)
    for ev in evals:
        eval_by_qid[ev.question_id].append(ev)

    comp_results: List[Dict[str, Any]] = []
    gap_results: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)

    for comp in comps:
        mappings = (
            db.query(QuestionCompetencyMapping)
            .filter(QuestionCompetencyMapping.competency_id == comp.id)
            .all()
        )
        weighted_awarded = 0.0
        weighted_max = 0.0
        contrib_questions = 0
        contrib_assessments: Set[int] = set()
        evidence_rows = []

        for m in mappings:
            for ev in eval_by_qid.get(m.question_id, []):
                if ev.max_marks > 0:
                    weighted_awarded += m.weight * ev.final_marks
                    weighted_max += m.weight * ev.max_marks
                    contrib_questions += 1
                    contrib_assessments.add(ev.assessment_id)
                    evidence_rows.append((ev.assessment_id, ev.question_id, m.weight, ev.final_marks, ev.max_marks))

        sufficient = contrib_questions >= comp.min_evidence_questions and weighted_max > 0.0
        score = round(100.0 * weighted_awarded / weighted_max, 2) if sufficient else None
        mastery = classify_mastery(score)
        coverage = round(min(1.0, contrib_questions / max(1, len(mappings))), 2) if mappings else 0.0

        comp_entry = {
            "student_id": student_id,
            "competency_id": comp.id,
            "competency_name": comp.name,
            "course_id": comp.course_id,
            "topic": comp.topic,
            "calculated_score": score,
            "target_score": comp.target_mastery_level,
            "mastery_level": mastery,
            "contributing_questions": contrib_questions,
            "contributing_assessments": len(contrib_assessments),
            "evidence_coverage": coverage,
            "algorithm_version": "comp-v1.0",
            "calculated_at": now.isoformat(),
        }
        comp_results.append(comp_entry)

        if persist:
            snap = CompetencyScoreSnapshot(
                student_id=student_id,
                competency_id=comp.id,
                calculated_score=score,
                target_score=comp.target_mastery_level,
                mastery_level=mastery,
                contributing_questions=contrib_questions,
                contributing_assessments=len(contrib_assessments),
                evidence_coverage=coverage,
                calculated_at=now,
            )
            db.add(snap)
            db.flush()
            for aid, qid, w, aw, mx in evidence_rows:
                db.add(CompetencyEvidence(snapshot_id=snap.id, assessment_id=aid, question_id=qid, weight=w, awarded_marks=aw, max_marks=mx))

        gap_val = round(max(0.0, comp.target_mastery_level - score), 2) if score is not None else 0.0
        priority = classify_skill_gap_priority(gap_val, sufficient)
        explanation = (
            f"Observed score {score}% vs target {comp.target_mastery_level}% across {contrib_questions} question(s)."
            if sufficient
            else f"Insufficient assessment evidence ({contrib_questions}/{comp.min_evidence_questions} required questions)."
        )
        gap_entry = {
            "student_id": student_id,
            "competency_id": comp.id,
            "competency_name": comp.name,
            "topic": comp.topic,
            "current_score": score,
            "target_score": comp.target_mastery_level,
            "gap_value": gap_val,
            "priority": priority,
            "sufficient_evidence": sufficient,
            "explanation": explanation,
        }
        gap_results.append(gap_entry)

        if persist:
            db.add(
                SkillGapRecord(
                    student_id=student_id,
                    competency_id=comp.id,
                    current_score=score,
                    target_score=comp.target_mastery_level,
                    gap_value=gap_val,
                    priority=priority,
                    explanation=explanation,
                    calculated_at=now,
                )
            )

    if persist:
        db.commit()
    return comp_results, gap_results


def compute_course_analytics(db: Session, course_id: int) -> Dict[str, Any]:
    enrolled = db.query(Enrollment).filter(Enrollment.course_id == course_id).all()
    assessments = db.query(Assessment).filter(Assessment.course_id == course_id).all()
    assess_ids = [a.id for a in assessments]
    subs = db.query(AssessmentSubmission).filter(AssessmentSubmission.assessment_id.in_(assess_ids)).all() if assess_ids else []

    evals = (
        db.query(AIEvaluation)
        .filter(
            AIEvaluation.assessment_id.in_(assess_ids),
            AIEvaluation.approval_status == "APPROVED",
            AIEvaluation.is_published.is_(True),
        )
        .all()
        if assess_ids
        else []
    )
    by_student_assess: Dict[Tuple[int, int], Tuple[float, float]] = {}
    for ev in evals:
        key = (ev.student_id, ev.assessment_id)
        aw, mx = by_student_assess.get(key, (0.0, 0.0))
        by_student_assess[key] = (aw + ev.final_marks, mx + ev.max_marks)

    pcts = [round((aw / mx) * 100.0, 2) for aw, mx in by_student_assess.values() if mx > 0.0]
    possible_subs = len(enrolled) * len(assessments)
    participation = round((len(subs) / possible_subs) * 100.0, 2) if possible_subs > 0 else 0.0

    return {
        "course_id": course_id,
        "total_enrolled_students": len(enrolled),
        "total_assessments": len(assessments),
        "total_submissions": len(subs),
        "participation_rate_pct": participation,
        "class_average_pct": round(sum(pcts) / len(pcts), 2) if pcts else None,
        "median_pct": round(statistics.median(pcts), 2) if pcts else None,
        "pass_percentage": round((sum(1 for p in pcts if p >= 40.0) / len(pcts)) * 100.0, 2) if pcts else None,
        "calculated_at": datetime.now(timezone.utc).isoformat(),
    }


def compute_assessment_question_analytics(db: Session, assessment_id: int) -> List[Dict[str, Any]]:
    aqs = db.query(AssessmentQuestion).filter(AssessmentQuestion.assessment_id == assessment_id).all()
    evals = (
        db.query(AIEvaluation)
        .filter(
            AIEvaluation.assessment_id == assessment_id,
            AIEvaluation.approval_status == "APPROVED",
            AIEvaluation.is_published.is_(True),
        )
        .all()
    )
    by_qid: Dict[int, List[AIEvaluation]] = defaultdict(list)
    for ev in evals:
        by_qid[ev.question_id].append(ev)

    out = []
    for aq in aqs:
        q = db.query(Question).filter(Question.id == aq.question_id).first()
        q_evals = by_qid.get(aq.question_id, [])
        avg_score = round(sum(e.final_marks for e in q_evals) / len(q_evals), 2) if q_evals else None
        correct_rate = (
            round((sum(1 for e in q_evals if e.final_marks >= e.max_marks * 0.99) / len(q_evals)) * 100.0, 2)
            if q_evals
            else None
        )
        empirical_diff = (
            "hard" if (correct_rate is not None and correct_rate < 40.0)
            else ("medium" if (correct_rate is not None and correct_rate < 75.0)
                  else ("easy" if correct_rate is not None else "insufficient_data"))
        )
        out.append({
            "question_id": aq.question_id,
            "topic": q.topic if q else "General",
            "faculty_assigned_difficulty": q.difficulty if q else "medium",
            "empirical_difficulty": empirical_diff,
            "max_marks": aq.marks,
            "responses_graded": len(q_evals),
            "average_marks": avg_score,
            "correct_percentage": correct_rate,
            "flagged_for_review": bool(correct_rate is not None and correct_rate < 30.0 and len(q_evals) >= 3),
        })
    return out
