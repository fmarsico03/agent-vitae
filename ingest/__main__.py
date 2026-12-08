"""Carga la base de conocimiento en la base vectorial.

    python -m ingest --dry-run           muestra los fragmentos, sin llamar a nada
    python -m ingest                     carga en la base de VITAE_VECTORSTORE (mock por defecto)
    python -m ingest --store pinecone    carga en Pinecone
    python -m ingest --delete-all        borra el namespace (lo usa el CI para el temporal)

Idempotente: reemplaza los fragmentos existentes y borra los que ya no están en el markdown.
"""
import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from ingest.chunker import KNOWLEDGE_DIR, chunk_dir
from vectorstore import get_store

ENV_FILE = Path(__file__).resolve().parent.parent / "agent" / ".env"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ingest", description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="solo muestra los fragmentos")
    parser.add_argument("--store", choices=["mock", "pinecone"], help="pisa VITAE_VECTORSTORE")
    parser.add_argument("--dir", type=Path, default=KNOWLEDGE_DIR, help="carpeta de los .md")
    parser.add_argument("--namespace", help="pisa PINECONE_NAMESPACE")
    parser.add_argument("--delete-all", action="store_true", help="borra todos los fragmentos y no carga nada")
    args = parser.parse_args(argv)
    if args.delete_all and not args.namespace:
        # Sin esto, un --delete-all suelto vaciaría el namespace del agente.
        parser.error("--delete-all necesita --namespace explícito")

    load_dotenv(ENV_FILE)
    if args.namespace:
        os.environ["PINECONE_NAMESPACE"] = args.namespace

    if args.delete_all:
        store = get_store(args.store)
        count = len(store.list_ids())
        if not count:
            # Si la ingesta falló antes de cargar, el namespace no existe y Pinecone da 404.
            print(f"Namespace {args.namespace!r} vacío o inexistente: nada que borrar.")
            return 0
        if hasattr(store, "drop"):
            store.drop()
        else:
            store.delete(sorted(store.list_ids()))
        print(f"Namespace {args.namespace!r} borrado ({count} fragmentos).")
        return 0

    fragments = chunk_dir(args.dir)

    if args.dry_run:
        for f in fragments:
            print(f"── {f.id}  ({len(f.text)} caracteres)")
            print(f.text, end="\n\n")
        print(f"{len(fragments)} fragmentos de {len({f.metadata['doc'] for f in fragments})} documentos.")
        return 0

    store = get_store(args.store, create_if_missing=True)
    previous = store.list_ids()
    store.upsert(fragments)
    stale = sorted(previous - {f.id for f in fragments})
    if stale:
        store.delete(stale)
    print(f"Cargados {len(fragments)} fragmentos; borrados {len(stale)} que ya no existen.")
    for id_ in stale:
        print(f"  - {id_}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
