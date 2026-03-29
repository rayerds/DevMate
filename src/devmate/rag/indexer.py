"""Document ingestion for the local RAG corpus."""

from __future__ import annotations

import argparse
from pathlib import Path
from uuid import uuid4

import chromadb
from langchain_text_splitters import RecursiveCharacterTextSplitter

from devmate.config import load_config
from devmate.logging_config import configure_logging
from devmate.models import create_embeddings


def ingest_documents(config_path: str) -> int:
    """Ingest markdown documents into Chroma."""
    config = load_config(config_path)
    docs_dir = Path(config.rag.docs_dir)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.rag.chunk_size,
        chunk_overlap=config.rag.chunk_overlap,
    )
    client = chromadb.HttpClient(
        host=config.rag.chroma_host,
        port=config.rag.chroma_port,
    )
    collection = client.get_or_create_collection(name=config.rag.collection_name)
    embeddings = create_embeddings(config)

    total_chunks = 0
    for path in sorted(docs_dir.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        chunks = splitter.split_text(text)
        if not chunks:
            continue
        vectors = embeddings.embed_documents(chunks)
        ids = [str(uuid4()) for _ in chunks]
        metadatas = [{"source": path.name} for _ in chunks]
        collection.add(
            ids=ids,
            documents=chunks,
            metadatas=metadatas,
            embeddings=vectors,
        )
        total_chunks += len(chunks)
    return total_chunks


def main() -> None:
    """CLI entry point for ingestion."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.toml")
    args = parser.parse_args()
    configure_logging()
    ingest_documents(args.config)
