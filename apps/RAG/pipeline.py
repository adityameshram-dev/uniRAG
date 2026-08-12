import logging

from apps.RAG.preprocessing.cleaner.clean import clean_text
from apps.RAG.preprocessing.metadata import generate_metadata
from apps.RAG.chunking.chunk import createchunks
from apps.RAG.chunking.chunk_config import CHUNK_CONFIG
from apps.RAG.embeddings.generator import generate_embeddings
from apps.RAG.vectorstore.index import VectorIndexer

logger = logging.getLogger(__name__)

def process_document(text, file_path, file_type, user_id=None, chat_id=None):

    extension = file_path.suffix.lower()

    if extension not in CHUNK_CONFIG:
        logger.warning("Skipping document with unsupported extension: %s", extension)
        return

    metadata = generate_metadata(text, file_path, file_type, user_id=user_id, chat_id=chat_id)

    cleaned_text = preprocess_text(text, file_type)
        
    chunks = process_chunks(cleaned_text, extension)

    # Empty chunk guard: no chunks -> skip embedding + FAISS insertion
    if not chunks:
        logger.warning("No chunks produced for %s; skipping embedding and indexing.", file_path)
        return

    embeddings = create_embeddings(chunks)
    
    store_DB(embeddings, metadata, chunks)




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
            metadata["chunk_text"] = chunks[0]
        indexer.add_embedding(embeddings, metadata)
        return

    metadata_list = []
    for i in range(embeddings.shape[0]):
        chunk_metadata = dict(metadata)
        if chunks is not None:
            chunk_metadata["chunk_index"] = i
            chunk_metadata["chunk_text"] = chunks[i]
        metadata_list.append(chunk_metadata)

    indexer.add_embeddings(embeddings, metadata_list)
