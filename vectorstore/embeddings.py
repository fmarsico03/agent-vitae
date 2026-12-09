"""Embeddings: Gemini (real) y por hash (mock, sin red)."""
import hashlib
import math
import os
import re

from vectorstore.base import Task

_GEMINI_TASKS = {"document": "RETRIEVAL_DOCUMENT", "query": "RETRIEVAL_QUERY"}
# Límite de textos por llamada a embed_content.
_GEMINI_BATCH = 100


class GeminiEmbedder:
    """Embeddings de Gemini vía google-genai, con la misma key que el agente."""

    def __init__(self, model: str, dimension: int):
        from google import genai

        self.model = model
        self.dimension = dimension
        if os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "").upper() == "TRUE":
            # Los modelos de embeddings de Vertex se publican por región, a diferencia
            # de los Gemini de chat usados acá, que solo están en "global" (GOOGLE_CLOUD_LOCATION).
            self._client = genai.Client(
                vertexai=True,
                project=os.environ["GOOGLE_CLOUD_PROJECT"],
                location=os.getenv("VITAE_EMBEDDING_LOCATION", "us-east1"),
            )
        else:
            self._client = genai.Client()

    def embed(self, texts: list[str], task: Task) -> list[list[float]]:
        from google.genai import types

        config = types.EmbedContentConfig(
            task_type=_GEMINI_TASKS[task], output_dimensionality=self.dimension
        )
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _GEMINI_BATCH):
            batch = texts[start : start + _GEMINI_BATCH]
            # Un Content por texto: con una lista de strings, gemini-embedding-2 los
            # junta en un solo embedding.
            contents = [types.Content(parts=[types.Part(text=t)]) for t in batch]
            response = self._client.models.embed_content(
                model=self.model, contents=contents, config=config
            )
            if len(response.embeddings) != len(batch):
                raise RuntimeError(
                    f"{self.model} devolvió {len(response.embeddings)} embeddings "
                    f"para {len(batch)} textos."
                )
            vectors.extend(list(e.values) for e in response.embeddings)
        return vectors


class HashEmbedder:
    """Embeddings determinísticos sin red: bolsa de palabras hasheada.

    Textos con palabras en común quedan cerca, así que alcanza para tests y para
    probar el flujo. No sirve para medir la calidad de la recuperación.
    """

    def __init__(self, dimension: int = 256):
        self.dimension = dimension

    def embed(self, texts: list[str], task: Task) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for word in re.findall(r"\w+", text.lower()):
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4], "big") % self.dimension] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]
