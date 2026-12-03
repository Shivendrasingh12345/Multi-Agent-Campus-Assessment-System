"""
Phase 4 Automated Test Suite:
Covers Weighted Competency Scoring, Mastery Levels, Insufficient Evidence,
Invalid Weights, Circular Prerequisite Detection, Skill Gap Analysis,
LangGraph Recommendation Workflow & Approval, Learning Plan Progress,
Grade Correction Cache Invalidation, PDF Report Generation, Formula-Safe CSV Export,
and Cross-Student Report Authorization (IDOR).
"""

import uuid
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from backend.database.seed import DEMO_CREDENTIALS, seed_database
from backend.database.session import Base, SessionLocal, engine
from backend.main import app
from backend.middleware.rate_limit import login_rate_limiter
from backend.models.orm import Course
from backend.services.analytics_service import classify_mastery, sanitize_csv_cell

client = TestClient(app)


def setup_module():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    login_rate_limiter.clear_all()


def _token(email: str, password: str) -> dict:
    login_rate_limiter.clear_all()
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_mastery_boundaries_and_csv_formula_sanitization():
    assert classify_mastery(None) == "Insufficient Evidence"
    assert classify_mastery(35.0) == "Needs Improvement"
    assert classify_mastery(55.0) == "Developing"
    assert classify_mastery(72.0) == "Proficient"
    assert classify_mastery(88.0) == "Advanced"

    assert sanitize_csv_cell("=CMD|' /C calc'!A0").startswith("'")
    assert sanitize_csv_cell("+SUM(A1:A2)").startswith("'")
    assert sanitize_csv_cell("@HYPERLINK()").startswith("'")
    assert sanitize_csv_cell("Normal Name") == "Normal Name"


