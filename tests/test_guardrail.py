import asyncio

from google.adk.models.lite_llm import LiteLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.models.registry import LLMRegistry
from google.genai import types

from agent import llm


class FakeLlm:
    """Modelo falso que devuelve partes fijas y guarda el pedido."""

    def __init__(self, parts):
        self.parts = parts
        self.request = None

    async def generate_content_async(self, request, stream=False):
        self.request = request
        yield LlmResponse(content=types.Content(role="model", parts=self.parts))


def verdict_with(monkeypatch, parts):
    fake = FakeLlm(parts)
    monkeypatch.setattr(LLMRegistry, "new_llm", staticmethod(lambda name: fake))
    return asyncio.run(llm._verdict("fake-model", "instr", "hola")), fake


def test_block_and_allow(monkeypatch):
    assert verdict_with(monkeypatch, [types.Part(text="BLOCK")])[0] is False
    assert verdict_with(monkeypatch, [types.Part(text="allow\n")])[0] is True


def test_ignores_reasoning_parts(monkeypatch):
    parts = [types.Part(text="The user asks... ALLOW maybe", thought=True), types.Part(text="BLOCK")]
    assert verdict_with(monkeypatch, parts)[0] is False


def test_only_reasoning_is_no_verdict(monkeypatch):
    parts = [types.Part(text="thinking...", thought=True)]
    assert verdict_with(monkeypatch, parts)[0] is None


def test_unknown_model_is_no_verdict(monkeypatch):
    def boom(name):
        raise ValueError(name)

    monkeypatch.setattr(LLMRegistry, "new_llm", staticmethod(boom))
    assert asyncio.run(llm._verdict("nope", "instr", "hola")) is None


def test_litellm_config_asks_low_reasoning():
    config = llm._verdict_config(LiteLlm(model="groq/openai/gpt-oss-20b"), "instr")
    assert config.thinking_config.thinking_level == types.ThinkingLevel.LOW
    assert config.max_output_tokens >= 256


def test_groq_name_resolves_to_litellm():
    assert isinstance(LLMRegistry.new_llm("groq/openai/gpt-oss-20b"), LiteLlm)


def test_text_is_framed(monkeypatch):
    _, fake = verdict_with(monkeypatch, [types.Part(text="ALLOW")])
    sent = fake.request.contents[0].parts[0].text
    assert "<<<\nhola\n>>>" in sent
    assert sent.endswith("Veredicto (ALLOW o BLOCK):")
