"""File validation and text extraction using pypdf and python-docx."""

import io
import re
import unicodedata
import zipfile
from pathlib import PurePath

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.core.config import get_settings
from app.core.errors import Invalid, TooLarge

ALLOWED = {"pdf", "docx", "txt", "md"}
MAX_UNZIPPED = 50 * 1024 * 1024


def validate(filename: str, data: bytes) -> str:
    """Checks extension, size and content signature. Returns the extension."""
    extension = PurePath(filename).suffix.lower().lstrip(".")
    if extension == "markdown":
        extension = "md"
    if extension not in ALLOWED:
        raise Invalid("Only PDF, DOCX, TXT and Markdown files are supported.")
    if not data:
        raise Invalid("The file is empty.")
    if len(data) > get_settings().max_upload_mb * 1024 * 1024:
        raise TooLarge(f"Files may be at most {get_settings().max_upload_mb} MB.")
    if extension == "pdf" and not data.startswith(b"%PDF-"):
        raise Invalid("This is not a valid PDF file.")
    if extension == "docx":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "word/document.xml" not in archive.namelist():
                    raise Invalid("This is not a valid DOCX file.")
                if sum(i.file_size for i in archive.infolist()) > MAX_UNZIPPED:
                    raise TooLarge("The document expands to an unreasonable size.")
        except zipfile.BadZipFile as exc:
            raise Invalid("This is not a valid DOCX file.") from exc
    if extension in ("txt", "md"):
        if b"\x00" in data:
            raise Invalid("Text files must not contain binary data.")
        try:
            data.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise Invalid("Text files must be UTF-8 encoded.") from exc
    return extension


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(c for c in text if c in "\n\t" or unicodedata.category(c)[0] != "C")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract(data: bytes, extension: str) -> list[tuple[int | None, str]]:
    """Returns (page number or None, normalized text) segments."""
    segments: list[tuple[int | None, str]]
    if extension == "pdf":
        reader = PdfReader(io.BytesIO(data))
        if len(reader.pages) > get_settings().max_pdf_pages:
            raise TooLarge("The PDF has too many pages.")
        segments = [(i, normalize(p.extract_text() or "")) for i, p in enumerate(reader.pages, 1)]
    elif extension == "docx":
        document = DocxDocument(io.BytesIO(data))
        parts = [p.text for p in document.paragraphs]
        for table in document.tables:
            parts.extend(" | ".join(cell.text for cell in row.cells) for row in table.rows)
        segments = [(None, normalize("\n".join(parts)))]
    else:
        segments = [(None, normalize(data.decode("utf-8-sig")))]
    segments = [(page, text) for page, text in segments if text]
    if not segments:
        raise Invalid("No text could be extracted. Scanned documents are not supported.")
    return segments
