import gc
import logging
import pymupdf
from pathlib import Path

logger = logging.getLogger(__name__)


class PDFExtractionError(Exception):
    """Base user-safe error raised when a PDF cannot be read or extracted."""

    default_message = "Could not read PDF. The file may be corrupt or password-protected."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.default_message)


class PDFPasswordProtectedError(PDFExtractionError):
    """Raised when an encrypted PDF requires a password before extraction."""

    default_message = (
        "This PDF is password-protected and cannot be processed without the correct password."
    )


class PDFIncorrectPasswordError(PDFPasswordProtectedError):
    """Raised when the supplied password cannot unlock an encrypted PDF."""

    default_message = "The password provided for this PDF is incorrect."


class PDFUnsupportedEncryptionError(PDFExtractionError):
    """Raised when an encrypted PDF uses unsupported encryption or restricts extraction."""

    default_message = (
        "This PDF uses unsupported encryption or restricts text extraction."
    )


def _open_pdf_document(file_path: Path, password: str | None = None):
    """Open a PDF document safely, validating encryption and permissions."""
    open_failed = False
    try:
        document = pymupdf.open(file_path)
    except PDFExtractionError:
        raise
    except Exception as exc:
        logger.warning("Failed to open PDF %s: %s", file_path, exc)
        open_failed = True

    if open_failed:
        # Release any orphaned PyMuPDF stream handle on Windows before raising.
        gc.collect()
        raise PDFExtractionError()

    try:
        needs_pass = bool(getattr(document, "needs_pass", False))

        if needs_pass:
            if password:
                authenticated = document.authenticate(password)
                if not authenticated:
                    raise PDFIncorrectPasswordError()
            else:
                authenticated = document.authenticate("")
                if not authenticated or bool(getattr(document, "is_encrypted", False)):
                    raise PDFPasswordProtectedError()

        if bool(getattr(document, "is_encrypted", False)):
            raise PDFUnsupportedEncryptionError()

        permissions = getattr(document, "permissions", None)
        if isinstance(permissions, int) and not (permissions & pymupdf.PDF_PERM_COPY):
            raise PDFUnsupportedEncryptionError()

        return document
    except Exception:
        document.close()
        raise


def _table_to_text(rows, table_name: str) -> str:
    """Convert a PDF table into readable text for RAG."""
    if not rows:
        return ""

    cleaned_rows = [
        [
            str(cell).replace("\r", " ").replace("\n", " ").strip()
            if cell is not None else ""
            for cell in row
        ]
        for row in rows
    ]

    cleaned_rows = [
        row for row in cleaned_rows if any(cell for cell in row)
    ]

    if not cleaned_rows:
        return ""

    width = max(len(row) for row in cleaned_rows)
    headers = [
        cell or f"Column {index}"
        for index, cell in enumerate(cleaned_rows[0] + [""] * (width - len(cleaned_rows[0])), start=1)
    ]
    lines = [
        "[TABLE START]",
        f"{table_name}:",
        "Header: " + " | ".join(headers),
    ]
    lines.extend(
        f"Row {row_number}: "
        + " | ".join(row + [""] * (width - len(row)))
        for row_number, row in enumerate(cleaned_rows[1:], start=1)
    )
    lines.append("[TABLE END]")
    return "\n".join(lines)


def _extract_page_with_tables(page) -> str:
    """Extract page text and detected digital PDF tables."""
    tables = []

    try:
        tables = page.find_tables().tables
    except Exception:
        # If table detection fails, normal text extraction still works.
        tables = []

    table_boxes = [table.bbox for table in tables]

    # Extract text outside detected table regions to avoid
    # duplicating table content in the output.
    text_blocks = []

    for block in page.get_text("blocks"):
        x0, y0, x1, y1, block_text = block[:5]

        if not block_text.strip():
            continue

        center_x = (x0 + x1) / 2
        center_y = (y0 + y1) / 2

        inside_table = any(
            tx0 <= center_x <= tx1 and ty0 <= center_y <= ty1
            for tx0, ty0, tx1, ty1 in table_boxes
        )

        if not inside_table:
            text_blocks.append(block_text.strip())

    parts = text_blocks.copy()



    for index, table in enumerate(tables, start=1):
        table_text = _table_to_text(table.extract(), f"Table {index}")

        if table_text:
            parts.append(table_text)



    # Fallback if block-based extraction returned nothing.
    if not parts:
        return page.get_text("text").strip()

    return "\n\n".join(parts)


def extract_pdf(file_path: Path, password: str | None = None) -> str:
    """Extract complete PDF text, including detected tables."""
    return "\n\n".join(extract_pdf_pages(file_path, password=password))


def extract_pdf_pages(file_path: Path, password: str | None = None) -> list[str]:
    """Return one extracted text string per physical PDF page."""
    document = _open_pdf_document(file_path, password=password)
    extraction_error: PDFExtractionError | None = None
    try:
        pages = [
            _extract_page_with_tables(page)
            for page in document
        ]
    except PDFExtractionError:
        raise
    except Exception as exc:
        logger.warning("Failed to extract pages from PDF %s: %s", file_path, exc)
        detail = str(exc).lower()
        if "encrypted" in detail or "closed" in detail:
            extraction_error = PDFUnsupportedEncryptionError()
        else:
            extraction_error = PDFExtractionError()
    finally:
        document.close()

    if extraction_error is not None:
        gc.collect()
        raise extraction_error

    return pages