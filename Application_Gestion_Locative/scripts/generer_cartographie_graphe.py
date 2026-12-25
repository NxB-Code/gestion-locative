"""Documentation retirée de la version publique."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

APP_ROOT = Path(__file__).resolve().parents[1]
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from services.cartographie_graphe import generate_app_graph

CONFIRM_WRITE_ENV = "L1_CONFIRM_WRITE"

def _confirmer_ecriture_l1() -> bool:
    """Documentation retirée de la version publique."""
    if os.environ.get(CONFIRM_WRITE_ENV) == "YES":
        return True
    print(
        "[L1-GUARD] Script write-capable bloque. "
        f"Relancer avec {CONFIRM_WRITE_ENV}=YES uniquement dans le contexte prevu.",
        file=sys.stderr,
    )
    return False

def main() -> int:
    parser = argparse.ArgumentParser(description="Genere app_graph.json et app_graph_mermaid.md")
    parser.add_argument(
        "--source-root",
        default=str(APP_ROOT),
        help="Racine Application_Gestion_Locative",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Dossier de sortie (defaut: <source_root>/static/generated)",
    )
    args = parser.parse_args()

    if not _confirmer_ecriture_l1():
        return 2

    source_root = Path(args.source_root).resolve()
    output_dir = Path(args.output_dir).resolve() if args.output_dir else (source_root / "static" / "generated")
    graph = generate_app_graph(source_root=source_root, output_dir=output_dir)

    print(f"Cartographie generee: {output_dir.as_posix()}")
    print(f"Noeuds: {graph['stats']['nodes_total']} | Liens: {graph['stats']['edges_total']}")
    if graph.get("warnings"):
        print(f"Warnings: {len(graph['warnings'])}")

    return 0

if __name__ == "__main__":
    raise SystemExit(main())
