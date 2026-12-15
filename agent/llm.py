import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
# ADK carga LiteLLM recién en la primera llamada (~3 s): se carga al arrancar para
# que esa llamada no supere VITAE_GUARDRAIL_TIMEOUT_S.
import litellm  # noqa: F401

from google.adk.models.base_llm import BaseLlm
from google.adk.models.lite_llm import LiteLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.registry import LLMRegistry
from google.adk.telemetry import tracer
from google.genai import types

load_dotenv(Path(__file__).resolve().parent / ".env")

model = os.getenv("Model")
model_fallback = os.getenv("Model_Fallback")
model_guardrail = os.getenv("Model_Guardrail")
model_guardrail_fallback = os.getenv("Model_Guardrail_Fallback")
guardrail_timeout_s = float(os.getenv("VITAE_GUARDRAIL_TIMEOUT_S") or "4")
# Plazo por llamada al modelo principal (y al de respaldo). Gemini no acepta menos de 10 s.
# Principal + respaldo tienen que entrar en el timeout del front (45 s).
model_timeout_s = max(10.0, float(os.getenv("VITAE_MODEL_TIMEOUT_S") or "15"))

logger = logging.getLogger(__name__)


def _verdict_config(llm: BaseLlm, instruction: str) -> types.GenerateContentConfig:
    """Config del pedido de veredicto. Los modelos vía LiteLLM (p. ej. `groq/...`)
    pueden ser de razonamiento: se les pide razonar poco y se les deja margen de
    salida, porque el razonamiento consume tokens de salida antes de la palabra.
    """
    if isinstance(llm, LiteLlm):
        return types.GenerateContentConfig(
            system_instruction=instruction,
            temperature=0,
            max_output_tokens=512,
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        )
    return types.GenerateContentConfig(
        system_instruction=instruction,
        temperature=0,
        max_output_tokens=16,
    )


def _framed(text: str) -> str:
    """Delimita el texto a evaluar y cierra pidiendo la palabra. Sin el cierre,
    gpt-oss a veces solo razona ante mensajes cortos ("Hola") y no responde nada.
    """
    return f"Texto a evaluar:\n<<<\n{text}\n>>>\nVeredicto (ALLOW o BLOCK):"


def _answer_text(content: types.Content | None) -> str:
    """Texto de la respuesta, sin las partes de razonamiento (`thought`)."""
    if not content:
        return ""
    return "".join(p.text or "" for p in content.parts or [] if not p.thought)


async def _verdict(model_name: str, instruction: str, text: str) -> bool | None:
    """Veredicto de un modelo: True si deja pasar, False si bloquea, None si falló."""
    try:
        llm = LLMRegistry.new_llm(model_name)
    except Exception:
        logger.warning("Guardrail %s no se pudo crear.", model_name, exc_info=True)
        return None
    request = LlmRequest(
        model=model_name,
        contents=[types.Content(role="user", parts=[types.Part(text=_framed(text))])],
        config=_verdict_config(llm, instruction),
    )
    async def call():
        response = None
        async for response in llm.generate_content_async(
            request, stream=False
        ):
            pass
        return response

    with tracer.start_as_current_span("guardrail_verdict") as span:
        span.set_attribute("vitae.model", model_name)
        try:
            response = await asyncio.wait_for(call(), guardrail_timeout_s)
        except TimeoutError:
            logger.warning("Guardrail %s no respondió en %ss.", model_name, guardrail_timeout_s)
            span.set_attribute("vitae.verdict", "timeout")
            return None
        except Exception:
            logger.warning("Guardrail %s falló.", model_name, exc_info=True)
            span.set_attribute("vitae.verdict", "error")
            return None
        if response is None or response.error_code:
            span.set_attribute("vitae.verdict", "error")
            return None
        verdict = _answer_text(response.content).strip().upper()
        if not verdict:
            logger.warning("Guardrail %s respondió sin veredicto.", model_name)
            span.set_attribute("vitae.verdict", "empty")
            return None
        allowed = not verdict.startswith("BLOCK")
        span.set_attribute("vitae.verdict", "allow" if allowed else "block")
        return allowed


async def is_allowed(instruction: str, text: str, direction: str) -> bool:
    """Pide al modelo de guardrail un veredicto ALLOW/BLOCK sobre `text`.
    Si el modelo falla o tarda más de VITAE_GUARDRAIL_TIMEOUT_S, prueba con el de respaldo. Si no hay modelo configurado,
    no hay texto o fallan los dos, deja pasar (fail-open): un guardrail caído
    no debe tumbar al agente. `direction` ("input"/"output") solo etiqueta la traza.
    """
    if not text.strip():
        return True
    with tracer.start_as_current_span("guardrail") as span:
        span.set_attribute("vitae.guardrail.direction", direction)
        for model_name in (model_guardrail, model_guardrail_fallback):
            if not model_name:
                continue
            verdict = await _verdict(model_name, instruction, text)
            if verdict is not None:
                return verdict
        return True
