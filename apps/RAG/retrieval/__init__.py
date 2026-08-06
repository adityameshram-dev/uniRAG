"""
Retrieval-Augmented Generation pipeline for uniRAG.

This package implements ONLY the retrieval + generation side of the RAG
system. The indexing pipeline (upload -> extract -> clean -> chunk ->
embed -> store) lives in ``apps.RAG.pipeline`` and is intentionally not
modified here.

Public modules:
    - loader: lazy, cached FAISS index + metadata loading
    - search: similarity search over the FAISS index
    - metadata_retriever: maps vector ids to enriched metadata records
    - filters: optional metadata filtering (user / document / file type)
    - reranker: optional re-ranking interface (placeholder)
    - context_builder: merges retrieved chunks into a bounded context
    - prompt.prompt_builder: builds the LLM prompt
    - llm.ollama_client: talks to a local Ollama server
    - services.rag_service: end-to-end orchestration
"""

