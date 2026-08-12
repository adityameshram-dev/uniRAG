from pathlib import Path
from .extractors.detector import checkextension

def extract(file_path: Path) -> str:
    extension = Path(file_path).suffix.lower()
    return checkextension(extension, file_path)


def extract_pages(file_path: Path):
    """Return page-aware extracted text for a file, else ``None``.

    Only PDFs have a reliable, document-embedded pagination. For PDFs this
    returns a list where each element is the raw text of one physical page
    (used by the pipeline to derive ``page_start`` / ``page_end``). All other
    file types have no reliable page concept (DOCX pagination depends on
    rendering) so they return ``None``.
    """
    extension = Path(file_path).suffix.lower()

    if extension == ".pdf":
        from .extractors.pdf_extractor import extract_pdf_pages
        return extract_pdf_pages(file_path)

    return None
