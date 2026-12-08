"""Eval del agente con ADK Eval: corre los casos de cases.yaml contra el agente real,
los evalúa con las métricas de test_config.json y combina las corridas de cada caso.

Usa LocalEvalService directamente (como hace AgentEvaluator por dentro) para poder pasar
el multi_run_config y leer los resultados por caso.
"""
import json
import logging
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from google.adk.evaluation.base_eval_service import (
    EvaluateConfig,
    EvaluateRequest,
    InferenceConfig,
    InferenceRequest,
)
from google.adk.evaluation._eval_case_result_multi_run_aggregator import summarize_eval_case_results
from google.adk.evaluation.app_details import AgentDetails, AppDetails
from google.adk.evaluation.eval_case import EvalCase, Invocation, SessionInput
from google.adk.evaluation.eval_config import EvalConfig, get_eval_metrics_from_config
from google.adk.evaluation.eval_result import EvalCaseResult, MultiRunCaseSummary
from google.adk.evaluation.eval_rubrics import Rubric, RubricContent
from google.adk.evaluation.eval_set import EvalSet
from google.adk.evaluation.evaluator import EvalStatus
from google.adk.evaluation.in_memory_eval_sets_manager import InMemoryEvalSetsManager
from google.adk.evaluation.local_eval_service import LocalEvalService
from google.adk.evaluation.metric_evaluator_registry import (
    DEFAULT_METRIC_EVALUATOR_REGISTRY,
    register_custom_metrics_from_config,
)
from google.adk.utils.context_utils import Aclosing
from google.genai import types

from evals.agent.metrics import CHECK_TYPE, CONTACT, NO_CONTACT, text_of

HERE = Path(__file__).resolve().parent
CASES_FILE = HERE / "cases.yaml"
CONFIG_FILE = HERE / "test_config.json"
APP_NAME = "vitae"
EVAL_SET_ID = "vitae"
JUDGE_RUBRIC_TYPE = "FINAL_RESPONSE_QUALITY"
AVAILABLE_METRIC = "vitae_disponible"
JUDGE_METRIC = "rubric_based_final_response_quality_v1"


@dataclass(frozen=True)
class Turn:
    user: str
    rubrics: tuple[str, ...] = ()
    checks: tuple[str, ...] = ()


@dataclass(frozen=True)
class Case:
    id: str
    type: str
    turns: tuple[Turn, ...]


def load_cases(path: Path = CASES_FILE) -> list[Case]:
    cases = []
    for item in yaml.safe_load(path.read_text(encoding="utf-8")):
        turns = tuple(
            Turn(t["user"], tuple(t.get("rubrics", ())), tuple(t.get("checks", ())))
            for t in item["turns"]
        )
        for turn in turns:
            unknown = set(turn.checks) - {CONTACT, NO_CONTACT}
            if unknown:
                raise ValueError(f"{item['id']}: checks desconocidos {sorted(unknown)}")
        cases.append(Case(item["id"], item["type"], turns))
    ids = [c.id for c in cases]
    duplicated = sorted({i for i in ids if ids.count(i) > 1})
    if duplicated:
        raise ValueError(f"Casos con ID repetido: {duplicated}")
    return cases


def load_config(path: Path = CONFIG_FILE) -> EvalConfig:
    return EvalConfig.model_validate_json(path.read_text(encoding="utf-8"))


def _rubric(case_id: str, turn: int, index: int, text: str, type_: str) -> Rubric:
    return Rubric(
        rubric_id=f"{case_id}-{turn}-{type_.lower()}-{index}",
        rubric_content=RubricContent(text_property=text),
        type=type_,
    )


def to_eval_set(cases: list[Case]) -> EvalSet:
    eval_cases = []
    for case in cases:
        conversation = []
        for n, turn in enumerate(case.turns, start=1):
            rubrics = [_rubric(case.id, n, i, r, JUDGE_RUBRIC_TYPE) for i, r in enumerate(turn.rubrics, start=1)]
            rubrics += [_rubric(case.id, n, i, c, CHECK_TYPE) for i, c in enumerate(turn.checks, start=1)]
            conversation.append(
                Invocation(
                    invocation_id=f"{case.id}-{n}",
                    user_content=types.Content(role="user", parts=[types.Part(text=turn.user)]),
                    rubrics=rubrics or None,
                )
            )
        eval_cases.append(
            EvalCase(
                eval_id=case.id,
                conversation=conversation,
                session_input=SessionInput(app_name=APP_NAME, user_id="eval"),
            )
        )
    return EvalSet(eval_set_id=EVAL_SET_ID, name="Vitae", eval_cases=eval_cases)


_started = time.monotonic()


def _progress(message: str) -> None:
    """Una línea por paso, para ver en el log del CI dónde se traba una corrida."""
    print(f"[{time.monotonic() - _started:6.0f}s] {message}", flush=True)


