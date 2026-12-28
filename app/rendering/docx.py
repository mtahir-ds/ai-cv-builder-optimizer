"""DOCX export: uses Word's built-in heading and list styles, which ATS parsers recognise."""

import io

from docx import Document
from docx.shared import Mm, Pt, RGBColor

from app.rendering.blocks import TEMPLATES, to_blocks
from app.schemas import CVDocument

WORD_STYLES = {"name": "Title", "heading": "Heading 1", "entry": "Heading 2", "bullet": "List Bullet"}


def render_docx(cv: CVDocument, template: str = "classic") -> bytes:
    look = TEMPLATES[template]
    document = Document()
    page = document.sections[0]
    page.page_height, page.page_width = Mm(297), Mm(210)
    page.left_margin = page.right_margin = Mm(18)
    page.top_margin = page.bottom_margin = Mm(15)

    sizes = {"Normal": 10.5, "Title": 18, "Heading 1": 12, "Heading 2": 10.5, "List Bullet": 10.5}
    for name, size in sizes.items():
        style = document.styles[name]
        style.font.name, style.font.size = look["docx_font"], Pt(size)
        if name in ("Title", "Heading 1"):
            style.font.color.rgb = RGBColor.from_string(look["color"])
        elif name == "Heading 2":
            style.font.color.rgb = RGBColor(0, 0, 0)

    for kind, text in to_blocks(cv):
        document.add_paragraph(text, style=WORD_STYLES.get(kind, "Normal"))
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
