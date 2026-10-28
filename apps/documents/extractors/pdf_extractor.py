import pymupdf
from pathlib import Path


def _table_to_text(rows) -> str:
    """Convert a PDF table into readable text for RAG."""
    if not rows:
        return ""

    cleaned_rows = [
        [str(cell).strip() if cell is not None else "" for cell in row]
        for row in rows
    ]

    cleaned_rows = [
        row for row in cleaned_rows if any(cell for cell in row)
    ]

    if not cleaned_rows:
        return ""

    headers = cleaned_rows[0]
    lines = []

    # Preserve column headings and their corresponding values.
    if len(headers) > 1 and all(headers):
        for row in cleaned_rows[1:]:
            values = [
                f"{headers[i]}: {value}"
                for i, value in enumerate(row)
                if i < len(headers) and value
            ]
            if values:
                lines.append(" | ".join(values))
    else:
        lines = [" | ".join(row) for row in cleaned_rows]

    if lines:
        return (
            "Table columns: " + " | ".join(headers)
            + "\n" + "\n".join(lines)
        )

    return "Table: " + " | ".join(headers)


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
    # Read original PDF words with their coordinates.
    # This preserves decimal points that table.extract() loses.
        bx0, by0, bx1, by1 = table.bbox

        words = [
            word
            for word in page.get_text("words")
            if (
                bx0 <= (word[0] + word[2]) / 2 <= bx1
                and by0 <= (word[1] + word[3]) / 2 <= by1
            )
        ]

        # Group words by their vertical position (table rows).
        words.sort(key=lambda word: (word[1], word[0]))

        rows = []

        for word in words:
            x0, y0, x1, y1, text = word[:5]
            center_y = (y0 + y1) / 2

            # Words on the same line belong to the same row.
            matching_row = None

            for row in rows:
                if abs(row["center_y"] - center_y) <= 3:
                    matching_row = row
                    break

            if matching_row is None:
                matching_row = {
                    "center_y": center_y,
                    "words": [],
                }
                rows.append(matching_row)

            matching_row["words"].append(word)

        # Keep columns in their original left-to-right order.
        reconstructed_rows = []

        for row in rows:
            row_words = sorted(row["words"], key=lambda word: word[0])
            reconstructed_rows.append([
                word[4] for word in row_words
            ])

        # Convert reconstructed rows into RAG-friendly text.
        table_text = _table_to_text(reconstructed_rows)

        if table_text:
            parts.append(f"Table {index}:\n{table_text}")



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
