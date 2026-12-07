"""Tipos e interfaces de la base vectorial. Sin dependencias externas."""
from dataclasses import dataclass, field
from typing import Literal, Protocol

Task = Literal["document", "query"]


@dataclass(frozen=True)
class Fragment:
    """Un fragmento de la base de conocimiento, listo para cargar."""

    id: str
    text: str
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Match:
    """Un fragmento recuperado, con su similitud de coseno con la consulta."""

    id: str
    score: float
    text: str
    metadata: dict[str, str]


class Embedder(Protocol):
    dimension: int

    def embed(self, texts: list[str], task: Task) -> list[list[float]]:
        """Embeddings de `texts`. `task` distingue fragmentos a guardar de consultas."""
        ...


class VectorStore(Protocol):
    def upsert(self, fragments: list[Fragment]) -> None:
        """Carga o reemplaza los fragmentos (los embebe como documentos)."""
        ...

    def query(self, text: str, top_k: int) -> list[Match]:
        """Los `top_k` fragmentos más parecidos a `text`, de mayor a menor similitud."""
        ...

    def list_ids(self) -> set[str]:
        """IDs de todos los fragmentos cargados."""
        ...

    def delete(self, ids: list[str]) -> None:
        """Borra los fragmentos con esos IDs."""
        ...
