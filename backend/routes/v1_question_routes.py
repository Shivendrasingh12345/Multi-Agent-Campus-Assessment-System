"""
Phase 2 Course Management & Question Bank routes (/api/v1/courses/*, /api/v1/questions/*).
Enforces backend RBAC, course ownership, immutable question versioning, safe archival,
and CSV question import/template export.
"""

import csv
import io
import json
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session, joinedload

from ..database.session import get_db
from ..middleware.auth_deps import get_current_user, require_roles
from ..models.orm import (
    AssessmentQuestion,
    Course,
    Department,
    Enrollment,
    FacultyProfile,
    Question,
    QuestionOption,
    QuestionVersion,
    StudentProfile,
    User,
)
from ..schemas.phase2 import (
    CourseCreateRequest,
    CourseUpdateRequest,
    EnrollmentCreateRequest,
    QuestionCreateRequest,
    QuestionFacultyView,
    QuestionOptionInput,
    QuestionUpdateRequest,
)

router = APIRouter(prefix="/api/v1", tags=["Phase 2 Courses & Question Bank"])


def _verify_course_manage_access(course: Course, user: User) -> None:
    role = user.role.name.lower()
    if role == "admin":
        return
    if role == "faculty" and user.faculty_profile and course.faculty_id == user.faculty_profile.id:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to manage this course.",
    )


def _create_question_snapshot(db: Session, question: Question) -> QuestionVersion:
    snapshot = {
        "question_id": question.id,
        "version": question.version,
        "statement": question.statement,
        "question_type": question.question_type,
        "max_marks": question.max_marks,
        "difficulty": question.difficulty,
        "topic": question.topic,
        "tags": json.loads(question.tags) if question.tags else [],
        "correct_answer": question.correct_answer,
        "rubric": question.rubric,
        "options": [
            {
                "label": o.label,
                "option_text": o.option_text,
                "is_correct": o.is_correct,
                "display_order": o.display_order,
            }
            for o in sorted(question.options, key=lambda x: x.display_order)
        ],
    }
    qv = QuestionVersion(
        question_id=question.id,
        version=question.version,
        snapshot_json=json.dumps(snapshot),
    )
    db.add(qv)
    db.flush()
    return qv


def _question_to_faculty_view(q: Question) -> QuestionFacultyView:
    return QuestionFacultyView(
        id=q.id,
        course_id=q.course_id,
        statement=q.statement,
        question_type=q.question_type,
        options=[
            QuestionOptionInput(
                label=o.label,
                option_text=o.option_text,
                is_correct=o.is_correct,
                display_order=o.display_order,
            )
            for o in q.options
        ],
        correct_answer=q.correct_answer,
        rubric=q.rubric,
        max_marks=q.max_marks,
        difficulty=q.difficulty,
        topic=q.topic,
        tags=json.loads(q.tags) if q.tags else [],
        version=q.version,
        is_archived=q.is_archived,
        created_at=q.created_at,
        updated_at=q.updated_at,
    )


# --- Course Management Endpoints ---

