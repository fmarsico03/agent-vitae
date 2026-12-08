import os

from google.adk.a2a.utils.agent_to_a2a import to_a2a

from agent.agent import root_agent
from agent.cv import CV_ROUTE, serve_cv

protocol = os.getenv("VITAE_A2A_PROTOCOL", "http")
# La agent card anuncia el puerto público. Con https (Cloud Run) es el 443, no el PORT
# interno del contenedor (8080): to_a2a siempre escribe el puerto en la URL.
public_port = 443 if protocol == "https" else int(os.getenv("PORT", "8000"))

app = to_a2a(
    root_agent,
    host=os.getenv("VITAE_A2A_HOST", "localhost"),
    port=public_port,
    protocol=protocol,
)
app.add_route(CV_ROUTE, serve_cv, methods=["GET"])
