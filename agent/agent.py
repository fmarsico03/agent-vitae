from pathlib import Path

from google.adk.agents import Agent
from google.genai import types

from agent.llm import model, model_timeout_s
from agent.prehooks.guardrail_input import guardrail_input
from agent.prehooks.retrieve import retrieve
from agent.posthooks.guardrail_output import guardrail_output
from agent.posthooks.route_model import route_model
from agent.posthooks.unavailable import unavailable

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "system.md"
SYSTEM_PROMPT = PROMPT_PATH.read_text(encoding="utf-8")

root_agent = Agent(
    name="vitae",
    model=model,
    description=(
        "Responde preguntas sobre el perfil, la experiencia y la formación "
        "de Franco Marsico, a partir de una base de conocimiento curada."
    ),
    instruction=SYSTEM_PROMPT,
    # Sin plazo, una llamada colgada al modelo deja al visitante esperando hasta que el front
    # corta. Con plazo, Gemini responde 504 y route_model pasa al modelo de respaldo.
    generate_content_config=types.GenerateContentConfig(
        http_options=types.HttpOptions(timeout=int(model_timeout_s * 1000)),
    ),
    before_model_callback=[guardrail_input, retrieve],
    after_model_callback=guardrail_output,
    on_model_error_callback=[route_model, unavailable],
)
