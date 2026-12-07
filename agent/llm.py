import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

from google.adk.models.llm_request import LlmRequest
from google.adk.models.registry import LLMRegistry
from google.genai import types

load_dotenv(Path(__file__).resolve().parent / ".env")

model = os.getenv("Model")
model_fallback = os.getenv("Model_Fallback")
model_guardrail = os.getenv("Model_Guardrail")
model_guardrail_fallback = os.getenv("Model_Guardrail_Fallback")
guardrail_timeout_s = float(os.getenv("VITAE_GUARDRAIL_TIMEOUT_S") or "4")

logger = logging.getLogger(__name__)


async def _verdict(model_name: str, instruction: str, text: str) -> bool | None:
    """Veredicto de un modelo: True si deja pasar, False si bloquea, None si falló."""
    request = LlmRequest(
        model=model_name,
        contents=[types.Content(role="user", parts=[types.Part(text=text)])],
        config=types.GenerateContentConfig(
            system_instruction=instruction,
            temperature=0,
            max_output_tokens=16,
        ),
    )
    async def call():
        response = None
        async for response in LLMRegistry.new_llm(model_name).generate_content_async(
            request, stream=False
        ):
            pass
        return response

    try:
        response = await asyncio.wait_for(call(), guardrail_timeout_s)
    except TimeoutError:
        logger.warning("Guardrail %s no respondió en %ss.", model_name, guardrail_timeout_s)
        return None
    except Exception:
        logger.warning("Guardrail %s falló.", model_name, exc_info=True)
        return None
    if response is None or response.error_code or not response.content:
        return None

    verdict = "".join(p.text or "" for p in response.content.parts or []).strip().upper()
    return not verdict.startswith("BLOCK")


async def is_allowed(instruction: str, text: str) -> bool:
    """Pide al modelo de guardrail un veredicto ALLOW/BLOCK sobre `text`.
    Si el modelo falla o tarda más de VITAE_GUARDRAIL_TIMEOUT_S, prueba con el de respaldo. Si no hay modelo configurado,
    no hay texto o fallan los dos, deja pasar (fail-open): un guardrail caído
    no debe tumbar al agente.
    """
    if not text.strip():
        return True
    for model_name in (model_guardrail, model_guardrail_fallback):
        if not model_name:
            continue
        verdict = await _verdict(model_name, instruction, text)
        if verdict is not None:
            return verdict
    return True
