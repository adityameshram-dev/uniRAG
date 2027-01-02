from __future__ import annotations

import json
import logging
import re
from typing import Any

from apps.RAG.preprocessing.cleaner.clean import clean_text
from apps.RAG.preprocessing.metadata import generate_metadata
from apps.RAG.chunking.chunk import createchunks, PDF_PAGE_CHUNKER
from apps.RAG.chunking.chunk_config import CHUNK_CONFIG
from apps.RAG.embeddings.generator import generate_embeddings
from apps.RAG.vectorstore.index import VectorIndexer
from apps.RAG.retrieval.search import validate_metadata_integrity

logger = logging.getLogger(__name__)

PAGE_SEPARATOR = "\n\n"


def process_document(text, file_path, file_type, user_id=None, chat_id=None, pages=None, image_data=None, original_name=None):

    extension = file_path.suffix.lower()

    if extension not in CHUNK_CONFIG:
        logger.warning("Skipping document with unsupported extension: %s", extension)
        return False

    page_count = len(pages) if extension == ".pdf" and pages is not None else None
    metadata = generate_metadata(
        text,
        file_path,
        file_type,
        user_id=user_id,
        chat_id=chat_id,
        image_data=image_data,
        original_name=original_name,
        page_count=page_count,
    )

    # Build the per-chunk payloads. For PDFs, when page text is available, we
    # chunk with page-aware boundaries so each chunk keeps page_start/page_end.
    # For every other file type (or when page data is missing) we keep the
    # existing whole-document chunking behaviour and store null pages.
    if extension == ".pdf" and pages:
        chunk_payloads = process_pdf_chunks(pages, extension)
    else:
        cleaned_text = preprocess_text(text, file_type)
        chunk_payloads = process_chunks(cleaned_text, extension)

    # Empty chunk guard: no chunks -> skip embedding + FAISS insertion
    if not chunk_payloads:
        logger.warning("No chunks produced for %s; skipping embedding and indexing.", file_path)
        return False

    chunk_texts = [c["text"] if isinstance(c, dict) else c for c in chunk_payloads]

    embeddings = create_embeddings(chunk_texts)

    store_DB(embeddings, metadata, chunk_payloads)
    return True


def process_pdf_chunks(pages, extension):
    """Chunk a PDF while preserving page attribution.

    Each element of ``pages`` is the raw text of one physical PDF page. Pages
    are cleaned individually (the PDF cleaner is line/page-local) and then
    re-assembled into a single document with a stable separator. We use the
    exact same :class:`RecursiveCharacterTextSplitter` parameters as the rest
    of the pipeline (chunk_size/chunk_overlap from ``CHUNK_CONFIG``) so chunk
    behaviour is preserved, but we enable ``add_start_index`` so every produced
    chunk carries the character offset where it began. That offset is mapped
    back onto the recorded per-page char ranges to derive ``page_start`` /
    ``page_end`` for each chunk -- including chunks that span a page boundary.

    Returns a list of ``{"text", "page_start", "page_end"}`` dicts.
    """
    cleaned_pages = [clean_text(page, "pdf") for page in pages]

    # Record the character offset where each page starts inside the combined
    # string (pages joined with PAGE_SEPARATOR, no trailing separator).
    page_starts = []
    offset = 0
    for page_text in cleaned_pages:
        page_starts.append(offset)
        offset += len(page_text) + len(PAGE_SEPARATOR)

    combined = PAGE_SEPARATOR.join(cleaned_pages)
    page_ends = [
        start + len(cleaned_pages[i])
        for i, start in enumerate(page_starts)
    ]
    bounds = list(zip(page_starts, page_ends))

    if "[TABLE START]" in combined:
        return _process_pdf_chunks_with_tables(combined, bounds, extension)

    documents = PDF_PAGE_CHUNKER.create_documents([combined])

    if not documents:
        return []

    payloads = []
    for doc in documents:
        text = doc.page_content.strip()
        if not text:
            continue

        start = int(doc.metadata.get("start_index", 0) or 0)
        chunk_end = start + len(text)

        page_start = None
        page_end = None
        for page_number, (lo, hi) in enumerate(bounds, start=1):
            # A chunk belongs to a page when its character span overlaps the
            # page's span. Overlap handling means a chunk may touch two pages.
            if start < hi and chunk_end > lo:
                if page_start is None:
                    page_start = page_number
                page_end = page_number

        payloads.append(
            {
                "text": text,
                "page_start": page_start,
                "page_end": page_end,
            }
        )

    logger.info("Page-aware PDF chunking: %d chunks from %d pages.", len(payloads), len(pages))
    return payloads