@router.post("/courses", status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreateRequest,
    _: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    if db.query(Course).filter(Course.code == payload.code.strip().upper()).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Course code already exists.")
    if not db.query(Department).filter(Department.id == payload.department_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Department not found.")
    if payload.faculty_id and not db.query(FacultyProfile).filter(FacultyProfile.id == payload.faculty_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Faculty profile not found.")

    course = Course(
        code=payload.code.strip().upper(),
        title=payload.title.strip(),
        description=payload.description.strip() if payload.description else None,
        credits=payload.credits,
        semester=payload.semester.strip(),
        department_id=payload.department_id,
        faculty_id=payload.faculty_id,
        status="active",
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    return {
        "id": course.id,
        "code": course.code,
        "title": course.title,
        "description": course.description,
        "credits": course.credits,
        "semester": course.semester,
        "status": course.status,
        "department_id": course.department_id,
        "faculty_id": course.faculty_id,
    }


@router.get("/courses/{course_id}")
def get_course_detail(
    course_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = (
        db.query(Course)
        .options(
            joinedload(Course.department),
            joinedload(Course.faculty).joinedload(FacultyProfile.user),
            joinedload(Course.enrollments),
        )
        .filter(Course.id == course_id)
        .first()
    )
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")

    role = current_user.role.name.lower()
    if role == "student":
        enrolled = (
            current_user.student_profile is not None
            and db.query(Enrollment)
            .filter(Enrollment.student_id == current_user.student_profile.id, Enrollment.course_id == course.id)
            .first()
            is not None
        )
        if not enrolled:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not enrolled in this course.")
    elif role == "faculty":
        if not current_user.faculty_profile or course.faculty_id != current_user.faculty_profile.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not assigned to this course.")

    return {
        "id": course.id,
        "code": course.code,
        "title": course.title,
        "description": course.description,
        "credits": course.credits,
        "semester": course.semester,
        "status": course.status,
        "department": course.department.name if course.department else "N/A",
        "faculty_name": course.faculty.user.full_name if (course.faculty and course.faculty.user) else None,
        "enrolled_count": len(course.enrollments),
    }


@router.patch("/courses/{course_id}")
def update_course(
    course_id: int,
    payload: CourseUpdateRequest,
    current_user: User = Depends(require_roles(["admin", "faculty"])),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    _verify_course_manage_access(course, current_user)

    if payload.title is not None:
        course.title = payload.title.strip()
    if payload.description is not None:
        course.description = payload.description.strip()
    if payload.semester is not None:
        course.semester = payload.semester.strip()
    if payload.status is not None:
        course.status = payload.status
    if payload.faculty_id is not None:
        if current_user.role.name.lower() != "admin":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only administrators may reassign faculty.")
        course.faculty_id = payload.faculty_id

    db.commit()
    db.refresh(course)
    return {"id": course.id, "code": course.code, "title": course.title, "status": course.status, "faculty_id": course.faculty_id}


@router.get("/courses/{course_id}/students")
def list_course_students(
    course_id: int,
    current_user: User = Depends(require_roles(["admin", "faculty"])),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    _verify_course_manage_access(course, current_user)

    enrollments = (
        db.query(Enrollment)
        .options(joinedload(Enrollment.student).joinedload(StudentProfile.user))
        .filter(Enrollment.course_id == course_id)
        .all()
    )
    return [
        {
            "student_id": e.student.id,
            "roll_number": e.student.roll_number,
            "full_name": e.student.user.full_name,
            "email": e.student.user.email,
            "semester": e.student.semester,
            "status": e.status,
        }
        for e in enrollments
        if e.student and e.student.user
    ]


@router.post("/courses/{course_id}/enrollments", status_code=status.HTTP_201_CREATED)
def enroll_student(
    course_id: int,
    payload: EnrollmentCreateRequest,
    _: User = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    if not db.query(Course).filter(Course.id == course_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    if not db.query(StudentProfile).filter(StudentProfile.id == payload.student_id).first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found.")

    existing = (
        db.query(Enrollment)
        .filter(Enrollment.course_id == course_id, Enrollment.student_id == payload.student_id)
        .first()
    )
    if existing:
        return {"id": existing.id, "course_id": course_id, "student_id": payload.student_id, "status": existing.status}

    enr = Enrollment(course_id=course_id, student_id=payload.student_id, status="active")
    db.add(enr)
    db.commit()
    db.refresh(enr)
    return {"id": enr.id, "course_id": course_id, "student_id": payload.student_id, "status": enr.status}


# --- Question Bank Endpoints (Faculty & Admin ONLY) ---

@router.get("/questions/template")
def download_question_csv_template(_: User = Depends(require_roles(["faculty", "admin"]))):
    header = "course_id,statement,question_type,options_json,correct_answer,rubric,max_marks,difficulty,topic,tags\n"
    sample = (
        '1,"What does ACID stand for in databases?",mcq,'
        '"[{""label"":""A"",""option_text"":""Atomicity Consistency Isolation Durability"",""is_correct"":true},{""label"":""B"",""option_text"":""Access Control Identity Data"",""is_correct"":false}]",'
        '"A","Full credit for A",2,easy,"Transactions","dbms;acid"\n'
    )
    return Response(
        content=header + sample,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=question_import_template.csv"},
    )


@router.get("/questions", response_model=List[QuestionFacultyView])
def list_questions(
    course_id: Optional[int] = Query(default=None),
    topic: Optional[str] = Query(default=None),
    question_type: Optional[str] = Query(default=None),
    difficulty: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
    include_archived: bool = Query(default=False),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    query = db.query(Question).options(joinedload(Question.options))
    if current_user.role.name.lower() == "faculty":
        if not current_user.faculty_profile:
            return []
        owned_ids = [
            c.id for c in db.query(Course).filter(Course.faculty_id == current_user.faculty_profile.id).all()
        ]
        if not owned_ids:
            return []
        query = query.filter(Question.course_id.in_(owned_ids))

    if not include_archived:
        query = query.filter(Question.is_archived.is_(False))
    if course_id is not None:
        query = query.filter(Question.course_id == course_id)
    if topic:
        query = query.filter(Question.topic.ilike(f"%{topic}%"))
    if question_type:
        query = query.filter(Question.question_type == question_type)
    if difficulty:
        query = query.filter(Question.difficulty == difficulty)
    if q:
        query = query.filter(Question.statement.ilike(f"%{q}%"))

    rows = query.order_by(Question.id.desc()).offset(skip).limit(limit).all()
    return [_question_to_faculty_view(r) for r in rows]


@router.post("/questions", response_model=QuestionFacultyView, status_code=status.HTTP_201_CREATED)
def create_question(
    payload: QuestionCreateRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == payload.course_id).first()
    if not course:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found.")
    _verify_course_manage_access(course, current_user)

    if payload.question_type in ("mcq", "multi_select") and len(payload.options) < 2:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="MCQ/Multi-select requires at least 2 options.")

    question = Question(
        course_id=course.id,
        created_by_user_id=current_user.id,
        statement=payload.statement.strip(),
        question_type=payload.question_type,
        correct_answer=payload.correct_answer,
        rubric=payload.rubric,
        max_marks=payload.max_marks,
        difficulty=payload.difficulty,
        topic=payload.topic.strip(),
        tags=json.dumps(payload.tags),
        version=1,
    )
    db.add(question)
    db.flush()

    for idx, opt in enumerate(payload.options):
        db.add(
            QuestionOption(
                question_id=question.id,
                label=opt.label,
                option_text=opt.option_text,
                is_correct=opt.is_correct,
                display_order=opt.display_order or idx,
            )
        )
    db.flush()
    db.refresh(question)
    _create_question_snapshot(db, question)
    db.commit()
    db.refresh(question)
    return _question_to_faculty_view(question)


@router.get("/questions/{question_id}", response_model=QuestionFacultyView)
def get_question(
    question_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    q = db.query(Question).options(joinedload(Question.options), joinedload(Question.course)).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")
    _verify_course_manage_access(q.course, current_user)
    return _question_to_faculty_view(q)


@router.patch("/questions/{question_id}", response_model=QuestionFacultyView)
def update_question(
    question_id: int,
    payload: QuestionUpdateRequest,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    q = db.query(Question).options(joinedload(Question.options), joinedload(Question.course)).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")
    _verify_course_manage_access(q.course, current_user)

    if payload.statement is not None:
        q.statement = payload.statement.strip()
    if payload.correct_answer is not None:
        q.correct_answer = payload.correct_answer
    if payload.rubric is not None:
        q.rubric = payload.rubric
    if payload.max_marks is not None:
        q.max_marks = payload.max_marks
    if payload.difficulty is not None:
        q.difficulty = payload.difficulty
    if payload.topic is not None:
        q.topic = payload.topic.strip()
    if payload.tags is not None:
        q.tags = json.dumps(payload.tags)
    if payload.is_archived is not None:
        q.is_archived = payload.is_archived

    if payload.options is not None:
        db.query(QuestionOption).filter(QuestionOption.question_id == q.id).delete()
        for idx, opt in enumerate(payload.options):
            db.add(
                QuestionOption(
                    question_id=q.id,
                    label=opt.label,
                    option_text=opt.option_text,
                    is_correct=opt.is_correct,
                    display_order=opt.display_order or idx,
                )
            )

    # Increment version and save a new immutable snapshot so already-published assessments keep old snapshot
    q.version += 1
    db.flush()
    db.refresh(q)
    _create_question_snapshot(db, q)
    db.commit()
    db.refresh(q)
    return _question_to_faculty_view(q)


@router.delete("/questions/{question_id}")
def delete_or_archive_question(
    question_id: int,
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    q = db.query(Question).options(joinedload(Question.course)).filter(Question.id == question_id).first()
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Question not found.")
    _verify_course_manage_access(q.course, current_user)

    # Safe archival instead of destructive deletion for referenced questions
    referenced = db.query(AssessmentQuestion).filter(AssessmentQuestion.question_id == q.id).count() > 0
    q.is_archived = True
    db.commit()
    return {
        "id": q.id,
        "status": "archived",
        "referenced_in_assessments": referenced,
    }


@router.post("/questions/import", status_code=status.HTTP_201_CREATED)
async def import_questions_csv(
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(["faculty", "admin"])),
    db: Session = Depends(get_db),
):
    raw = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(raw))
    required_cols = {"course_id", "statement", "question_type", "max_marks", "difficulty", "topic"}
    if not reader.fieldnames or not required_cols.issubset(set(reader.fieldnames)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"CSV missing required columns: {sorted(required_cols - set(reader.fieldnames or []))}",
        )

    created_ids: List[int] = []
    errors: List[str] = []
    valid_types = {"mcq", "multi_select", "true_false", "short_answer", "long_answer", "numerical", "coding"}
    valid_diffs = {"easy", "medium", "hard"}

    for row_num, row in enumerate(reader, start=2):
        try:
            cid = int(row["course_id"])
            course = db.query(Course).filter(Course.id == cid).first()
            if not course:
                errors.append(f"Row {row_num}: Course {cid} not found.")
                continue
            _verify_course_manage_access(course, current_user)

            qtype = row["question_type"].strip().lower()
            diff = row["difficulty"].strip().lower()
            if qtype not in valid_types or diff not in valid_diffs:
                errors.append(f"Row {row_num}: Invalid question_type '{qtype}' or difficulty '{diff}'.")
                continue

            marks = float(row["max_marks"])
            if marks <= 0:
                errors.append(f"Row {row_num}: max_marks must be positive.")
                continue

            options_raw = json.loads(row["options_json"]) if row.get("options_json") else []
            tags = [t.strip() for t in (row.get("tags") or "").split(";") if t.strip()]

            q = Question(
                course_id=cid,
                created_by_user_id=current_user.id,
                statement=row["statement"].strip(),
                question_type=qtype,
                correct_answer=row.get("correct_answer"),
                rubric=row.get("rubric"),
                max_marks=marks,
                difficulty=diff,
                topic=row["topic"].strip(),
                tags=json.dumps(tags),
                version=1,
            )
            db.add(q)
            db.flush()
            for idx, opt in enumerate(options_raw):
                db.add(
                    QuestionOption(
                        question_id=q.id,
                        label=str(opt["label"]),
                        option_text=str(opt["option_text"]),
                        is_correct=bool(opt.get("is_correct", False)),
                        display_order=idx,
                    )
                )
            db.flush()
            db.refresh(q)
            _create_question_snapshot(db, q)
            created_ids.append(q.id)
        except HTTPException as exc:
            errors.append(f"Row {row_num}: {exc.detail}")
        except Exception as exc:
            errors.append(f"Row {row_num}: {exc}")

    if errors and not created_ids:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail={"errors": errors})

    db.commit()
    return {"imported_count": len(created_ids), "question_ids": created_ids, "errors": errors}
