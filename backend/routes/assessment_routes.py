"""
Multi-agent assessment execution, history, agent status, and PDF report routes.
"""

import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from ..database.db import db_manager
from ..schemas.assessment import AssessmentRunRequest
from ..services.agent_orchestrator import orchestrator
from ..services.report_generator import generate_pdf_bytes, save_pdf_report

router = APIRouter(prefix="/api", tags=["Assessment & Agents"])
BASE_DIR = Path(__file__).resolve().parent.parent.parent
SAMPLE_PATH = BASE_DIR / "data" / "sample_campus_data.json"
REPORTS_DIR = BASE_DIR / "reports"


@router.post("/assessment/run")
def run_assessment(request: Optional[AssessmentRunRequest] = None):
    submission_id = None
    campus_payload = None

    if request and request.campus_data is not None:
        campus_payload = request.campus_data.model_dump()
        submission_id = db_manager.save_campus_data(campus_payload)
    else:
        latest = db_manager.get_latest_campus_data()
        if latest is not None:
            submission_id = latest.get("submission_id")
            campus_payload = latest
        elif SAMPLE_PATH.exists():
            campus_payload = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
            submission_id = db_manager.save_campus_data(campus_payload)
        else:
            raise HTTPException(status_code=400, detail="No campus data available to assess.")

    report = orchestrator.run_assessment(campus_payload)
    assessment_id = db_manager.save_assessment_run(submission_id, report)
    report["assessment_id"] = assessment_id
    return report


@router.get("/assessment/latest")
def get_latest_assessment():
    latest = db_manager.get_latest_assessment()
    if latest is None:
        raise HTTPException(status_code=404, detail="No assessment has been executed yet.")
    return latest


@router.get("/assessment/history")
def get_assessment_history(limit: int = Query(default=25, ge=1, le=100)):
    return {"history": db_manager.get_assessment_history(limit=limit)}


@router.get("/agents")
def get_agents():
    return {"agents": orchestrator.list_agents()}


@router.get("/assessment/report")
def get_assessment_report(format: str = Query(default="json", pattern="^(json|pdf)$")):
    latest = db_manager.get_latest_assessment()
    if latest is None:
        raise HTTPException(status_code=404, detail="No assessment report available. Run an assessment first.")

    if format == "pdf":
        pdf_bytes = generate_pdf_bytes(latest)
        save_pdf_report(latest, REPORTS_DIR / f"campus_report_{latest.get('assessment_id', 'latest')}.pdf")
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=campus_assessment_report.pdf"},
        )

    return latest
