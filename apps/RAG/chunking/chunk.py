from langchain_text_splitters import RecursiveCharacterTextSplitter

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

    print(f"\nTotal Chunks: {len(chunks)}\n")
    # printchunks(chunks)
    return chunks

def printchunks(chunks):
    for i, chunk in enumerate(chunks, start=1):
        print("=" * 50)
        print(f"Chunk {i}")
        print("=" * 50)
        print(chunk)
        print()