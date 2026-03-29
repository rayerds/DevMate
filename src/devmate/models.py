"""Model factories used by the agent and RAG pipeline."""

from __future__ import annotations

from typing import Any

import httpx
from langchain_core.embeddings import Embeddings
from langchain_openai import ChatOpenAI

from devmate.config import AppConfig


class MiniMaxEmbeddings(Embeddings):
    """MiniMax embeddings client based on the native embeddings endpoint.

    The MiniMax embeddings API uses a request body with `texts`, `model`, and
    `type` (typically `db` for documents and `query` for search queries), plus
    a MiniMax Group ID for account scoping.
    """

    def __init__(
        self,
        *,
        endpoint_url: str,
        api_key: str,
        group_id: str,
        model: str,
        document_type: str = "db",
        query_type: str = "query",
        timeout: float = 60.0,
    ) -> None:
        self.endpoint_url = endpoint_url
        self.api_key = api_key
        self.group_id = group_id
        self.model = model
        self.document_type = document_type
        self.query_type = query_type
        self.timeout = timeout

    def _embed(self, texts: list[str], embed_type: str) -> list[list[float]]:
        payload: dict[str, Any] = {
            "texts": texts,
            "model": self.model,
            "type": embed_type,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "GroupId": self.group_id,
        }
        with httpx.Client(timeout=self.timeout) as client:
            response = client.post(
                self.endpoint_url,
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        vectors = data.get("vectors")
        if not isinstance(vectors, list) or not vectors:
            raise ValueError("MiniMax embeddings response does not contain vectors")
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed documents for vector storage."""
        return self._embed(texts, self.document_type)

    def embed_query(self, text: str) -> list[float]:
        """Embed a query for similarity search."""
        return self._embed([text], self.query_type)[0]


def create_chat_model(config: AppConfig, *, planning: bool = False) -> ChatOpenAI:
    """Create the configured chat model.

    The implementation uses ChatOpenAI so the model endpoint can point to any
    OpenAI-compatible provider through config.toml, including MiniMax.
    """
    model_name = (
        config.model.planning_model_name
        if planning
        else config.model.model_name
    )
    extra_body = {"reasoning_split": True} if config.model.reasoning_split else None
    return ChatOpenAI(
        api_key=config.model.api_key,
        base_url=config.model.ai_base_url,
        model=model_name,
        temperature=config.model.temperature,
        extra_body=extra_body,
    )


def create_embeddings(config: AppConfig) -> MiniMaxEmbeddings:
    """Create the configured MiniMax embeddings client."""
    return MiniMaxEmbeddings(
        endpoint_url=config.model.embedding_endpoint_url,
        api_key=config.model.embedding_api_key,
        group_id=config.model.embedding_group_id,
        model=config.model.embedding_model_name,
        document_type=config.model.embedding_document_type,
        query_type=config.model.embedding_query_type,
    )
