"""
Phase 1 Academic, Dashboard, Courses, and Assessments routes (/api/v1/*)
with strict backend RBAC and resource ownership checks.
"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from ..database.session import get_db
from ..middleware.auth_deps import get_current_user, require_roles
from ..models.orm import Assessment, Course, Enrollment, FacultyProfile, StudentProfile, User
from ..schemas.auth import (
    ActivityItem,
    AssessmentCreateRequest,
    AssessmentItem,
    CourseItem,
    FacultyDashboardResponse,
    StudentDashboardResponse,
)

router = APIRouter(prefix="/api/v1", tags=["Phase 1 Dashboards & Academics"])


def _course_to_schema(c: Course) -> CourseItem:
    return CourseItem(
        id=c.id,
        code=c.code,
        title=c.title,
        credits=c.credits,
        semester=c.semester,
        department=c.department.name if c.department else "N/A",
        faculty_name=c.faculty.user.full_name if (c.faculty and c.faculty.user) else None,
        enrolled_count=len(c.enrollments),
    )


def _assessment_to_schema(a: Assessment) -> AssessmentItem:
    return AssessmentItem(
        id=a.id,
        course_id=a.course_id,
        course_code=a.course.code if a.course else "",
        course_title=a.course.title if a.course else "",
        title=a.title,
        description=a.description,
        assessment_type=a.assessment_type,
        max_score=a.max_score,
        due_date=a.due_date,
        status=a.status,
        pending_evaluations=a.pending_evaluations,
    )


@router.get("/students/dashboard", response_model=StudentDashboardResponse)
def get_student_dashboard(
    current_user: User = Depends(require_roles(["student"])),
    db: Session = Depends(get_db),
):
    sp = (
        db.query(StudentProfile)
        .options(joinedload(StudentProfile.department))
        .filter(StudentProfile.user_id == current_user.id)
        .first()
    )
    if not sp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")

    enrollments = (
        db.query(Enrollment)
        .options(
            joinedload(Enrollment.course).joinedload(Course.department),
            joinedload(Enrollment.course).joinedload(Course.faculty).joinedload(FacultyProfile.user),
            joinedload(Enrollment.course).joinedload(Course.enrollments),
        )
        .filter(Enrollment.student_id == sp.id, Enrollment.status == "active")
        .all()
    )
    courses = [e.course for e in enrollments if e.course is not None]
    course_ids = [c.id for c in courses]

    assessments = (
        db.query(Assessment)
        .options(joinedload(Assessment.course))
        .filter(Assessment.course_id.in_(course_ids))
        .order_by(Assessment.due_date.asc())
        .all()
        if course_ids
        else []
    )
    upcoming = [_assessment_to_schema(a) for a in assessments if a.status in ("upcoming", "active")]
    completed = [_assessment_to_schema(a) for a in assessments if a.status == "completed"]

    recent_activity = [
        ActivityItem(
            title=f"{a.course.code}: {a.title}",
            detail=f"Status: {a.status.title()} • Max Score: {a.max_score}",
            timestamp=a.created_at,
        )
        for a in sorted(assessments, key=lambda x: x.created_at, reverse=True)[:5]
    ]

    return StudentDashboardResponse(
        welcome_message=f"Welcome back, {current_user.full_name}",
        student_info={
            "roll_number": sp.roll_number,
            "department": sp.department.name if sp.department else "N/A",
            "semester": sp.semester,
            "cgpa": sp.cgpa,
            "attendance_rate": sp.attendance_rate,
        },
        enrolled_courses=[_course_to_schema(c) for c in courses],
        upcoming_assessments=upcoming,
        completed_assessments=completed,
        recent_activity=recent_activity,
        assessment_status={
            "total": len(assessments),
            "upcoming": len(upcoming),
            "completed": len(completed),
        },
    )


@router.get("/faculty/dashboard", response_model=FacultyDashboardResponse)
def get_faculty_dashboard(
    current_user: User = Depends(require_roles(["faculty"])),
    db: Session = Depends(get_db),
):
    fp = (
        db.query(FacultyProfile)
        .options(joinedload(FacultyProfile.department))
        .filter(FacultyProfile.user_id == current_user.id)
        .first()
    )
    if not fp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Faculty profile not found.")

    courses = (
        db.query(Course)
        .options(
            joinedload(Course.department),
            joinedload(Course.faculty).joinedload(FacultyProfile.user),
            joinedload(Course.enrollments),
        )
        .filter(Course.faculty_id == fp.id)
        .all()
    )
    course_ids = [c.id for c in courses]
    total_enrolled = sum(len(c.enrollments) for c in courses)

    assessments = (
        db.query(Assessment)
        .options(joinedload(Assessment.course))
        .filter(Assessment.course_id.in_(course_ids))
        .order_by(Assessment.due_date.asc())
        .all()
        if course_ids
        else []
    )
    active = [_assessment_to_schema(a) for a in assessments if a.status in ("upcoming", "active")]
    pending_evals = sum(a.pending_evaluations for a in assessments)

    recent_activity = [
        ActivityItem(
            title=f"Assessment in {a.course.code}: {a.title}",
            detail=f"{a.pending_evaluations} pending evaluations • Due {a.due_date.strftime('%Y-%m-%d')}",
            timestamp=a.created_at,
        )
        for a in sorted(assessments, key=lambda x: x.created_at, reverse=True)[:5]
    ]

    return FacultyDashboardResponse(
        welcome_message=f"Welcome, {current_user.full_name}",
        faculty_info={
            "employee_code": fp.employee_code,
            "designation": fp.designation,
            "department": fp.department.name if fp.department else "N/A",
            "office_room": fp.office_room,
        },
        assigned_courses=[_course_to_schema(c) for c in courses],
        total_enrolled_students=total_enrolled,
        active_assessments=active,
        pending_evaluations=pending_evals,
        recent_activity=recent_activity,
    )


@router.get("/courses", response_model=List[CourseItem])
def list_courses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = current_user.role.name.lower()
    base_q = db.query(Course).options(
        joinedload(Course.department),
        joinedload(Course.faculty).joinedload(FacultyProfile.user),
        joinedload(Course.enrollments),
    )

    if role == "student":
        if not current_user.student_profile:
            return []
        course_ids = [
            e.course_id
            for e in db.query(Enrollment).filter(Enrollment.student_id == current_user.student_profile.id).all()
        ]
        courses = base_q.filter(Course.id.in_(course_ids)).all() if course_ids else []
    elif role == "faculty":
        if not current_user.faculty_profile:
            return []
        courses = base_q.filter(Course.faculty_id == current_user.faculty_profile.id).all()
    else:
        courses = base_q.all()

    return [_course_to_schema(c) for c in courses]


@router.get("/assessments", response_model=List[AssessmentItem])
def list_assessments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = current_user.role.name.lower()
    base_q = db.query(Assessment).options(joinedload(Assessment.course)).order_by(Assessment.due_date.asc())

    if role == "student":
        if not current_user.student_profile:
            return []
        course_ids = [
            e.course_id
            for e in db.query(Enrollment).filter(Enrollment.student_id == current_user.student_profile.id).all()
        ]
        rows = base_q.filter(Assessment.course_id.in_(course_ids)).all() if course_ids else []
    elif role == "faculty":
        if not current_user.faculty_profile:
            return []
        course_ids = [
            c.id for c in db.query(Course).filter(Course.faculty_id == current_user.faculty_profile.id).all()
        ]
        rows = base_q.filter(Assessment.course_id.in_(course_ids)).all() if course_ids else []
    else:
        rows = base_q.all()

    return [_assessment_to_schema(a) for a in rows]


@router.post("/assessments", response_model=AssessmentItem, status_code=status.HTTP_201_CREATED)
def create_assessment(
    payload: AssessmentCreateRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == payload.course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    role = current_user.role.name.lower()
    if role == "faculty":
        if not current_user.faculty_profile or course.faculty_id != current_user.faculty_profile.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not authorized to create assessments for an unassigned course.",
            )

    enrolled_count = db.query(Enrollment).filter(Enrollment.course_id == course.id).count()
    assessment = Assessment(
        course_id=course.id,
        created_by_user_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        assessment_type=payload.assessment_type,
        max_score=payload.max_score,
        due_date=payload.due_date,
        status=payload.status,
        pending_evaluations=enrolled_count,
    )
    db.add(assessment)
    db.commit()
    db.refresh(assessment)
    assessment.course = course
    return _assessment_to_schema(assessment)
