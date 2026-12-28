import io
import os
from pathlib import Path
from typing import Tuple

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

ALLOWED_EXTENSIONS = {".pdf", ".txt"}


def get_max_upload_bytes() -> int:
    raw = os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)).strip()
    try:
        return max(1024, int(raw))
    except ValueError:
        return 10 * 1024 * 1024


def validate_upload_bytes(filename: str, content: bytes) -> Tuple[str, str]:
    """Validate filename extension, byte size, and actual file signature/content."""
    safe_name = Path(filename or "").name
    if not safe_name or "." not in safe_name:
        raise ValueError("Only PDF and TXT files are supported.")

    ext = "." + safe_name.rsplit(".", 1)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Only PDF and TXT files are supported.")

    if not content:
        raise ValueError("Uploaded file is empty.")

    max_bytes = get_max_upload_bytes()
    if len(content) > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.")

    if ext == ".pdf":
        if not content.lstrip().startswith(b"%PDF-"):
            raise ValueError("Invalid PDF file signature.")
        return safe_name, "application/pdf"

    if b"\x00" in content:
        raise ValueError("Invalid text file content.")
    try:
        content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("TXT file must be valid UTF-8 text.") from exc
    return safe_name, "text/plain"


def extract_text_from_bytes(filename: str, content: bytes) -> str:
    ext = Path(filename).suffix.lower()

    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(content))
        parts = []
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                parts.append(page_text)
        return "\n".join(parts)

    if ext == ".txt":
        return content.decode("utf-8")

    raise ValueError("Only PDF and TXT files are supported.")


def extract_text(file_path: str) -> str:
    path = Path(file_path)
    return extract_text_from_bytes(path.name, path.read_bytes())


def split_text(text: str, filename: str):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
    )
    chunks = splitter.split_text(text)

    return [
        Document(
            page_content=chunk,
            metadata={"source": filename},
        )
        for chunk in chunks
    ]
