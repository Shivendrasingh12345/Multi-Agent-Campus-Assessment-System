"""Phase 3 AI Multi-Agent Engine tables (14 tables).

Revision ID: 0003_phase3_ai_multi_agent
Revises: 0002_phase2_assessment_mgmt
Create Date: 2026-12-03
"""

from alembic import op
from backend.database.session import Base
from backend.models import ai_orm  # noqa: F401

revision = "0003_phase3_ai_multi_agent"
down_revision = "0002_phase2_assessment_mgmt"
branch_labels = None
depends_on = None

PHASE3_TABLES = [
    "prompt_versions",
    "ai_workflows",
    "ai_workflow_events",
    "ai_agent_runs",
    "ai_generation_requests",
    "ai_generated_questions",
    "ai_question_validations",
    "evaluation_rubrics",
    "ai_evaluations",
    "evaluation_criteria_scores",
    "ai_feedback",
    "faculty_reviews",
    "grade_revisions",
    "ai_usage_records",
]


def upgrade() -> None:
    bind = op.get_bind()
    tables = [Base.metadata.tables[name] for name in PHASE3_TABLES]
    Base.metadata.create_all(bind=bind, tables=tables, checkfirst=True)


def downgrade() -> None:
    for name in reversed(PHASE3_TABLES):
        op.drop_table(name)
