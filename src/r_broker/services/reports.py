"""Report generation for completed research jobs."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from docx import Document
from fpdf import FPDF


def write_docx_report(
    *,
    prompt: str,
    preset: str,
    result: dict[str, Any],
    output_path: Path,
) -> Path:
    """Write a DOCX report for a normalized research result."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    document = Document()
    document.add_heading("Deep Research Report", level=0)
    document.add_paragraph(f"Preset: {preset}")
    document.add_heading("Research Question", level=1)
    document.add_paragraph(prompt)
    document.add_heading("Answer", level=1)
    document.add_paragraph(str(result.get("final_answer") or "No answer returned."))
    _add_sources(document, result.get("citations") or [])
    _add_usage(document, result.get("usage") or {})
    document.save(output_path)
    return output_path


def write_pdf_report(
    *,
    prompt: str,
    preset: str,
    result: dict[str, Any],
    output_path: Path,
) -> Path:
    """Write a simple PDF report for a normalized research result."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 18)
    pdf.multi_cell(0, 10, "Deep Research Report", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(0, 6, f"Preset: {preset}", new_x="LMARGIN", new_y="NEXT")
    _pdf_section(pdf, "Research Question", prompt)
    _pdf_section(pdf, "Answer", str(result.get("final_answer") or "No answer returned."))
    citations = result.get("citations") or []
    if citations:
        sources = "\n".join(
            f"{item.get('index', idx)}. {item.get('title', 'Source')} | {item.get('url', '')}"
            for idx, item in enumerate(citations, start=1)
        )
        _pdf_section(pdf, "Sources", sources)
    pdf.output(str(output_path))
    return output_path


def _add_sources(document: Document, citations: list[dict[str, Any]]) -> None:
    document.add_heading("Sources", level=1)
    if not citations:
        document.add_paragraph("No citations returned.")
        return
    for index, citation in enumerate(citations, start=1):
        label = citation.get("index", index)
        title = citation.get("title", "Source")
        url = citation.get("url", "")
        document.add_paragraph(f"[{label}] {title} | {url}", style="List Bullet")


def _add_usage(document: Document, usage: dict[str, Any]) -> None:
    if not usage:
        return
    document.add_heading("Usage", level=1)
    table = document.add_table(rows=1, cols=2)
    table.rows[0].cells[0].text = "Metric"
    table.rows[0].cells[1].text = "Value"
    for key, value in usage.items():
        cells = table.add_row().cells
        cells[0].text = str(key)
        cells[1].text = str(value)


def _pdf_section(pdf: FPDF, title: str, body: str) -> None:
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 13)
    pdf.multi_cell(0, 7, title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.multi_cell(0, 6, body, new_x="LMARGIN", new_y="NEXT")
