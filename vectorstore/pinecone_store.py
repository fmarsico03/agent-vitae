"""Base vectorial en Pinecone (índice serverless, métrica coseno)."""
from vectorstore.base import Embedder, Fragment, Match

_UPSERT_BATCH = 100
_DELETE_BATCH = 1000


class PineconeStore:
    def __init__(
        self,
        embedder: Embedder,
        api_key: str,
        index_name: str,
        namespace: str,
        cloud: str,
        region: str,
        create_if_missing: bool = False,
    ):
        from pinecone import Pinecone, ServerlessSpec

        self.embedder = embedder
        self.namespace = namespace
        client = Pinecone(api_key=api_key)
        if not client.has_index(index_name):
            if not create_if_missing:
                raise RuntimeError(
                    f"No existe el índice {index_name!r} en Pinecone: correr python -m ingest --store pinecone."
                )
            client.create_index(
                name=index_name,
                dimension=embedder.dimension,
                metric="cosine",
                spec=ServerlessSpec(cloud=cloud, region=region),
            )
        else:
            existing = client.describe_index(index_name).dimension
            if existing != embedder.dimension:
                raise ValueError(
                    f"El índice {index_name!r} tiene dimensión {existing} y los "
                    f"embeddings {embedder.dimension}: hay que recrearlo o cambiar la dimensión."
                )
        self._index = client.Index(index_name)

    def upsert(self, fragments: list[Fragment]) -> None:
        vectors = self.embedder.embed([f.text for f in fragments], "document")
        rows = [
            {"id": f.id, "values": v, "metadata": {**f.metadata, "text": f.text}}
            for f, v in zip(fragments, vectors)
        ]
        for start in range(0, len(rows), _UPSERT_BATCH):
            self._index.upsert(
                vectors=rows[start : start + _UPSERT_BATCH],
                namespace=self.namespace,
                show_progress=False,
            )

    def query(self, text: str, top_k: int) -> list[Match]:
        [vector] = self.embedder.embed([text], "query")
        response = self._index.query(
            vector=vector, top_k=top_k, namespace=self.namespace, include_metadata=True
        )
        matches = []
        for m in response.matches:
            metadata = dict(m.metadata or {})
            matches.append(Match(m.id, m.score, metadata.pop("text", ""), metadata))
        return matches

    def list_ids(self) -> set[str]:
        return {
            item.id
            for page in self._index.list(namespace=self.namespace)
            for item in page.vectors
            if item.id
        }

    def delete(self, ids: list[str]) -> None:
        for start in range(0, len(ids), _DELETE_BATCH):
            self._index.delete(ids=ids[start : start + _DELETE_BATCH], namespace=self.namespace)

    def drop(self) -> None:
        """Borra el namespace entero (no solo sus fragmentos): no ocupa lugar en el límite del plan."""
        self._index.delete_namespace(name=self.namespace)
