"""Eval de la recuperación.

    python -m evals.retrieval                        contra la base de VITAE_VECTORSTORE
    python -m evals.retrieval --store pinecone --namespace ci-123

Devuelve 1 si el acierto o el MRR quedan por debajo del mínimo. Con GITHUB_STEP_SUMMARY
definido (GitHub Actions), agrega el resumen al job.
"""
import argparse
import json
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parents[2] / "agent" / ".env"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.retrieval", description=__doc__.splitlines()[0])
    parser.add_argument("--store", choices=["mock", "pinecone"], help="pisa VITAE_VECTORSTORE")
    parser.add_argument("--namespace", help="pisa PINECONE_NAMESPACE")
    parser.add_argument("--cases", type=Path, help="archivo de casos (por defecto, cases.yaml)")
    parser.add_argument("--min-hit-rate", type=float, default=0.95, help="mínimo de casos con un fragmento esperado")
    parser.add_argument("--min-mrr", type=float, default=0.9, help="MRR mínimo")
    parser.add_argument("--output", type=Path, help="guarda los resultados por caso en JSON")
    args = parser.parse_args(argv)

    # Las variables ya definidas (las del CI) ganan sobre agent/.env.
    load_dotenv(ENV_FILE)
    if args.store:
        os.environ["VITAE_VECTORSTORE"] = args.store
    if args.namespace:
        os.environ["PINECONE_NAMESPACE"] = args.namespace
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    # Después de fijar las variables: la base se arma con ellas en la primera búsqueda.
    from evals.retrieval import runner

    cases = runner.load_cases(args.cases or runner.CASES_FILE)
    results = runner.run(cases)
    summary = runner.report(results, args.min_hit_rate, args.min_mrr)
    print(summary)
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(summary)
    if args.output:
        args.output.write_text(
            json.dumps(
                [{"id": r.case.id, "rank": r.rank, "retrieved": list(r.retrieved)} for r in results],
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return 0 if runner.passed(results, args.min_hit_rate, args.min_mrr) else 1


if __name__ == "__main__":
    sys.exit(main())
