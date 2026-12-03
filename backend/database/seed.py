"""
Idempotent demonstration seed script for Phase 1 Foundation & Auth.
Creates roles, departments, demo Student/Faculty/Admin accounts (Argon2-hashed),
courses, enrollments, and sample assessments.
"""

from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from ..core.security import hash_password
from ..database.session import SessionLocal
from ..models.orm import (
    Assessment,
    Course,
    Department,
    Enrollment,
    FacultyProfile,
    Role,
    StudentProfile,
    User,
)

DEMO_CREDENTIALS = {
    "student": ("student.demo@campus.edu", "Student@123"),
    "faculty": ("faculty.demo@campus.edu", "Faculty@123"),
    "faculty_other": ("faculty.ece@campus.edu", "Faculty@123"),
    "admin": ("admin.demo@campus.edu", "Admin@123"),
}


def seed_database(db: Session) -> None:
    # 1. Roles
    role_defs = [
        ("student", "Student with access to personal dashboard, enrolled courses, and assessments"),
        ("faculty", "Faculty member managing assigned courses and assessments"),
        ("admin", "Administrator with full platform management privileges"),
    ]
    roles = {}
    for name, desc in role_defs:
        r = db.query(Role).filter(Role.name == name).first()
        if not r:
            r = Role(name=name, description=desc)
            db.add(r)
            db.flush()
        roles[name] = r

    # 2. Departments
    dept_defs = [
        ("CSE", "Computer Science & Engineering"),
        ("ECE", "Electronics & Communication Engineering"),
    ]
    depts = {}
    for code, name in dept_defs:
        d = db.query(Department).filter(Department.code == code).first()
        if not d:
            d = Department(code=code, name=name)
            db.add(d)
            db.flush()
        depts[code] = d

    # 3. Demo Users
    def get_or_create_user(email: str, password: str, full_name: str, role_name: str, phone: str, bio: str) -> User:
        u = db.query(User).filter(User.email == email).first()
        if not u:
            u = User(
                email=email,
                password_hash=hash_password(password),
                full_name=full_name,
                phone=phone,
                bio=bio,
                role_id=roles[role_name].id,
                is_active=True,
            )
            db.add(u)
            db.flush()
        return u

    student_user = get_or_create_user(
        DEMO_CREDENTIALS["student"][0],
        DEMO_CREDENTIALS["student"][1],
        "Aarav Sharma (Demo Student)",
        "student",
        "+91-9876543210",
        "B.Tech CSE Semester 6 undergraduate focusing on distributed systems.",
    )
    faculty_user = get_or_create_user(
        DEMO_CREDENTIALS["faculty"][0],
        DEMO_CREDENTIALS["faculty"][1],
        "Dr. Meera Iyer (Demo Faculty)",
        "faculty",
        "+91-9811122233",
        "Associate Professor, Department of Computer Science & Engineering.",
    )
    faculty_other_user = get_or_create_user(
        DEMO_CREDENTIALS["faculty_other"][0],
        DEMO_CREDENTIALS["faculty_other"][1],
        "Dr. Vikram Rao (Demo ECE Faculty)",
        "faculty",
        "+91-9822233344",
        "Professor, Department of Electronics & Communication Engineering.",
    )
    get_or_create_user(
        DEMO_CREDENTIALS["admin"][0],
        DEMO_CREDENTIALS["admin"][1],
        "Priya Nair (Demo Admin)",
        "admin",
        "+91-9800011122",
        "Campus Assessment Platform Administrator.",
    )

    # 4. Profiles
    sp = db.query(StudentProfile).filter(StudentProfile.user_id == student_user.id).first()
    if not sp:
        sp = StudentProfile(
            user_id=student_user.id,
            department_id=depts["CSE"].id,
            roll_number="CSE2023001",
            semester=6,
            cgpa=8.45,
            attendance_rate=89.5,
        )
        db.add(sp)
        db.flush()

    fp = db.query(FacultyProfile).filter(FacultyProfile.user_id == faculty_user.id).first()
    if not fp:
        fp = FacultyProfile(
            user_id=faculty_user.id,
            department_id=depts["CSE"].id,
            employee_code="FAC-CSE-101",
            designation="Associate Professor",
            office_room="CS-304",
        )
        db.add(fp)
        db.flush()

    fp_other = db.query(FacultyProfile).filter(FacultyProfile.user_id == faculty_other_user.id).first()
    if not fp_other:
        fp_other = FacultyProfile(
            user_id=faculty_other_user.id,
            department_id=depts["ECE"].id,
            employee_code="FAC-ECE-201",
            designation="Professor",
            office_room="EC-210",
        )
        db.add(fp_other)
        db.flush()

    # 5. Courses
    course_defs = [
        ("CS301", "Software Engineering & Architecture", 4, "Spring 2026", depts["CSE"].id, fp.id),
        ("CS302", "Database Management Systems", 4, "Spring 2026", depts["CSE"].id, fp.id),
        ("EC305", "Embedded Systems Design", 3, "Spring 2026", depts["ECE"].id, fp_other.id),
    ]
    courses = {}
    for code, title, credits, sem, dept_id, fac_id in course_defs:
        c = db.query(Course).filter(Course.code == code).first()
        if not c:
            c = Course(code=code, title=title, credits=credits, semester=sem, department_id=dept_id, faculty_id=fac_id)
            db.add(c)
            db.flush()
        courses[code] = c

    # 6. Enrollments (Demo Student enrolled in CS301 & CS302)
    for code in ("CS301", "CS302"):
        enr = db.query(Enrollment).filter(Enrollment.student_id == sp.id, Enrollment.course_id == courses[code].id).first()
        if not enr:
            db.add(Enrollment(student_id=sp.id, course_id=courses[code].id, status="active"))

    # 7. Assessments
    now = datetime.now(timezone.utc)
    assessment_defs = [
        ("CS301", faculty_user.id, "Midterm System Design Assessment", "Architecture & REST design evaluation", "exam", 100.0, now + timedelta(days=7), "upcoming", 14),
        ("CS301", faculty_user.id, "Lab 1: Clean API Modeling", "Schema normalization & validation lab", "lab", 50.0, now - timedelta(days=5), "completed", 0),
        ("CS302", faculty_user.id, "SQL Normalization & Indexing Quiz", "B-Tree indexing and 3NF decomposition", "quiz", 40.0, now + timedelta(days=3), "upcoming", 9),
        ("EC305", faculty_other_user.id, "Microcontroller Lab Evaluation", "Interrupt handling and PWM timers", "lab", 50.0, now + timedelta(days=10), "upcoming", 5),
    ]
    for code, creator_id, title, desc, a_type, max_s, due, status, pending in assessment_defs:
        exists = db.query(Assessment).filter(Assessment.course_id == courses[code].id, Assessment.title == title).first()
        if not exists:
            db.add(
                Assessment(
                    course_id=courses[code].id,
                    created_by_user_id=creator_id,
                    title=title,
                    description=desc,
                    assessment_type=a_type,
                    max_score=max_s,
                    due_date=due,
                    status=status,
                    pending_evaluations=pending,
                )
            )

    db.commit()


if __name__ == "__main__":
    with SessionLocal() as session:
        seed_database(session)
        print("Idempotent Phase 1 demo seed completed successfully.")
