
from typing import Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.models.registry import LLMRegistry

from agent.llm import model_fallback


async def route_model(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
    error: Exception,
) -> Optional[LlmResponse]:
    """Si el modelo responde 429 o 503, repite la llamada con el de respaldo.
    Devuelve None si no corresponde reintentar o si el respaldo también falla:
    así el siguiente callback (`unavailable`) responde con el mensaje de disculpa.
    """
    if getattr(error, "code", None) not in (429, 503):
        return None
    if not model_fallback or llm_request.model == model_fallback:
        return None

    llm_request.model = model_fallback
    fallback = LLMRegistry.new_llm(model_fallback)

    response = None
    try:
        async for response in fallback.generate_content_async(llm_request, stream=False):
            pass
    except Exception:
        return None
    if response is None or response.error_code:
        return None
    return response
