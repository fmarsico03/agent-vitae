"""Expone el agente por A2A.

Local:      uvicorn agent.a2a_app:app --port 8000
Cloud Run:  uvicorn agent.a2a_app:app --host 0.0.0.0 --port $PORT

La agent card queda en /.well-known/agent-card.json y el CV en /cv.pdf. La URL que anuncia sale de
VITAE_A2A_HOST, VITAE_A2A_PROTOCOL y PORT (en Cloud Run, el host público y https).
"""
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
# CV en PDF: destino del mensaje de "no disponible" (agent/posthooks/unavailable.py).
app.add_route(CV_ROUTE, serve_cv, methods=["GET"])
