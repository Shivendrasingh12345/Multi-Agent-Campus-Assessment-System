"""
Comprehensive Phase 2 Backend Test Suite:
Covers Course Management, Question Bank + CSV Import + Versioning Immutability,
Assessment Lifecycle, Server-Authoritative Timer, Autosave (Out-of-Order & Duplicate),
Manual & Automatic Timeout Submission, Answer-Key Leakage Prevention, Ownership & IDOR.
"""

import uuid
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from backend.core.security import hash_password
from backend.database.seed import DEMO_CREDENTIALS, seed_database
from backend.database.session import Base, SessionLocal, engine
from backend.main import app
from backend.middleware.rate_limit import login_rate_limiter
from backend.models.orm import (
    AssessmentAttempt,
    Department,
    FacultyProfile,
    Role,
    StudentProfile,
    User,
)
from backend.services.auto_submit_worker import finalize_expired_attempts

client = TestClient(app)


def setup_module():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
        # Ensure a second student exists for cross-student IDOR tests
        if not db.query(User).filter(User.email == "student2.demo@campus.edu").first():
            s_role = db.query(Role).filter(Role.name == "student").first()
            cse = db.query(Department).filter(Department.code == "CSE").first()
            u2 = User(
                email="student2.demo@campus.edu",
                password_hash=hash_password("Student@123"),
                full_name="Riya Verma (Demo Student 2)",
                role_id=s_role.id,
                is_active=True,
            )
            db.add(u2)
            db.flush()
            db.add(
                StudentProfile(
                    user_id=u2.id,
                    department_id=cse.id,
                    roll_number="CSE2023002",
                    semester=6,
                    cgpa=8.8,
                    attendance_rate=92.0,
                )
            )
            db.commit()
    login_rate_limiter.clear_all()


