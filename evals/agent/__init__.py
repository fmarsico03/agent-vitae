"""Eval del agente con ADK Eval.

El evaluador de ADK importa `agentplatform` y `vertexai` (del paquete google-cloud-aiplatform)
aunque solo los usan las métricas de Vertex AI, que esta eval no usa: necesitan un proyecto de
GCP con facturación. Instalar google-adk[eval] no es opción: exige google-cloud-aiplatform<3,
que exige google-genai<3, y el agente usa google-genai 3. En su lugar se registran módulos
vacíos que fallan con un mensaje claro si algo intenta usarlos.
"""
import sys
import types


def _missing(name: str) -> types.ModuleType:
    module = types.ModuleType(name)

    def __getattr__(attr: str):
        if attr.startswith("__"):
            raise AttributeError(attr)
        raise RuntimeError(
            f"{name}.{attr}: las métricas de Vertex AI no están soportadas en esta eval "
            "(no se instala google-cloud-aiplatform)."
        )

    module.__getattr__ = __getattr__
    return module


for _name in ("agentplatform", "vertexai"):
    try:
        __import__(_name)
    except ImportError:
        sys.modules[_name] = _missing(_name)
