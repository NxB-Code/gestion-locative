"""Documentation retirée de la version publique."""

from __future__ import annotations

from pathlib import Path

from services.cartographie_graphe import generate_app_graph

APP_ROOT = Path(__file__).resolve().parents[1]

def test_generateur_cartographie_structure_stable(tmp_path):
    graph = generate_app_graph(source_root=APP_ROOT, output_dir=tmp_path)

    assert set(graph.keys()) >= {"generated_at", "source_root", "nodes", "edges", "stats", "warnings"}
    assert isinstance(graph["nodes"], list) and graph["nodes"]
    assert isinstance(graph["edges"], list) and graph["edges"]

    stats = graph["stats"]
    assert stats["nodes_total"] == len(graph["nodes"])
    assert stats["edges_total"] == len(graph["edges"])
    assert set(stats["node_types"].keys()) >= {"blueprint", "endpoint", "template", "table", "service"}

    blueprint_labels = {
        node["label"]
        for node in graph["nodes"]
        if node["type"] == "blueprint"
    }
    assert {"dashboard", "documents", "flux", "baux", "locatif", "comptabilite", "parametres"}.issubset(blueprint_labels)

def test_generateur_cartographie_ecrit_json_et_markdown_mermaid(tmp_path):
    generate_app_graph(source_root=APP_ROOT, output_dir=tmp_path)

    json_path = tmp_path / "app_graph.json"
    md_path = tmp_path / "app_graph_mermaid.md"
    assert json_path.is_file()
    assert md_path.is_file()

    md_content = md_path.read_text(encoding="utf-8")
    assert "```mermaid" in md_content
    assert "flowchart LR" in md_content

