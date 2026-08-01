import logging
from langchain_text_splitters import RecursiveCharacterTextSplitter

logger = logging.getLogger(__name__)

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
