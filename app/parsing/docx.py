"""DOCX to text, including tables, text boxes, headers and footers."""

import io
import zipfile

from docx import Document
from docx.oxml.ns import qn
from docx.text.run import Run

from app.config import get_settings
from app.errors import InvalidInput


def _is_hidden(run: Run) -> bool:
    """Hidden, tiny, or white text on a white background."""
    font = run.font
    if font.hidden or (font.size is not None and font.size.pt < 4):
        return True
    color = run._element.xpath("./w:rPr/w:color/@w:val")
    if color and color[0].upper() == "FFFFFF":
        # white is visible only if the text, paragraph or table cell is shaded
        fills = run._element.xpath("ancestor-or-self::*/*[self::w:rPr or self::w:pPr or self::w:tcPr]"
                                   "/w:shd/@w:fill")
        return not any(f.upper() not in ("FFFFFF", "AUTO") for f in fills)
    return False


def _xml_text(root) -> list[str]:
    """Read every paragraph in document order. This reaches table cells and text boxes too."""
    lines = []
    for paragraph in root.iter(qn("w:p")):
        # Word stores each text box twice (new and old format); skip the old "Fallback" copy
        if any(a.tag.endswith("}Fallback") for a in paragraph.iterancestors()):
            continue
        parts = []
        for r in paragraph.iter(qn("w:r")):
            # a text box inside this paragraph has its own paragraphs: don't read them twice
            if next(r.iterancestors(qn("w:p"))) is not paragraph:
                continue
            run = Run(r, None)
            if not _is_hidden(run):
                parts.append(run.text)
        line = "".join(parts).strip()
        if line:
            lines.append(line)
    return lines


def extract_docx(data: bytes) -> str:
    """Return the visible text of a DOCX."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if "word/document.xml" not in archive.namelist():
                raise InvalidInput("This file is not a Word document.")
            if sum(i.file_size for i in archive.infolist()) > get_settings().max_docx_unzipped_bytes:
                raise InvalidInput("The Word document is too large when unpacked.")
        document = Document(io.BytesIO(data))
        # contact details are often in the header, so read headers first and footers last
        headers = [s.header for s in document.sections if not s.header.is_linked_to_previous]
        footers = [s.footer for s in document.sections if not s.footer.is_linked_to_previous]
        lines: list[str] = []
        for part in headers:
            lines += _xml_text(part._element)
        lines += _xml_text(document.element.body)
        for part in footers:
            lines += _xml_text(part._element)
        return "\n".join(lines)
    except InvalidInput:
        raise
    except Exception:
        raise InvalidInput("The Word document could not be read. Is it damaged?") from None
