"""
Comprehensive Phase 1 Backend Test Suite:
Auth, Argon2, JWT expiration, Refresh Token Rotation, Logout/Revocation,
RBAC, Resource Ownership, Dashboards, DB Connectivity & Migrations.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from backend.core.config import get_settings
from backend.core.security import create_access_token
from backend.database.seed import DEMO_CREDENTIALS, seed_database
from backend.database.session import Base, SessionLocal, engine
from backend.main import app
from backend.middleware.rate_limit import login_rate_limiter
from backend.models.orm import Course

client = TestClient(app)
settings = get_settings()


def setup_module():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    login_rate_limiter.clear_all()


def _login(email: str, password: str):
    login_rate_limiter.clear_all()
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_health_and_ready_database_connectivity():
    assert client.get("/health").status_code == 200
    r_ready = client.get("/ready")
    assert r_ready.status_code == 200
    assert r_ready.json()["database"] == "connected"


def test_alembic_migrations_on_fresh_database(tmp_path: Path):
    root = Path(__file__).resolve().parent.parent
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "backend" / "alembic"))
    fresh_db = tmp_path / "migration_test.db"
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{fresh_db.as_posix()}")
    command.upgrade(cfg, "head")
    assert fresh_db.exists()


def test_successful_login_and_me():
    email, pwd = DEMO_CREDENTIALS["student"]
    r = _login(email, pwd)
    assert r.status_code == 200
    data = r.json()
    assert data["access_token"]
    assert data["user"]["role"] == "student"
    assert settings.refresh_cookie_name in r.cookies

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {data['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == email


def test_incorrect_password_and_unknown_user():
    email, _ = DEMO_CREDENTIALS["student"]
    assert _login(email, "WrongPassword!99").status_code == 401
    assert _login("nonexistent.user@campus.edu", "SomePass@123").status_code == 401


def test_expired_access_token_rejected():
    expired = create_access_token(
        user_id=1,
        email=DEMO_CREDENTIALS["student"][0],
        role="student",
        expires_delta=timedelta(seconds=-10),
    )
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401
    assert "expired" in r.json()["detail"].lower()


def test_refresh_token_rotation_and_logout_revocation():
    c = TestClient(app)
    email, pwd = DEMO_CREDENTIALS["student"]
    login_rate_limiter.clear_all()
    r_login = c.post("/api/v1/auth/login", json={"email": email, "password": pwd})
    assert r_login.status_code == 200
    old_refresh = r_login.cookies.get(settings.refresh_cookie_name)
    csrf1 = r_login.json()["csrf_token"]

    # Refresh rotates token
    r_ref = c.post("/api/v1/auth/refresh", headers={settings.csrf_header_name: csrf1})
    assert r_ref.status_code == 200
    new_refresh = r_ref.cookies.get(settings.refresh_cookie_name)
    csrf2 = r_ref.json()["csrf_token"]
    assert new_refresh and new_refresh != old_refresh

    # Logout revokes current refresh session
    r_out = c.post("/api/v1/auth/logout", headers={settings.csrf_header_name: csrf2})
    assert r_out.status_code == 200

    # Reusing revoked refresh token fails with 401
    c.cookies.set(settings.refresh_cookie_name, new_refresh, path="/api/v1/auth")
    c.cookies.set(settings.csrf_cookie_name, csrf2, path="/")
    r_reuse = c.post("/api/v1/auth/refresh", headers={settings.csrf_header_name: csrf2})
    assert r_reuse.status_code == 401


def test_unauthorized_api_access_rejected():
    assert client.get("/api/v1/students/dashboard").status_code == 401
    assert client.get("/api/v1/faculty/dashboard").status_code == 401
    assert client.get("/api/v1/courses").status_code == 401
    assert client.get("/api/v1/users/profile").status_code == 401


def test_student_dashboard_and_rbac_blocking_faculty_resources():
    email, pwd = DEMO_CREDENTIALS["student"]
    token = _login(email, pwd).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    r_dash = client.get("/api/v1/students/dashboard", headers=headers)
    assert r_dash.status_code == 200
    body = r_dash.json()
    assert len(body["enrolled_courses"]) >= 2
    assert body["assessment_status"]["total"] >= 2

    # Student cannot access faculty dashboard or create assessments
    assert client.get("/api/v1/faculty/dashboard", headers=headers).status_code == 403
    r_create = client.post(
        "/api/v1/assessments",
        headers=headers,
        json={
            "course_id": body["enrolled_courses"][0]["id"],
            "title": "Unauthorized Student Assessment",
            "due_date": (datetime.now(timezone.utc) + timedelta(days=5)).isoformat(),
        },
    )
    assert r_create.status_code == 403


def test_faculty_dashboard_and_unassigned_course_ownership():
    email, pwd = DEMO_CREDENTIALS["faculty"]
    token = _login(email, pwd).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    r_dash = client.get("/api/v1/faculty/dashboard", headers=headers)
    assert r_dash.status_code == 200
    body = r_dash.json()
    assert len(body["assigned_courses"]) >= 2
    assert body["total_enrolled_students"] >= 1

    # Faculty CAN create assessment for their own assigned course
    assigned_id = body["assigned_courses"][0]["id"]
    r_ok = client.post(
        "/api/v1/assessments",
        headers=headers,
        json={
            "course_id": assigned_id,
            "title": "Phase 1 Security Review Quiz",
            "assessment_type": "quiz",
            "max_score": 50,
            "due_date": (datetime.now(timezone.utc) + timedelta(days=4)).isoformat(),
        },
    )
    assert r_ok.status_code == 201

    # Faculty CANNOT create assessment for an unassigned course (EC305 belongs to another faculty)
    with SessionLocal() as db:
        ec_course = db.query(Course).filter(Course.code == "EC305").first()
        assert ec_course is not None
        unassigned_id = ec_course.id

    r_forbid = client.post(
        "/api/v1/assessments",
        headers=headers,
        json={
            "course_id": unassigned_id,
            "title": "Unauthorized Cross-Faculty Assessment",
            "assessment_type": "quiz",
            "max_score": 50,
            "due_date": (datetime.now(timezone.utc) + timedelta(days=4)).isoformat(),
        },
    )
    assert r_forbid.status_code == 403


def test_profile_update_and_invalid_input_handling():
    email, pwd = DEMO_CREDENTIALS["student"]
    token = _login(email, pwd).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Valid profile update
    r_upd = client.patch("/api/v1/users/profile", headers=headers, json={"phone": "+91-9999988888"})
    assert r_upd.status_code == 200
    assert r_upd.json()["phone"] == "+91-9999988888"

    # Attempting to self-assign admin role is forbidden by strict schema (extra="forbid" -> 422)
    r_esc = client.patch("/api/v1/users/profile", headers=headers, json={"role": "admin"})
    assert r_esc.status_code == 422

    # Invalid login payload
    assert client.post("/api/v1/auth/login", json={"email": "not-an-email", "password": "123"}).status_code == 422
