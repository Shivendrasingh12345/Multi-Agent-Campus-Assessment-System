"""Phase 2 assessment management schema extension.

Revision ID: 0002_phase2_assessment_mgmt
Revises: 0001_phase1_initial
Create Date: 2026-12-03
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_phase2_assessment_mgmt"
down_revision = "0001_phase1_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Extend courses without dropping Phase 1 data
    op.add_column("courses", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("courses", sa.Column("status", sa.String(length=20), nullable=False, server_default="active"))
    op.add_column("courses", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    # 2. Extend assessments without dropping Phase 1 data
    op.add_column("assessments", sa.Column("instructions", sa.Text(), nullable=True))
    op.add_column("assessments", sa.Column("total_marks", sa.Float(), nullable=False, server_default="100.0"))
    op.add_column("assessments", sa.Column("passing_marks", sa.Float(), nullable=False, server_default="40.0"))
    op.add_column("assessments", sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="60"))
    op.add_column("assessments", sa.Column("start_time", sa.DateTime(timezone=True), nullable=True))
    op.add_column("assessments", sa.Column("end_time", sa.DateTime(timezone=True), nullable=True))
    op.add_column("assessments", sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("assessments", sa.Column("randomize_questions", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("assessments", sa.Column("randomize_options", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("assessments", sa.Column("submission_rules", sa.Text(), nullable=True))
    op.add_column("assessments", sa.Column("publication_status", sa.String(length=20), nullable=False, server_default="draft"))
    op.add_column("assessments", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    # 3. Question bank tables
    op.create_table(
        "questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("statement", sa.Text(), nullable=False),
        sa.Column("question_type", sa.String(length=30), nullable=False),
        sa.Column("correct_answer", sa.Text(), nullable=True),
        sa.Column("rubric", sa.Text(), nullable=True),
        sa.Column("max_marks", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("difficulty", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("topic", sa.String(length=120), nullable=False, server_default="General"),
        sa.Column("tags", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_questions_course_topic_diff", "questions", ["course_id", "topic", "difficulty"])

    op.create_table(
        "question_options",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("label", sa.String(length=10), nullable=False),
        sa.Column("option_text", sa.Text(), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "question_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("question_id", "version", name="uq_question_version"),
    )

    op.create_table(
        "assessment_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("assessment_id", sa.Integer(), sa.ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("question_version_id", sa.Integer(), sa.ForeignKey("question_versions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("marks", sa.Float(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("assessment_id", "question_id", name="uq_assessment_question"),
    )

    op.create_table(
        "assessment_accommodations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("assessment_id", sa.Integer(), sa.ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("extra_minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("assessment_id", "student_id", name="uq_assessment_student_accommodation"),
    )

    op.create_table(
        "assessment_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("assessment_id", sa.Integer(), sa.ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="IN_PROGRESS"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("question_order_json", sa.Text(), nullable=True),
        sa.UniqueConstraint("assessment_id", "student_id", "attempt_number", name="uq_attempt_number"),
    )
    op.create_index("ix_attempts_status_deadline", "assessment_attempts", ["status", "deadline_at"])

    op.create_table(
        "student_answers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("attempt_id", sa.Integer(), sa.ForeignKey("assessment_attempts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("assessment_question_id", sa.Integer(), sa.ForeignKey("assessment_questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("answer_text", sa.Text(), nullable=True),
        sa.Column("selected_options_json", sa.Text(), nullable=True),
        sa.Column("is_marked_for_review", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("attempt_id", "question_id", name="uq_attempt_question_answer"),
    )

    op.create_table(
        "assessment_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("receipt_code", sa.String(length=64), nullable=False, unique=True),
        sa.Column("attempt_id", sa.Integer(), sa.ForeignKey("assessment_attempts.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("assessment_id", sa.Integer(), sa.ForeignKey("assessments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_id", sa.Integer(), sa.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_used_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_questions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("answered_questions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unanswered_questions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("submission_method", sa.String(length=30), nullable=False),
        sa.Column("submission_reason", sa.String(length=40), nullable=False),
        sa.Column("submission_status", sa.String(length=30), nullable=False),
    )
    op.create_index("ix_assessment_submissions_receipt_code", "assessment_submissions", ["receipt_code"], unique=True)


def downgrade() -> None:
    op.drop_table("assessment_submissions")
    op.drop_table("student_answers")
    op.drop_table("assessment_attempts")
    op.drop_table("assessment_accommodations")
    op.drop_table("assessment_questions")
    op.drop_table("question_versions")
    op.drop_table("question_options")
    op.drop_table("questions")
