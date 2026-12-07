from pathlib import Path

import pytest

from ingest.__main__ import main
from ingest.chunker import chunk_dir, chunk_document, slugify
from vectorstore import Fragment, get_store


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_slugify_saca_tildes_y_signos():
    assert slugify("¿Qué estudió?") == "que-estudio"
    assert slugify("AI Engineer Jr. — Movistar (marzo 2026)") == "ai-engineer-jr-movistar-marzo-2026"


def test_un_fragmento_por_seccion_con_su_ruta(tmp_path):
    path = _write(
        tmp_path,
        "perfil.md",
        "# Perfil\n\n**Fuente:** CV (v2).\n\n## Quién es\n\nFranco.\n\n## Idiomas\n\n- Español\n",
    )
    fragments = chunk_document(path)
    assert [f.id for f in fragments] == ["perfil#quien-es", "perfil#idiomas"]
    assert fragments[0].text == "Perfil > Quién es\n\nFranco."
    assert fragments[0].metadata == {
        "doc": "perfil",
        "title": "Perfil",
        "source": "CV (v2).",
        "section": "Quién es",
    }


def test_preguntas_frecuentes_un_fragmento_por_pregunta(tmp_path):
    path = _write(
        tmp_path,
        "preguntas-frecuentes.md",
        "# Preguntas frecuentes\n\n## Perfil\n\n**¿Quién es?**\nUn ingeniero.\n\n**¿Qué busca?**\nIA en producción.\n",
    )
    fragments = chunk_document(path)
    assert [f.id for f in fragments] == ["preguntas-frecuentes#quien-es", "preguntas-frecuentes#que-busca"]
    assert fragments[1].text == "Preguntas frecuentes > Perfil\n\n**¿Qué busca?**\nIA en producción."
    assert fragments[1].metadata["question"] == "¿Qué busca?"


def test_texto_fuera_de_seccion_falla(tmp_path):
    path = _write(tmp_path, "x.md", "# X\n\nTexto suelto.\n\n## A\n\nb\n")
    with pytest.raises(ValueError, match="fuera de una sección"):
        chunk_document(path)


def test_ids_repetidos_fallan(tmp_path):
    _write(tmp_path, "x.md", "# X\n\n## A\n\nuno\n\n## A\n\ndos\n")
    with pytest.raises(ValueError, match="ID repetido"):
        chunk_dir(tmp_path)


def test_base_real_se_fragmenta_sin_errores():
    fragments = chunk_dir()
    assert fragments
    assert all(f.text.strip() and " > " in f.text.splitlines()[0] for f in fragments)


def test_mock_recupera_el_fragmento_mas_parecido():
    store = get_store("mock")
    store.upsert(
        [
            Fragment("a", "Terraform Docker Kubernetes en GoCloud"),
            Fragment("b", "Ingeniería en Sistemas en UTN FRBA"),
        ]
    )
    [top] = store.query("¿Usó Kubernetes?", top_k=1)
    assert top.id == "a"


def test_ingesta_idempotente_y_borra_lo_que_ya_no_existe(tmp_path, monkeypatch):
    store = get_store("mock")
    monkeypatch.setattr("ingest.__main__.get_store", lambda kind, **_: store)
    _write(tmp_path, "perfil.md", "# Perfil\n\n## A\n\nuno\n\n## B\n\ndos\n")

    main(["--dir", str(tmp_path)])
    main(["--dir", str(tmp_path)])
    assert store.list_ids() == {"perfil#a", "perfil#b"}

    _write(tmp_path, "perfil.md", "# Perfil\n\n## A\n\nuno\n")
    main(["--dir", str(tmp_path)])
    assert store.list_ids() == {"perfil#a"}
