import asyncio

import pytest
from google.adk.models.llm_request import LlmRequest
from google.genai import types

from agent.prehooks import retrieve as retrieve_module
from agent.prehooks.retrieve import HEADER, NO_FRAGMENTS, format_fragments, previous_model_text, retrieve
from vectorstore import Fragment, Match, get_store


def _request(text: str) -> LlmRequest:
    return LlmRequest(
        contents=[types.Content(role="user", parts=[types.Part(text=text)])],
        config=types.GenerateContentConfig(system_instruction="Prompt base."),
    )


@pytest.fixture
def mock_store(monkeypatch):
    monkeypatch.setenv("VITAE_VECTORSTORE", "mock")
    monkeypatch.delenv("VITAE_RETRIEVAL_MIN_SCORE", raising=False)
    store = get_store("mock")
    store.upsert(
        [
            Fragment("habilidades#infraestructura", "Terraform Docker Kubernetes en GoCloud", {"source": "CV"}),
            Fragment("formacion#universidad", "Ingeniería en Sistemas en UTN FRBA", {"source": "CV"}),
        ]
    )
    monkeypatch.setattr(retrieve_module, "_store", store)
    return store


def test_format_fragments_sin_resultados():
    assert format_fragments([]) == f"{HEADER}\n\n{NO_FRAGMENTS}"


def test_format_fragments_incluye_id_y_texto_sin_la_fuente():
    # La fuente no va al modelo: si la ve, responde "según su CV".
    text = format_fragments([Match("perfil#idiomas", 0.8, "Español nativo", {"source": "CV (v2)."})])
    assert '<fragmento id="perfil#idiomas">\nEspañol nativo\n</fragmento>' in text
    assert "CV" not in text


def test_agrega_los_fragmentos_a_la_instruccion(mock_store):
    request = _request("¿Usó Kubernetes?")
    assert asyncio.run(retrieve(None, request)) is None
    instruction = request.config.system_instruction
    assert instruction.startswith("Prompt base.")
    assert HEADER in instruction
    assert instruction.index("habilidades#infraestructura") < instruction.index("formacion#universidad")


def test_umbral_deja_afuera_lo_poco_parecido(mock_store, monkeypatch):
    monkeypatch.setenv("VITAE_RETRIEVAL_MIN_SCORE", "0.99")
    request = _request("¿Usó Kubernetes?")
    asyncio.run(retrieve(None, request))
    assert NO_FRAGMENTS in request.config.system_instruction


def test_si_falla_la_base_responde_no_disponible(monkeypatch):
    class Broken:
        def query(self, text, top_k):
            raise ConnectionError("Pinecone caído")

    monkeypatch.setattr(retrieve_module, "_store", Broken())
    request = _request("¿Usó Kubernetes?")
    response = asyncio.run(retrieve(None, request))
    assert response is not None
    assert response.custom_metadata["vitae_unavailable"] is True
    assert response.custom_metadata["error"] == "RetrievalError"
    assert HEADER not in (request.config.system_instruction or "")


def _conversation(*turns: tuple[str, str]) -> LlmRequest:
    return LlmRequest(
        contents=[types.Content(role=role, parts=[types.Part(text=text)]) for role, text in turns],
        config=types.GenerateContentConfig(system_instruction="Prompt base."),
    )


def test_previous_model_text_toma_la_respuesta_anterior_al_ultimo_mensaje():
    request = _conversation(
        ("user", "Hola"),
        ("model", "Primera respuesta"),
        ("user", "Otra pregunta"),
        ("model", "Respuesta anterior"),
        ("user", "si"),
    )
    assert previous_model_text(request) == "Respuesta anterior"
    assert previous_model_text(_conversation(("user", "Hola"))) == ""


def test_repregunta_recupera_lo_que_ofrecio_el_agente(mock_store, monkeypatch):
    monkeypatch.setenv("VITAE_RETRIEVAL_TOP_K", "2")
    mock_store.upsert([Fragment("habilidades#bases-de-datos", "Bases de datos: MySQL, PostgreSQL y MongoDB")])

    sin_contexto = _conversation(("user", "si"))
    asyncio.run(retrieve(None, sin_contexto))
    assert "habilidades#bases-de-datos" not in sin_contexto.config.system_instruction

    con_contexto = _conversation(
        ("user", "¿Cuál es su stack?"),
        ("model", "Python y FastAPI. ¿Querés saber sobre sus bases de datos?"),
        ("user", "si"),
    )
    asyncio.run(retrieve(None, con_contexto))
    assert "habilidades#bases-de-datos" in con_contexto.config.system_instruction


def test_pregunta_nueva_no_se_contamina_con_la_respuesta_anterior(mock_store):
    request = _conversation(
        ("user", "¿Dónde estudió?"),
        ("model", "Ingeniería en Sistemas en UTN FRBA."),
        ("user", "¿Usó Kubernetes?"),
    )
    asyncio.run(retrieve(None, request))
    instruction = request.config.system_instruction
    fragments = instruction[instruction.index(HEADER):]
    assert fragments.index("habilidades#infraestructura") < fragments.index("formacion#universidad")


def test_recordatorio_de_idioma_va_despues_de_los_fragmentos(mock_store):
    request = _request("Is he open to remote work?")
    asyncio.run(retrieve(None, request))
    instruction = request.config.system_instruction
    assert instruction.index(HEADER) < instruction.index("«Is he open to remote work?»")
