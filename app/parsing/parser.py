"""Entry point: validate an uploaded CV, extract its text and make it safe for the agents."""

from dataclasses import dataclass, field

from app.config import get_settings
from app.errors import FileTooLarge, InvalidInput, NoExtractableText, UnsupportedFile
from app.guardrails import clean_text, remove_injections
from app.parsing.docx import extract_docx
from app.parsing.pdf import extract_pdf

def extract_plain(data: bytes) -> str:
    """TXT and Markdown: must be real UTF-8 text, not a renamed binary file."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UnsupportedFile("The text file is not valid UTF-8 text.") from None
    if "\x00" in text:
        raise UnsupportedFile("The text file contains binary data.")
    return text


# extension -> (first bytes a real file of that type starts with, extractor)
FILE_TYPES = {
    ".pdf": (b"%PDF-", extract_pdf),
    ".docx": (b"PK\x03\x04", extract_docx),
    ".txt": (b"", extract_plain),
    ".md": (b"", extract_plain),
}


@dataclass
class ParsedDocument:
    text: str
    removed_lines: list[str] = field(default_factory=list)   # suspected injections, shown to the user


def extract_text(filename: str, data: bytes) -> str:
    """Validate an uploaded file and return its visible text. Checks run cheapest first."""
    settings = get_settings()
    if len(data) > settings.max_file_bytes:
        raise FileTooLarge(f"The file is larger than {settings.max_file_bytes // (1024 * 1024)} MB.")

    extension = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in FILE_TYPES:
        raise UnsupportedFile("Please upload a PDF, DOCX, TXT or MD file.")
    signature, extract = FILE_TYPES[extension]
    # a renamed file (virus.exe -> cv.pdf) fails here
    if not data.startswith(signature):
        raise UnsupportedFile(f"The file content is not really {extension[1:].upper()}.")
    return clean_text(extract(data))


def parse_cv(filename: str, data: bytes) -> ParsedDocument:
    """Text of an uploaded CV, with size checks and injected instructions removed."""
    settings = get_settings()
    text = extract_text(filename, data)
    if len(text) < settings.min_cv_chars:
        raise NoExtractableText("No readable text found. Scanned or image-only CVs are not supported.")
    if len(text) > settings.max_cv_chars:
        raise InvalidInput("The CV contains too much text.")

    text, removed = remove_injections(text)
    return ParsedDocument(text, removed)
