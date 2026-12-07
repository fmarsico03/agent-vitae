from pathlib import Path

from google.adk.agents import Agent

from agent.llm import model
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
    before_model_callback=[guardrail_input, retrieve],
    after_model_callback=guardrail_output,
    on_model_error_callback=[route_model, unavailable],
)
