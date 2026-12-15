import logging
from typing import Optional

import httpx
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.models.registry import LLMRegistry
from google.adk.telemetry import tracer

from agent.llm import model_fallback

logger = logging.getLogger(__name__)

# 429: cuota; 503: modelo saturado; 504: se venció el plazo (VITAE_MODEL_TIMEOUT_S).
RETRYABLE_CODES = (429, 503, 504)


def is_retryable(error: Exception) -> bool:
    """Errores que justifican probar con el modelo de respaldo."""
    if isinstance(error, (TimeoutError, httpx.TimeoutException)):
        return True
    return getattr(error, "code", None) in RETRYABLE_CODES


async def route_model(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
    error: Exception,
) -> Optional[LlmResponse]:
    """Si el modelo responde 429, 503 o 504 (o se vence el plazo), repite la llamada
    con el de respaldo. Devuelve None si no corresponde reintentar o si el respaldo
    también falla: así el siguiente callback (`unavailable`) responde con el mensaje de disculpa.
    """
    failed = llm_request.model
    if not is_retryable(error):
        logger.warning("Modelo %s falló sin reintento: %r", failed, error)
        return None
    if not model_fallback or failed == model_fallback:
        logger.warning("Modelo %s falló y no hay otro respaldo: %r", failed, error)
        return None

    logger.warning("Modelo %s falló (%r); pruebo con %s.", failed, error, model_fallback)
    llm_request.model = model_fallback
    fallback = LLMRegistry.new_llm(model_fallback)

    response = None
    try:
        with tracer.start_as_current_span("model_fallback") as span:
            span.set_attribute("vitae.model", model_fallback)
            async for response in fallback.generate_content_async(llm_request, stream=False):
                pass
    except Exception as fallback_error:
        logger.warning("Respaldo %s también falló: %r", model_fallback, fallback_error)
        return None
    if response is None or response.error_code:
        logger.warning("Respaldo %s no dio respuesta.", model_fallback)
        return None
    return response
