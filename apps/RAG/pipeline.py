import logging

from apps.RAG.preprocessing.cleaner.clean import clean_text
from apps.RAG.preprocessing.metadata import generate_metadata
from apps.RAG.chunking.chunk import createchunks, PDF_PAGE_CHUNKER
from apps.RAG.chunking.chunk_config import CHUNK_CONFIG
from apps.RAG.embeddings.generator import generate_embeddings
from apps.RAG.vectorstore.index import VectorIndexer

logger = logging.getLogger(__name__)

PAGE_SEPARATOR = "\n\n"


def process_document(text, file_path, file_type, user_id=None, chat_id=None, pages=None, image_data=None, original_name=None):

    extension = file_path.suffix.lower()

    if extension not in CHUNK_CONFIG:
        logger.warning("Skipping document with unsupported extension: %s", extension)
        return

    metadata = generate_metadata(
        text,
        file_path,
        file_type,
        user_id=user_id,
        chat_id=chat_id,
        image_data=image_data,
        original_name=original_name,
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
        return

    chunk_texts = [c["text"] if isinstance(c, dict) else c for c in chunk_payloads]

    embeddings = create_embeddings(chunk_texts)

    store_DB(embeddings, metadata, chunk_payloads)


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




def preprocess_text(text, file_type):
    return clean_text(text, file_type)

def process_chunks(text, extension):
    chunk_size = CHUNK_CONFIG[extension]["chunk_size"]
    overlap = CHUNK_CONFIG[extension]["chunk_overlap"]

    return createchunks(text, chunk_size, overlap)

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
