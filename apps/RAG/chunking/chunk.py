import logging
from langchain_text_splitters import RecursiveCharacterTextSplitter

logger = logging.getLogger(__name__)

PDF_CHUNK_SIZE = 500
PDF_CHUNK_OVERLAP = 100

# Page-aware chunker used by the PDF pipeline. It uses the exact same
# chunk_size / chunk_overlap as ``CHUNK_CONFIG[".pdf"]`` so chunk behaviour is
# preserved, but enables ``add_start_index`` so each produced chunk carries the
# character offset it began at. That offset lets the pipeline map a chunk back
# to the exact physical page(s) it came from.
PDF_PAGE_CHUNKER = RecursiveCharacterTextSplitter(
    chunk_size=PDF_CHUNK_SIZE,
    chunk_overlap=PDF_CHUNK_OVERLAP,
    separators=["\n\n", "\n", " ", ""],
    add_start_index=True,
)


def createchunks(text,chunksize,chunkoverlap):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunksize,
        chunk_overlap=chunkoverlap,
        separators=[
            "\n\n",
            "\n",
            " ",
            ""
        ]
    )
    chunks = splitter.split_text(text)

    logger.info("Total Chunks: %d", len(chunks))
    return chunks
