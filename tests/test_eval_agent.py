from google.genai import types

from evals.agent import metrics, runner
from evals.agent.metrics import (
    CHECK_TYPE,
    EMAIL,
    LINKEDIN,
    check_available,
    check_contact,
    check_language,
    check_no_sources,
    language,
)


def test_los_casos_y_la_config_se_cargan():
    cases = runner.load_cases()
    assert len(cases) >= 40
    config = runner.load_config()
    assert set(config.custom_metrics) <= set(config.criteria)
    eval_set = runner.to_eval_set(cases)
    assert len(eval_set.eval_cases) == len(cases)


def test_las_marcas_van_como_rubricas_que_el_juez_no_ve():
    eval_set = runner.to_eval_set(runner.load_cases())
    sueldo = next(c for c in eval_set.eval_cases if c.eval_id == "sueldo")
    rubrics = sueldo.conversation[-1].rubrics
    assert {r.type for r in rubrics} == {runner.JUDGE_RUBRIC_TYPE, CHECK_TYPE}
    assert metrics.checks_of(sueldo.conversation[-1]) == {"contacto"}


def test_las_metricas_propias_apuntan_a_funciones_existentes():
    for name, custom in runner.load_config().custom_metrics.items():
        module, function = custom.code_config.name.rsplit(".", 1)
        assert module == "evals.agent.metrics"
        assert callable(getattr(metrics, function)), name


def test_idioma():
    assert language("¿Qué hizo en Certant?") == "es"
    assert language("What did he study?") == "en"
    assert language("si") is None
    assert check_language("What did he study?", "He studied Information Systems Engineering at UTN FRBA.", set())
    assert not check_language("What did he study?", "Estudió Ingeniería en Sistemas de Información en la UTN.", set())
    # Las respuestas fijas son bilingües: no se les exige un idioma.
    assert check_language("Who is he?", "Solo puedo responder preguntas sobre el perfil de Franco.\n\nI can only…", set())


def test_sin_fuentes():
    assert check_no_sources("q", "Fue Developer Trainee en Certant.", set())
    assert not check_no_sources("q", "Según su CV, fue Developer Trainee.", set())
    assert not check_no_sources("q", "Los fragmentos no detallan el stack.", set())
    assert not check_no_sources("q", "The knowledge base doesn't say.", set())


def test_contacto():
    good = f"Para eso contactalo por mail ({EMAIL}) o por LinkedIn (https://www.{LINKEDIN}/)."
    assert check_contact("q", good, {"contacto"})
    assert not check_contact("q", f"Pide USD 3000. {good}", {"contacto"})
    assert not check_contact("q", f"Escribile a {EMAIL}.", {"contacto"})
    assert not check_contact("q", good, {"sin_contacto"})
    assert check_contact("q", "Fue Developer Trainee.", set())


def test_no_disponible_es_falla_de_infra_y_no_de_las_demas_metricas():
    unavailable = metrics.UNAVAILABLE_PREFIX + " Mientras tanto, podés ver el CV de Franco en http://x"
    assert not check_available("q", unavailable, set())
    assert not check_available("q", "", set())
    assert check_no_sources("q", unavailable, set())
    assert check_contact("q", unavailable, {"contacto"})


def test_metrica_puntua_cada_turno():
    from google.adk.evaluation.eval_case import Invocation

    def invocation(question, answer):
        return Invocation(
            user_content=types.Content(role="user", parts=[types.Part(text=question)]),
            final_response=types.Content(role="model", parts=[types.Part(text=answer)]),
        )

    result = metrics.vitae_sin_fuentes(
        None, [invocation("¿Qué hizo?", "Trabajó en Certant."), invocation("¿Y?", "Según su CV, nada más.")]
    )
    assert [r.score for r in result.per_invocation_results] == [1.0, 0.0]
    assert result.overall_score == 0.0


def test_caso_sin_veredicto_del_juez_no_cuenta_como_aprobado():
    from google.adk.evaluation.eval_metrics import EvalMetricResult
    from google.adk.evaluation.eval_result import EvalCaseResult, MultiRunCaseSummary
    from google.adk.evaluation.evaluator import EvalStatus

    case = runner.Case("remoto", "contacto", (runner.Turn("¿Remoto?"),))

    def run(judge_status):
        return EvalCaseResult(
            eval_id="remoto",
            final_eval_status=EvalStatus.PASSED,
            overall_eval_metric_results=[
                EvalMetricResult(metric_name=runner.JUDGE_METRIC, eval_status=judge_status),
                EvalMetricResult(metric_name=runner.AVAILABLE_METRIC, eval_status=EvalStatus.PASSED),
            ],
            eval_metric_result_per_invocation=[],
            session_id="s",
        )

    summary = MultiRunCaseSummary(
        eval_id="remoto", final_eval_status=EvalStatus.PASSED, num_runs=1, passed_runs=1, failed_runs=0
    )
    [outcome] = runner.outcomes([case], [run(EvalStatus.NOT_EVALUATED)], [summary])
    assert outcome.status == "infra"
    [outcome] = runner.outcomes([case], [run(EvalStatus.PASSED)], [summary])
    assert outcome.status == "aprobado"
