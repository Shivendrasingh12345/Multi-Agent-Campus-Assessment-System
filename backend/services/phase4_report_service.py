"""
Phase 4 Professional PDF Report Generator for:
1. Individual Student Performance Report
2. Faculty Class Performance Report
3. Assessment Result Report
Reuses the pure-Python PDF 1.4 generator for zero external C-library fragility.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from .report_generator import _escape_pdf_text, _wrap_line


def _lines_to_pdf_bytes(lines: List[str]) -> bytes:
    lines_per_page = 46
    pages = [lines[i : i + lines_per_page] for i in range(0, len(lines), lines_per_page)] or [[]]
    objects: List[bytes] = [b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"]

    page_ids, content_ids = [], []
    nid = 4
    for _ in pages:
        page_ids.append(nid)
        content_ids.append(nid + 1)
        nid += 2

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>\nendobj\n".encode("latin-1"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    total_pages = len(pages)
    for page_num, (plines, pid, cid) in enumerate(zip(pages, page_ids, content_ids), start=1):
        cmds = ["BT", "/F1 10 Tf", "45 760 Td", "15 TL"]
        full_lines = list(plines) + ["", f"Page {page_num} of {total_pages}"]
        for idx, line in enumerate(full_lines):
            esc = _escape_pdf_text(line)
            cmds.append(f"({esc}) Tj" if idx == 0 else f"T* ({esc}) Tj")
        cmds.append("ET")
        stream = "\n".join(cmds).encode("latin-1")
        objects.append(
            f"{pid} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>\nendobj\n".encode("latin-1")
        )
        objects.append(
            f"{cid} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream\nendobj\n"
        )

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)
    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    pdf.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return bytes(pdf)


def build_student_performance_pdf(
    report_id: str,
    student_name: str,
    roll_number: str,
    overview: Dict[str, Any],
    competencies: List[Dict[str, Any]],
    gaps: List[Dict[str, Any]],
    recommendations: List[Dict[str, Any]],
) -> bytes:
    lines: List[str] = [
        "MULTI-AGENT CAMPUS ASSESSMENT SYSTEM - STUDENT PERFORMANCE REPORT",
        "=" * 68,
        f"Report ID: {report_id} | Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"Student: {student_name} | Roll No: {roll_number}",
        "",
        "OVERALL PUBLISHED PERFORMANCE:",
        f"  Evaluated Assessments: {overview.get('assessments_evaluated', 0)}",
        f"  Average Score: {overview.get('average_percentage', 'N/A')}% | Median: {overview.get('median_percentage', 'N/A')}%",
        f"  Pass Rate: {overview.get('pass_percentage', 'N/A')}%",
        "",
        "COMPETENCY SCORES:",
    ]
    for c in competencies:
        sc = f"{c['calculated_score']}%" if c["calculated_score"] is not None else "Insufficient Evidence"
        lines.append(f"  - {c['competency_name']}: {sc} ({c['mastery_level']}, target {c['target_score']}%)")

    lines.append("")
    lines.append("IDENTIFIED SKILL GAPS:")
    for g in gaps:
        if g.get("gap_value", 0) > 0:
            lines.extend(_wrap_line(f"  [{g['priority']}] {g['competency_name']}: gap {g['gap_value']}% - {g['explanation']}"))

    lines.append("")
    lines.append("PERSONALIZED LEARNING RECOMMENDATIONS:")
    for r in recommendations[:6]:
        lines.extend(_wrap_line(f"  - [{r.get('priority')}] {r.get('measurable_objective')}"))

    return _lines_to_pdf_bytes(lines)


def build_faculty_class_pdf(
    report_id: str,
    course_code: str,
    course_title: str,
    course_stats: Dict[str, Any],
) -> bytes:
    lines: List[str] = [
        "MULTI-AGENT CAMPUS ASSESSMENT SYSTEM - FACULTY CLASS REPORT",
        "=" * 68,
        f"Report ID: {report_id} | Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        f"Course: {course_code} - {course_title}",
        "",
        "CLASS METRICS (PUBLISHED EVALUATIONS):",
        f"  Enrolled Students: {course_stats.get('total_enrolled_students', 0)}",
        f"  Assessments: {course_stats.get('total_assessments', 0)} | Submissions: {course_stats.get('total_submissions', 0)}",
        f"  Participation Rate: {course_stats.get('participation_rate_pct', 0)}%",
        f"  Class Average: {course_stats.get('class_average_pct', 'N/A')}% | Median: {course_stats.get('median_pct', 'N/A')}%",
        f"  Pass Percentage: {course_stats.get('pass_percentage', 'N/A')}%",
    ]
    return _lines_to_pdf_bytes(lines)


def write_pdf_file(pdf_bytes: bytes, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pdf_bytes)
    return path
