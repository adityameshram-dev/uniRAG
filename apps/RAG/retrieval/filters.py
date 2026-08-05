"""
Step 4 — Optional metadata filters.

Modular predicates that can filter retrieved metadata records by:

* ``user_id``    — records that belong to a specific user.
* ``document``   — records from a specific document (by filename/stored name).
* ``file type``  — records from a specific file type (pdf/docx/image/audio).

Every filter is a pure function returning a boolean, and the pipeline applies
them only when the corresponding key is supplied. This keeps filtering modular
and trivial to extend with new predicate functions.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

logger = logging.getLogger(__name__)

# Predicate: (record, expected_value) -> bool
FilterPredicate = Callable[[dict[str, Any], Any], bool]


def filter_by_user_id(record: dict[str, Any], user_id: Any) -> bool:
    """Keep records whose ``user_id`` equals the expected value.

    Records without a ``user_id`` field are excluded when a user filter is
    active, since we cannot guarantee ownership.
    """
    value = record.get("user_id")
    if value is None:
        return False
    return str(value) == str(user_id)


def filter_by_document(record: dict[str, Any], document: Any) -> bool:
    """Keep records whose filename/stored name matches the expected document."""
    target = str(document).strip().lower()
    if not target:
        return True

    candidates = [
        str(record.get("file_name", "")),
        str(record.get("filename", "")),
        str(record.get("stored_as", "")),
    ]
    return any(target in candidate.lower() for candidate in candidates)


def filter_by_file_type(record: dict[str, Any], file_type: Any) -> bool:
    """Keep records whose document_type matches the expected file type."""
    value = record.get("document_type")
    if value is None:
        # Fall back to the file extension without the leading dot.
        value = record.get("extension", "").lstrip(".")
    return str(value).strip().lower() == str(file_type).strip().lower()


# Registry so callers can build the active filter list declaratively.
FILTER_REGISTRY: dict[str, FilterPredicate] = {
    "user_id": filter_by_user_id,
    "document": filter_by_document,
    "file_type": filter_by_file_type,
}


def build_filter(filters: dict[str, Any] | None) -> FilterPredicate | None:
    """
    Build a combined predicate from a filters dict.

    Parameters
    ----------
    filters : dict, optional
        Example: ``{"user_id": 4, "document": "report.pdf",
        "file_type": "pdf"}``

    Returns
    -------
    Callable or None
        A predicate that ANDs all provided filters, or ``None`` when no
        filters are supplied (meaning "keep everything").
    """
    if not filters:
        return None

    # Keep (key, predicate) pairs so the combined closure can re-look-up the
    # expected value from the original filters dict.
    active: list[tuple[str, FilterPredicate]] = []
    for key, expected in filters.items():
        predicate = FILTER_REGISTRY.get(key)
        if predicate is None:
            logger.warning("Unknown filter key ignored: %s", key)
            continue
        if expected is None or (isinstance(expected, str) and not expected.strip()):
            continue
        active.append((key, predicate))

    if not active:
        return None

    def combined(record: dict[str, Any]) -> bool:
        return all(
            predicate(record, filters[key])
            for key, predicate in active
        )

    return combined


def apply_filters(
    records: list[dict[str, Any]],
    filters: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """
    Filter a list of metadata records using the provided filters.

    Records that fail the combined predicate are removed. Order is preserved.
    """
    if not filters:
        return records

    predicate = build_filter(filters)
    if predicate is None:
        return records

    filtered = [record for record in records if predicate(record)]
    logger.info(
        "Metadata filtering applied: %d -> %d records.",
        len(records),
        len(filtered),
    )
    return filtered

