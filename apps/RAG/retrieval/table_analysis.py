from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any


_NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?")


def is_table_analysis_question(question: str) -> bool:
    question = question.casefold()
    return bool(
        re.search(
            r"\b(highest|lowest|maximum|minimum|rank(?:ing)?|top\s+\d+|"
            r"count|total|how many|average|mean|difference|gap|"
            r"above|over|below|under|at least|at most|more than|less than)\b",
            question,
        )
    )


def analyze_table_question(
    question: str,
    records: Iterable[dict[str, Any]],
) -> str | None:
    """Answer supported table analytics directly from all scoped DOCX chunks."""
    tables_by_header: dict[tuple[str, ...], tuple[list[str], list[list[str]]]] = {}
    for record in records:
        text = str(record.get("chunk_text") or record.get("text") or "")
        for headers, rows in _parse_table_chunks(text):
            key = tuple(header.casefold() for header in headers)
            if key not in tables_by_header:
                tables_by_header[key] = (headers, [])
            tables_by_header[key][1].extend(rows)

    if not tables_by_header:
        return None

    question_lower = question.casefold()
    for headers, rows in tables_by_header.values():
        name_index = _find_column(headers, r"\b(name|student)\b")
        value_index = _find_column(
            headers, r"\b(percentage|percent|score|marks|grade)\b"
        )
        if name_index is None or value_index is None:
            continue

        values = []
        seen_rows = set()
        for row in rows:
            if max(name_index, value_index) >= len(row):
                continue
            name = row[name_index].strip()
            match = _NUMBER.search(row[value_index].replace(",", "."))
            if not name or not match:
                continue
            value = float(match.group().replace(",", "."))
            key = (name.casefold(), value)
            if key in seen_rows:
                continue
            seen_rows.add(key)
            values.append((name, value))

        if not values:
            continue

        is_percent = "percent" in headers[value_index].casefold() or "%" in headers[value_index]
        unit = "%" if is_percent else ""
        if re.search(r"\b(difference|gap|range)\b", question_lower):
            difference = max(value for _, value in values) - min(
                value for _, value in values
            )
            suffix = " percentage points" if is_percent else ""
            return f"The difference is {_format(difference)}{suffix}."
        ranking = re.search(r"\btop\s+(\d+)\b", question_lower)
        if not ranking and re.search(r"\b(highest|maximum|best)\b", question_lower):
            name, value = max(values, key=lambda item: item[1])
            return f"{name} scored the highest: {_format(value)}{unit}."
        if re.search(r"\b(lowest|minimum)\b", question_lower):
            name, value = min(values, key=lambda item: item[1])
            return f"{name} scored the lowest: {_format(value)}{unit}."

        threshold_match = re.search(
            r"\b(above|over|below|under|at least|at most|more than|less than)\s+"
            r"(-?\d+(?:[.,]\d+)?)\s*%?",
            question_lower,
        )
        if threshold_match:
            operator, threshold_text = threshold_match.groups()
            threshold = float(threshold_text.replace(",", "."))
            if operator in {"above", "over", "more than"}:
                selected = [item for item in values if item[1] > threshold]
            elif operator in {"below", "under", "less than"}:
                selected = [item for item in values if item[1] < threshold]
            elif operator == "at least":
                selected = [item for item in values if item[1] >= threshold]
            else:
                selected = [item for item in values if item[1] <= threshold]
            if re.search(r"\b(count|how many|total)\b", question_lower):
                return f"Total students matching the filter: {len(selected)}."
            return "Students: " + ", ".join(item[0] for item in selected) + "."

        if re.search(r"\b(average|mean)\b", question_lower):
            average = sum(value for _, value in values) / len(values)
            return f"The average is {_format(average)}{unit}."
        if re.search(r"\b(count|total|how many)\b", question_lower):
            return f"Total students: {len(values)}."

        if ranking or re.search(r"\brank(?:ing)?\b", question_lower):
            limit = int(ranking.group(1)) if ranking else len(values)
            ordered = sorted(values, key=lambda item: item[1], reverse=True)[:limit]
            return "Ranking: " + ", ".join(
                f"{index}. {name} ({_format(value)}{unit})"
                for index, (name, value) in enumerate(ordered, start=1)
            ) + "."

    return None


def _parse_table_chunks(text: str) -> list[tuple[list[str], list[list[str]]]]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    headers: list[str] | None = None
    rows: list[list[str]] = []
    tables = []

    for line in lines:
        if line.startswith("Header:"):
            if headers and rows:
                tables.append((headers, rows))
            headers = _split_cells(line.partition(":")[2])
            rows = []
        elif line.startswith("Row "):
            raw_cells = line.partition(":")[2].split("|")
            cells = _split_cells(line.partition(":")[2])
            if headers is None and cells and all(
                re.match(r"\s*Column\s+\d+\s*:", cell, re.IGNORECASE)
                for cell in raw_cells
            ):
                headers = [
                    re.sub(r"^Column\s+\d+\s*:\s*", "", cell, flags=re.IGNORECASE)
                    for cell in cells
                ]
                rows = []
            elif headers is not None:
                rows.append(cells)

    if headers and rows:
        tables.append((headers, rows))
    return tables


def _split_cells(text: str) -> list[str]:
    return [
        re.sub(r"^Column\s+\d+\s*:\s*", "", cell, flags=re.IGNORECASE).strip()
        for cell in text.split("|")
    ]


def _find_column(headers: list[str], pattern: str) -> int | None:
    return next(
        (
            index
            for index, header in enumerate(headers)
            if re.search(pattern, header, re.IGNORECASE)
        ),
        None,
    )


def _format(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".")