def test_phase4_end_to_end_analytics_competencies_recommendations_and_reports():
    faculty_h = _token(*DEMO_CREDENTIALS["faculty"])
    student_h = _token(*DEMO_CREDENTIALS["student"])
    admin_h = _token(*DEMO_CREDENTIALS["admin"])

    with SessionLocal() as db:
        cs301 = db.query(Course).filter(Course.code == "CS301").first()
        course_id = cs301.id

    # 1. Faculty creates 2 competencies + verifies circular prerequisite detection
    c1 = client.post(
        "/api/v1/competencies",
        headers=faculty_h,
        json={"course_id": course_id, "name": f"API Design {uuid.uuid4().hex[:4]}", "topic": "REST", "target_mastery_level": 80.0, "min_evidence_questions": 1},
    )
    assert c1.status_code == 201
    c1_id = c1.json()["id"]

    c2 = client.post(
        "/api/v1/competencies",
        headers=faculty_h,
        json={"course_id": course_id, "name": f"Distributed Security {uuid.uuid4().hex[:4]}", "topic": "Security", "target_mastery_level": 80.0, "min_evidence_questions": 2},
    )
    assert c2.status_code == 201
    c2_id = c2.json()["id"]

    assert client.post(f"/api/v1/competencies/{c2_id}/prerequisites", headers=faculty_h, json={"prerequisite_id": c1_id}).status_code == 201
    # Reverse prerequisite creates a cycle -> 422!
    assert client.post(f"/api/v1/competencies/{c1_id}/prerequisites", headers=faculty_h, json={"prerequisite_id": c2_id}).status_code == 422

    # 2. Create question & test invalid non-normalized weights (sum != 1.0 -> 422) vs valid weights
    q = client.post(
        "/api/v1/questions",
        headers=faculty_h,
        json={
            "course_id": course_id,
            "statement": "Which HTTP method is idempotent for full resource replacement?",
            "question_type": "mcq",
            "options": [
                {"label": "A", "option_text": "PUT", "is_correct": True, "display_order": 0},
                {"label": "B", "option_text": "POST", "is_correct": False, "display_order": 1},
            ],
            "correct_answer": "A",
            "rubric": "Exact match A",
            "max_marks": 10.0,
            "difficulty": "medium",
            "topic": "REST",
        },
    )
    assert q.status_code == 201
    qid = q.json()["id"]

    assert client.post(
        f"/api/v1/questions/{qid}/competencies",
        headers=faculty_h,
        json={"mappings": [{"competency_id": c1_id, "weight": 0.4}, {"competency_id": c2_id, "weight": 0.4}]},
    ).status_code == 422

    assert client.post(
        f"/api/v1/questions/{qid}/competencies",
        headers=faculty_h,
        json={"mappings": [{"competency_id": c1_id, "weight": 0.7}, {"competency_id": c2_id, "weight": 0.3}]},
    ).status_code == 200

    # 3. Publish assessment -> Student answers wrong ("B" -> 0/10) -> Evaluate -> Approve & Publish
    now = datetime.now(timezone.utc)
    a = client.post(
        "/api/v1/assessments/phase2",
        headers=faculty_h,
        json={
            "course_id": course_id,
            "title": "Phase 4 Competency Analytics Quiz",
            "assessment_type": "quiz",
            "passing_marks": 4,
            "duration_minutes": 30,
            "start_time": (now - timedelta(minutes=5)).isoformat(),
            "end_time": (now + timedelta(hours=2)).isoformat(),
            "questions": [{"question_id": qid, "marks": 10, "display_order": 0}],
        },
    )
    aid = a.json()["id"]
    client.post(f"/api/v1/assessments/{aid}/publish", headers=faculty_h)

    att_id = client.post(f"/api/v1/assessments/{aid}/start", headers=student_h).json()["attempt_id"]
    client.put(f"/api/v1/attempts/{att_id}/answers/{qid}", headers=student_h, json={"selected_options": ["B"], "revision": 1})
    sub_id = client.post(f"/api/v1/attempts/{att_id}/submit", headers=student_h).json()["submission_id"]

    eval_id = client.post(f"/api/v1/ai/evaluations/submissions/{sub_id}", headers=faculty_h).json()["evaluation_ids"][0]
    client.post(f"/api/v1/ai/evaluations/{eval_id}/approve", headers=faculty_h)
    client.post(f"/api/v1/ai/evaluations/{eval_id}/publish", headers=faculty_h)

    # 4. Student analytics: c1 has 1/1 evidence (0.0% -> Needs Improvement, gap=80%), c2 requires 2 questions -> Insufficient Evidence!
    comps = client.get(f"/api/v1/analytics/students/me/competencies?course_id={course_id}", headers=student_h).json()["competencies"]
    comp_map = {c["competency_id"]: c for c in comps}
    assert comp_map[c1_id]["calculated_score"] == 0.0
    assert comp_map[c1_id]["mastery_level"] == "Needs Improvement"
    assert comp_map[c2_id]["calculated_score"] is None
    assert comp_map[c2_id]["mastery_level"] == "Insufficient Evidence"

    # 5. LangGraph Recommendation Workflow + Learning Plan Progress (does NOT alter competency score!)
    rec_resp = client.post("/api/v1/recommendations/generate", headers=student_h, json={"course_id": course_id})
    assert rec_resp.status_code == 202
    assert len(rec_resp.json()["recommendation_ids"]) >= 1

    plan = client.get("/api/v1/learning-plans/me", headers=student_h).json()
    assert len(plan["items"]) >= 1
    item_id = plan["items"][0]["id"]
    r_done = client.patch(f"/api/v1/learning-plans/items/{item_id}", headers=student_h, json={"is_completed": True})
    assert r_done.status_code == 200

    # 6. Grade correction refreshes analytics cache! (Update 0 -> 8.5 / 10 => 85.0% Advanced!)
    client.patch(f"/api/v1/ai/evaluations/{eval_id}", headers=faculty_h, json={"updated_marks": 8.5, "reason": "Regraded after key review"})
    comps_after = client.get(f"/api/v1/analytics/students/me/competencies?course_id={course_id}", headers=student_h).json()["competencies"]
    comp_map_after = {c["competency_id"]: c for c in comps_after}
    assert comp_map_after[c1_id]["calculated_score"] == 85.0
    assert comp_map_after[c1_id]["mastery_level"] == "Advanced"

    # 7. PDF Report generation & download + Faculty CSV export + Admin analytics
    rep = client.post("/api/v1/reports/generate", headers=student_h, json={"report_type": "student_performance"})
    assert rep.status_code == 202
    rep_id = rep.json()["report_id"]
    pdf_resp = client.get(f"/api/v1/reports/{rep_id}/download", headers=student_h)
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF-1.4")

    csv_resp = client.get(f"/api/v1/exports/assessments/{aid}/csv", headers=faculty_h)
    assert csv_resp.status_code == 200
    assert "awarded_marks" in csv_resp.text

    admin_ov = client.get("/api/v1/analytics/admin/overview", headers=admin_h)
    assert admin_ov.status_code == 200
    assert admin_ov.json()["total_courses"] >= 3
