from typing import Optional

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from agent.cv import cv_url


def _message() -> str:
    es = "Perdón, en este momento el agente no está disponible."
    en = "Sorry, the agent is not available right now."
    url = cv_url()
    es += f" Mientras tanto, podés ver el CV de Franco en {url}"
    en += f" In the meantime, you can see Franco's CV at {url}"
    return f"{es}\n\n{en}"


def unavailable_response(reason: str) -> LlmResponse:
    """Respuesta fija de "no disponible" con link al CV. `reason` queda en los metadatos."""
    return LlmResponse(
        content=types.Content(role="model", parts=[types.Part(text=_message())]),
        custom_metadata={"vitae_unavailable": True, "error": reason},
    )


async def unavailable(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
    error: Exception,
) -> Optional[LlmResponse]:
    """Último recurso: pide perdón y deriva al CV en vez de propagar el error."""
    return unavailable_response(type(error).__name__)
