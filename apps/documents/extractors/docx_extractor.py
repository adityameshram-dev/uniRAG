import re
from pathlib import Path
from docx import Document


def extract_docx(file_path: Path) -> str:
    document = Document(file_path)
    parts = []

    # Extract paragraphs and tables in document order.
    body = document.element.body

    for element in body.iterchildren():

        # Paragraph
        if element.tag.endswith("}p"):
            from docx.text.paragraph import Paragraph

            para = Paragraph(element, document)

            if para.text.strip():
                parts.append(para.text.strip())

        # Table
        elif element.tag.endswith("}tbl"):
            from docx.table import Table

            table = Table(element, document)
            rows = []

            for row in table.rows:
                # Preserve empty cells to maintain column alignment.
                cells = [
                    " ".join(cell.text.split())
                    for cell in row.cells
                ]

                # Keep row positions intact.
                if any(cells):
                    rows.append(cells)

            if rows:
                parts.append("[TABLE START]")
                has_header = any(
                    re.search(
                        r"\b(name|student|roll|percentage|percent|score|marks|grade|id)\b",
                        cell,
                        re.IGNORECASE,
                    )
                    for cell in rows[0]
                ) or _looks_like_header(rows)
                header = rows[0] if has_header else [
                    f"Column {index}" for index in range(1, len(rows[0]) + 1)
                ]
                data_rows = rows[1:] if has_header else rows
                parts.append("Header: " + " | ".join(header))

                for row_index, row in enumerate(data_rows, start=1):
                    parts.append(f"Row {row_index}: " + " | ".join(row))

                parts.append("[TABLE END]")

    return "\n".join(parts)


def _looks_like_header(rows: list[list[str]]) -> bool:
    if not rows:
        return False

    first_row = rows[0]
    nonempty_cells = [cell for cell in first_row if cell]
    if not nonempty_cells:
        return False
    numeric_cells = sum(
        bool(re.fullmatch(r"[$€£₹]?\s*-?\d[\d,]*(?:\.\d+)?%?", cell.strip()))
        for cell in nonempty_cells
    )
    return numeric_cells / len(nonempty_cells) < 0.5
