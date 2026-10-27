import pymupdf
from pathlib import Path


def extract_pdf(file_path: Path) -> str:

    document = pymupdf.open(file_path)

    text = ""

    for page in document:
        text += page.get_text() + "\n\n"

    document.close()

    return text


def extract_pdf_pages(file_path: Path) -> list[str]:
    """Extract a PDF page-by-page, returning one raw text string per page.

    This is the page-preserving counterpart of :func:`extract_pdf`. Keeping
    page boundaries here is the single source of truth for later PDF page
    attribution: each returned string corresponds 1:1 to a physical PDF page
    (1-based after callers prepend an index).

    The combined ``extract_pdf`` output is still available for text previews
    and legacy callers; this function is what feeds the chunking pipeline so
    page numbers survive all the way to FAISS metadata.
    """

    document = pymupdf.open(file_path)

    pages = [page.get_text() for page in document]

    document.close()

    return pages