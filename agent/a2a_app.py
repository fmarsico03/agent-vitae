import asyncio
import os

from google.adk.a2a.utils.agent_to_a2a import to_a2a
from opentelemetry import trace

from agent import telemetry
from agent.agent import root_agent
from agent.cv import CV_ROUTE, serve_cv

telemetry.setup()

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


class FlushTracesMiddleware:
    """Cloud Run congela la CPU apenas termina la respuesta: el export de spans en
    el hilo de fondo del BatchSpanProcessor se quedaría a mitad de camino. Fuerza
    el flush, todavía dentro de la request, después de mandar la respuesta al
    cliente (no bloquea lo que el visitante percibe, solo cuánto tarda la request
    en darse por terminada para Cloud Run)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        await self.app(scope, receive, send)
        # Sin ningún exporter configurado (sin credenciales ni Arize key, p. ej. en
        # tests), el provider es el proxy de la API de OTel, que no tiene force_flush.
        flush = getattr(trace.get_tracer_provider(), "force_flush", None)
        if flush:
            await asyncio.to_thread(flush, 5000)


app.add_middleware(FlushTracesMiddleware)
