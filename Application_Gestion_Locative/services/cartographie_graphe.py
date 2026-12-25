"""Documentation retirée de la version publique."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import ast
import json
from pathlib import Path
import re
from typing import Any

NODE_BLUEPRINT = "blueprint"
NODE_ENDPOINT = "endpoint"
NODE_TEMPLATE = "template"
NODE_TABLE = "table"
NODE_SERVICE = "service"
NODE_ARTIFACT = "artifact"

EDGE_BLUEPRINT_ENDPOINT = "blueprint_endpoint"
EDGE_ENDPOINT_TEMPLATE = "endpoint_template"
EDGE_TEMPLATE_ENDPOINT = "template_endpoint"
EDGE_ENDPOINT_ENDPOINT = "endpoint_endpoint"
EDGE_TABLE_TABLE = "table_table"
EDGE_SERVICE_TABLE = "service_table"
EDGE_SERVICE_ARTIFACT = "service_artifact"

ARTIFACT_EXTENSIONS = ("pdf", "zip", "docx", "xlsx", "csv")

@dataclass(frozen=True)
class RouteInfo:
    blueprint: str
    endpoint: str
    function_name: str
    route_paths: tuple[str, ...]
    methods: tuple[str, ...]
    file_path: Path
    templates: tuple[str, ...]
    redirect_targets: tuple[str, ...]

def _to_posix_relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()

def _module_name_from_path(root: Path, file_path: Path) -> str:
    rel = file_path.resolve().relative_to(root.resolve())
    parts = list(rel.parts)
    if parts[-1] == "__init__.py":
        parts = parts[:-1]
    else:
        parts[-1] = parts[-1][:-3]
    return ".".join(parts)

def _resolve_import_module(module_name: str, level: int, imported_module: str | None) -> str:
    parts = module_name.split(".")
    if level > 0:
        parts = parts[:-level]
    if imported_module:
        parts.extend(imported_module.split("."))
    return ".".join(part for part in parts if part)

def _call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None

def _extract_string_constant(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None

def _extract_methods_from_route_call(call_node: ast.Call) -> tuple[str, ...]:
    for keyword in call_node.keywords:
        if keyword.arg == "methods" and isinstance(keyword.value, (ast.List, ast.Tuple)):
            methods: list[str] = []
            for item in keyword.value.elts:
                text = _extract_string_constant(item)
                if text:
                    methods.append(text.upper())
            if methods:
                return tuple(sorted(set(methods)))
    return ("GET",)

def _extract_endpoint_override(call_node: ast.Call) -> str | None:
    for keyword in call_node.keywords:
        if keyword.arg == "endpoint":
            return _extract_string_constant(keyword.value)
    return None

def _extract_url_for_target(call_node: ast.Call) -> str | None:
    if _call_name(call_node.func) != "url_for":
        return None
    if not call_node.args:
        return None
    return _extract_string_constant(call_node.args[0])

def _extract_tables_from_sql(sql_text: str) -> tuple[dict[str, set[str]], set[str]]:
    table_references: dict[str, set[str]] = {}
    all_tables: set[str] = set()

    create_table_pattern = re.compile(
        r"CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+[`\"\[]?([A-Za-z_][A-Za-z0-9_]*)[`\"\]]?\s*\((.*?)\)\s*;",
        re.IGNORECASE | re.DOTALL,
    )
    ref_pattern = re.compile(
        r"REFERENCES\s+[`\"\[]?([A-Za-z_][A-Za-z0-9_]*)[`\"\]]?",
        re.IGNORECASE,
    )

    for match in create_table_pattern.finditer(sql_text):
        table_name = match.group(1).lower()
        body = match.group(2)
        all_tables.add(table_name)
        table_references.setdefault(table_name, set())
        for ref in ref_pattern.findall(body):
            table_references[table_name].add(ref.lower())
            all_tables.add(ref.lower())

    return table_references, all_tables

def _extract_blueprint_definitions(module_ast: ast.Module) -> dict[str, str]:
    result: dict[str, str] = {}
    for node in module_ast.body:
        if not isinstance(node, ast.Assign):
            continue
        if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
            continue
        target_name = node.targets[0].id
        if not isinstance(node.value, ast.Call):
            continue
        if _call_name(node.value.func) != "Blueprint":
            continue
        if not node.value.args:
            continue
        blueprint_name = _extract_string_constant(node.value.args[0])
        if blueprint_name:
            result[target_name] = blueprint_name
    return result

def _collect_module_blueprint_map(route_files: list[Path], root: Path, warnings: list[str]) -> dict[str, dict[str, str]]:
    module_map: dict[str, dict[str, str]] = {}
    for file_path in route_files:
        try:
            source = file_path.read_text(encoding="utf-8")
            module_ast = ast.parse(source)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"AST parse impossible pour {file_path.name}: {exc}")
            continue
        module_name = _module_name_from_path(root, file_path)
        module_map[module_name] = _extract_blueprint_definitions(module_ast)
    return module_map

def _parse_route_file(
    file_path: Path,
    root: Path,
    module_blueprints: dict[str, dict[str, str]],
    warnings: list[str],
) -> list[RouteInfo]:
    try:
        source = file_path.read_text(encoding="utf-8")
        module_ast = ast.parse(source)
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"Lecture route impossible {file_path.name}: {exc}")
        return []

    module_name = _module_name_from_path(root, file_path)
    local_blueprints = dict(module_blueprints.get(module_name, {}))

    for node in module_ast.body:
        if not isinstance(node, ast.ImportFrom):
            continue
        imported_module = _resolve_import_module(module_name, node.level, node.module)
        blueprint_candidates = module_blueprints.get(imported_module, {})
        for alias in node.names:
            if alias.name in blueprint_candidates:
                local_name = alias.asname or alias.name
                local_blueprints[local_name] = blueprint_candidates[alias.name]

    route_infos: list[RouteInfo] = []
    for node in module_ast.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue

        route_decorators: list[tuple[str, str, tuple[str, ...]]] = []
        for deco in node.decorator_list:
            if not isinstance(deco, ast.Call):
                continue
            if not isinstance(deco.func, ast.Attribute):
                continue
            if deco.func.attr != "route":
                continue
            if not isinstance(deco.func.value, ast.Name):
                continue
            blueprint_var = deco.func.value.id
            blueprint_name = local_blueprints.get(blueprint_var)
            if not blueprint_name:
                continue
            if not deco.args:
                continue
            route_path = _extract_string_constant(deco.args[0]) or ""
            endpoint_name = _extract_endpoint_override(deco) or node.name
            methods = _extract_methods_from_route_call(deco)
            route_decorators.append((blueprint_name, endpoint_name, methods + (route_path,)))

        if not route_decorators:
            continue

        templates: set[str] = set()
        redirect_targets: set[str] = set()

        for inner in ast.walk(node):
            if not isinstance(inner, ast.Call):
                continue

            if _call_name(inner.func) == "render_template" and inner.args:
                tpl = _extract_string_constant(inner.args[0])
                if tpl:
                    templates.add(tpl)
                continue

            if _call_name(inner.func) == "redirect" and inner.args and isinstance(inner.args[0], ast.Call):
                target = _extract_url_for_target(inner.args[0])
                if target:
                    redirect_targets.add(target)

        grouped: dict[tuple[str, str], dict[str, set[str]]] = {}
        for blueprint_name, endpoint_name, route_payload in route_decorators:
            methods = set(route_payload[:-1])
            route_path = route_payload[-1]
            key = (blueprint_name, endpoint_name)
            if key not in grouped:
                grouped[key] = {"methods": set(), "paths": set()}
            grouped[key]["methods"].update(methods)
            grouped[key]["paths"].add(route_path)

        for (blueprint_name, endpoint_name), payload in grouped.items():
            route_infos.append(
                RouteInfo(
                    blueprint=blueprint_name,
                    endpoint=endpoint_name,
                    function_name=node.name,
                    route_paths=tuple(sorted(payload["paths"])),
                    methods=tuple(sorted(payload["methods"])),
                    file_path=file_path,
                    templates=tuple(sorted(templates)),
                    redirect_targets=tuple(sorted(redirect_targets)),
                )
            )

    return route_infos

def _parse_template_url_for_calls(template_path: Path) -> set[str]:
    try:
        text = template_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = template_path.read_text(encoding="utf-8", errors="ignore")
    return set(re.findall(r"url_for\(\s*['\"]([^'\"]+)['\"]", text))

def _service_artifacts_from_text(service_text: str) -> set[str]:
    lower = service_text.lower()
    found: set[str] = set()
    for ext in ARTIFACT_EXTENSIONS:
        if f".{ext}" in lower:
            found.add(ext)
    return found

def _service_table_references(service_text: str, tables: set[str]) -> set[str]:
    references: set[str] = set()
    for table in tables:
        pattern = re.compile(
            rf"\b(from|join|into|update|table|references)\s+[`\"']?{re.escape(table)}\b",
            re.IGNORECASE,
        )
        if pattern.search(service_text):
            references.add(table)
    return references

def _make_mermaid_markdown(graph: dict[str, Any]) -> str:
    node_map: dict[str, str] = {}
    lines: list[str] = []

    for index, node in enumerate(graph["nodes"], start=1):
        node_map[node["id"]] = f"n{index}"

    lines.append("# Cartographie Graphe Application")
    lines.append("")
    lines.append(f"- generated_at: {graph['generated_at']}")
    lines.append(f"- source_root: {graph['source_root']}")
    lines.append(f"- nodes: {graph['stats']['nodes_total']}")
    lines.append(f"- edges: {graph['stats']['edges_total']}")
    if graph.get("warnings"):
        lines.append("- warnings:")
        for warning in graph["warnings"]:
            lines.append(f"  - {warning}")
    lines.append("")
    lines.append("```mermaid")
    lines.append("flowchart LR")

    for node in graph["nodes"]:
        token = node_map[node["id"]]
        label = f"{node['type']} | {node['label']}".replace('"', "'")
        lines.append(f'  {token}["{label}"]')

    for edge in graph["edges"]:
        source = node_map.get(edge["source"])
        target = node_map.get(edge["target"])
        if not source or not target:
            continue
        edge_label = edge.get("label") or edge["type"]
        edge_label = edge_label.replace('"', "'")
        lines.append(f"  {source} -->|{edge_label}| {target}")

    lines.append("```")
    lines.append("")
    lines.append("## Noeuds")
    lines.append("")
    for node in graph["nodes"]:
        meta = node.get("meta") or {}
        lines.append(f"- `{node['id']}` ({node['type']}) - {node['label']}")
        if node.get("path"):
            lines.append(f"  - path: `{node['path']}`")
        if meta:
            lines.append(f"  - meta: `{json.dumps(meta, ensure_ascii=False, sort_keys=True)}`")

    lines.append("")
    lines.append("## Liens")
    lines.append("")
    for edge in graph["edges"]:
        label = edge.get("label")
        label_block = f" ({label})" if label else ""
        lines.append(f"- `{edge['source']}` -> `{edge['target']}` [{edge['type']}] {label_block}".rstrip())

    return "\n".join(lines) + "\n"

def generate_app_graph(
    source_root: Path | str | None = None,
    output_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Documentation retirée de la version publique."""
    if source_root is None:
        source_root_path = Path(__file__).resolve().parents[1]
    else:
        source_root_path = Path(source_root).resolve()

    if output_dir is None:
        output_dir_path = source_root_path / "static" / "generated"
    else:
        output_dir_path = Path(output_dir).resolve()
    output_dir_path.mkdir(parents=True, exist_ok=True)

    warnings: list[str] = []
    node_map: dict[str, dict[str, Any]] = {}
    edge_map: dict[tuple[str, str, str, str], dict[str, Any]] = {}

    def add_node(node_id: str, node_type: str, label: str, *, path: str = "", meta: dict[str, Any] | None = None) -> None:
        payload = {
            "id": node_id,
            "type": node_type,
            "label": label,
            "path": path,
            "meta": meta or {},
        }
        existing = node_map.get(node_id)
        if existing is None:
            node_map[node_id] = payload
            return
        existing_meta = dict(existing.get("meta") or {})
        incoming_meta = dict(payload.get("meta") or {})
        existing_meta.update(incoming_meta)
        existing["meta"] = existing_meta
        if not existing.get("path") and payload.get("path"):
            existing["path"] = payload["path"]

    def add_edge(
        source: str,
        target: str,
        edge_type: str,
        *,
        label: str = "",
        meta: dict[str, Any] | None = None,
    ) -> None:
        key = (source, target, edge_type, label)
        if key in edge_map:
            return
        edge_map[key] = {
            "source": source,
            "target": target,
            "type": edge_type,
            "label": label,
            "meta": meta or {},
        }

    routes_root = source_root_path / "routes"
    route_files = sorted(
        path
        for path in routes_root.rglob("*.py")
        if "__pycache__" not in path.parts and not path.name.endswith(".bak") and not path.name.endswith(".bak2")
    )

    module_blueprints = _collect_module_blueprint_map(route_files, source_root_path, warnings)
    all_route_infos: list[RouteInfo] = []
    endpoint_full_names: set[str] = set()
    endpoint_name_to_full: dict[str, set[str]] = {}

    for route_file in route_files:
        infos = _parse_route_file(route_file, source_root_path, module_blueprints, warnings)
        all_route_infos.extend(infos)

    for route in all_route_infos:
        full_endpoint = f"{route.blueprint}.{route.endpoint}"
        endpoint_full_names.add(full_endpoint)
        endpoint_name_to_full.setdefault(route.endpoint, set()).add(full_endpoint)

        blueprint_id = f"{NODE_BLUEPRINT}:{route.blueprint}"
        add_node(
            blueprint_id,
            NODE_BLUEPRINT,
            route.blueprint,
            path=_to_posix_relative(route.file_path, source_root_path),
            meta={"blueprint": route.blueprint},
        )

        endpoint_id = f"{NODE_ENDPOINT}:{full_endpoint}"
        add_node(
            endpoint_id,
            NODE_ENDPOINT,
            full_endpoint,
            path=_to_posix_relative(route.file_path, source_root_path),
            meta={
                "blueprint": route.blueprint,
                "endpoint": route.endpoint,
                "function": route.function_name,
                "methods": list(route.methods),
                "routes": list(route.route_paths),
                "route": route.route_paths[0] if route.route_paths else "",
            },
        )
        add_edge(blueprint_id, endpoint_id, EDGE_BLUEPRINT_ENDPOINT, label="expose")

        for template_name in route.templates:
            template_rel = f"templates/{template_name}"
            template_id = f"{NODE_TEMPLATE}:{template_rel}"
            add_node(
                template_id,
                NODE_TEMPLATE,
                template_name,
                path=template_rel,
                meta={"template": template_name},
            )
            add_edge(endpoint_id, template_id, EDGE_ENDPOINT_TEMPLATE, label="render_template")

        for target in route.redirect_targets:
            if target == "static":
                resolved = "static"
            elif "." in target:
                resolved = target
            else:
                candidates = endpoint_name_to_full.get(target, set())
                resolved = next(iter(candidates)) if len(candidates) == 1 else ""
            if not resolved:
                warnings.append(f"Redirect non resolu depuis {full_endpoint}: {target}")
                continue
            target_id = f"{NODE_ENDPOINT}:{resolved}"
            target_meta = {"endpoint": resolved}
            if resolved == "static":
                target_meta["route"] = "/static/<path:filename>"
            add_node(target_id, NODE_ENDPOINT, resolved, meta=target_meta)
            add_edge(endpoint_id, target_id, EDGE_ENDPOINT_ENDPOINT, label="redirect")

    templates_root = source_root_path / "templates"
    template_files = sorted(path for path in templates_root.rglob("*.html") if "__pycache__" not in path.parts)

    for template_path in template_files:
        template_rel = _to_posix_relative(template_path, source_root_path)
        template_name = template_path.name
        template_id = f"{NODE_TEMPLATE}:{template_rel}"
        add_node(
            template_id,
            NODE_TEMPLATE,
            template_name,
            path=template_rel,
            meta={"template": template_name},
        )
        for raw_target in _parse_template_url_for_calls(template_path):
            if raw_target == "static":
                resolved = "static"
            elif "." in raw_target:
                resolved = raw_target
            else:
                candidates = endpoint_name_to_full.get(raw_target, set())
                resolved = next(iter(candidates)) if len(candidates) == 1 else ""
            if not resolved:
                warnings.append(f"url_for non resolu dans {template_name}: {raw_target}")
                continue
            endpoint_id = f"{NODE_ENDPOINT}:{resolved}"
            endpoint_meta = {"endpoint": resolved}
            if resolved == "static":
                endpoint_meta["route"] = "/static/<path:filename>"
            add_node(endpoint_id, NODE_ENDPOINT, resolved, meta=endpoint_meta)
            add_edge(template_id, endpoint_id, EDGE_TEMPLATE_ENDPOINT, label="url_for")

    table_refs: dict[str, set[str]] = {}
    all_tables: set[str] = set()

    schema_sources = [source_root_path / "db" / "core.py"]
    schema_sources.extend(sorted((source_root_path / "migrations").rglob("*.sql")))

    for schema_file in schema_sources:
        if not schema_file.exists():
            continue
        try:
            schema_text = schema_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            schema_text = schema_file.read_text(encoding="utf-8", errors="ignore")
        refs, tables = _extract_tables_from_sql(schema_text)
        all_tables.update(tables)
        for table_name, referenced_tables in refs.items():
            table_refs.setdefault(table_name, set()).update(referenced_tables)

    for table_name in sorted(all_tables):
        table_id = f"{NODE_TABLE}:{table_name}"
        add_node(table_id, NODE_TABLE, table_name, meta={"table": table_name})

    for source_table, targets in table_refs.items():
        for target_table in targets:
            add_edge(
                f"{NODE_TABLE}:{source_table}",
                f"{NODE_TABLE}:{target_table}",
                EDGE_TABLE_TABLE,
                label="foreign_key",
            )

    service_files = sorted((source_root_path / "services").glob("*.py"))
    for root_file in ("pdf_service.py", "ocr_service.py"):
        candidate = source_root_path / root_file
        if candidate.exists():
            service_files.append(candidate)

    for service_file in sorted(service_files):
        if service_file.name == "__init__.py":
            continue
        try:
            service_text = service_file.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            service_text = service_file.read_text(encoding="utf-8", errors="ignore")
        service_rel = _to_posix_relative(service_file, source_root_path)
        module_label = service_rel.replace("/", ".").replace(".py", "")
        service_id = f"{NODE_SERVICE}:{module_label}"
        add_node(
            service_id,
            NODE_SERVICE,
            module_label,
            path=service_rel,
            meta={"module": module_label},
        )

        for table_name in sorted(_service_table_references(service_text, all_tables)):
            add_edge(
                service_id,
                f"{NODE_TABLE}:{table_name}",
                EDGE_SERVICE_TABLE,
                label="sql_reference",
            )

        for artifact_ext in sorted(_service_artifacts_from_text(service_text)):
            artifact_id = f"{NODE_ARTIFACT}:{artifact_ext}"
            add_node(
                artifact_id,
                NODE_ARTIFACT,
                artifact_ext.upper(),
                meta={"extension": artifact_ext, "generated": True},
            )
            add_edge(service_id, artifact_id, EDGE_SERVICE_ARTIFACT, label="artifact_reference")

    nodes = sorted(node_map.values(), key=lambda item: item["id"])
    edges = sorted(
        edge_map.values(),
        key=lambda item: (item["source"], item["target"], item["type"], item.get("label", "")),
    )

    node_type_counts: dict[str, int] = {}
    for node in nodes:
        node_type_counts[node["type"]] = node_type_counts.get(node["type"], 0) + 1

    edge_type_counts: dict[str, int] = {}
    for edge in edges:
        edge_type_counts[edge["type"]] = edge_type_counts.get(edge["type"], 0) + 1

    graph = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_root": source_root_path.as_posix(),
        "nodes": nodes,
        "edges": edges,
        "stats": {
            "nodes_total": len(nodes),
            "edges_total": len(edges),
            "node_types": dict(sorted(node_type_counts.items())),
            "edge_types": dict(sorted(edge_type_counts.items())),
        },
        "warnings": sorted(set(warnings)),
    }

    json_path = output_dir_path / "app_graph.json"
    mermaid_path = output_dir_path / "app_graph_mermaid.md"

    json_path.write_text(json.dumps(graph, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    mermaid_path.write_text(_make_mermaid_markdown(graph), encoding="utf-8")

    return graph

def load_graph_from_disk(output_dir: Path | str | None = None) -> dict[str, Any]:
    if output_dir is None:
        source_root_path = Path(__file__).resolve().parents[1]
        output_dir_path = source_root_path / "static" / "generated"
    else:
        output_dir_path = Path(output_dir).resolve()
    json_path = output_dir_path / "app_graph.json"
    return json.loads(json_path.read_text(encoding="utf-8"))

def ensure_graph_files(force: bool = False) -> tuple[dict[str, Any], bool]:
    source_root_path = Path(__file__).resolve().parents[1]
    output_dir_path = source_root_path / "static" / "generated"
    json_path = output_dir_path / "app_graph.json"
    if force or not json_path.exists():
        graph = generate_app_graph(source_root=source_root_path, output_dir=output_dir_path)
        return graph, True
    return load_graph_from_disk(output_dir=output_dir_path), False
