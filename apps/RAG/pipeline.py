from apps.RAG.preprocessing.cleaner.clean import clean_text
from apps.RAG.preprocessing.metadata import generate_metadata
from apps.RAG.chunking.chunk import createchunks
from apps.RAG.chunking.chunk_config import CHUNK_CONFIG
from apps.RAG.embeddings.generator import generate_embeddings


def process_document(text, file_path, file_type):

    extension = file_path.suffix.lower()

    if extension not in CHUNK_CONFIG:
        return

    metadata = generate_metadata(text, file_path, file_type)

    cleaned_text = preprocess_text(text, file_type)
        
    chunks = process_chunks(cleaned_text, extension)

    embeddings = create_embeddings(chunks)
    print(type(embeddings))


def preprocess_text(text, file_type):
    return clean_text(text, file_type)

def process_chunks(text, extension):
    chunk_size = CHUNK_CONFIG[extension]["chunk_size"]
    overlap = CHUNK_CONFIG[extension]["chunk_overlap"]

    return createchunks(text, chunk_size, overlap)

def create_embeddings(chunks):
    embeddings = generate_embeddings(chunks)
    for i, embedding in enumerate(embeddings, start=1):
        print(f"Chunk {i}")
        print(embedding)
        print(f"Dimension: {len(embedding)}")
        print("-" * 50)

    return embeddings