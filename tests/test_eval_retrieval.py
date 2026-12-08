import pytest

from evals.retrieval import runner
from evals.retrieval.runner import Case, Result, check_expected_ids, load_cases, passed, report, score
from ingest.chunker import chunk_dir


def _result(expected: tuple[str, ...], retrieved: tuple[str, ...], type_: str = "t") -> Result:
    return Result(Case(id=f"c{len(retrieved)}", type=type_, question="q", expected=expected), retrieved)


def test_rank_es_la_posicion_del_primer_esperado():
    assert _result(("b", "c"), ("a", "c", "b")).rank == 2
    assert _result(("x",), ("a", "b")).rank is None


def test_score_calcula_acierto_y_mrr():
    results = [_result(("a",), ("a",)), _result(("b",), ("a", "b")), _result(("z",), ("a",))]
    s = score(results)
    assert s.hit_rate == pytest.approx(2 / 3)
    assert s.mrr == pytest.approx((1 + 0.5 + 0) / 3)


def test_los_casos_del_repo_apuntan_a_fragmentos_existentes():
    # Si se renombra una sección de la base, este test avisa sin llamar a ningún servicio.
    check_expected_ids(load_cases(), {f.id for f in chunk_dir()})


def test_id_inexistente_falla():
    with pytest.raises(ValueError, match="inexistente"):
        check_expected_ids([Case("c", "t", "q", ("no-existe#x",))], {"a#b"})


def test_reporte_lista_los_casos_fallidos():
    results = [_result(("a",), ("a",)), _result(("z",), ("a", "b"))]
    text = report(results, min_hit_rate=0.9, min_mrr=0.5)
    assert "Reprobada" in text
    assert "a, b" in text
    assert not passed(results, 0.9, 0.5)


def test_corre_contra_el_mock(monkeypatch):
    monkeypatch.setenv("VITAE_VECTORSTORE", "mock")
    monkeypatch.delenv("VITAE_RETRIEVAL_MIN_SCORE", raising=False)
    monkeypatch.setattr("agent.prehooks.retrieve._store", None)
    results = runner.run(load_cases()[:3])
    assert len(results) == 3
    assert all(r.retrieved for r in results)


def test_reintenta_ante_429(monkeypatch):
    calls = []

    class RateLimited(Exception):
        code = 429

    def fake_search(question, previous_reply):
        calls.append(question)
        if len(calls) == 1:
            raise RateLimited()
        return []

    monkeypatch.setattr(runner, "search_with_context", fake_search)
    monkeypatch.setattr(runner, "RATE_LIMIT_WAIT_S", 0)
    assert runner.run_case(Case("c", "t", "q", ("a",))).retrieved == ()
    assert len(calls) == 2