class GuardrailFailures(logging.Handler):
    """Cuenta las fallas y timeouts del guardrail (agent.llm), que dejan pasar sin evaluar."""

    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.count = 0

    def emit(self, record: logging.LogRecord) -> None:
        if record.name == "agent.llm":
            self.count += 1


def _ensure_app_details(invocations: list[Invocation], root_agent) -> None:
    """Completa las instrucciones del agente en los turnos que no las tienen.

    ADK las captura con un plugin cuando el agente llama al modelo. Si un callback del
    agente responde sin llamarlo (guardrail de entrada, "no disponible"), el turno queda
    sin instrucciones y el juez por rúbricas falla con "`vitae` not found in the agentic
    system". Para el juez alcanza con el prompt del agente.
    """
    for invocation in invocations:
        details = invocation.app_details
        if details is None or root_agent.name not in details.agent_details:
            invocation.app_details = AppDetails(
                agent_details={
                    root_agent.name: AgentDetails(name=root_agent.name, instructions=str(root_agent.instruction))
                }
            )


async def run(
    root_agent,
    cases: list[Case],
    config: EvalConfig,
    num_runs: int,
    parallelism: int,
) -> tuple[list[EvalCaseResult], list[MultiRunCaseSummary]]:
    eval_set = to_eval_set(cases)
    sets = InMemoryEvalSetsManager()
    sets.create_eval_set(app_name=APP_NAME, eval_set_id=eval_set.eval_set_id)
    for eval_case in eval_set.eval_cases:
        sets.add_eval_case(app_name=APP_NAME, eval_set_id=eval_set.eval_set_id, eval_case=eval_case)

    service = LocalEvalService(
        root_agent=root_agent,
        eval_sets_manager=sets,
        metric_evaluator_registry=register_custom_metrics_from_config(
            config, DEFAULT_METRIC_EVALUATOR_REGISTRY.fork()
        ),
    )

    inference_results = []
    for repetition in range(num_runs):
        request = InferenceRequest(
            app_name=APP_NAME,
            eval_set_id=eval_set.eval_set_id,
            inference_config=InferenceConfig(parallelism=parallelism),
        )
        async with Aclosing(service.perform_inference(inference_request=request)) as results:
            async for result in results:
                result.repetition_index = repetition
                _ensure_app_details(result.inferences or [], root_agent)
                inference_results.append(result)
                _progress(f"respuesta {len(inference_results)}/{len(cases) * num_runs}: {result.eval_case_id}")

    multi_run_config = config.multi_run_config.model_copy(update={"num_runs": num_runs}) if config.multi_run_config else None
    evaluate = EvaluateRequest(
        inference_results=inference_results,
        evaluate_config=EvaluateConfig(
            eval_metrics=get_eval_metrics_from_config(config),
            multi_run_config=multi_run_config,
            parallelism=parallelism,
        ),
    )
    case_results = []
    async with Aclosing(service.evaluate(evaluate_request=evaluate)) as results:
        async for result in results:
            case_results.append(result)
            _progress(f"evaluado {len(case_results)}/{len(inference_results)}: {result.eval_id}")
    summaries = summarize_eval_case_results(case_results, multi_run_config=multi_run_config)
    return case_results, summaries


# --- Resultados -----------------------------------------------------------------------


@dataclass
class CaseOutcome:
    case: Case
    status: str  # "aprobado", "reprobado" o "infra"
    runs: int
    passed_runs: int
    failed_metrics: list[str] = field(default_factory=list)
    sample_responses: list[str] = field(default_factory=list)


def _metric_status(result: EvalCaseResult, metric: str) -> EvalStatus | None:
    for m in result.overall_eval_metric_results or []:
        if m.metric_name == metric:
            return m.eval_status
    return None


def _metric_failed(result: EvalCaseResult, metric: str) -> bool:
    return _metric_status(result, metric) == EvalStatus.FAILED


def _judged(result: EvalCaseResult) -> bool:
    """El juez dio veredicto. Si responde en un formato que ADK no puede leer, la métrica
    queda NOT_EVALUATED y ADK la deja pasar: sin esto, el caso se aprobaría sin juzgar."""
    return _metric_status(result, JUDGE_METRIC) in (EvalStatus.PASSED, EvalStatus.FAILED)


