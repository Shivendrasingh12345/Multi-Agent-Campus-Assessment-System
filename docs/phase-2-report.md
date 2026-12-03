# Phase 2 — Assessment Management Report

## Branch
`feature/phase-2-assessment-management` (branched from `feature/phase-1-foundation-auth`)

## Completed Modules
1. **Course Management (`backend/routes/v1_question_routes.py`):** Admin course creation, faculty assignment, student enrollment, role-scoped course detail, and course student roster.
2. **Question Bank & Immutable Versioning (`questions`, `question_options`, `question_versions`):** Supports `mcq`, `multi_select`, `true_false`, `short_answer`, `long_answer`, `numerical`, and `coding` (stored securely, never executed). Editing a question creates a new `QuestionVersion` snapshot without mutating published assessments. Safe archival (`is_archived=True`) protects referenced questions. Includes CSV import + downloadable template.
3. **Assessment Creation & Lifecycle (`draft`, `scheduled`, `active`, `closed`, `archived`):** Auto-calculated `total_marks`, `passing_marks <= total_marks` & `start_time < end_time` validation, UTC timestamps, publish/close transitions, and modification locks on published assessments.
4. **Server-Authoritative Timer, Autosave & Submission (`backend/routes/v1_attempt_routes.py`, `backend/services/auto_submit_worker.py`):**
   - Server-calculated `deadline_at = min(end_time, started_at + duration + accommodation_extra_minutes)`.
   - Resumable active attempts with duplicate-attempt prevention and attempt-limit enforcement.
   - Revision-checked idempotent autosave (`PUT /api/v1/attempts/{id}/answers/{qid}`) rejecting stale out-of-order updates and post-deadline/post-submission edits.
   - Manual and background automatic (`TIME_EXPIRED`) submission with unique `RCPT-...` receipts.
   - Strict student schemas preventing answer-key, `is_correct`, and rubric leakage.
5. **Frontend (`frontend-app/`):** Added distraction-free `ExamAttemptPage.tsx` (timer, 5-state question palette, debounced autosave, local recovery queue, confirmation modal, receipt view), `QuestionBankPage.tsx`, and `SubmissionsPage.tsx`.
6. **DevOps:** Added `worker` auto-submission container to `docker-compose.yml` alongside PostgreSQL 16, Backend, and Frontend.

## Actual Test Results
- **Backend Pytest (`pytest -c pytest.ini -v`):** `21 passed` (10 Phase 1 + 10 legacy + full 20-step Phase 2 end-to-end test covering all constraints, IDOR, answer-key leakage, stale autosave, and controlled-clock auto-submission).
- **Frontend (`npm run lint && npm run test && npm run build`):** TypeScript check passed, Vitest `4 passed`, Vite production build succeeded.

## Known Limitations
- Docker/PostgreSQL were not installed locally on this workstation; Alembic migration `0002_phase2_assessment_mgmt` and Pytest were verified locally against SQLite while PostgreSQL 16 + worker container are configured in `docker-compose.yml` and `.github/workflows/ci.yml`.
- Playwright browser screenshots were not captured on this workstation.
- Automated AI grading and multi-agent rubric evaluation are intentionally deferred to Phase 3.