def _process_pdf_chunks_with_tables(combined, bounds, extension):
    """Keep structured PDF table rows intact while retaining prose chunking."""
    table_pattern = re.compile(r"\[TABLE START\].*?\[TABLE END\]", re.DOTALL)
    table_chunk_size = CHUNK_CONFIG[extension]["chunk_size"]
    payloads = []
    position = 0

    def add_payload(text, start, end):
        page_start = None
        page_end = None
        for page_number, (lo, hi) in enumerate(bounds, start=1):
            if start < hi and end > lo:
                if page_start is None:
                    page_start = page_number
                page_end = page_number
        payloads.append({
            "text": text,
            "page_start": page_start,
            "page_end": page_end,
        })

    def add_prose_chunks(prose, offset):
        for document in PDF_PAGE_CHUNKER.create_documents([prose]):
            text = document.page_content.strip()
            if not text:
                continue
            start = offset + int(document.metadata.get("start_index", 0) or 0)
            add_payload(text, start, start + len(text))

    for match in table_pattern.finditer(combined):
        prose = combined[position:match.start()]
        if prose.strip():
            add_prose_chunks(prose, position)

        table_chunks = _chunk_docx_table(match.group(), table_chunk_size)
        for chunk in table_chunks:
            add_payload(chunk, match.start(), match.end())
        position = match.end()

    trailing_prose = combined[position:]
    if trailing_prose.strip():
        add_prose_chunks(trailing_prose, position)

    logger.info("Page-aware PDF table chunking: %d chunks.", len(payloads))
    return payloads




def preprocess_text(text, file_type):
    return clean_text(text, file_type)

def process_chunks(text, extension):
    chunk_size = CHUNK_CONFIG[extension]["chunk_size"]
    overlap = CHUNK_CONFIG[extension]["chunk_overlap"]

    if extension == ".docx":
        return process_docx_chunks(text, chunk_size, overlap)

    return createchunks(text, chunk_size, overlap)


def process_docx_chunks(text, chunk_size, overlap):
    """Keep DOCX table rows intact and repeat the header for each table chunk."""
    table_pattern = re.compile(r"\[TABLE START\].*?\[TABLE END\]", re.DOTALL)
    payloads = []
    position = 0

    for match in table_pattern.finditer(text):
        prose = text[position:match.start()].strip()
        if prose:
            payloads.extend(createchunks(prose, chunk_size, overlap))

        payloads.extend(_chunk_docx_table(match.group(), chunk_size))
        position = match.end()

    prose = text[position:].strip()
    if prose:
        payloads.extend(createchunks(prose, chunk_size, overlap))
    return payloads


def _chunk_docx_table(table_text, chunk_size):
    lines = [line.strip() for line in table_text.splitlines() if line.strip()]
    header = next((line for line in lines if line.startswith("Header:")), None)
    table_name = next(
        (line for line in lines if re.fullmatch(r"Table\s+[^:]+:", line, re.IGNORECASE)),
        None,
    )
    rows = [line for line in lines if line.startswith("Row ")]

    if header is None and rows:
        legacy_header = rows[0].partition(":")[2].split("|")
        if all(re.match(r"\s*Column\s+\d+\s*:", cell, re.IGNORECASE) for cell in legacy_header):
            header_values = [_strip_legacy_column(cell) for cell in legacy_header]
            header = "Header: " + " | ".join(header_values)
            rows = [
                f"Row {index}: "
                + " | ".join(_strip_legacy_column(cell) for cell in row.partition(":")[2].split("|"))
                for index, row in enumerate(rows[1:], start=1)
            ]

    if header is None:
        return createchunks(table_text, chunk_size, CHUNK_CONFIG[".docx"]["chunk_overlap"])

    prefix = "\n".join(part for part in ("[TABLE START]", table_name, header) if part)
    suffix = "[TABLE END]"
    chunks = []
    current_rows = []

    for row in rows:
        candidate = "\n".join((prefix, *current_rows, row, suffix))
        if current_rows and len(candidate) > chunk_size:
            chunks.append("\n".join((prefix, *current_rows, suffix)))
            current_rows = [row]
        else:
            current_rows.append(row)

    if current_rows or not rows:
        chunks.append("\n".join((prefix, *current_rows, suffix)))
    return chunks


