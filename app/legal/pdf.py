"""Small ReportLab helper shared by notice and packet PDFs."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Sequence

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas


def _safe_text(text: str) -> str:
    """Standard PDF fonts use WinAnsi, which is effectively CP1252."""
    return text.encode("cp1252", errors="replace").decode("cp1252")


def build_pdf(
    title: str,
    lines: Sequence[str],
    path: str | Path | None = None,
) -> bytes:
    """Render simple text lines to PDF bytes, optionally writing them to path."""
    buffer = io.BytesIO()
    page_width, page_height = A4
    margin = 54
    max_width = page_width - (2 * margin)
    bottom = margin

    pdf = canvas.Canvas(buffer, pagesize=A4, pageCompression=0)
    pdf.setTitle(_safe_text(title))
    pdf.setAuthor("Parchahi")
    pdf.setSubject("Parchahi generated document")

    y = page_height - margin

    def new_page() -> None:
        nonlocal y
        pdf.showPage()
        y = page_height - margin

    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(margin, y, _safe_text(title))
    y -= 24

    for raw_line in lines:
        line = _safe_text(str(raw_line))
        if not line.strip():
            y -= 8
            continue

        heading = line.startswith("## ")
        if heading:
            line = line[3:].strip()
            font, size, leading, gap = "Helvetica-Bold", 11, 14, 5
        else:
            font, size, leading, gap = "Helvetica", 9.5, 12, 2

        paragraphs = simpleSplit(line, font, size, max_width)
        for part in paragraphs or [""]:
            if y < bottom + leading:
                new_page()
                pdf.setFont("Helvetica-Bold", 11)
                pdf.drawString(margin, y, _safe_text(title))
                y -= 18
            pdf.setFont(font, size)
            pdf.drawString(margin, y, part)
            y -= leading
        y -= gap

    pdf.showPage()
    pdf.save()
    data = buffer.getvalue()

    if path is not None:
        output = Path(path)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(data)
    return data
