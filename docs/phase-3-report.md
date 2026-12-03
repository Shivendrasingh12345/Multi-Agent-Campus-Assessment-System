# Phase 3 — AI Multi-Agent Engine Report (LangGraph)

## Branch
`feature/phase-3-ai-multi-agent-engine` (branched from `feature/phase-2-assessment-management`)

## Architecture
```mermaid
flowchart LR
    START1((START)) --> QGEN[Question Generation Agent]
    QGEN --> QVAL[Question Validation Agent]
    QVAL -->|Fail & retries < max| QGEN
    QVAL -->|Pass or max retries| FREV1[LangGraph interrupt: Faculty Review]
    FREV1 -->|Command resume| BANK[(Approved Question Bank)] --> END1((END))

    START2((START)) --> SVAL[Submission Validation]
    SVAL --> EVAL[Evaluation Agent: Deterministic / Rubric AI]
    EVAL --> SCVAL[Score & Criterion Sum Validation]
    SCVAL --> FB[Feedback Agent]
    FB --> FREV2[LangGraph interrupt: Faculty Review]
    FREV2 -->|Command resume + Publish| PUB[(Published Student Results)] --> END2((END))
```

## Implemented Components
- **Genuine LangGraph Coordinator (`backend/ai/coordinator_graph.py`):** Two persistent `StateGraph` workflows with typed state (`QuestionGenState`, `AnswerEvalState`), conditional regeneration edges, `SqliteSaver` persistent checkpoints, and human-in-the-loop `interrupt()` / `Command(resume=...)`.
- **Configurable AI Provider Abstraction (`backend/ai/provider.py`):** Supports `openai`, `gemini`, `ollama`, and `deterministic` (zero-key offline/CI engine) with timeouts, bounded retries, PII redaction, and token usage tracking.
- **14 New Normalized Phase 3 Tables (`backend/models/ai_orm.py`, Alembic `0003_phase3_ai_multi_agent`):** `prompt_versions`, `ai_workflows`, `ai_workflow_events`, `ai_agent_runs`, `ai_generation_requests`, `ai_generated_questions`, `ai_question_validations`, `evaluation_rubrics`, `ai_evaluations`, `evaluation_criteria_scores`, `ai_feedback`, `faculty_reviews`, `grade_revisions`, `ai_usage_records`.
- **Security & Responsible Evaluation:** Prompt-injection detection & neutralization, deterministic objective grading, coding evaluated as text only (never executed), mandatory override reason + `GradeRevision` audit, strict separation of approval vs. publication (`404` on student results until published).
- **Frontend (`frontend-app/`):** Added `AIQuestionGeneratorPage.tsx` (with 5-stage workflow progress bar + inline faculty approve/reject queue) and `StudentResultsPage.tsx`.
- **DevOps:** Added Redis 7 service to `docker-compose.yml`.

## Benchmark Results (`results/phase-3/ai_benchmark_summary.json`)
- **Objective Grading Accuracy:** `100.0%`
- **Mean Absolute Error (8 synthetic cases):** `0.44`
- **Invalid Output Rate:** `0.0%`
- **Prompt Injection Blocked:** `True` (`0.0 / 10.0` awarded)

## Known Limitations
- Local tests and benchmark were executed with the `deterministic` provider (no paid API keys configured on workstation); live OpenAI/Gemini/Ollama providers activate automatically via `.env` (`AI_PROVIDER`, `AI_MODEL`, `OPENAI_API_KEY` / `GOOGLE_API_KEY` / `OLLAMA_BASE_URL`).
- Docker/PostgreSQL/Redis are configured in `docker-compose.yml` but were not started locally because Docker is not installed on this workstation.
