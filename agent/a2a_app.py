import os

from google.adk.a2a.utils.agent_to_a2a import to_a2a

from agent.agent import root_agent
from agent.cv import CV_ROUTE, serve_cv

app = to_a2a(
    root_agent,
    host=os.getenv("VITAE_A2A_HOST", "localhost"),
    port=int(os.getenv("PORT", "8000")),
    protocol=os.getenv("VITAE_A2A_PROTOCOL", "http"),
)
app.add_route(CV_ROUTE, serve_cv, methods=["GET"])