def _token(email: str, password: str) -> dict:
    login_rate_limiter.clear_all()
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_full_phase2_end_to_end_workflow():
    admin_h = _token(*DEMO_CREDENTIALS["admin"])
    faculty_h = _token(*DEMO_CREDENTIALS["faculty"])
    student_h = _token(*DEMO_CREDENTIALS["student"])
    student2_h = _token("student2.demo@campus.edu", "Student@123")

    with SessionLocal() as db:
        cse_id = db.query(Department).filter(Department.code == "CSE").first().id
        fac_id = db.query(FacultyProfile).filter(FacultyProfile.employee_code == "FAC-CSE-101").first().id
        stu_id = db.query(StudentProfile).filter(StudentProfile.roll_number == "CSE2023001").first().id

    # 1-3. Admin creates course, assigns faculty, enrolls student
    r_course = client.post(
        "/api/v1/courses",
        headers=admin_h,
        json={
            "code": f"CS{uuid.uuid4().hex[:5].upper()}",
            "title": "Distributed Systems Assessment Lab",
            "description": "Phase 2 E2E test course",
            "credits": 4,
            "semester": "Spring 2026",
            "department_id": cse_id,
            "faculty_id": fac_id,
        },
    )
    assert r_course.status_code == 201
    course_id = r_course.json()["id"]

    r_enr = client.post(f"/api/v1/courses/{course_id}/enrollments", headers=admin_h, json={"student_id": stu_id})
    assert r_enr.status_code == 201

    # 4-5. Faculty creates questions (MCQ + Coding); Student is blocked from question bank
    assert client.get("/api/v1/questions", headers=student_h).status_code == 403

    r_q1 = client.post(
        "/api/v1/questions",
        headers=faculty_h,
        json={
            "course_id": course_id,
            "statement": "Which theorem states consistency, availability, and partition tolerance trade-offs?",
            "question_type": "mcq",
            "options": [
                {"label": "A", "option_text": "CAP Theorem", "is_correct": True, "display_order": 0},
                {"label": "B", "option_text": "Bayes Theorem", "is_correct": False, "display_order": 1},
            ],
            "correct_answer": "A",
            "rubric": "Must select A",
            "max_marks": 5,
            "difficulty": "easy",
            "topic": "Distributed Systems",
            "tags": ["cap", "theory"],
        },
    )
    assert r_q1.status_code == 201
    q1_id = r_q1.json()["id"]

    r_q2 = client.post(
        "/api/v1/questions",
        headers=faculty_h,
        json={
            "course_id": course_id,
            "statement": "Write a Python function to reverse a string (stored securely, not executed).",
            "question_type": "coding",
            "correct_answer": "def rev(s): return s[::-1]",
            "rubric": "Correct slice or loop implementation",
            "max_marks": 10,
            "difficulty": "medium",
            "topic": "Coding",
            "tags": ["python"],
        },
    )
    assert r_q2.status_code == 201
    q2_id = r_q2.json()["id"]

    # CSV import validation
    csv_body = (
        "course_id,statement,question_type,options_json,correct_answer,rubric,max_marks,difficulty,topic,tags\n"
        f'{course_id},"True or False: Raft is a consensus algorithm.",true_false,"[]","True","Exact match",2,easy,"Consensus","raft"\n'
    )
    r_imp = client.post(
        "/api/v1/questions/import",
        headers=faculty_h,
        files={"file": ("questions.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    assert r_imp.status_code == 201
    assert r_imp.json()["imported_count"] == 1

    # 6-7. Faculty creates assessment (validating invalid dates & passing_marks > total_marks)
    now = datetime.now(timezone.utc)
    r_bad_dates = client.post(
        "/api/v1/assessments/phase2",
        headers=faculty_h,
        json={
            "course_id": course_id,
            "title": "Invalid Window Exam",
            "start_time": (now + timedelta(hours=2)).isoformat(),
            "end_time": (now + timedelta(hours=1)).isoformat(),
            "duration_minutes": 30,
        },
    )
    assert r_bad_dates.status_code == 422

    r_assess = client.post(
        "/api/v1/assessments/phase2",
        headers=faculty_h,
        json={
            "course_id": course_id,
            "title": "Phase 2 Live Timed Midterm",
            "instructions": "Answer all questions before the timer ends.",
            "assessment_type": "midterm",
            "passing_marks": 6,
            "duration_minutes": 45,
            "start_time": (now - timedelta(minutes=5)).isoformat(),
            "end_time": (now + timedelta(hours=2)).isoformat(),
            "max_attempts": 2,
            "questions": [
                {"question_id": q1_id, "marks": 5, "display_order": 0},
                {"question_id": q2_id, "marks": 10, "display_order": 1},
            ],
        },
    )
    assert r_assess.status_code == 201
    assert r_assess.json()["total_marks"] == 15.0
    assessment_id = r_assess.json()["id"]

    # Publish assessment
    r_pub = client.post(f"/api/v1/assessments/{assessment_id}/publish", headers=faculty_h)
    assert r_pub.status_code == 200
    assert r_pub.json()["publication_status"] == "active"

    # Editing question q1 AFTER publication creates v2, leaving published assessment snapshot at v1!
    r_q1_upd = client.patch(
        f"/api/v1/questions/{q1_id}",
        headers=faculty_h,
        json={"statement": "UPDATED v2 statement that must not alter published exam!"},
    )
    assert r_q1_upd.status_code == 200
    assert r_q1_upd.json()["version"] == 2

    # Editing published assessment itself is blocked (409)
    assert client.patch(f"/api/v1/assessments/{assessment_id}", headers=faculty_h, json={"title": "Tampered"}).status_code == 409

    # 8-10. Student starts assessment (Unenrolled student2 is blocked with 403!)
    assert client.post(f"/api/v1/assessments/{assessment_id}/start", headers=student2_h).status_code == 403

    r_start = client.post(f"/api/v1/assessments/{assessment_id}/start", headers=student_h)
    assert r_start.status_code == 200
    attempt_id = r_start.json()["attempt_id"]
    assert r_start.json()["remaining_seconds"] > 0

    # Calling start again resumes the SAME active attempt (duplicate attempt prevention)
    r_resume = client.post(f"/api/v1/assessments/{assessment_id}/start", headers=student_h)
    assert r_resume.json()["attempt_id"] == attempt_id

    # Verify student questions NEVER leak correct_answer, rubric, or is_correct AND preserve v1 immutable snapshot
    r_qs = client.get(f"/api/v1/attempts/{attempt_id}/questions", headers=student_h)
    assert r_qs.status_code == 200
    qs_payload = r_qs.json()
    assert len(qs_payload) == 2
    assert "CAP" not in qs_payload[0]["statement"] or "UPDATED v2" not in qs_payload[0]["statement"]
    assert qs_payload[0]["version"] == 1
    assert "correct_answer" not in qs_payload[0]
    assert "rubric" not in qs_payload[0]
    for opt in qs_payload[0]["options"]:
        assert "is_correct" not in opt

    # 11-12. Autosave answers + Out-of-order stale revision protection
    r_save2 = client.put(
        f"/api/v1/attempts/{attempt_id}/answers/{q1_id}",
        headers=student_h,
        json={"selected_options": ["A"], "is_marked_for_review": True, "revision": 2},
    )
    assert r_save2.status_code == 200
    assert r_save2.json()["status"] == "saved"

    # Stale revision 1 must be ignored
    r_stale = client.put(
        f"/api/v1/attempts/{attempt_id}/answers/{q1_id}",
        headers=student_h,
        json={"selected_options": ["B"], "is_marked_for_review": False, "revision": 1},
    )
    assert r_stale.status_code == 200
    assert r_stale.json()["status"] == "ignored_stale"

    # 13-14. Refresh/reload restores saved answer "A" and remaining time
    r_qs_after = client.get(f"/api/v1/attempts/{attempt_id}/questions", headers=student_h).json()
    assert r_qs_after[0]["saved_selected_options"] == ["A"]
    assert r_qs_after[0]["is_marked_for_review"] is True

    # 20. Unauthorized student2 cannot read or submit student1's attempt
    assert client.get(f"/api/v1/attempts/{attempt_id}", headers=student2_h).status_code == 403
    assert client.post(f"/api/v1/attempts/{attempt_id}/submit", headers=student2_h).status_code == 403

    # 15-16. Manual submission + idempotency + lock check
    r_sub = client.post(f"/api/v1/attempts/{attempt_id}/submit", headers=student_h)
    assert r_sub.status_code == 200
    receipt = r_sub.json()
    assert receipt["receipt_code"].startswith("RCPT-")
    assert receipt["answered_questions"] == 1
    assert receipt["unanswered_questions"] == 1

    # Duplicate submission returns identical receipt idempotently
    r_sub_dup = client.post(f"/api/v1/attempts/{attempt_id}/submit", headers=student_h)
    assert r_sub_dup.json()["receipt_code"] == receipt["receipt_code"]

    # 19. Modifying answer after submission is rejected (409)
    r_after_lock = client.put(
        f"/api/v1/attempts/{attempt_id}/answers/{q1_id}",
        headers=student_h,
        json={"selected_options": ["B"], "revision": 3},
    )
    assert r_after_lock.status_code == 409

    # 17. Faculty views submissions & exports CSV
    r_fsubs = client.get(f"/api/v1/assessments/{assessment_id}/submissions", headers=faculty_h)
    assert r_fsubs.status_code == 200
    assert len(r_fsubs.json()) == 1

    r_csv = client.get(f"/api/v1/assessments/{assessment_id}/submissions/export", headers=faculty_h)
    assert r_csv.status_code == 200
    assert "receipt_code" in r_csv.text

    # 18. Second attempt auto-submitted after timeout using controlled clock!
    r_start2 = client.post(f"/api/v1/assessments/{assessment_id}/start", headers=student_h)
    assert r_start2.status_code == 200
    att2_id = r_start2.json()["attempt_id"]
    future_clock = datetime.now(timezone.utc) + timedelta(hours=3)
    with SessionLocal() as db:
        finalized = finalize_expired_attempts(db, now_utc=future_clock)
        assert finalized >= 1
        att2 = db.query(AssessmentAttempt).filter(AssessmentAttempt.id == att2_id).first()
        assert att2.status == "AUTO_SUBMITTED"

    # Attempt limit (max_attempts=2) prevents 3rd attempt
    assert client.post(f"/api/v1/assessments/{assessment_id}/start", headers=student_h).status_code == 403

    # Safe archival of referenced question
    r_del = client.delete(f"/api/v1/questions/{q1_id}", headers=faculty_h)
    assert r_del.status_code == 200
    assert r_del.json()["status"] == "archived"
    assert r_del.json()["referenced_in_assessments"] is True
