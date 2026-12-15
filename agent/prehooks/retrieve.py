import asyncio
import logging
import os
import threading
from typing import Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.telemetry import tracer

from agent.posthooks.unavailable import unavailable_response
from agent.prehooks.guardrail_input import last_user_text
from vectorstore import Match, VectorStore, get_store

logger = logging.getLogger(__name__)

HEADER = "## Fragmentos de la base de conocimiento"
PREVIOUS_REPLY_CHARS = 1500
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


def search_with_context(question: str, previous_reply: str) -> list[Match]:
    """Busca con la pregunta sola y, si hay respuesta anterior, también con las dos juntas.

    La pregunta sola sirve para temas nuevos; junto a la respuesta anterior, para repreguntas
    como "si" o "¿y en qué año?". Los dos rankings se intercalan (1.º de la pregunta, 1.º con
    contexto, 2.º de la pregunta…) en vez de ordenarse por puntaje: la respuesta anterior se
    parece mucho a los fragmentos de los que salió y, por puntaje, taparía un tema nuevo.
    """
    rankings = [search(question)]
    if previous_reply.strip():
        rankings.append(search(f"{previous_reply[-PREVIOUS_REPLY_CHARS:]}\n\n{question}"))
    merged: list[Match] = []
    seen: set[str] = set()
    for rank in range(max(len(r) for r in rankings)):
        for ranking in rankings:
            if rank < len(ranking) and ranking[rank].id not in seen:
                seen.add(ranking[rank].id)
                merged.append(ranking[rank])
    top_k, _, _ = _settings()
    return merged[:top_k]


def previous_model_text(llm_request: LlmRequest) -> str:
    """Texto de la última respuesta del agente antes del último mensaje del usuario."""
    contents = llm_request.contents or []
    seen_user = False
    for content in reversed(contents):
        text = "".join(p.text or "" for p in content.parts or [] if not p.thought)
        if not text.strip():
            continue
        if content.role == "user" and not seen_user:
            seen_user = True
        elif content.role == "model" and seen_user:
            return text
    return ""


def format_fragments(matches: list[Match]) -> str:
    if not matches:
        return f"{HEADER}\n\n{NO_FRAGMENTS}"
    blocks = [
        f'<fragmento id="{m.id}">\n{m.text}\n</fragmento>'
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
            with tracer.start_as_current_span("retrieve"):
                matches = await asyncio.wait_for(
                    asyncio.to_thread(search_with_context, question, previous_model_text(llm_request)),
                    timeout_s,
                )
        except Exception:
            logger.warning("Falló la recuperación de fragmentos.", exc_info=True)
            return unavailable_response("RetrievalError")
    logger.info("Fragmentos recuperados: %s", [(m.id, round(m.score, 3)) for m in matches])
    llm_request.append_instructions([format_fragments(matches), final_reminder(question)])
    return None


def final_reminder(question: str) -> str:
    """Recordatorio al final de la instrucción, donde los modelos chicos lo respetan: sin esto
    responden en español aunque el visitante escriba en otro idioma (los fragmentos están en
    español) y nombran los fragmentos como fuente."""
    return (
        f"## Antes de responder\n\nEl último mensaje del visitante es: «{question.strip()[:300]}». "
        "Respondé en el idioma de ese mensaje. No menciones los fragmentos, la base de conocimiento "
        "ni el CV como fuente: contá los datos como hechos sobre Franco."
    )
