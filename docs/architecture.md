# System Architecture — Multi-Agent Campus Assessment System (Phase 1)

```mermaid
flowchart LR
    UI[React + TypeScript + Vite + Tailwind UI] -->|JWT + HttpOnly Refresh Cookie + CSRF| API[FastAPI REST API /api/v1]
    API --> AUTH[AuthService + Argon2 + JWT + Rate Limiter]
    API --> RBAC[RBAC & Ownership Middleware]
    API --> REPO[SQLAlchemy 2.0 Repositories]
    REPO --> PG[(PostgreSQL / Alembic Migrations)]
    API --> LEGACY[Preserved Multi-Agent Services /api/*]
```

## Layer Separation
- **Frontend (`frontend-app/`):** React 18, TypeScript, Vite, Tailwind CSS, React Router v6, Vitest.
- **API Routes (`backend/routes/`):** Thin HTTP controllers (`v1_auth_routes.py`, `v1_academic_routes.py`) delegating to services & repositories.
- **Security & Middleware (`backend/core/`, `backend/middleware/`):** Argon2id hashing, JWT signing/verification, sliding-window login rate limiter, double-submit CSRF protection, and RBAC dependencies.
- **Persistence (`backend/models/orm.py`, `backend/repositories/`, `backend/alembic/`):** 10 normalized relational tables managed via Alembic migrations.
- **Extensibility:** Future Phase 2+ AI agent orchestration, RAG, and automated grading services plug cleanly into `backend/services/` and `backend/agents/` without modifying Phase 1 auth/database primitives.
