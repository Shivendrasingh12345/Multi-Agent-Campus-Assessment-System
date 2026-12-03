# Multi-Agent Campus Assessment System

An AI-powered multi-agent web application that evaluates university campus quality across five specialized domains using independent Python agents, a Coordinator Agent, transparent weighted scoring, SQLite persistence, Chart.js visualizations, and downloadable PDF reports.

---

## Problem Statement
University quality assurance involves fragmented metrics across academics, faculty, infrastructure, student satisfaction, and placements. Manual evaluations are slow, opaque, and inconsistent.

## Objectives
- Evaluate five core campus domains independently using dedicated AI agents.
- Consolidate findings into a transparent, weighted overall score (`0–100`).
- Identify domain strengths, critical weaknesses, and prioritized recommendations.
- Persist assessment history in SQLite and export downloadable PDF reports.

---

## Multi-Agent Architecture

```mermaid
flowchart LR
    U[User / Dashboard UI] --> API[FastAPI REST Backend]
    API --> DB[(SQLite Database)]
    API --> ORCH[Agent Orchestrator]
    ORCH --> A1[Academic Agent 25%]
    ORCH --> A2[Faculty Agent 20%]
    ORCH --> A3[Infrastructure Agent 20%]
    ORCH --> A4[Student Satisfaction Agent 15%]
    ORCH --> A5[Placement Agent 20%]
    A1 --> COORD[Coordinator Agent]
    A2 --> COORD
    A3 --> COORD
    A4 --> COORD
    A5 --> COORD
    COORD --> PDF[PDF Report Generator]
    COORD --> DB
    COORD --> U
```

## Agent Responsibilities
1. **Academic Assessment Agent (25%):** Pass percentage, average CGPA, distinction rate, attendance, research publications.
2. **Faculty Assessment Agent (20%):** PhD ratio, experience, student feedback, student-faculty ratio, FDP participation.
3. **Infrastructure Assessment Agent (20%):** Classrooms, laboratories, library, Wi-Fi reliability, maintenance.
4. **Student Satisfaction Agent (15%):** Overall satisfaction, extracurriculars, support services, grievance resolution, complaints.
5. **Placement Assessment Agent (20%):** Placement percentage, average/highest salary packages, internships, recruiter count.
6. **Coordinator / Chief Assessment Agent:** Aggregates all 5 reports, calculates overall weighted score, classifies performance (`Excellent` / `Very Good` / `Good` / `Needs Improvement` / `Critical`), and ranks prioritized recommendations.

---

## Technology Stack
- **Frontend:** HTML5, CSS3, Vanilla JavaScript, Chart.js
- **Backend:** Python 3.10+, FastAPI, Pydantic v2, Uvicorn
- **Database:** SQLite
- **Testing:** pytest, httpx

---

## Installation & Running

```bash
cd multi-agent-campus-assessment
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Open in browser:
- **Dashboard:** `http://127.0.0.1:8000/static/dashboard.html`
- **Campus Data Entry:** `http://127.0.0.1:8000/static/index.html`
- **OpenAPI Docs:** `http://127.0.0.1:8000/docs`

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/campus-data` | Validate and store campus data in SQLite |
| `GET` | `/api/campus-data` | Retrieve latest campus data and submission history |
| `POST` | `/api/assessment/run` | Execute all 6 agents and save consolidated report |
| `GET` | `/api/assessment/latest` | Retrieve latest assessment report |
| `GET` | `/api/assessment/history` | List past assessment runs from SQLite |
| `GET` | `/api/agents` | List all 6 agents, responsibilities, and execution status |
| `GET` | `/api/assessment/report?format=pdf` | Download final report as PDF (or `format=json`) |

---

## Running Tests

```bash
pytest tests/ -v
```

## Future Scope
- Optional LLM narrative synthesis via `OPENAI_API_KEY` (rule-based engine runs by default).
- Multi-campus side-by-side comparison and semester-over-semester trend charts.
- Role-based authentication for department heads and accreditation reviewers.