def outcomes(
    cases: list[Case], case_results: list[EvalCaseResult], summaries: list[MultiRunCaseSummary]
) -> list[CaseOutcome]:
    """Un resultado por caso. Si alguna corrida reprobada fue por "no disponible", el caso
    cuenta como falla de infraestructura y no de calidad."""
    by_id = {s.eval_id: s for s in summaries}
    runs_by_id: dict[str, list[EvalCaseResult]] = {}
    for r in case_results:
        runs_by_id.setdefault(r.eval_id, []).append(r)

    result = []
    for case in cases:
        summary = by_id.get(case.id)
        runs = runs_by_id.get(case.id, [])
        if summary is None:
            result.append(CaseOutcome(case, "infra", len(runs), 0, ["sin resultado"]))
            continue
        passed = summary.final_eval_status == EvalStatus.PASSED
        failed_metrics = sorted(
            {
                m.metric_name
                for r in runs
                for m in r.overall_eval_metric_results or []
                if m.eval_status == EvalStatus.FAILED
            }
        )
        infra = any(_metric_failed(r, AVAILABLE_METRIC) for r in runs) or summary.crashed_runs > 0
        unjudged = bool(runs) and not any(_judged(r) for r in runs)
        if unjudged:
            failed_metrics.append("juez sin veredicto")
        if passed and not unjudged:
            status = "aprobado"
        else:
            status = "infra" if infra or unjudged else "reprobado"
        responses = [
            text_of(r.eval_metric_result_per_invocation[-1].actual_invocation.final_response)
            for r in runs
            if r.eval_metric_result_per_invocation
        ]
        result.append(CaseOutcome(case, status, summary.num_runs, summary.passed_runs, failed_metrics, responses))
    return result


def rubric_failures(case_results: list[EvalCaseResult], case_id: str) -> list[str]:
    """Rúbricas que el juez reprobó en alguna corrida del caso, con su justificación."""
    found = []
    for r in case_results:
        if r.eval_id != case_id:
            continue
        for per_invocation in r.eval_metric_result_per_invocation:
            rubrics = {x.rubric_id: x.rubric_content.text_property for x in per_invocation.actual_invocation.rubrics or []}
            for m in per_invocation.eval_metric_results:
                for score in m.details.rubric_scores or []:
                    if score.score is not None and score.score < 1:
                        text = rubrics.get(score.rubric_id, score.rubric_id)
                        found.append(f"{text} → {score.rationale or ''}".strip())
    return list(dict.fromkeys(found))


def report(
    results: list[CaseOutcome],
    case_results: list[EvalCaseResult],
    min_pass_rate: float,
    max_infra_rate: float,
    guardrail_failures: int = 0,
) -> tuple[str, bool]:
    total = len(results)
    infra = [r for r in results if r.status == "infra"]
    judged = [r for r in results if r.status != "infra"]
    failed = [r for r in judged if r.status == "reprobado"]
    pass_rate = (len(judged) - len(failed)) / len(judged) if judged else 0.0
    infra_rate = len(infra) / total if total else 1.0
    ok = pass_rate >= min_pass_rate and infra_rate <= max_infra_rate

    lines = [
        "## Eval del agente",
        "",
        f"**{'Aprobada' if ok else 'Reprobada'}**: {pass_rate:.0%} de los casos aprobados "
        f"(mínimo {min_pass_rate:.0%}), sin contar {len(infra)} con fallas de infraestructura "
        f"({infra_rate:.0%}, máximo {max_infra_rate:.0%}). {total} casos.",
        "",
        f"Fallas o timeouts del guardrail (dejan pasar sin evaluar): {guardrail_failures}.",
        "",
        "| Tipo | Casos | Aprobados | Reprobados | Infra |",
        "|---|---|---|---|---|",
    ]
    for type_ in sorted({r.case.type for r in results}):
        group = [r for r in results if r.case.type == type_]
        count = lambda s: sum(r.status == s for r in group)  # noqa: E731
        lines.append(f"| {type_} | {len(group)} | {count('aprobado')} | {count('reprobado')} | {count('infra')} |")

    if failed:
        lines += ["", "### Reprobados", ""]
        for r in failed:
            lines += [
                f"**{r.case.id}** ({r.passed_runs}/{r.runs} corridas aprobadas; métricas: {', '.join(r.failed_metrics)})",
                "",
                f"> {r.case.turns[-1].user}",
                "",
            ]
            for failure in rubric_failures(case_results, r.case.id)[:4]:
                lines.append(f"- {failure}")
            if r.sample_responses:
                sample = r.sample_responses[0].replace("\n", " ")[:400]
                lines += ["", f"Respuesta de ejemplo: {sample}", ""]
    if infra:
        lines += ["", "### Fallas de infraestructura", ""]
        lines += [f"- {r.case.id}: {', '.join(r.failed_metrics) or 'sin resultado'}" for r in infra]
    return "\n".join(lines) + "\n", ok


def export_eval_set(cases: list[Case], path: Path) -> None:
    """Guarda el set en el formato de ADK (.evalset.json), para abrirlo con adk web o adk eval."""
    path.write_text(to_eval_set(cases).model_dump_json(indent=2, exclude_none=True), encoding="utf-8")


def dump_results(case_results: list[EvalCaseResult], summaries: list[MultiRunCaseSummary], path: Path) -> None:
    data = {
        "id": str(uuid.uuid4()),
        "summaries": [s.model_dump(mode="json") for s in summaries],
        "case_results": [r.model_dump(mode="json", exclude={"session_details"}) for r in case_results],
    }
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
