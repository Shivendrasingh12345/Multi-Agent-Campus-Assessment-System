import copy
import json
from pathlib import Path
from fastapi.testclient import TestClient

from backend.agents.academic_agent import AcademicAssessmentAgent
from backend.agents.coordinator_agent import CoordinatorAssessmentAgent
from backend.agents.faculty_agent import FacultyAssessmentAgent
from backend.agents.infrastructure_agent import InfrastructureAssessmentAgent
from backend.agents.placement_agent import PlacementAssessmentAgent
from backend.agents.student_agent import StudentSatisfactionAgent
from backend.database.db import DatabaseManager
from backend.main import app
from backend.services.llm_helper import enhance_executive_summary
from backend.services.scoring_engine import classify_score, compute_overall_score

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DATA = json.loads((ROOT / "data" / "sample_campus_data.json").read_text(encoding="utf-8"))
client = TestClient(app)


def test_valid_campus_data_submission():
    r = client.post("/api/campus-data", json=SAMPLE_DATA)
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "saved"
    assert body["submission_id"] >= 1


def test_missing_campus_information_rejected():
    missing = copy.deepcopy(SAMPLE_DATA)
    del missing["academic"]
    assert client.post("/api/campus-data", json=missing).status_code == 422


def test_invalid_academic_scores_rejected():
    bad_acad = copy.deepcopy(SAMPLE_DATA)
    bad_acad["academic"]["pass_percentage"] = 145.0
    assert client.post("/api/campus-data", json=bad_acad).status_code == 422

    bad_cgpa = copy.deepcopy(SAMPLE_DATA)
    bad_cgpa["academic"]["average_cgpa"] = 12.5
    assert client.post("/api/campus-data", json=bad_cgpa).status_code == 422


def test_invalid_placement_percentages_and_packages_rejected():
    bad_place = copy.deepcopy(SAMPLE_DATA)
    bad_place["placement"]["placement_percentage"] = -5.0
    assert client.post("/api/campus-data", json=bad_place).status_code == 422

    bad_pkg = copy.deepcopy(SAMPLE_DATA)
    bad_pkg["placement"]["average_package_lpa"] = 20.0
    bad_pkg["placement"]["highest_package_lpa"] = 10.0
    assert client.post("/api/campus-data", json=bad_pkg).status_code == 422


def test_individual_agent_execution():
    agents_and_keys = [
        (AcademicAssessmentAgent(), "academic"),
        (FacultyAssessmentAgent(), "faculty"),
        (InfrastructureAssessmentAgent(), "infrastructure"),
        (StudentSatisfactionAgent(), "student_satisfaction"),
        (PlacementAssessmentAgent(), "placement"),
    ]
    for agent, key in agents_and_keys:
        res = agent.evaluate(SAMPLE_DATA[key])
        assert 0.0 <= res.score <= 100.0
        assert res.summary
        assert len(res.recommendations) >= 1


def test_coordinator_aggregation():
    results = [
        AcademicAssessmentAgent().evaluate(SAMPLE_DATA["academic"]),
        FacultyAssessmentAgent().evaluate(SAMPLE_DATA["faculty"]),
        InfrastructureAssessmentAgent().evaluate(SAMPLE_DATA["infrastructure"]),
        StudentSatisfactionAgent().evaluate(SAMPLE_DATA["student_satisfaction"]),
        PlacementAssessmentAgent().evaluate(SAMPLE_DATA["placement"]),
    ]
    consolidated = CoordinatorAssessmentAgent().consolidate(SAMPLE_DATA, results)
    assert 0.0 <= consolidated["overall_score"] <= 100.0
    assert len(consolidated["agent_reports"]) == 5
    assert len(consolidated["prioritized_recommendations"]) >= 5
    assert "Overall Score =" in consolidated["scoring_formula"]


def test_overall_score_calculation():
    scores = {
        "academic": 90.0,
        "faculty": 80.0,
        "infrastructure": 70.0,
        "student_satisfaction": 60.0,
        "placement": 80.0,
    }
    # 90*0.25 + 80*0.20 + 70*0.20 + 60*0.15 + 80*0.20 = 22.5 + 16 + 14 + 9 + 16 = 77.5
    overall, label, contribs = compute_overall_score(scores)
    assert overall == 77.5
    assert label == "Very Good"
    assert round(sum(contribs.values()), 2) == 77.5
    assert classify_score(95.0) == "Excellent"
    assert classify_score(65.0) == "Good"
    assert classify_score(45.0) == "Needs Improvement"
    assert classify_score(30.0) == "Critical"


def test_api_endpoints_and_pdf_report():
    r_run = client.post("/api/assessment/run", json={"campus_data": SAMPLE_DATA, "use_latest_saved": False})
    assert r_run.status_code == 200
    assert client.get("/api/campus-data").status_code == 200
    assert client.get("/api/assessment/latest").status_code == 200
    assert len(client.get("/api/assessment/history").json()["history"]) >= 1
    assert len(client.get("/api/agents").json()["agents"]) == 6

    r_pdf = client.get("/api/assessment/report?format=pdf")
    assert r_pdf.status_code == 200
    assert r_pdf.headers["content-type"] == "application/pdf"
    assert r_pdf.content.startswith(b"%PDF-1.4")


def test_database_storage(tmp_path: Path):
    db = DatabaseManager(db_path=tmp_path / "test.db")
    sub_id = db.save_campus_data(SAMPLE_DATA)
    assert sub_id >= 1
    latest = db.get_latest_campus_data()
    assert latest["campus_name"] == SAMPLE_DATA["campus_name"]


def test_llm_rule_based_fallback(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    fallback = "Rule-based executive summary."
    assert enhance_executive_summary({"campus_name": "Test"}, fallback) == fallback
