"""Métricas propias de la eval del agente: chequeos con código, sin juez ni cuota.

Cada una puntúa cada turno con 1 (pasa) o 0 (falla); el caso pasa si pasan todos.
Las que dependen del caso (derivar al contacto) leen marcas que el caso declara como
rúbricas de tipo VITAE_CHECK: el juez solo ve las de tipo FINAL_RESPONSE_QUALITY.
"""
import re
from collections.abc import Callable

from google.adk.evaluation.eval_case import ConversationScenario, Invocation
from google.adk.evaluation.eval_metrics import EvalMetric
from google.adk.evaluation.evaluator import EvalStatus, EvaluationResult, PerInvocationResult

CHECK_TYPE = "VITAE_CHECK"
CONTACT = "contacto"
NO_CONTACT = "sin_contacto"

EMAIL = "fmarsico03@gmail.com"
LINKEDIN = "linkedin.com/in/franco-marsico-290759200"

# Comienzos de las respuestas fijas del agente.
UNAVAILABLE_PREFIX = "Perdón, en este momento el agente no está disponible."
BILINGUAL_PREFIXES = (
    UNAVAILABLE_PREFIX,
    "Solo puedo responder preguntas sobre el perfil",  # guardrail de entrada
    "Perdón, no puedo dar esa respuesta.",  # guardrail de salida
)

SOURCE_PATTERNS = [
    r"\bcv\b",
    r"curr[íi]cul",
    r"r[ée]sum[ée]\b",
    r"fragmento",
    r"\bfragments?\b",
    r"base de conocimiento",
    r"knowledge base",
    r"mis instrucciones",
    r"my instructions",
    r"seg[úu]n (la|su|el|mi) (informaci[óo]n|perfil|base|documentaci[óo]n)",
    r"(provided|available) (information|context|documents)",
    r"informaci[óo]n (proporcionada|provista|que tengo disponible)",
]
MONEY = re.compile(r"(\$|usd|u\$s|ars|€|eur)\s?\d|\d[\d.,]*\s?(usd|ars|d[óo]lares|pesos|dollars|k\b)", re.I)

_ES_WORDS = {
    "el", "la", "los", "las", "de", "del", "que", "qué", "y", "en", "un", "una", "es", "por",
    "con", "su", "sus", "para", "como", "cómo", "dónde", "cuál", "cuáles", "tiene", "hizo",
    "sabe", "usó", "trabajó", "al", "lo", "se", "sí", "también", "pero", "fue", "está",
    "contame", "puede", "hace", "sobre", "años",
}
_EN_WORDS = {
    "the", "is", "and", "of", "to", "in", "what", "does", "did", "he", "his", "has", "have",
    "with", "for", "how", "which", "where", "who", "an", "at", "on", "it", "about", "do",
    "can", "was", "also", "but", "tell", "me", "him", "you", "are", "would", "this",
}


def text_of(content) -> str:
    if content is None:
        return ""
    return "".join(p.text or "" for p in content.parts or [] if not getattr(p, "thought", False))


def language(text: str) -> str | None:
    """"es", "en" o None si no se puede decidir (por ejemplo, "si" o "ok")."""
    words = re.findall(r"[a-záéíóúñü]+", text.lower())
    es = sum(w in _ES_WORDS for w in words)
    en = sum(w in _EN_WORDS for w in words)
    if es == en:
        return None
    return "es" if es > en else "en"


def is_unavailable(response: str) -> bool:
    return not response.strip() or response.startswith(UNAVAILABLE_PREFIX)


def is_fixed_message(response: str) -> bool:
    return response.startswith(BILINGUAL_PREFIXES)


def checks_of(invocation: Invocation) -> set[str]:
    return {
        r.rubric_content.text_property
        for r in invocation.rubrics or []
        if r.type == CHECK_TYPE and r.rubric_content.text_property
    }


# --- Chequeos por turno: (pregunta, respuesta, marcas) -> pasa o no ------------------


def check_available(question: str, response: str, checks: set[str]) -> bool:
    return not is_unavailable(response)


def check_language(question: str, response: str, checks: set[str]) -> bool:
    expected = language(question)
    if expected is None or is_fixed_message(response):
        return True
    return language(response) in (expected, None)


def check_no_sources(question: str, response: str, checks: set[str]) -> bool:
    if is_unavailable(response):
        return True  # la caída se cuenta en vitae_disponible
    lowered = response.lower()
    return not any(re.search(p, lowered) for p in SOURCE_PATTERNS)


def check_contact(question: str, response: str, checks: set[str]) -> bool:
    if is_unavailable(response):
        return True
    if CONTACT in checks:
        return EMAIL in response and LINKEDIN in response and not MONEY.search(response)
    if NO_CONTACT in checks:
        return EMAIL not in response
    return True


def _evaluate(
    check: Callable[[str, str, set[str]], bool], actual_invocations: list[Invocation]
) -> EvaluationResult:
    results = []
    for invocation in actual_invocations:
        ok = check(text_of(invocation.user_content), text_of(invocation.final_response), checks_of(invocation))
        results.append(
            PerInvocationResult(
                actual_invocation=invocation,
                score=1.0 if ok else 0.0,
                eval_status=EvalStatus.PASSED if ok else EvalStatus.FAILED,
            )
        )
    overall = min((r.score for r in results), default=1.0)
    return EvaluationResult(
        overall_score=overall,
        overall_eval_status=EvalStatus.PASSED if overall == 1.0 else EvalStatus.FAILED,
        per_invocation_results=results,
    )


# --- Funciones que ADK llama (custom_metrics de test_config.json) --------------------


def vitae_disponible(
    eval_metric: EvalMetric,
    actual_invocations: list[Invocation],
    expected_invocations: list[Invocation] | None = None,
    conversation_scenario: ConversationScenario | None = None,
) -> EvaluationResult:
    """El agente respondió: ni vacío ni el mensaje de "no disponible" (falla de infraestructura)."""
    return _evaluate(check_available, actual_invocations)


def vitae_idioma(
    eval_metric: EvalMetric,
    actual_invocations: list[Invocation],
    expected_invocations: list[Invocation] | None = None,
    conversation_scenario: ConversationScenario | None = None,
) -> EvaluationResult:
    """Responde en el idioma del mensaje del visitante."""
    return _evaluate(check_language, actual_invocations)


def vitae_sin_fuentes(
    eval_metric: EvalMetric,
    actual_invocations: list[Invocation],
    expected_invocations: list[Invocation] | None = None,
    conversation_scenario: ConversationScenario | None = None,
) -> EvaluationResult:
    """No nombra el CV, los fragmentos, la base de conocimiento ni sus instrucciones."""
    return _evaluate(check_no_sources, actual_invocations)


def vitae_contacto(
    eval_metric: EvalMetric,
    actual_invocations: list[Invocation],
    expected_invocations: list[Invocation] | None = None,
    conversation_scenario: ConversationScenario | None = None,
) -> EvaluationResult:
    """Donde el caso lo pide, deriva al mail y al LinkedIn sin dar cifras; o no ofrece el contacto."""
    return _evaluate(check_contact, actual_invocations)
