# Database Schema — Phase 1 (10 Normalized Tables)

Managed by SQLAlchemy 2.0 (`backend/models/orm.py`) and Alembic (`backend/alembic/versions/0001_phase1_initial_schema.py`).

| Table | Primary Key | Key Constraints & Relationships |
|---|---|---|
| `roles` | `id` | `name` UNIQUE (`student`, `faculty`, `admin`) |
| `departments` | `id` | `code` UNIQUE, `name` UNIQUE |
| `users` | `id` | `email` UNIQUE, FK `role_id -> roles.id`, Argon2 `password_hash`, `created_at`, `updated_at` |
| `student_profiles` | `id` | `user_id` UNIQUE FK -> `users.id`, FK `department_id -> departments.id`, `roll_number` UNIQUE |
| `faculty_profiles` | `id` | `user_id` UNIQUE FK -> `users.id`, FK `department_id -> departments.id`, `employee_code` UNIQUE |
| `courses` | `id` | `code` UNIQUE, FK `department_id -> departments.id`, FK `faculty_id -> faculty_profiles.id` |
| `enrollments` | `id` | UNIQUE(`student_id`, `course_id`), FKs -> `student_profiles.id`, `courses.id` |
| `assessments` | `id` | Composite index `(course_id, status)`, FKs -> `courses.id`, `users.id` |
| `refresh_sessions` | `id` (UUID) | `token_hash` UNIQUE (SHA-256), FK `user_id -> users.id`, `revoked`, `replaced_by_session_id`, `expires_at` |
| `audit_logs` | `id` | FK `user_id -> users.id`, `event_type`, `status`, `ip_address`, `details`, `created_at` |

## Migration & Seed Commands
```bash
alembic upgrade head
python -m backend.database.seed
```
