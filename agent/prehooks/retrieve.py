"""before_model_callback: recupera fragmentos de la base y los suma a las instrucciones.

Corre después del guardrail de entrada. Busca con el último mensaje del visitante y agrega
los fragmentos a la instrucción de sistema de esta llamada, así que no se acumulan en el
historial. Si la base vectorial falla o tarda, responde con el mensaje de "no disponible"
en vez de dejar que el modelo diga que el dato no figura.
"""
import asyncio
import logging
import os
import threading
from typing import Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse

from agent.posthooks.unavailable import unavailable_response
from agent.prehooks.guardrail_input import last_user_text
from vectorstore import Match, VectorStore, get_store

logger = logging.getLogger(__name__)

HEADER = "## Fragmentos de la base de conocimiento"
NO_FRAGMENTS = "No se recuperó ningún fragmento para este mensaje."

_store: VectorStore | None = None
_lock = threading.Lock()


def _is_mock() -> bool:
    return (os.getenv("VITAE_VECTORSTORE") or "mock").lower() == "mock"


def _settings() -> tuple[int, float, float]:
    # Las similitudes del mock son mucho más bajas que las reales: sin umbral por defecto.
    default_min_score = "0" if _is_mock() else "0.5"
    return (
        int(os.getenv("VITAE_RETRIEVAL_TOP_K") or "5"),
        float(os.getenv("VITAE_RETRIEVAL_MIN_SCORE") or default_min_score),
        float(os.getenv("VITAE_RETRIEVAL_TIMEOUT_S") or "8"),
    )


def _get_store() -> VectorStore:
    """La base vectorial, creada en la primera consulta. Con mock, la carga en memoria."""
    global _store
    with _lock:
        if _store is None:
            store = get_store()
            if _is_mock():
                # La base en memoria arranca vacía: se carga con la misma fragmentación que la ingesta.
                from ingest.chunker import chunk_dir

                store.upsert(chunk_dir())
            _store = store
        return _store


def search(text: str) -> list[Match]:
    top_k, min_score, _ = _settings()
    return [m for m in _get_store().query(text, top_k) if m.score >= min_score]


def format_fragments(matches: list[Match]) -> str:
    if not matches:
        return f"{HEADER}\n\n{NO_FRAGMENTS}"
    blocks = [
        f'<fragmento id="{m.id}" fuente="{m.metadata.get("source", "")}">\n{m.text}\n</fragmento>'
        for m in matches
    ]
    return HEADER + "\n\n" + "\n\n".join(blocks)


async def retrieve(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
) -> Optional[LlmResponse]:
    question = last_user_text(llm_request)
    matches: list[Match] = []
    if question.strip():
        _, _, timeout_s = _settings()
        try:
            matches = await asyncio.wait_for(asyncio.to_thread(search, question), timeout_s)
        except Exception:
            logger.warning("Falló la recuperación de fragmentos.", exc_info=True)
            return unavailable_response("RetrievalError")
    logger.info("Fragmentos recuperados: %s", [(m.id, round(m.score, 3)) for m in matches])
    llm_request.append_instructions([format_fragments(matches)])
    return None
