# Phase 2 Assessment Management, Question Bank, Lifecycle & Autosave Guide

## 1. Course & Question Bank (`docs/question-bank.md` / `v1_question_routes.py`)
- Students receive `HTTP 403` on all `/api/v1/questions*` endpoints.
- Every question edit increments `questions.version` and writes an immutable `question_versions.snapshot_json`.
- `assessment_questions` pins `question_version_id` at creation time so published exams never drift.
- Deleting a referenced question sets `is_archived = True` instead of destructive deletion.

## 2. Assessment Lifecycle (`draft -> scheduled -> active -> closed -> archived`)
- Availability is computed strictly from server UTC `datetime.now(timezone.utc)` vs `start_time` and `end_time`.
- `PATCH /api/v1/assessments/{id}` returns `HTTP 409` once published.

## 3. Server-Authoritative Timer, Autosave & Auto-Submission
- `POST /api/v1/assessments/{id}/start` computes `deadline_at = min(end_time, started_at + duration + extra_minutes)`.
- `PUT /api/v1/attempts/{id}/answers/{qid}` enforces monotonic `revision` numbers (`revision < existing.revision` returns `ignored_stale`).
- `backend/services/auto_submit_worker.py` finalizes expired `IN_PROGRESS` attempts as `AUTO_SUBMITTED` (`TIME_EXPIRED`) inside a database transaction with a unique `RCPT-...` receipt.
