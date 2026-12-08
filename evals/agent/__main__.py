"""Eval del agente con ADK Eval.

    python -m evals.agent                          todos los casos, corridas de test_config.json
    python -m evals.agent --num-runs 1 --only contacto,ingles
    python -m evals.agent --export vitae.evalset.json   solo exporta el set para adk web

Devuelve 1 si el porcentaje de casos aprobados (sin contar las fallas de infraestructura)
queda por debajo del mínimo, o si las fallas de infraestructura superan el máximo.
Con GITHUB_STEP_SUMMARY definido (GitHub Actions), agrega el resumen al job.
"""
import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ENV_FILE = Path(__file__).resolve().parents[2] / "agent" / ".env"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evals.agent", description=__doc__.splitlines()[0])
    parser.add_argument("--num-runs", type=int, help="corridas por caso (por defecto, las de test_config.json)")
    parser.add_argument("--only", help="tipos o IDs de caso, separados por coma")
    parser.add_argument("--parallelism", type=int, default=1, help="casos en paralelo (cuidar la cuota por minuto)")
    parser.add_argument("--min-pass-rate", type=float, default=0.9, help="mínimo de casos aprobados")
    parser.add_argument("--max-infra-rate", type=float, default=0.2, help="máximo de casos con fallas de infraestructura")
    parser.add_argument("--output", type=Path, help="guarda los resultados completos en JSON")
    parser.add_argument("--export", type=Path, help="exporta el set como .evalset.json y termina")
    args = parser.parse_args(argv)

    # Las variables ya definidas (las del CI o la terminal) ganan sobre agent/.env.
    load_dotenv(ENV_FILE)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    from evals.agent import runner

    cases = runner.load_cases()
    if args.only:
        wanted = {x.strip() for x in args.only.split(",")}
        cases = [c for c in cases if c.id in wanted or c.type in wanted]
        if not cases:
            parser.error(f"--only no coincide con ningún caso: {args.only}")
    if args.export:
        runner.export_eval_set(cases, args.export)
        print(f"Exportados {len(cases)} casos a {args.export}.")
        return 0

    from agent.agent import root_agent

    config = runner.load_config()
    num_runs = args.num_runs or (config.multi_run_config.num_runs if config.multi_run_config else None) or 1
    print(f"Evaluando {len(cases)} casos × {num_runs} corridas con el modelo {root_agent.model}…", flush=True)
    guardrail_failures = runner.GuardrailFailures()
    logging.getLogger("agent.llm").addHandler(guardrail_failures)
    case_results, summaries = asyncio.run(runner.run(root_agent, cases, config, num_runs, args.parallelism))
    results = runner.outcomes(cases, case_results, summaries)
    summary, ok = runner.report(
        results, case_results, args.min_pass_rate, args.max_infra_rate, guardrail_failures.count
    )
    print(summary)
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(summary)
    if args.output:
        runner.dump_results(case_results, summaries, args.output)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
