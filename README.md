# Multi-Agent Campus Assessment System (Phase 1 Foundation & Auth)

An industry-ready, modular full-stack platform for university campus assessment built with **FastAPI**, **React + TypeScript + Vite + Tailwind CSS**, **PostgreSQL**, **SQLAlchemy 2.0**, **Alembic**, and **Argon2 + JWT + Refresh Token Rotation**.

## Quick Start (Docker Compose — PostgreSQL + Backend + Frontend)

```bash
cp .env.example .env
docker compose up --build
```
- Frontend UI: `http://localhost:3000`
- Backend Swagger Docs: `http://localhost:8000/docs`
- Health / Readiness: `http://localhost:8000/health` & `http://localhost:8000/ready`

## Local Development Setup

### Backend
```bash
pip install -r backend/requirements.txt
alembic upgrade head
python -m backend.database.seed
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend (`frontend-app/`)
```bash
cd frontend-app
npm install
npm run dev
```
Open `http://localhost:5173`.

## Demo Accounts
| Role | Email | Password |
|---|---|---|
| Student | `student.demo@campus.edu` | `Student@123` |
| Faculty | `faculty.demo@campus.edu` | `Faculty@123` |
| Admin | `admin.demo@campus.edu` | `Admin@123` |

## Testing
- **Backend (Pytest):** `pytest -c pytest.ini -v`
- **Frontend (Vitest + Build):** `cd frontend-app && npm run test && npm run build`

## Documentation
- [Architecture](docs/architecture.md)
- [Database Schema](docs/database-schema.md)
- [API Documentation](docs/api-documentation.md)
- [Authentication & Security](docs/authentication.md)
- [Phase 1 Report](docs/phase-1-report.md)
