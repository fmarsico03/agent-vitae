import asyncio

import httpx
import pytest
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.models.registry import LLMRegistry
from google.genai import errors, types

from agent.posthooks import route_model as rm


class FakeLlm:
    def __init__(self, error=None):
        self.error = error
        self.calls = 0

    async def generate_content_async(self, request, stream=False):
        self.calls += 1
        if self.error:
            raise self.error
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text="respaldo")]))


def api_error(code):
    return errors.ServerError(code, {"error": {"code": code, "message": "x", "status": "X"}})


def run(monkeypatch, error, fallback=None):
    fake = fallback or FakeLlm()
    monkeypatch.setattr(rm, "model_fallback", "fallback-model")
    monkeypatch.setattr(LLMRegistry, "new_llm", staticmethod(lambda name: fake))
    request = LlmRequest(model="main-model", contents=[])
    return asyncio.run(rm.route_model(None, request, error)), fake, request


@pytest.mark.parametrize("error", [api_error(503), api_error(504), errors.ClientError(429, {"error": {"code": 429}}),
                                   httpx.ReadTimeout("t"), TimeoutError()])
def test_retryable_errors_go_to_fallback(monkeypatch, error):
    response, fake, request = run(monkeypatch, error)
    assert response.content.parts[0].text == "respaldo"
    assert request.model == "fallback-model"
    assert fake.calls == 1


@pytest.mark.parametrize("error", [api_error(500), errors.ClientError(400, {"error": {"code": 400}}), ValueError()])
def test_other_errors_do_not_retry(monkeypatch, error):
    response, fake, _ = run(monkeypatch, error)
    assert response is None
    assert fake.calls == 0


def test_fallback_failure_returns_none(monkeypatch):
    response, _, _ = run(monkeypatch, api_error(504), fallback=FakeLlm(error=api_error(503)))
    assert response is None


def test_agent_has_model_deadline():
    from agent.agent import root_agent
    from agent.llm import model_timeout_s

    assert root_agent.generate_content_config.http_options.timeout == int(model_timeout_s * 1000)
    assert model_timeout_s >= 10
