"""Phase 4 Analytics, Competency Mapping, Skill Gaps, Learning Plans & Reports (14 tables).

Revision ID: 0004_phase4_analytics_skill_gaps
Revises: 0003_phase3_ai_multi_agent
Create Date: 2026-12-03
"""

from alembic import op
from backend.database.session import Base
from backend.models import analytics_orm  # noqa: F401

revision = "0004_phase4_analytics_skill_gaps"
down_revision = "0003_phase3_ai_multi_agent"
branch_labels = None
depends_on = None

PHASE4_TABLES = [
    "competencies",
    "competency_prerequisites",
    "question_competency_mappings",
    "competency_score_snapshots",
    "competency_evidence",
    "skill_gap_records",
    "learning_resources",
    "learning_recommendations",
    "learning_plans",
    "learning_plan_items",
    "learning_progress",
    "analytics_snapshots",
    "report_jobs",
    "report_exports",
]


def upgrade() -> None:
    bind = op.get_bind()
    tables = [Base.metadata.tables[name] for name in PHASE4_TABLES]
    Base.metadata.create_all(bind=bind, tables=tables, checkfirst=True)


def downgrade() -> None:
    for name in reversed(PHASE4_TABLES):
        op.drop_table(name)
