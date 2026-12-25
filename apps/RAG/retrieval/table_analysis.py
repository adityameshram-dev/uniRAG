from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

import numpy as np
import pandas as pd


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
    pdf_table = False

    for line in lines:
        if line.startswith("Header:"):
            if headers:
                tables.append((headers, rows))
            headers = _split_cells(line.partition(":")[2])
            rows = []
            pdf_table = False
        elif line.startswith("Table columns:"):
            if headers:
                tables.append((headers, rows))
            headers = _split_cells(line.partition(":")[2])
            rows = []
            pdf_table = True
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
        elif "|" in line:
            keyed_cells = _parse_keyed_table_row(line)
            if keyed_cells is not None:
                row_headers, values = keyed_cells
                if headers is None:
                    headers = row_headers
                    rows = []
                if [header.casefold() for header in row_headers] == [
                    header.casefold() for header in headers
                ]:
                    rows.append(values)
                elif pdf_table:
                    tables.append((headers, rows))
                    headers, rows = row_headers, [values]
                    pdf_table = True
        elif pdf_table and headers is not None:
            parts = [cell.strip() for cell in line.split("|")]
            keyed_cells = {}
            for part in parts:
                key, separator, value = part.partition(":")
                if separator and key.strip() in headers:
                    keyed_cells[key.strip()] = value.strip()
            if keyed_cells:
                rows.append([keyed_cells.get(header, "") for header in headers])
            elif len(parts) == len(headers) and "|" in line:
                rows.append(parts)
            else:
                pdf_table = False

    if headers:
        tables.append((headers, rows))
    return tables


def _parse_keyed_table_row(line: str) -> tuple[list[str], list[str]] | None:
    parts = [cell.strip() for cell in line.split("|")]
    if len(parts) < 2:
        return None
    keyed_cells = [cell.partition(":") for cell in parts]
    if any(not separator or not key.strip() for key, separator, _ in keyed_cells):
        return None
    return (
        [key.strip() for key, _, _ in keyed_cells],
        [value.strip() for _, _, value in keyed_cells],
    )


def _pdf_table_names(text: str) -> list[str]:
    names: list[str] = []
    pending_name = None
    for line in text.splitlines():
        line = line.strip()
        match = re.fullmatch(r"(Table\s+[^:]+):", line, re.IGNORECASE)
        if match:
            pending_name = match.group(1).strip()
        elif line.startswith(("Header:", "Table columns:")):
            names.append(pending_name)
            pending_name = None
    return names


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


_ANALYSIS_WORDS = re.compile(
    r"\b(highest|lowest|maximum|minimum|rank(?:ing)?|"
    r"top\s+(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)|"
    r"bottom\s+(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)|"
    r"count|total|how many|average|mean|median|sum|standard deviation|"
    r"compare|comparison|difference|gap|between|above|over|below|under|"
    r"after|before|"
    r"at least|at most|more than|less than|equal|equals|different|missing|null|duplicate|"
    r"outlier|unusual|trends?|insight|summary|percentage|percent|most|least|"
    r"best|worst|bottom|topper|work|performance|performer|sold|ascending|descending)\b",
    re.IGNORECASE,
)
_NUMERIC_SYMBOLS = re.compile(r"[$€£₹%\s]")
_MISSING_TEXT = {"", "-", "--", "na", "n/a", "null", "none", "nan"}


def is_general_analysis_question(question: str) -> bool:
    """Return whether a question appears to request a tabular calculation."""
    return bool(_ANALYSIS_WORDS.search(question or ""))


def has_extracted_table(record: Mapping[str, Any]) -> bool:
    """Return whether a retrieval record contains a recognized table format."""
    text = str(record.get("chunk_text") or record.get("text") or "")
    if "[TABLE START]" in text:
        return True
    is_pdf = str(record.get("extension", "")).casefold() == ".pdf"
    return any(
        line.strip().startswith("Table columns:")
        or (
            is_pdf
            and bool(re.fullmatch(
                r"[^|:]+:\s*[^|]*(?:\|\s*[^|:]+:\s*[^|]*)+",
                line.strip(),
            ))
        )
        for line in text.splitlines()
    )


