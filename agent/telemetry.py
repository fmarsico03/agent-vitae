"""Trazas OTel: Cloud Trace siempre (vía ADC, igual que Vertex AI) y Arize si
hay API key. Sin sidecar: ADK ya arma los spans del flow central (`call_llm`,
tool calls); acá solo se conectan los exporters sobre el mismo TracerProvider.
"""
import logging
import os

from google.adk.telemetry.google_cloud import get_gcp_exporters, get_gcp_resource
from google.adk.telemetry.setup import OTelHooks, maybe_set_otel_providers

logger = logging.getLogger(__name__)


def _arize_hooks() -> OTelHooks:
    api_key = os.getenv("ARIZE_API_KEY")
    space_id = os.getenv("ARIZE_SPACE_ID")
    if not api_key or not space_id:
        return OTelHooks()
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    exporter = OTLPSpanExporter(
        endpoint="https://otlp.arize.com/v1/traces",
        # x-project-name identifica el proyecto en Arize; sin esto rechaza el
        # export con 400 ("trace export requires project routing"). model_id
        # (probado antes) no es un header sino un atributo de resource: no sirve acá.
        headers={"space_id": space_id, "api_key": api_key, "x-project-name": "vitae"},
    )
    return OTelHooks(span_processors=[BatchSpanProcessor(exporter)])


def setup() -> None:
    """Arma el TracerProvider una sola vez, al arrancar el proceso."""
    resource = get_gcp_resource(project_id=os.getenv("GOOGLE_CLOUD_PROJECT"))
    try:
        gcp_hooks = get_gcp_exporters(enable_cloud_tracing=True)
    except Exception:
        # Sin ADC (tests, CI, un local sin `gcloud auth login`) no hay con qué
        # autenticar a Cloud Trace: sigue sin esa traza en vez de tumbar el agente.
        logger.warning("No se pudo armar el exporter de Cloud Trace.", exc_info=True)
        gcp_hooks = OTelHooks()
    maybe_set_otel_providers(
        otel_hooks_to_setup=[gcp_hooks, _arize_hooks()], otel_resource=resource
    )
