"""
Pure-Python PDF report generator (PDF 1.4) for Campus Assessment Reports.
Produces a valid, downloadable PDF without requiring external C/PDF libraries.
"""

from pathlib import Path
from typing import Any, Dict, List


def _escape_pdf_text(text: str) -> str:
    clean = text.encode("latin-1", errors="replace").decode("latin-1")
    return clean.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_line(text: str, max_chars: int = 86) -> List[str]:
    words = text.split()
    if not words:
        return [""]
    lines: List[str] = []
    curr = words[0]
    for w in words[1:]:
        if len(curr) + 1 + len(w) <= max_chars:
            curr += " " + w
        else:
            lines.append(curr)
            curr = w
    lines.append(curr)
    return lines


def generate_pdf_bytes(report: Dict[str, Any]) -> bytes:
    lines: List[str] = [
        "MULTI-AGENT CAMPUS ASSESSMENT SYSTEM - FINAL REPORT",
        "=" * 64,
        f"Campus: {report.get('campus_name', 'N/A')}",
        f"Department: {report.get('department', 'N/A')} | Year: {report.get('academic_year', 'N/A')}",
        f"Overall Score: {report.get('overall_score', 0)}/100 ({report.get('classification', 'N/A')})",
        "",
        "EXECUTIVE SUMMARY:",
    ]
    lines.extend(_wrap_line(report.get("executive_summary", "")))
    lines.append("")
    lines.append("SCORING FORMULA:")
    lines.extend(_wrap_line(report.get("scoring_formula", "")))
    lines.append("")
    lines.append("DOMAIN SCORES:")
    for domain, score in report.get("domain_scores", {}).items():
        w = report.get("weights", {}).get(domain, 0)
        lines.append(f"  - {domain.replace('_', ' ').title()}: {score}/100 (Weight: {int(w * 100)}%)")

    lines.append("")
    lines.append("CAMPUS STRENGTHS:")
    for s in report.get("campus_strengths", [])[:6]:
        lines.extend(_wrap_line(f"  + {s}"))

    lines.append("")
    lines.append("CRITICAL WEAKNESSES:")
    for w in report.get("critical_weaknesses", [])[:6]:
        lines.extend(_wrap_line(f"  - {w}"))

    lines.append("")
    lines.append("PRIORITIZED RECOMMENDATIONS:")
    for rec in report.get("prioritized_recommendations", [])[:8]:
        lines.extend(_wrap_line(f"  [{rec['priority']}] ({rec['domain']}): {rec['recommendation']}"))

    # Build a clean single-page or multi-page PDF 1.4
    lines_per_page = 46
    pages = [lines[i : i + lines_per_page] for i in range(0, len(lines), lines_per_page)] or [[]]

    objects: List[bytes] = []
    # 1: Catalog, 2: Pages, 3: Font
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")

    page_obj_nums = []
    content_obj_nums = []
    next_id = 4
    for _ in pages:
        page_obj_nums.append(next_id)
        content_obj_nums.append(next_id + 1)
        next_id += 2

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_nums)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(pages)} >>\nendobj\n".encode("latin-1"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    for page_lines, pid, cid in zip(pages, page_obj_nums, content_obj_nums):
        stream_cmds = ["BT", "/F1 10 Tf", "45 760 Td", "15 TL"]
        for idx, line in enumerate(page_lines):
            esc = _escape_pdf_text(line)
            if idx == 0:
                stream_cmds.append(f"({esc}) Tj")
            else:
                stream_cmds.append(f"T* ({esc}) Tj")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")

        page_obj = (
            f"{pid} 0 obj\n"
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>\n"
            f"endobj\n"
        ).encode("latin-1")
        content_obj = (
            f"{cid} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )
        objects.append(page_obj)
        objects.append(content_obj)

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    pdf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    return bytes(pdf)


def save_pdf_report(report: Dict[str, Any], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(generate_pdf_bytes(report))
    return out_path