def table_records_to_dataframes(
    records: Iterable[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Convert extracted table chunks into DataFrames with source metadata.

    Chunks with the same source, table name, and header are reunited. Missing
    cells stay missing; they are never coerced to zero.
    """
    grouped: dict[tuple[Any, ...], dict[str, Any]] = {}
    for record in records:
        text = str(record.get("chunk_text") or record.get("text") or "")
        parsed_tables = _parse_table_chunks(text)
        table_names = _pdf_table_names(text)
        row_numbers = _explicit_row_numbers(text)
        row_offset = 0
        for table_index, (headers, rows) in enumerate(parsed_tables):
            source = _table_source(record)
            table_name = (
                source["table_name"]
                or (table_names[table_index] if table_index < len(table_names) else None)
            )
            source["table_name"] = table_name
            key = (
                source.get("filename"),
                table_name,
                tuple(header.casefold() for header in headers),
            )
            group = grouped.setdefault(
                key,
                {
                    "headers": headers,
                    "rows": [],
                    "row_provenance": [],
                    "seen_pdf_rows": set(),
                    "source": source,
                },
            )
            numbers = row_numbers[row_offset:row_offset + len(rows)]
            row_offset += len(rows)
            has_row_numbers = len(numbers) == len(rows)
            for row_index, row in enumerate(rows):
                row_number = numbers[row_index] if has_row_numbers else None
                provenance = {
                    "row": row_number,
                    "page": source.get("page"),
                    "chunk_index": record.get("chunk_index"),
                }
                page_identity = _page_identity(source.get("page"))
                duplicate_key = (
                    source.get("filename"),
                    table_name,
                    page_identity,
                    row_number,
                )
                is_overlapping_pdf_row = (
                    str(record.get("extension", "")).casefold() == ".pdf"
                    and table_name is not None
                    and row_number is not None
                )
                if is_overlapping_pdf_row and duplicate_key in group["seen_pdf_rows"]:
                    continue
                if is_overlapping_pdf_row:
                    group["seen_pdf_rows"].add(duplicate_key)
                group["rows"].append(row)
                group["row_provenance"].append(provenance)
            group["source"] = _merge_table_source(group["source"], source)

    tables: list[dict[str, Any]] = []
    for group in grouped.values():
        headers = _unique_headers(group["headers"])
        row_items = [
            (row, provenance)
            for row, provenance in zip(group["rows"], group["row_provenance"])
            if any(str(cell or "").strip() for cell in row)
        ]
        if row_items and all(item[1]["row"] is not None for item in row_items):
            row_items.sort(key=lambda item: (
                _page_start(item[1]["page"]) or 0,
                item[1]["row"],
            ))
        rows = [item[0] for item in row_items]
        row_provenance = [item[1] for item in row_items]
        width = max([len(headers), *(len(row) for row in rows)], default=len(headers))
        if width > len(headers):
            headers.extend(f"Extra column {index}" for index in range(1, width - len(headers) + 1))
        normalized_rows = [
            (row + [None] * (width - len(row)))[:width]
            for row in rows
            if any(str(cell or "").strip() for cell in row)
        ]
        frame = pd.DataFrame(normalized_rows, columns=headers)
        frame = _detect_column_types(frame)
        frame.attrs["source"] = group["source"]
        frame.attrs["row_provenance"] = row_provenance
        frame.attrs["column_types"] = {
            column: _column_type(frame, column) for column in frame.columns
        }
        tables.append({"dataframe": frame, "source": group["source"]})
    return tables


def _explicit_row_numbers(text: str) -> list[int]:
    return [
        int(match.group(1))
        for line in text.splitlines()
        if (match := re.match(r"Row\s+(\d+)\s*:", line.strip()))
    ]


def _page_start(page: Any) -> int | None:
    if isinstance(page, Mapping):
        return page.get("start")
    return page if isinstance(page, int) else None


def _page_identity(page: Any) -> tuple[Any, ...] | Any:
    if isinstance(page, Mapping):
        return page.get("start"), page.get("end")
    return page


def build_query_plan(
    question: str,
    tables: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Infer a restricted query plan from a question and available schemas.

    The returned plan contains only allow-listed operations and column names;
    callers must still pass it through :func:`execute_query_plan`.
    """
    if not tables or not is_general_analysis_question(question):
        return None

    normalized_question = question.casefold()
    scored_tables = []
    for index, table in enumerate(tables):
        frame = table["dataframe"]
        score = sum(
            _column_match_score(normalized_question, column)
            for column in frame.columns
        )
        scored_tables.append((score, index, frame))
    _, table_index, frame = max(scored_tables, key=lambda item: (item[0], -item[1]))

    column_types = frame.attrs.get("column_types", {})
    numeric_columns = [
        column for column in frame.columns
        if column_types.get(column) == "numeric"
    ]
    categorical_columns = [
        column for column in frame.columns
        if column_types.get(column) == "categorical"
    ]
    date_columns = [
        column for column in frame.columns
        if column_types.get(column) == "date"
    ]
    metric = _best_column(normalized_question, numeric_columns)
    if metric is None and len(numeric_columns) == 1:
        metric = numeric_columns[0]
    category = _best_column(normalized_question, categorical_columns)
    date_column = _best_column(normalized_question, date_columns)

    if re.search(r"\b(missing|null|duplicate|outlier|unusual|insight|summary)\b", normalized_question):
        return {"operation": "summary", "table_index": table_index}
    if re.search(r"\btrend\b", normalized_question):
        if date_column is None and len(date_columns) == 1:
            date_column = date_columns[0]
        if metric and date_column:
            return {
                "operation": "trend",
                "column": metric,
                "date_column": date_column,
                "stat": "sum" if re.search(r"\b(total|sum|revenue|sales)\b", normalized_question) else "mean",
                "table_index": table_index,
            }
        return None

    if (
        len(numeric_columns) > 1
        and metric is None
        and re.search(r"\b(which|compare|highest|lowest|average|mean)\b", normalized_question)
    ):
        return {
            "operation": "compare_columns",
            "columns": numeric_columns,
            "stat": _requested_stat(normalized_question) or "mean",
            "table_index": table_index,
        }

    if re.search(r"\b(compare|comparison)\b", normalized_question):
        if category:
            choices = [
                value for value in frame[category].dropna().astype(str).unique()
                if value.casefold() in normalized_question
            ]
            return {
                "operation": "compare",
                "entity_column": category,
                "values": choices,
                "column": metric,
                "stat": _requested_stat(normalized_question) or "mean",
                "table_index": table_index,
            }

    if re.search(r"\b(between|above|over|below|under|at least|at most|more than|less than|greater than)\b", normalized_question):
        between = re.search(
            r"\bbetween\s+(-?\d+(?:[.,]\d+)?)\s+(?:and|to)\s+(-?\d+(?:[.,]\d+)?)",
            normalized_question,
        )
        if between and metric:
            lower, upper = between.groups()
            return {
                "operation": "filter",
                "filters": [{
                    "column": metric,
                    "operator": "between",
                    "value": float(lower.replace(",", ".")),
                    "upper": float(upper.replace(",", ".")),
                }],
                "table_index": table_index,
            }
        threshold = re.search(
            r"\b(above|over|below|under|at least|at most|more than|less than|greater than)\s+(-?\d+(?:[.,]\d+)?)\s*%?",
            normalized_question,
        )
        if threshold and metric:
            operator_text, value = threshold.groups()
            operator = {
                "above": "gt", "over": "gt", "more than": "gt", "greater than": "gt",
                "below": "lt", "under": "lt", "less than": "lt",
                "at least": "gte", "at most": "lte",
            }[operator_text]
            return {
                "operation": "filter",
                "filters": [{"column": metric, "operator": operator, "value": float(value.replace(",", "."))}],
                "table_index": table_index,
            }

    date_filter = re.search(
        r"\b(after|before|on or after|on or before)\s+"
        r"(\d{4}[-/]\d{1,2}[-/]\d{1,2})\b",
        normalized_question,
    )
    if date_filter:
        if date_column is None and len(date_columns) == 1:
            date_column = date_columns[0]
        if date_column:
            operator = {
                "after": "gt",
                "before": "lt",
                "on or after": "gte",
                "on or before": "lte",
            }[date_filter.group(1)]
            return {
                "operation": "filter",
                "filters": [{
                    "column": date_column,
                    "operator": operator,
                    "value": date_filter.group(2).replace("/", "-"),
                }],
                "table_index": table_index,
            }

    equality = re.search(
        r"\b(not equal to|not equal|different from|equal to|equals?)\s+(.+)$",
        normalized_question,
    )
    if equality and category:
        operator = "ne" if equality.group(1) in {"not equal to", "not equal", "different from"} else "eq"
        values = [
            str(value)
            for value in frame[category].dropna().unique()
            if re.search(rf"\b{re.escape(str(value).casefold())}\b", normalized_question)
        ]
        if values:
            return {
                "operation": "filter",
                "filters": [{"column": category, "operator": operator, "value": values[0]}],
                "table_index": table_index,
            }

    ranking = re.search(
        r"\b(top|bottom)\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b",
        normalized_question,
    )
    if ranking or re.search(r"\b(highest|lowest|maximum|minimum|best|worst|most|least|bottom|topper|rank(?:ing)?)\b", normalized_question):
        ascending = bool(
            ranking and ranking.group(1) == "bottom"
            or re.search(r"\b(lowest|minimum|worst|least|bottom|ascending)\b", normalized_question)
        )
        limit = _parse_limit(ranking.group(2)) if ranking else 1
        if metric and category and _is_grouping_question(normalized_question, category):
            return {
                "operation": "aggregate",
                "column": metric,
                "group_by": category,
                "stat": "sum" if re.search(r"\b(total|revenue|sales|most sold)\b", normalized_question) else "mean",
                "ascending": ascending,
                "limit": limit,
                "table_index": table_index,
            }
        entity_column = _entity_column(frame, categorical_columns)
        if metric:
            return {
                "operation": "rank",
                "column": metric,
                "entity_column": entity_column,
                "ascending": ascending,
                "limit": limit,
                "table_index": table_index,
            }

    stat = _requested_stat(normalized_question)
    if stat:
        if stat == "count":
            return {"operation": "aggregate", "stat": stat, "column": metric, "table_index": table_index}
        if metric:
            return {"operation": "aggregate", "column": metric, "stat": stat, "table_index": table_index}

    if re.search(r"\b(count|how many|number of)\b", normalized_question):
        return {"operation": "aggregate", "stat": "count", "table_index": table_index}
    return None


def execute_query_plan(
    dataframe: pd.DataFrame,
    plan: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate and execute a supported analysis plan without evaluating code."""
    validated = _validate_query_plan(dataframe, plan)
    operation = validated["operation"]

    if operation == "rank":
        column = validated["column"]
        ordered = dataframe.sort_values(
            column,
            ascending=validated["ascending"],
            na_position="last",
            kind="stable",
        )
        limit = validated["limit"]
        selected = ordered.dropna(subset=[column]).head(limit)
        if len(ordered.dropna(subset=[column])) > limit and limit:
            boundary = selected.iloc[-1][column]
            selected = ordered[
                ordered[column].notna()
                & (
                    ordered[column] >= boundary
                    if not validated["ascending"]
                    else ordered[column] <= boundary
                )
            ]
        return _result(validated, {
            "rows": _frame_records(selected),
            "count": len(selected),
            "column": column,
        }, dataframe)

    if operation == "aggregate":
        column = validated.get("column")
        stat = validated["stat"]
        if column is None and validated.get("group_by"):
            grouped = (
                dataframe.dropna(subset=[validated["group_by"]])
                .groupby(validated["group_by"], dropna=True)
                .size()
                .reset_index(name="value")
                .rename(columns={validated["group_by"]: "category"})
            )
            result = {"groups": _frame_records(grouped), "stat": stat}
        elif column is None:
            value = int(len(dataframe)) if stat == "count" else None
            result: Any = {"value": value, "stat": stat}
        elif validated.get("group_by"):
            group_by = validated["group_by"]
            grouped = _aggregate_series(dataframe, group_by, column, stat)
            if validated.get("ascending") is not None:
                grouped = grouped.sort_values(
                    "value", ascending=validated["ascending"], kind="stable"
                )
            limit = validated.get("limit")
            if limit:
                grouped = _select_with_ties(
                    grouped,
                    limit,
                    "value",
                    bool(validated.get("ascending", False)),
                )
            result = {"groups": _frame_records(grouped), "stat": stat, "column": column}
        else:
            result = {
                "value": _aggregate(dataframe[column], stat),
                "stat": stat,
                "column": column,
                "non_missing_count": int(dataframe[column].count()),
            }
        return _result(validated, result, dataframe)

    if operation == "compare":
        entity_column = validated["entity_column"]
        selected = dataframe
        if validated["values"]:
            selected = selected[selected[entity_column].astype(str).isin(validated["values"])]
        if validated.get("column"):
            compared = _aggregate_series(
                selected, entity_column, validated["column"], validated["stat"]
            )
            result = {"groups": _frame_records(compared), "stat": validated["stat"]}
        else:
            result = {"rows": _frame_records(selected), "count": len(selected)}
        return _result(validated, result, dataframe)

    if operation == "filter":
        selected = _apply_filters(dataframe, validated["filters"])
        return _result(
            validated,
            {"rows": _frame_records(selected), "count": len(selected)},
            dataframe,
        )

    if operation == "compare_columns":
        result = {
            "columns": [
                {"column": column, "value": _aggregate(dataframe[column], validated["stat"])}
                for column in validated["columns"]
            ],
            "stat": validated["stat"],
        }
        return _result(validated, result, dataframe)

    if operation == "percentage":
        column = validated["column"]
        denominator = float(dataframe[column].sum(skipna=True))
        rows = _frame_records(dataframe)
        for index, row in enumerate(rows):
            value = dataframe.iloc[index][column]
            row["percentage_of_total"] = (
                float(value) / denominator * 100
                if pd.notna(value) and denominator != 0
                else None
            )
        return _result(validated, {"rows": rows, "total": denominator}, dataframe)

    if operation == "summary":
        return _result(validated, _dataset_summary(dataframe), dataframe)

    if operation == "trend":
        date_column = validated["date_column"]
        metric = validated["column"]
        if dataframe.empty:
            return _result(
                validated,
                {"points": [], "stat": validated["stat"]},
                dataframe,
            )
        selected = dataframe.loc[
            dataframe[date_column].notna() & dataframe[metric].notna(),
            [date_column, metric],
        ].copy()
        selected["_date"] = selected[date_column].dt.date
        trend = (
            selected.groupby("_date", dropna=True)[metric]
            .agg(validated["stat"])
            .reset_index(name="value")
            .rename(columns={"_date": "date"})
        )
        return _result(validated, {"points": _frame_records(trend), "stat": validated["stat"]}, dataframe)

    raise ValueError(f"Unsupported analysis operation: {operation}")


def analyze_tables(
    question: str,
    records: Iterable[Mapping[str, Any]],
) -> dict[str, Any] | None:
    """Build DataFrames, infer a safe plan, and return structured results."""
    tables = table_records_to_dataframes(records)
    plan = build_query_plan(question, tables)
    if plan is None:
        return None
    table_index = plan.pop("table_index")
    table = tables[table_index]
    result = execute_query_plan(table["dataframe"], plan)
    result["source"] = table["source"]
    result["query_plan"] = plan
    return result


def _validate_query_plan(
    dataframe: pd.DataFrame,
    plan: Mapping[str, Any],
) -> dict[str, Any]:
    if not isinstance(plan, Mapping):
        raise ValueError("Query plan must be a mapping.")
    operation = plan.get("operation")
    allowed = {
        "rank", "aggregate", "compare", "filter", "compare_columns",
        "percentage", "summary", "trend",
    }
    if operation not in allowed:
        raise ValueError("Unsupported analysis operation.")
    common = {"operation", "table_index"}
    allowed_fields = {
        "rank": common | {"column", "entity_column", "ascending", "limit"},
        "aggregate": common | {"column", "group_by", "stat", "ascending", "limit"},
        "compare": common | {"entity_column", "values", "column", "stat"},
        "filter": common | {"filters"},
        "compare_columns": common | {"columns", "stat"},
        "percentage": common | {"column"},
        "summary": common,
        "trend": common | {"date_column", "column", "stat"},
    }[operation]
    if set(plan) - allowed_fields:
        raise ValueError("Query plan contains unsupported fields.")

    validated = dict(plan)
    if operation in {"rank", "aggregate", "compare", "percentage", "trend"}:
        column = validated.get("column")
        if column is not None:
            _require_column(dataframe, column)
            if len(dataframe) and _column_type(dataframe, column) != "numeric":
                raise ValueError(f"Column {column!r} must be numerical.")
        elif operation in {"rank", "percentage", "trend"}:
            raise ValueError(f"Operation {operation!r} requires a numerical column.")
    if operation == "rank":
        _require_column(dataframe, validated.get("entity_column"), optional=True)
        validated["ascending"] = _as_bool(validated.get("ascending", False), "ascending")
        validated["limit"] = _positive_int(validated.get("limit", 3), "limit")
    if operation == "aggregate":
        stat = validated.get("stat", "mean")
        if stat not in {"sum", "mean", "median", "min", "max", "count", "std"}:
            raise ValueError("Unsupported aggregation.")
        if validated.get("column") is None and stat != "count":
            raise ValueError("This aggregation requires a numerical column.")
        validated["stat"] = stat
        if validated.get("group_by") is not None:
            _require_column(dataframe, validated["group_by"])
        if validated.get("ascending") is not None:
            validated["ascending"] = _as_bool(validated["ascending"], "ascending")
        if validated.get("limit") is not None:
            validated["limit"] = _positive_int(validated["limit"], "limit")
    if operation == "compare":
        _require_column(dataframe, validated.get("entity_column"))
        values = validated.get("values", [])
        if not isinstance(values, list) or not all(isinstance(value, (str, int, float)) for value in values):
            raise ValueError("Comparison values must be a list of scalar values.")
        validated["values"] = [str(value) for value in values]
        validated["stat"] = validated.get("stat", "mean")
        if validated["stat"] not in {"sum", "mean", "median", "min", "max", "count", "std"}:
            raise ValueError("Unsupported comparison aggregation.")
    if operation == "filter":
        filters = validated.get("filters")
        if not isinstance(filters, list) or not filters:
            raise ValueError("At least one filter is required.")
        for condition in filters:
            if not isinstance(condition, Mapping):
                raise ValueError("Each filter must be a mapping.")
            if set(condition) - {"column", "operator", "value", "upper"}:
                raise ValueError("Filter contains unsupported fields.")
            _require_column(dataframe, condition.get("column"))
            if condition.get("operator") not in {"gt", "gte", "lt", "lte", "eq", "ne", "between", "in", "contains"}:
                raise ValueError("Unsupported filter operator.")
            if "value" not in condition:
                raise ValueError("A filter requires a value.")
            if condition["operator"] == "between" and "upper" not in condition:
                raise ValueError("A between filter requires an upper value.")
            if condition["operator"] == "in" and not isinstance(condition.get("value"), list):
                raise ValueError("An in filter requires a list of values.")
    if operation == "compare_columns":
        columns = validated.get("columns", [])
        if not isinstance(columns, list) or not columns:
            raise ValueError("At least one numerical column is required.")
        for column in columns:
            _require_column(dataframe, column)
            if len(dataframe) and _column_type(dataframe, column) != "numeric":
                raise ValueError(f"Column {column!r} must be numerical.")
        validated["stat"] = validated.get("stat", "mean")
        if validated["stat"] not in {"sum", "mean", "median", "min", "max", "count", "std"}:
            raise ValueError("Unsupported comparison aggregation.")
    if operation == "percentage":
        _require_column(dataframe, validated.get("column"))
    if operation == "trend":
        _require_column(dataframe, validated.get("date_column"))
        if len(dataframe) and _column_type(dataframe, validated["date_column"]) != "date":
            raise ValueError(f"Column {validated['date_column']!r} must be a date.")
        validated["stat"] = validated.get("stat", "mean")
        if validated["stat"] not in {"sum", "mean", "median", "min", "max"}:
            raise ValueError("Unsupported trend aggregation.")
    return validated


def _table_source(record: Mapping[str, Any]) -> dict[str, Any]:
    source = {
        "filename": record.get("filename") or record.get("file_name") or record.get("original_name"),
        "table_name": record.get("table_name") or record.get("table_title"),
        "page": record.get("page"),
    }
    if source["page"] is None:
        source["page"] = {
            "start": record.get("page_start"),
            "end": record.get("page_end"),
        }
        if source["page"] == {"start": None, "end": None}:
            source["page"] = None
    return source


def _merge_table_source(
    existing: dict[str, Any],
    current: dict[str, Any],
) -> dict[str, Any]:
    if existing.get("table_name") is None:
        existing["table_name"] = current.get("table_name")
    existing_page = existing.get("page")
    current_page = current.get("page")
    if isinstance(existing_page, Mapping) and isinstance(current_page, Mapping):
        starts = [page for page in (existing_page.get("start"), current_page.get("start")) if page is not None]
        ends = [page for page in (existing_page.get("end"), current_page.get("end")) if page is not None]
        if starts or ends:
            existing["page"] = {
                "start": min(starts) if starts else None,
                "end": max(ends) if ends else None,
            }
    elif existing_page is None:
        existing["page"] = current_page
    elif current_page is not None and current_page != existing_page:
        existing["page"] = [existing_page, current_page]
    return existing


def _unique_headers(headers: list[str]) -> list[str]:
    result: list[str] = []
    used: set[str] = set()
    for index, raw_header in enumerate(headers, start=1):
        header = raw_header.strip() or f"Column {index}"
        candidate = header
        suffix = 2
        while candidate.casefold() in used:
            candidate = f"{header} ({suffix})"
            suffix += 1
        used.add(candidate.casefold())
        result.append(candidate)
    return result


def _detect_column_types(dataframe: pd.DataFrame) -> pd.DataFrame:
    for column in dataframe.columns:
        original = dataframe[column].map(_clean_cell)
        non_missing = original.notna()
        if not non_missing.any():
            dataframe[column] = original
            continue

        numeric = original.map(_parse_numeric)
        numeric_count = int(numeric.notna().sum())
        if numeric_count and numeric_count / int(non_missing.sum()) >= 0.8:
            dataframe[column] = pd.to_numeric(numeric, errors="coerce")
            continue

        date_candidates = original.astype("string").str.contains(
            r"[-/]|[A-Za-z]{3,}", regex=True, na=False
        )
        if date_candidates[non_missing].mean() >= 0.8:
            parsed_dates = pd.to_datetime(original, format="mixed", errors="coerce")
            if parsed_dates.notna().sum() / int(non_missing.sum()) >= 0.8:
                dataframe[column] = parsed_dates
                continue
        dataframe[column] = original
    return dataframe


def _clean_cell(value: Any) -> Any:
    if value is None or pd.isna(value):
        return pd.NA
    text = str(value).strip()
    return pd.NA if text.casefold() in _MISSING_TEXT else text


def _parse_numeric(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    text = str(value).strip()
    negative = text.startswith("(") and text.endswith(")")
    text = text[1:-1] if negative else text
    text = _NUMERIC_SYMBOLS.sub("", text)
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        parts = text.split(",")
        if len(parts) == 2 and len(parts[1]) in {1, 2}:
            text = ".".join(parts)
        else:
            text = "".join(parts)
    if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", text):
        return None
    number = float(text)
    return -number if negative else number


def _column_type(dataframe: pd.DataFrame, column: str) -> str:
    if column not in dataframe.columns:
        return "unknown"
    if pd.api.types.is_datetime64_any_dtype(dataframe[column].dtype):
        return "date"
    if pd.api.types.is_numeric_dtype(dataframe[column].dtype):
        return "numeric"
    return "categorical"


def _require_column(dataframe: pd.DataFrame, column: Any, optional: bool = False) -> None:
    if column is None and optional:
        return
    if not isinstance(column, str) or column not in dataframe.columns:
        raise ValueError(f"Unknown column: {column!r}.")


def _select_with_ties(
    dataframe: pd.DataFrame,
    limit: int,
    column: str,
    ascending: bool,
) -> pd.DataFrame:
    selected = dataframe.dropna(subset=[column]).head(limit)
    if len(dataframe.dropna(subset=[column])) <= limit or selected.empty:
        return selected
    boundary = selected.iloc[-1][column]
    tied = dataframe[
        dataframe[column].notna()
        & (
            dataframe[column] <= boundary
            if ascending
            else dataframe[column] >= boundary
        )
    ]
    return tied


def _aggregate(series: pd.Series, stat: str) -> Any:
    non_missing = series.dropna()
    if stat == "count":
        return int(non_missing.count())
    if non_missing.empty:
        return None
    if stat == "sum":
        return float(non_missing.sum())
    if stat == "mean":
        return float(non_missing.mean())
    if stat == "median":
        return float(non_missing.median())
    if stat == "min":
        return _json_value(non_missing.min())
    if stat == "max":
        return _json_value(non_missing.max())
    if stat == "std":
        return float(non_missing.std(ddof=1)) if len(non_missing) > 1 else None
    raise ValueError(f"Unsupported aggregation: {stat}")


def _aggregate_series(
    dataframe: pd.DataFrame,
    group_by: str,
    column: str,
    stat: str,
) -> pd.DataFrame:
    grouped = (
        dataframe.dropna(subset=[group_by])
        .groupby(group_by, dropna=True)[column]
        .agg(stat)
        .reset_index(name="value")
    )
    return grouped.rename(columns={group_by: "category"})


def _apply_filters(dataframe: pd.DataFrame, filters: list[Mapping[str, Any]]) -> pd.DataFrame:
    if dataframe.empty:
        return dataframe.copy()
    selected = dataframe
    for condition in filters:
        column = condition["column"]
        series = selected[column]
        operator = condition["operator"]
        value = condition.get("value")
        kind = _column_type(selected, column)
        if kind == "date":
            value = (
                [pd.to_datetime(item, errors="raise") for item in value]
                if operator == "in"
                else pd.to_datetime(value, errors="raise")
            )
            if operator == "between":
                upper = pd.to_datetime(condition["upper"], errors="raise")
            else:
                upper = None
        elif kind == "numeric":
            value = (
                [_coerce_filter_number(item) for item in value]
                if operator == "in"
                else _coerce_filter_number(value)
            )
            upper = (
                _coerce_filter_number(condition["upper"])
                if operator == "between"
                else None
            )
        else:
            upper = condition.get("upper")
        if operator == "gt":
            mask = series > value
        elif operator == "gte":
            mask = series >= value
        elif operator == "lt":
            mask = series < value
        elif operator == "lte":
            mask = series <= value
        elif operator == "eq":
            mask = series.notna() & (series.astype("string").str.casefold() == str(value).casefold())
        elif operator == "ne":
            mask = series.notna() & (series.astype("string").str.casefold() != str(value).casefold())
        elif operator == "between":
            if _column_type(selected, column) == "date":
                mask = series.between(value, upper, inclusive="both")
            else:
                mask = series.between(value, upper, inclusive="both")
        elif operator == "in":
            if kind == "categorical":
                accepted = {str(item).casefold() for item in value}
                mask = series.notna() & series.astype("string").str.casefold().isin(accepted)
            else:
                mask = series.isin(value)
        else:
            mask = series.astype(str).str.contains(str(value), case=False, na=False, regex=False)
        selected = selected.loc[mask.fillna(False)]
    return selected


def _coerce_filter_number(value: Any) -> float:
    parsed = _parse_numeric(value)
    if parsed is None:
        raise ValueError(f"Expected a numerical filter value, got {value!r}.")
    return parsed


def _dataset_summary(dataframe: pd.DataFrame) -> dict[str, Any]:
    types = {column: _column_type(dataframe, column) for column in dataframe.columns}
    missing = {column: int(dataframe[column].isna().sum()) for column in dataframe.columns}
    outliers: dict[str, int] = {}
    for column, kind in types.items():
        if kind != "numeric":
            continue
        values = dataframe[column].dropna()
        if values.empty:
            outliers[column] = 0
            continue
        lower = values.quantile(0.25)
        upper = values.quantile(0.75)
        spread = upper - lower
        outliers[column] = int(((values < lower - 1.5 * spread) | (values > upper + 1.5 * spread)).sum())
    return {
        "row_count": int(len(dataframe)),
        "column_count": int(len(dataframe.columns)),
        "columns": list(dataframe.columns),
        "column_types": types,
        "missing_values": missing,
        "duplicate_rows": int(dataframe.duplicated().sum()),
        "unusual_values_iqr": outliers,
    }


def _result(
    plan: Mapping[str, Any],
    result: dict[str, Any],
    dataframe: pd.DataFrame,
) -> dict[str, Any]:
    return {
        "operation": plan["operation"],
        "result": _json_value(result),
        "row_count": int(len(dataframe)),
        "columns": list(dataframe.columns),
    }


def _frame_records(dataframe: pd.DataFrame) -> list[dict[str, Any]]:
    return [
        {str(key): _json_value(value) for key, value in row.items()}
        for row in dataframe.to_dict(orient="records")
    ]


def _json_value(value: Any) -> Any:
    if value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def _requested_stat(question: str) -> str | None:
    for pattern, stat in (
        (r"\b(average|mean)\b", "mean"),
        (r"\bmedian\b", "median"),
        (r"\bstandard deviation|std dev\b", "std"),
        (r"\b(minimum|min)\b", "min"),
        (r"\b(maximum|max)\b", "max"),
        (r"\b(sum|total)\b", "sum"),
        (r"\b(count|how many|number of)\b", "count"),
    ):
        if re.search(pattern, question):
            return stat
    return None


def _parse_limit(value: str) -> int:
    if value.isdigit():
        return int(value)
    return {
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
        "nine": 9,
        "ten": 10,
    }[value]


def _column_match_score(question: str, column: str) -> int:
    normalized = re.sub(r"[^a-z0-9]+", " ", column.casefold()).strip()
    if not normalized:
        return 0
    if normalized in question:
        return 10 + len(normalized.split())
    tokens = [token for token in normalized.split() if len(token) > 2]
    return sum(
        bool(re.search(rf"\b{re.escape(token)}(?:s|es)?\b", question))
        for token in tokens
    )


def _is_grouping_question(question: str, column: str) -> bool:
    tokens = [
        re.escape(token)
        for token in re.sub(r"[^a-z0-9]+", " ", column.casefold()).split()
    ]
    if not tokens:
        return False
    phrase = r"\s+".join(rf"{token}(?:s|es)?" for token in tokens)
    return bool(
        re.search(rf"\b(?:by|per|each)\s+(?:the\s+)?{phrase}\b", question)
        or re.search(
            rf"\b(?:which|what|highest|lowest|best|worst|most|least)"
            rf"\s+(?:(?:performing|revenue|sales|sold)\s+)?{phrase}\b",
            question,
        )
        or re.search(rf"\bmost[- ]sold\s+{phrase}\b", question)
    )


def _best_column(question: str, columns: list[str]) -> str | None:
    if not columns:
        return None
    scored = sorted(
        ((_column_match_score(question, column), column) for column in columns),
        key=lambda item: item[0],
        reverse=True,
    )
    return scored[0][1] if scored and scored[0][0] > 0 else None


def _entity_column(dataframe: pd.DataFrame, columns: list[str]) -> str | None:
    candidates = [
        column for column in columns
        if dataframe[column].nunique(dropna=True) > 1
    ]
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda column: (
            dataframe[column].nunique(dropna=True) / max(len(dataframe), 1),
            -list(dataframe.columns).index(column),
        ),
    )


def _as_bool(value: Any, field: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be a boolean.")
    return value


def _positive_int(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{field} must be a positive integer.")
    return value
