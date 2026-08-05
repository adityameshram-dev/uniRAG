"""
Custom exception hierarchy for the retrieval pipeline.

Every error raised by the retrieval + generation flow subclasses
:class:`RetrievalError` so callers can catch one base type and still
differentiate between specific failure modes.
"""

from __future__ import annotations


class RetrievalError(Exception):
    """Base class for all retrieval-pipeline errors."""


class IndexNotFoundError(RetrievalError):
    """Raised when the FAISS index file is missing or unreadable."""


class MetadataNotFoundError(RetrievalError):
    """Raised when the metadata file is missing or unreadable."""


class EmptyIndexError(RetrievalError):
    """Raised when a search is attempted on an index with zero vectors."""


class DimensionMismatchError(RetrievalError):
    """Raised when query embedding dimension differs from index dimension."""


class EmbeddingError(RetrievalError):
    """Raised when query embedding generation fails."""


class NoResultsError(RetrievalError):
    """Raised when a search returns no usable results."""


class LLMConnectionError(RetrievalError):
    """Raised when the Ollama LLM backend cannot be reached."""


class LLMTimeoutError(RetrievalError):
    """Raised when the Ollama LLM backend times out."""


class LLMResponseError(RetrievalError):
    """Raised when the LLM returns an unexpected/empty response."""

