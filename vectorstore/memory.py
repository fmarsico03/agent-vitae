"""Base vectorial en memoria, para tests, evals y CI sin credenciales."""
import math

from vectorstore.base import Embedder, Fragment, Match


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


class MemoryStore:
    def __init__(self, embedder: Embedder):
        self.embedder = embedder
        self._rows: dict[str, tuple[list[float], Fragment]] = {}

    def upsert(self, fragments: list[Fragment]) -> None:
        vectors = self.embedder.embed([f.text for f in fragments], "document")
        for fragment, vector in zip(fragments, vectors):
            self._rows[fragment.id] = (vector, fragment)

    def query(self, text: str, top_k: int) -> list[Match]:
        [vector] = self.embedder.embed([text], "query")
        scored = [
            Match(f.id, _cosine(vector, v), f.text, dict(f.metadata))
            for v, f in self._rows.values()
        ]
        return sorted(scored, key=lambda m: m.score, reverse=True)[:top_k]

    def list_ids(self) -> set[str]:
        return set(self._rows)

    def delete(self, ids: list[str]) -> None:
        for id_ in ids:
            self._rows.pop(id_, None)
