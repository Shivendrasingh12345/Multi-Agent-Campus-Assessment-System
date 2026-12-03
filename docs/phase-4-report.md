# Phase 4 — Analytics, Skill Gaps & Personalized Learning Report

## Branch
`feature/phase-4-analytics-skill-gaps` (branched from `feature/phase-3-ai-multi-agent-engine`)

## Completed Features
- **14 Normalized Phase 4 Tables (`backend/models/analytics_orm.py`, Alembic `0004_phase4_analytics_skill_gaps`):** `competencies`, `competency_prerequisites`, `question_competency_mappings`, `competency_score_snapshots`, `competency_evidence`, `skill_gap_records`, `learning_resources`, `learning_recommendations`, `learning_plans`, `learning_plan_items`, `learning_progress`, `analytics_snapshots`, `report_jobs`, `report_exports`.
- **Explainable Analytics, Competency & Skill Gap Engines (`backend/services/analytics_service.py`):**
  - Published-only metrics (never includes provisional AI grades).
  - Weighted Competency Formula: `100 * Sum(weight * awarded_marks) / Sum(weight * max_marks)`.
  - Mastery levels: `0–39%` Needs Improvement, `40–59%` Developing, `60–79%` Proficient, `80–100%` Advanced, and `"Insufficient Evidence"` when below minimum question count.
  - Circular prerequisite DFS detection and normalized mapping weight validation (`sum(weights) == 1.0`).
  - Automatic cache invalidation when faculty publishes or corrects grades.
- **LangGraph Recommendation Workflow (`backend/ai/recommendation_graph.py`):** Persistent `StateGraph` generating verified skill-gap-backed learning plans with optional faculty approval `interrupt()` and rule-based fallback.
- **Professional PDF Reports & Formula-Safe CSV Exports (`backend/services/phase4_report_service.py`, `backend/routes/v1_analytics_routes.py`):** Student Performance PDF, Faculty Class PDF, Assessment/Course CSV exports with formula-injection sanitization (`=`, `+`, `-`, `@`) and audit logging.
- **React + Recharts Frontend (`frontend-app/`):** Added `StudentAnalyticsPage.tsx` (LineChart trend, BarChart competency vs target, accessible skill gap table, PDF download) and `LearningPlanPage.tsx`.
