"""Eval de la recuperación: corre cada caso contra la base vectorial con la misma búsqueda
que usa el agente y mide si llegan los fragmentos esperados."""
import logging
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import yaml

from agent.prehooks.retrieve import search_with_context
from ingest.chunker import chunk_dir

logger = logging.getLogger(__name__)

CASES_FILE = Path(__file__).resolve().parent / "cases.yaml"
RATE_LIMIT_RETRIES = 5
RATE_LIMIT_WAIT_S = 30.0


@dataclass(frozen=True)
class Case:
    id: str
    type: str
    question: str
    expected: tuple[str, ...]
    previous_reply: str = ""


@dataclass(frozen=True)
class Result:
    case: Case
    retrieved: tuple[str, ...]

    @property
    def rank(self) -> int | None:
        """Posición (desde 1) del primer fragmento esperado, o None si no llegó ninguno."""
        for position, id_ in enumerate(self.retrieved, start=1):
            if id_ in self.case.expected:
                return position
        return None


@dataclass(frozen=True)
class Scores:
    hit_rate: float
    mrr: float
    total: int


def load_cases(path: Path = CASES_FILE) -> list[Case]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    cases = [
        Case(
            id=item["id"],
            type=item["type"],
            question=item["question"],
            expected=tuple(item["expected"]),
            previous_reply=item.get("previous_reply", ""),
        )
        for item in raw
    ]
    duplicated = sorted({c.id for c in cases if [x.id for x in cases].count(c.id) > 1})
    if duplicated:
        raise ValueError(f"Casos con ID repetido: {duplicated}")
    return cases


def check_expected_ids(cases: list[Case], known_ids: set[str]) -> None:
    """Falla si un caso espera un fragmento que la ingesta ya no genera (sección renombrada)."""
    unknown = sorted({(c.id, e) for c in cases for e in c.expected if e not in known_ids})
    if unknown:
        lines = "\n".join(f"  {case}: {id_}" for case, id_ in unknown)
        raise ValueError(f"ID inexistente en la base de conocimiento:\n{lines}")


def _is_rate_limit(error: Exception) -> bool:
    return getattr(error, "code", None) == 429 or "RESOURCE_EXHAUSTED" in str(error)


def run_case(case: Case) -> Result:
    for attempt in range(RATE_LIMIT_RETRIES + 1):
        try:
            matches = search_with_context(case.question, case.previous_reply)
            return Result(case, tuple(m.id for m in matches))
        except Exception as error:
            if not _is_rate_limit(error) or attempt == RATE_LIMIT_RETRIES:
                raise
            logger.warning("Cuota por minuto agotada; espero %.0f s (%s).", RATE_LIMIT_WAIT_S, case.id)
            time.sleep(RATE_LIMIT_WAIT_S)
    raise AssertionError("inalcanzable")


def run(cases: list[Case]) -> list[Result]:
    check_expected_ids(cases, {f.id for f in chunk_dir()})
    return [run_case(c) for c in cases]


def score(results: list[Result]) -> Scores:
    if not results:
        return Scores(0.0, 0.0, 0)
    ranks = [r.rank for r in results]
    return Scores(
        hit_rate=sum(r is not None for r in ranks) / len(ranks),
        mrr=sum(1 / r for r in ranks if r is not None) / len(ranks),
        total=len(ranks),
    )


def scores_by_type(results: list[Result]) -> dict[str, Scores]:
    groups: dict[str, list[Result]] = defaultdict(list)
    for r in results:
        groups[r.case.type].append(r)
    return {type_: score(group) for type_, group in sorted(groups.items())}


def report(results: list[Result], min_hit_rate: float, min_mrr: float) -> str:
    """Resumen en markdown: totales, por tipo y los casos que fallaron."""
    total = score(results)
    ok = passed(results, min_hit_rate, min_mrr)
    lines = [
        "## Eval de recuperación",
        "",
        f"**{'Aprobada' if ok else 'Reprobada'}**: acierto {total.hit_rate:.0%} "
        f"(mínimo {min_hit_rate:.0%}), MRR {total.mrr:.2f} (mínimo {min_mrr:.2f}), {total.total} casos.",
        "",
        "| Tipo | Casos | Acierto | MRR |",
        "|---|---|---|---|",
    ]
    for type_, s in scores_by_type(results).items():
        lines.append(f"| {type_} | {s.total} | {s.hit_rate:.0%} | {s.mrr:.2f} |")
    misses = [r for r in results if r.rank is None]
    late = [r for r in results if r.rank is not None and r.rank > 1]
    if misses:
        lines += ["", "### Sin ningún fragmento esperado", "", "| Caso | Pregunta | Recuperados |", "|---|---|---|"]
        lines += [f"| {r.case.id} | {r.case.question} | {', '.join(r.retrieved) or '(ninguno)'} |" for r in misses]
    if late:
        lines += ["", "### Esperado, pero no primero", "", "| Caso | Posición | Primero |", "|---|---|---|"]
        lines += [f"| {r.case.id} | {r.rank} | {r.retrieved[0]} |" for r in late]
    return "\n".join(lines) + "\n"


def passed(results: list[Result], min_hit_rate: float, min_mrr: float) -> bool:
    total = score(results)
    return total.hit_rate >= min_hit_rate and total.mrr >= min_mrr
