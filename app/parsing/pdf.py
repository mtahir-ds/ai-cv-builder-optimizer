"""PDF to text, handling two-column layouts and hidden text."""

import io

import pdfplumber
from pdfplumber.page import Page

from app.config import get_settings
from app.errors import InvalidInput

MIN_FONT_SIZE = 4   # smaller than this is unreadable to people, but not to an AI


def _is_white(color) -> bool:
    """PDF colours can be grey (1 number), RGB (3) or CMYK (4)."""
    if color is None:
        return False                      # no colour set means black
    values = color if isinstance(color, (tuple, list)) else (color,)
    if not all(isinstance(v, (int, float)) for v in values):
        return False
    if len(values) == 4:
        return all(v <= 0.05 for v in values)   # CMYK: no ink = white
    return all(v >= 0.95 for v in values)


def _visible_only(page: Page) -> Page:
    """Remove text a human cannot see: a common way to smuggle instructions into a CV."""
    # white text is fine when it sits on a coloured box (dark sidebars are common)
    boxes = [r for r in page.rects if r.get("fill") and not _is_white(r.get("non_stroking_color"))]

    def keep(obj: dict) -> bool:
        if obj["object_type"] != "char":
            return True
        off_page = (obj["x1"] < 0 or obj["x0"] > page.width
                    or obj["bottom"] < 0 or obj["top"] > page.height)
        if off_page or obj["size"] < MIN_FONT_SIZE:
            return False
        if _is_white(obj.get("non_stroking_color")):
            return any(b["x0"] <= obj["x0"] and obj["x1"] <= b["x1"]
                       and b["top"] <= obj["top"] and obj["bottom"] <= b["bottom"] for b in boxes)
        return True

    return page.filter(keep)


def _find_column_split(page: Page) -> tuple[float, float] | None:
    """Look for an empty vertical strip between two columns.

    Returns (x of the split, bottom of the full-width header), or None for one column.
    """
    words = page.extract_words()
    if len(words) < 40:
        return None
    best = None
    for x in range(int(page.width * 0.25), int(page.width * 0.75), 5):
        crossing = [w for w in words if w["x0"] - 4 < x < w["x1"] + 4]
        header_bottom = max((w["bottom"] for w in crossing), default=0)
        if header_bottom > page.height * 0.25:      # words cross low down: not a gutter
            continue
        body = [w for w in words if w["top"] >= header_bottom]
        left = sum(w["x1"] <= x for w in body)
        # both sides need real content, so right-aligned dates are not mistaken for a column
        if body and min(left, len(body) - left) >= 0.2 * len(body):
            if best is None or header_bottom < best[1]:
                best = (x, header_bottom)
    return best


def _page_text(page: Page) -> str:
    page = _visible_only(page)
    split = _find_column_split(page)
    if split is None:
        return page.extract_text() or ""
    x, top = split
    areas = [(0, top, x, page.height), (x, top, page.width, page.height)]   # left, then right
    if top > 0:
        areas.insert(0, (0, 0, page.width, top))                            # header first
    return "\n".join(page.within_bbox(a, strict=False).extract_text() or "" for a in areas)


def extract_pdf(data: bytes) -> str:
    """Return the visible text of a PDF."""
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > get_settings().max_cv_pages:
                raise InvalidInput(f"The CV has more than {get_settings().max_cv_pages} pages.")
            return "\n".join(_page_text(page) for page in pdf.pages)
    except InvalidInput:
        raise
    except Exception:
        # corrupt or password-protected file; "from None" keeps file contents out of logs
        raise InvalidInput("The PDF could not be read. Is it damaged or password-protected?") from None