def _strip_legacy_column(cell):
    return re.sub(r"^\s*Column\s+\d+\s*:\s*", "", cell, flags=re.IGNORECASE).strip()

def create_embeddings(chunks):
    embeddings = generate_embeddings(chunks)

    logger.info("Generated embeddings for %d chunks.", len(chunks))

    return embeddings

def store_DB(embeddings, metadata, chunks=None):

    indexer = VectorIndexer()

    if embeddings.ndim == 1:
        # Single embedding -> treat as one chunk
        if chunks:
            metadata = dict(metadata)
            metadata["chunk_index"] = 0
            _apply_chunk_payload(metadata, chunks[0])
        indexer.add_embedding(embeddings, metadata)
        return

    metadata_list = []
    for i in range(embeddings.shape[0]):
        chunk_metadata = dict(metadata)
        if chunks is not None:
            chunk_metadata["chunk_index"] = i
            _apply_chunk_payload(chunk_metadata, chunks[i])
        metadata_list.append(chunk_metadata)

    indexer.add_embeddings(embeddings, metadata_list)


def _apply_chunk_payload(chunk_metadata, payload):
    """Merge a chunk payload (dict or plain string) into a metadata record.

    Adds chunk_text plus page_start/page_end when the payload carries page
    information; for plain strings page fields are set to None (non-PDF or
    legacy paths).
    """
    if isinstance(payload, dict):
        chunk_metadata["chunk_text"] = payload.get("text")
        chunk_metadata["page_start"] = payload.get("page_start")
        chunk_metadata["page_end"] = payload.get("page_end")
    else:
        chunk_metadata["chunk_text"] = payload
        chunk_metadata["page_start"] = None
        chunk_metadata["page_end"] = None


# ---------------------------------------------------------------------------
# Retrieval + Memory Orchestration Pipeline
# ---------------------------------------------------------------------------


