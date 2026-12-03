# API Documentation — Phase 1 (`/api/v1/*`)

Interactive Swagger UI is available at `/docs` and OpenAPI JSON at `/openapi.json`.

| Method | Endpoint | Auth / Role | Description |
|---|---|---|---|
| `POST` | `/api/v1/auth/login` | Public (Rate Limited) | Authenticates user with Argon2, returns JWT access token & sets HttpOnly refresh + CSRF cookies |
| `POST` | `/api/v1/auth/refresh` | Refresh Cookie + CSRF | Rotates refresh session (revokes old token, detects reuse) and issues new access token |
| `POST` | `/api/v1/auth/logout` | Refresh Cookie + CSRF | Revokes active refresh session in DB and clears cookies |
| `GET` | `/api/v1/auth/me` | Authenticated | Returns current authenticated user summary |
| `GET` | `/api/v1/students/dashboard` | `student` | Returns enrolled courses, upcoming/completed assessments, academic info & recent activity |
| `GET` | `/api/v1/faculty/dashboard` | `faculty` | Returns assigned courses, total enrolled students, active assessments, pending evaluations & activity |
| `GET` | `/api/v1/courses` | Authenticated | Role-scoped courses (enrolled for student, assigned for faculty, all for admin) |
| `GET` | `/api/v1/assessments` | Authenticated | Role-scoped assessments |
| `POST` | `/api/v1/assessments` | `faculty` / `admin` | Creates assessment; enforces faculty course ownership (`403` on unassigned courses) |
| `GET` | `/api/v1/users/profile` | Authenticated | Returns authenticated user profile |
| `PATCH` | `/api/v1/users/profile` | Authenticated | Updates permitted profile fields (`full_name`, `phone`, `bio`); rejects privilege escalation (`422`) |
| `GET` | `/health` | Public | Service liveness check |
| `GET` | `/ready` | Public | Database connectivity readiness check (`SELECT 1`) |
