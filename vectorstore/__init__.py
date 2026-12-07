"""Adaptador único de la base vectorial. La implementación se elige por configuración.

VITAE_VECTORSTORE=mock      MemoryStore + HashEmbedder (sin red ni credenciales)
VITAE_VECTORSTORE=pinecone  PineconeStore + GeminiEmbedder
"""
import os

from vectorstore.base import Embedder, Fragment, Match, VectorStore


def get_store(kind: str | None = None, *, create_if_missing: bool = False) -> VectorStore:
    """Arma la base vectorial según `kind` o, si no se pasa, VITAE_VECTORSTORE.

    `create_if_missing` crea el índice de Pinecone si no existe (solo la ingesta lo pide).
    """
    kind = (kind or os.getenv("VITAE_VECTORSTORE") or "mock").lower()
    if kind == "mock":
        from vectorstore.embeddings import HashEmbedder
        from vectorstore.memory import MemoryStore

        return MemoryStore(HashEmbedder())
    if kind == "pinecone":
        from vectorstore.embeddings import GeminiEmbedder
        from vectorstore.pinecone_store import PineconeStore

        embedder = GeminiEmbedder(
            model=_required("VITAE_EMBEDDING_MODEL"),
            dimension=int(os.getenv("VITAE_EMBEDDING_DIM", "768")),
        )
        return PineconeStore(
            embedder,
            api_key=_required("PINECONE_API_KEY"),
            index_name=os.getenv("PINECONE_INDEX", "vitae"),
            namespace=os.getenv("PINECONE_NAMESPACE", "cv"),
            cloud=os.getenv("PINECONE_CLOUD", "aws"),
            region=os.getenv("PINECONE_REGION", "us-east-1"),
            create_if_missing=create_if_missing,
        )
    raise ValueError(f"VITAE_VECTORSTORE desconocido: {kind!r} (mock o pinecone)")


def _required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Falta la variable de entorno {name}.")
    return value


__all__ = ["Embedder", "Fragment", "Match", "VectorStore", "get_store"]
