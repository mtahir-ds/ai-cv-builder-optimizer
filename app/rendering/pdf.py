"""PDF export with ReportLab: real, selectable text in a single column."""

import io
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate

from app.rendering.blocks import TEMPLATES, to_blocks
from app.schemas import CVDocument


def render_pdf(cv: CVDocument, template: str = "classic") -> bytes:
    look = TEMPLATES[template]
    color = HexColor(f"#{look['color']}")
    base = ParagraphStyle("text", fontName=look["pdf_font"], fontSize=10.5, leading=14, spaceAfter=2)

    def style(name: str, **changes) -> ParagraphStyle:
        return ParagraphStyle(name, parent=base, **changes)

    styles = {
        "text": base,
        "name": style("name", fontName=look["pdf_bold"], fontSize=18, leading=22, textColor=color),
        "contact": style("contact", fontSize=9.5),
        "heading": style("heading", fontName=look["pdf_bold"], fontSize=12, textColor=color,
                         spaceBefore=10, spaceAfter=4, borderWidth=0, keepWithNext=1),
        "entry": style("entry", fontName=look["pdf_bold"], spaceBefore=4, keepWithNext=1),
        "dates": style("dates", fontSize=9.5, keepWithNext=1),
        "bullet": style("bullet", leftIndent=12, bulletIndent=2),
    }
    buffer = io.BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                                 topMargin=15 * mm, bottomMargin=15 * mm,
                                 title=f"CV - {cv.full_name or 'candidate'}", author=cv.full_name or "")
    # escape(): user text such as "<b>" must be printed, not treated as markup
    document.build([Paragraph(escape(text), styles[kind], bulletText="•" if kind == "bullet" else None)
                    for kind, text in to_blocks(cv)])
    return buffer.getvalue()
