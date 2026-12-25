import pymupdf
from pathlib import Path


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


def extract_pdf(file_path: Path) -> str:
    """Extract complete PDF text, including detected tables."""
    with pymupdf.open(file_path) as document:
        pages = [
            _extract_page_with_tables(page)
            for page in document
        ]

    return "\n\n".join(pages)


def extract_pdf_pages(file_path: Path) -> list[str]:
    """Return one extracted text string per physical PDF page."""
    with pymupdf.open(file_path) as document:
        pages = [
            _extract_page_with_tables(page)
            for page in document
        ]

    return pages