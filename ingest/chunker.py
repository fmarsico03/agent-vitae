"""Separa los markdown de la base de conocimiento en fragmentos. Sin red ni dependencias.

Un fragmento por sección `##`; en las preguntas frecuentes, uno por par pregunta-respuesta.
Cada fragmento empieza con su ruta (`Título > Sección`) para que se recupere aunque la
sección sola no diga de qué habla. El ID sale del archivo y de la sección, así que es el
mismo en cada corrida.
"""
import re
import unicodedata
from pathlib import Path

from vectorstore.base import Fragment

KNOWLEDGE_DIR = Path(__file__).resolve().parent / "knowledge"
# Archivos que se fragmentan por pregunta en vez de por sección.
QA_DOCS = {"preguntas-frecuentes"}

_TITLE = re.compile(r"^#\s+(.+)$")
_SECTION = re.compile(r"^##\s+(.+)$")
_SOURCES = re.compile(r"^\*\*Fuentes?:\*\*\s*(.+)$")
_QUESTION = re.compile(r"^\*\*(¿.+\?)\*\*\s*$")


def slugify(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")[:80]


def chunk_document(path: Path) -> list[Fragment]:
    doc = path.stem
    title, sources = doc, ""
    sections: list[tuple[str, list[str]]] = []
    current: list[str] | None = None

    for line in path.read_text(encoding="utf-8").splitlines():
        if current is None and (m := _TITLE.match(line)):
            title = m.group(1).strip()
        elif current is None and (m := _SOURCES.match(line)):
            sources = m.group(1).strip()
        elif m := _SECTION.match(line):
            current = []
            sections.append((m.group(1).strip(), current))
        elif current is not None:
            current.append(line)
        elif line.strip():
            raise ValueError(f"{path.name}: texto fuera de una sección: {line!r}")

    base = {"doc": doc, "title": title, "source": sources}
    fragments: list[Fragment] = []
    for section, lines in sections:
        if doc in QA_DOCS:
            fragments += _split_questions(doc, title, section, lines, base)
        elif body := "\n".join(lines).strip():
            fragments.append(
                Fragment(
                    id=f"{doc}#{slugify(section)}",
                    text=f"{title} > {section}\n\n{body}",
                    metadata={**base, "section": section},
                )
            )
    return fragments


def _split_questions(doc, title, section, lines, base) -> list[Fragment]:
    pairs: list[tuple[str, list[str]]] = []
    for line in lines:
        if m := _QUESTION.match(line):
            pairs.append((m.group(1), [line]))
        elif pairs:
            pairs[-1][1].append(line)
        elif line.strip():
            raise ValueError(f"{doc}: texto antes de la primera pregunta de {section!r}")
    return [
        Fragment(
            id=f"{doc}#{slugify(question)}",
            text=f"{title} > {section}\n\n" + "\n".join(body).strip(),
            metadata={**base, "section": section, "question": question},
        )
        for question, body in pairs
    ]


def chunk_dir(directory: Path = KNOWLEDGE_DIR) -> list[Fragment]:
    """Fragmentos de todos los .md de `directory`, en orden de archivo. Falla si hay IDs repetidos."""
    fragments = [f for path in sorted(directory.glob("*.md")) for f in chunk_document(path)]
    seen: set[str] = set()
    for f in fragments:
        if f.id in seen:
            raise ValueError(f"ID repetido: {f.id} (dos secciones con el mismo título)")
        seen.add(f.id)
    return fragments