def run_rag_pipeline(
    query: str,
    chat_id: int | str | None = None,
    user_id: int | str | None = None,
    config: Any | None = None,
    top_k: int = 5,
    rag_service: Any | None = None,
    memory_manager: Any | None = None,
    use_memory: bool = True,
) -> dict[str, Any]:
    """Main orchestrator for RAG with Memory.

    Execution Flow:
    1. User Query
       ↓
    2. Short-term + Long-term Memory
       ↓
    3. Context-aware Query
       ↓
    4. Existing RAG Retrieval / FAISS
       ↓
    5. Retrieved Documents + Relevant Memory
       ↓
    6. Existing LLM
       ↓
    7. Answer
       ↓
    8. Save Conversation + Important Memory

    Args:
        query: Raw user question.
        chat_id: Active chat session ID.
        user_id: Active user ID.
        config: Optional RAGConfig object.
        top_k: Maximum document chunks to retrieve.
        rag_service: Optional RAGService instance.
        memory_manager: Optional ConversationMemoryManager instance.
        use_memory: Whether to enable memory features (default True).

    Returns:
        dict: Standard result dict containing:
            ``{"answer", "sources", "document_sources", "retrieved_chunks", "search_query", ...}``
    """
    import time
    from apps.RAG.memory import get_memory_manager
    from apps.RAG.retrieval.rag_service import (
        RAGConfig,
        RAGService,
        GENERATION_FAILURE_MESSAGE,
        NO_RESULT_MESSAGE,
        is_no_answer,
    )
    from apps.RAG.retrieval.query_embedder import generate_query_embedding
    from apps.RAG.retrieval.filters import apply_filters
    from apps.RAG.retrieval.exceptions import EmptyIndexError
    from apps.RAG.retrieval.table_analysis import (
        analyze_tables,
        analyze_table_question,
        has_extracted_table,
        is_general_analysis_question,
        is_table_analysis_question,
    )

    t0_total = time.perf_counter()
    timings: dict[str, float] = {}

    # 1. User Query & Configuration
    if config is None:
        config = RAGConfig(
            top_k=top_k,
            user_id=user_id,
            chat_id=chat_id,
        )
    else:
        if chat_id is not None and config.chat_id is None:
            config.chat_id = chat_id
        if user_id is not None and config.user_id is None:
            config.user_id = user_id

    if rag_service is None:
        rag_service = RAGService()

    # 2. Short-term + Long-term Memory & 3. Context-aware Query
    mem_ctx: dict[str, Any] = {}
    search_query = query
    memory_prompt = ""

    if use_memory:
        t0_mem = time.perf_counter()
        if memory_manager is None:
            memory_manager = get_memory_manager()

        mem_ctx = memory_manager.get_memory_context(
            query=query,
            user_id=config.user_id,
            chat_id=config.chat_id,
            ollama_client=rag_service.ollama_client,
            model=config.model,
            ollama_base_url=config.ollama_base_url,
            query_rewrite_timeout=config.query_rewrite_timeout,
        )
        search_query = mem_ctx.get("rewritten_query") or query
        memory_prompt = mem_ctx.get("combined_memory_prompt") or ""
        timings["memory"] = round(time.perf_counter() - t0_mem, 4)

    # 4. Existing RAG Retrieval / FAISS
    records: list[dict[str, Any]] = []
    distances = None
    indices = None
    structured_answer = None
    analysis_result = None
    analysis_records: list[dict[str, Any]] = []
    analysis_metadata = None

    general_analysis_requested = (
        config.analysis_mode and is_general_analysis_question(query)
    )
    table_analysis_requested = (
        not config.analysis_mode and is_table_analysis_question(query)
    )
    empty_analysis_index = False
    if general_analysis_requested or table_analysis_requested:
        rag_service.loader.ensure_fresh()
        analysis_index = rag_service.loader.get_index()
        empty_analysis_index = analysis_index.ntotal == 0
        if not empty_analysis_index:
            analysis_metadata = rag_service.loader.get_metadata()
            validate_metadata_integrity(analysis_index, analysis_metadata)

    if general_analysis_requested and not empty_analysis_index:
        rag_service.loader.ensure_fresh()
        metadata = analysis_metadata
        scoped_tables = [
            record
            for record in metadata.values()
            if isinstance(record, dict)
            and has_extracted_table(record)
        ]
        merged_filters: dict[str, Any] = dict(config.filters)
        if config.user_id is not None:
            merged_filters["user_id"] = config.user_id
        if config.chat_id is not None:
            merged_filters["chat_id"] = config.chat_id
        scoped_tables = apply_filters(scoped_tables, merged_filters or None)
        analysis_result = analyze_tables(query, scoped_tables)
        if analysis_result is not None:
            source_filename = analysis_result["source"].get("filename")
            source_table = analysis_result["source"].get("table_name")
            analysis_records = [
                rag_service.metadata_retriever._build_record(int(vector_id), record)
                for vector_id, record in metadata.items()
                if isinstance(record, dict)
                and has_extracted_table(record)
                and record in scoped_tables
                and record.get("filename") == source_filename
                and (
                    source_table is None
                    or (record.get("table_name") or record.get("table_title")) is None
                    or (record.get("table_name") or record.get("table_title")) == source_table
                )
            ]

    if table_analysis_requested and not empty_analysis_index:
        rag_service.loader.ensure_fresh()
        metadata = analysis_metadata
        scoped_metadata = [
            record
            for record in metadata.values()
            if isinstance(record, dict)
            and str(record.get("extension", "")).lower() == ".docx"
            and "[TABLE START]" in str(record.get("chunk_text") or "")
        ]
        merged_filters: dict[str, Any] = dict(config.filters)
        if config.user_id is not None:
            merged_filters["user_id"] = config.user_id
        if config.chat_id is not None:
            merged_filters["chat_id"] = config.chat_id
        scoped_metadata = apply_filters(scoped_metadata, merged_filters or None)
        structured_answer = analyze_table_question(query, scoped_metadata)
        if structured_answer is not None:
            records = [
                rag_service.metadata_retriever._build_record(vector_id, record)
                for vector_id, record in metadata.items()
                if isinstance(record, dict)
                and str(record.get("extension", "")).lower() == ".docx"
                and "[TABLE START]" in str(record.get("chunk_text") or "")
                and record in scoped_metadata
            ]

    if structured_answer is None:
        try:
            # 4a. Embed search query (reuses existing SentenceTransformer)
            t0_emb = time.perf_counter()
            query_embedding = generate_query_embedding(search_query)
            timings["embedding"] = round(time.perf_counter() - t0_emb, 4)

            # 4b. Ensure FAISS loader has fresh data
            rag_service.loader.ensure_fresh()

            # 4c. Search FAISS index
            t0_srch = time.perf_counter()
            distances, indices = rag_service.searcher.search(
                query_embedding,
                config.top_k,
                chat_id=config.chat_id,
                user_id=config.user_id,
            )
            timings["search"] = round(time.perf_counter() - t0_srch, 4)

            # 4d. Metadata retrieval
            records = rag_service.metadata_retriever.retrieve(indices[0])

            # 4e. Attach distance
            for i, record in enumerate(records):
                try:
                    record["_distance"] = float(distances[0][i])
                except (IndexError, TypeError, ValueError):
                    record["_distance"] = None

            # 4f. Metadata filtering
            merged_filters: dict[str, Any] = dict(config.filters)
            if config.user_id is not None:
                merged_filters["user_id"] = config.user_id
            if config.chat_id is not None:
                merged_filters["chat_id"] = config.chat_id
            records = apply_filters(records, merged_filters or None)

            # 4g. Reranking
            records = rag_service.reranker.rerank(records, search_query)

        except EmptyIndexError:
            logger.info("No document vectors found for this query.")
            records = []

    if analysis_records:
        combined_records: list[dict[str, Any]] = []
        seen_chunk_ids: set[Any] = set()
        for record in [*records, *analysis_records]:
            chunk_id = record.get("chunk_id")
            if chunk_id is not None:
                if chunk_id in seen_chunk_ids:
                    continue
                seen_chunk_ids.add(chunk_id)
            combined_records.append(record)
        records = combined_records

    # 5. Retrieved Documents + Relevant Memory Context
    rag_service.context_builder.max_chars = config.max_context_chars
    rag_service.context_builder.include_metadata = config.include_context_metadata
    doc_context = (
        ""
        if structured_answer is not None or analysis_result is not None
        else rag_service.context_builder.build(records)
    )

    prompt = rag_service.prompt_builder.build(
        question=query,
        context=doc_context,
        memory=memory_prompt,
    )

    # Memory can resolve references and preferences, but only document
    # evidence may support an answer.
    if analysis_result is not None:
        calculation_context = (
            "The following values were computed from the uploaded table using "
            "validated Python analysis. Explain the result clearly, and do not "
            "invent or alter values:\n"
            + json.dumps(
                {
                    "source": analysis_result["source"],
                    "query_plan": analysis_result["query_plan"],
                    "calculation": analysis_result["result"],
                },
                ensure_ascii=False,
                allow_nan=False,
            )
        )
        analysis_prompt = rag_service.prompt_builder.build(
            question=query,
            context=calculation_context,
            memory=memory_prompt,
        )
        answer = rag_service._generate_validated_answer(
            analysis_prompt,
            query,
            config,
        )
        timings["llm"] = (
            round(rag_service._llm_elapsed, 4)
            if hasattr(rag_service, "_llm_elapsed")
            else 0.0
        )
    elif structured_answer is not None:
        answer = structured_answer
        timings["llm"] = 0.0
    elif doc_context.strip():
        answer = rag_service._generate_validated_answer(prompt, query, config)
        timings["llm"] = round(rag_service._llm_elapsed, 4) if hasattr(rag_service, "_llm_elapsed") else 0.0
    else:
        answer = NO_RESULT_MESSAGE
        timings["llm"] = 0.0

    # 7. Answer validation
    if is_no_answer(answer):
        logger.info(
            "LLM indicated no answer was found; returning safe no-result response with empty sources."
        )
        answer = NO_RESULT_MESSAGE
        records = []

    # 8. Save Conversation + Important Memory
    if (
        use_memory
        and memory_manager is not None
        and answer != GENERATION_FAILURE_MESSAGE
    ):
        try:
            memory_manager.save_turn(
                user_query=query,
                assistant_response=answer,
                user_id=config.user_id,
                chat_id=config.chat_id,
                llm_client=rag_service.ollama_client,
            )
        except Exception as exc:
            logger.warning("Failed to save memory turn: %s", exc)

    timings["total"] = round(time.perf_counter() - t0_total, 4)

    # 9. Compose Result
    result: dict[str, Any] = {
        "answer": answer,
        "sources": rag_service._build_sources(records),
        "document_sources": rag_service._build_document_sources(records),
        "retrieved_chunks": records,
        "search_query": search_query,
        "rewritten_query": search_query if search_query != query else None,
        "memory_used": bool(memory_prompt.strip()),
    }
    if config.include_timings:
        result["timings"] = timings
    if analysis_result is not None:
        result["analysis"] = analysis_result

    return result


# Convenience alias for answering queries through the orchestrator
answer_query = run_rag_pipeline
