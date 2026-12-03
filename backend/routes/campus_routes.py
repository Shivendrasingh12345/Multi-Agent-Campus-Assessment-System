"""
Campus data submission and retrieval routes.
"""

import json
from pathlib import Path
from fastapi import APIRouter, HTTPException

from ..database.db import db_manager
from ..schemas.assessment import CampusDataInput

router = APIRouter(prefix="/api", tags=["Campus Data"])
SAMPLE_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "sample_campus_data.json"


@router.post("/campus-data")
def submit_campus_data(payload: CampusDataInput):
    data_dict = payload.model_dump()
    submission_id = db_manager.save_campus_data(data_dict)
    return {
        "status": "saved",
        "submission_id": submission_id,
        "campus_name": payload.campus_name,
        "department": payload.department,
        "data": data_dict,
    }


@router.get("/campus-data")
def get_campus_data():
    latest = db_manager.get_latest_campus_data()
    history = db_manager.list_campus_data(limit=10)
    if latest is None and SAMPLE_PATH.exists():
        sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        return {"latest": sample, "is_sample": True, "history": history}
    if latest is None:
        raise HTTPException(status_code=404, detail="No campus data submitted yet.")
    return {"latest": latest, "is_sample": False, "history": history}


@router.get("/campus-data/sample")
def get_sample_campus_data():
    if not SAMPLE_PATH.exists():
        raise HTTPException(status_code=404, detail="Sample campus data file not found.")
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
