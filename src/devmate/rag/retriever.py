"""RAG retrieval helpers."""

from __future__ import annotations

import logging

import chromadb
from langchain_core.tools import tool

from devmate.config import AppConfig
from devmate.models import create_embeddings

LOGGER = logging.getLogger(__name__)


class KnowledgeBaseSearcher:
    """Search markdown knowledge stored in Chroma."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.client = chromadb.HttpClient(
            host=config.rag.chroma_host,
            port=config.rag.chroma_port,
        )
        self.collection = self.client.get_or_create_collection(
            name=config.rag.collection_name,
        )
        self.embeddings = create_embeddings(config)

    def search(self, query: str, limit: int = 4) -> str:
        """Return a formatted search result block."""
        query_vector = self.embeddings.embed_query(query)
        result = self.collection.query(
            query_embeddings=[query_vector],
            n_results=limit,
        )

        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        if not documents:
            return "No local knowledge found."

        chunks: list[str] = []
        for index, document in enumerate(documents):
            metadata = metadatas[index] if index < len(metadatas) else {}
            source = metadata.get("source", "unknown")
            chunks.append(f"[source={source}]\n{document}")
        return "\n\n".join(chunks)


def build_search_knowledge_base_tool(searcher: KnowledgeBaseSearcher):
    """Build a LangChain tool around the configured searcher."""

    @tool
    async def search_knowledge_base(query: str) -> str:
        """Search the local vector knowledge base for internal guidance."""
        LOGGER.info("Searching local knowledge base: %s", query)
        return searcher.search(query)

    return search_knowledge_base
