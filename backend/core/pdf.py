"""ReportLab helpers. Every generated PDF carries the DEMO watermark (no legal validity claimed)."""

import io

from django.utils import timezone
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

DEMO_WATERMARK = "DEMO — not a legally valid notarization"


def _watermark(c, width, height, text):
    c.saveState()
    c.setFont("Helvetica-Bold", 30)
    c.setFillGray(0.85)
    c.translate(width / 2, height / 2)
    c.rotate(35)
    c.drawCentredString(0, 0, text)
    c.restoreState()
    c.setFont("Helvetica-Oblique", 8)
    c.setFillGray(0.4)
    c.drawString(20 * mm, 10 * mm, text)
    c.setFillGray(0)


def render_text_pdf(title, body, meta_lines=(), watermark=DEMO_WATERMARK):
    """Render a simple A4 PDF: title, metadata lines, wrapped body text. Returns bytes."""
    buf = io.BytesIO()
    width, height = A4
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(title)
    left, right, top, bottom = 20 * mm, width - 20 * mm, height - 20 * mm, 20 * mm

    def new_page():
        _watermark(c, width, height, watermark)
        return top

    y = new_page()
    c.setFont("Helvetica-Bold", 15)
    c.drawString(left, y, title[:90])
    y -= 9 * mm
    c.setFont("Helvetica", 9)
    for line in list(meta_lines) + [f"Generated {timezone.now():%Y-%m-%d %H:%M %Z}"]:
        c.drawString(left, y, str(line)[:120])
        y -= 5 * mm
    y -= 4 * mm
    c.setFont("Helvetica", 11)
    for paragraph in str(body).splitlines() or [""]:
        for line in simpleSplit(paragraph, "Helvetica", 11, right - left) or [""]:
            if y < bottom:
                c.showPage()
                y = new_page()
                c.setFont("Helvetica", 11)
            c.drawString(left, y, line)
            y -= 6 * mm
    c.showPage()
    c.save()
    return buf.getvalue()
