"""
SQLite database management for Multi-Agent Campus Assessment System.
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "campus_assessment.db"


class DatabaseManager:
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS campus_submissions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    campus_name TEXT NOT NULL,
                    department TEXT NOT NULL,
                    academic_year TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS assessment_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    submission_id INTEGER,
                    campus_name TEXT NOT NULL,
                    department TEXT NOT NULL,
                    overall_score REAL NOT NULL,
                    classification TEXT NOT NULL,
                    academic_score REAL NOT NULL,
                    faculty_score REAL NOT NULL,
                    infrastructure_score REAL NOT NULL,
                    student_score REAL NOT NULL,
                    placement_score REAL NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (submission_id) REFERENCES campus_submissions (id)
                )
            """)
            conn.commit()

    def save_campus_data(self, payload: Dict[str, Any]) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO campus_submissions (campus_name, department, academic_year, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    payload["campus_name"],
                    payload["department"],
                    payload.get("academic_year", "2025-2026"),
                    json.dumps(payload),
                    now,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def get_latest_campus_data(self) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, payload_json, created_at FROM campus_submissions ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            data = json.loads(row["payload_json"])
            data["submission_id"] = row["id"]
            data["created_at"] = row["created_at"]
            return data

    def list_campus_data(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, campus_name, department, academic_year, payload_json, created_at FROM campus_submissions ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            results = []
            for r in rows:
                item = json.loads(r["payload_json"])
                item["submission_id"] = r["id"]
                item["created_at"] = r["created_at"]
                results.append(item)
            return results

    def save_assessment_run(self, submission_id: Optional[int], report: Dict[str, Any]) -> int:
        now = datetime.now(timezone.utc).isoformat()
        scores = report["domain_scores"]
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO assessment_runs (
                    submission_id, campus_name, department, overall_score, classification,
                    academic_score, faculty_score, infrastructure_score, student_score, placement_score,
                    report_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    submission_id,
                    report["campus_name"],
                    report["department"],
                    report["overall_score"],
                    report["classification"],
                    scores["academic"],
                    scores["faculty"],
                    scores["infrastructure"],
                    scores["student_satisfaction"],
                    scores["placement"],
                    json.dumps(report),
                    now,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def get_latest_assessment(self) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, report_json, created_at FROM assessment_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            data = json.loads(row["report_json"])
            data["assessment_id"] = row["id"]
            data["created_at"] = row["created_at"]
            return data

    def get_assessment_history(self, limit: int = 25) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, campus_name, department, overall_score, classification,
                       academic_score, faculty_score, infrastructure_score, student_score, placement_score,
                       created_at
                FROM assessment_runs
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]


db_manager = DatabaseManager()
