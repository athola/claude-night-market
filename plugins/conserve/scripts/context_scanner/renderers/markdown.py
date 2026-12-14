"""Markdown context map, JSON, and single-section rendering."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from ..models import ScanResult, Section
from .utils import (
    _MAX_DISPLAY_CONFIGS,
    _MAX_DISPLAY_ENV_VARS,
    _MAX_DISPLAY_FILES,
    _MAX_DISPLAY_HOT_FILES,
    _MAX_DISPLAY_ROUTES,
    _MAX_DISPLAY_SCHEMAS,
    _MAX_DISPLAY_SECTION_HOT_FILES,
    _MAX_DISPLAY_SECTION_ITEMS,
    _MAX_DISPLAY_SECTION_ROUTES,
    _copy_result,
    _round_tokens,
    summarize,
    summarize_dependencies,
)

# ---------------------------------------------------------------------------
# T006: Markdown and JSON Renderers
# ---------------------------------------------------------------------------


def _render_header(result: ScanResult, include_timestamp: bool) -> list[str]:
    """Header line and meta-row for the markdown context map."""
    ts = (
        datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        if include_timestamp
        else ""
    )
    header_parts = [f"# Context Map: {result.project_name}"]
    meta_parts: list[str] = []
    if ts:
        meta_parts.append(f"Generated: {ts}")
    meta_parts.append(f"Files: {result.total_files}")
    header_parts.append(" | ".join(meta_parts))
    return [*header_parts, ""]


def _render_structure(result: ScanResult) -> list[str]:
    if not result.directories:
        return []
    lines = ["## Structure", ""]
    for d in result.directories:
        lang = f" ({d.primary_language})" if d.primary_language else ""
        lines.append(f"  {d.path:<20s} {d.file_count:>4d} files{lang}")
    if result.truncated_dirs > 0:
        lines.append(f"  ...{result.truncated_dirs} more directories")
    lines.append("")
    return lines


def _render_dependencies(result: ScanResult, max_deps: int) -> list[str]:
    lines: list[str] = []
    for eco in result.ecosystems:
        if eco.name == "Generic" or not eco.dependencies:
            continue
        lines.append(f"## Dependencies ({eco.name})")
        if eco.package_manager:
            lines.append(f"Package manager: {eco.package_manager}")
        lines.append("")
        shown_deps = summarize_dependencies(eco.dependencies, max_items=max_deps)
        for dep in shown_deps.shown:
            ver = f" {dep.version}" if dep.version else ""
            cat = " (dev)" if dep.category == "dev" else ""
            lines.append(f"  - {dep.name}{ver}{cat}")
        if shown_deps.remaining > 0:
            lines.append(f"  ...{shown_deps.remaining} more")
        lines.append("")
    return lines


def _render_frameworks(result: ScanResult) -> list[str]:
    all_frameworks = result.all_frameworks
    if not all_frameworks:
        return []
    lines = ["## Frameworks Detected", ""]
    seen: set[str] = set()
    for fw in all_frameworks:
        if fw.name not in seen:
            seen.add(fw.name)
            lines.append(f"  - {fw.name}")
    lines.append("")
    return lines


def _render_entry_points(result: ScanResult) -> list[str]:
    all_eps = result.all_entry_points
    if not all_eps:
        return []
    lines = ["## Entry Points", ""]
    for ep in all_eps:
        lines.append(f"  - {ep.path} ({ep.kind})")
    lines.append("")
    return lines


def _render_routes(result: ScanResult) -> list[str]:
    if not result.routes:
        return []
    lines = ["## Routes", ""]
    for r in result.routes[:_MAX_DISPLAY_ROUTES]:
        lines.append(f"  {r.method:<6s} {r.path}  ({r.file})")
    if len(result.routes) > _MAX_DISPLAY_ROUTES:
        lines.append(f"  ...{len(result.routes) - _MAX_DISPLAY_ROUTES} more")
    lines.append("")
    return lines


def _render_hot_files(result: ScanResult) -> list[str]:
    if not result.hot_files:
        return []
    lines = ["## Hot Files (high blast radius)", ""]
    graph = result.import_graph
    for hf in result.hot_files[:_MAX_DISPLAY_HOT_FILES]:
        if graph and hf in graph.imported_by:
            count = len(graph.imported_by[hf])
        else:
            count = result.hot_file_counts.get(hf, 0)
        lines.append(f"  - {hf} ({count} importers)")
    if len(result.hot_files) > _MAX_DISPLAY_HOT_FILES:
        lines.append(f"  ...{len(result.hot_files) - _MAX_DISPLAY_HOT_FILES} more")
    lines.append("")
    return lines


def _render_env_vars(result: ScanResult) -> list[str]:
    if not result.env_vars:
        return []
    lines = ["## Environment Variables", ""]
    for ev in result.env_vars[:_MAX_DISPLAY_ENV_VARS]:
        default_mark = " (has default)" if ev.has_default else " (required)"
        lines.append(f"  - {ev.name}{default_mark}")
    if len(result.env_vars) > _MAX_DISPLAY_ENV_VARS:
        lines.append(f"  ...{len(result.env_vars) - _MAX_DISPLAY_ENV_VARS} more")
    lines.append("")
    return lines


def _render_middleware(result: ScanResult) -> list[str]:
    if not result.middleware:
        return []
    lines = ["## Middleware", ""]
    for mw in result.middleware:
        lines.append(f"  - {mw.name} ({mw.file})")
    lines.append("")
    return lines


def _render_schemas(result: ScanResult) -> list[str]:
    if not result.schemas:
        return []
    lines = ["## Models/Schemas", ""]
    for s in result.schemas[:_MAX_DISPLAY_SCHEMAS]:
        fields = f"({s.field_count} fields)" if s.field_count else ""
        lines.append(f"  {s.name:<16} {s.file} {fields}")
    if len(result.schemas) > _MAX_DISPLAY_SCHEMAS:
        lines.append(f"  ...{len(result.schemas) - _MAX_DISPLAY_SCHEMAS} more")
    lines.append("")
    return lines


def _render_config_files(result: ScanResult) -> list[str]:
    if not result.config_files:
        return []
    lines = ["## Configuration", ""]
    for cf in result.config_files[:_MAX_DISPLAY_CONFIGS]:
        lines.append(f"  - {cf}")
    if len(result.config_files) > _MAX_DISPLAY_CONFIGS:
        lines.append(f"  ...{len(result.config_files) - _MAX_DISPLAY_CONFIGS} more")
    lines.append("")
    return lines


def _render_token_savings(result: ScanResult) -> list[str]:
    if not (result.token_estimate and result.token_estimate.total > 0):
        return []
    est = result.token_estimate
    lines = [f"## Token Savings: ~{_round_tokens(est.total)} tokens saved", ""]
    if est.route_tokens:
        lines.append(f"  Routes: ~{_round_tokens(est.route_tokens)}")
    if est.hot_file_tokens:
        lines.append(f"  Hot files: ~{_round_tokens(est.hot_file_tokens)}")
    if est.env_var_tokens:
        lines.append(f"  Env vars: ~{_round_tokens(est.env_var_tokens)}")
    if est.file_scan_tokens:
        lines.append(f"  File scanning: ~{_round_tokens(est.file_scan_tokens)}")
    lines.append("")
    return lines


def render_markdown(
    result: ScanResult,
    max_dirs: int = 8,
    max_deps: int = 8,
    include_timestamp: bool = True,
) -> str:
    """Render scan result as a markdown context map.

    Sections appear in fixed order: header, structure, dependencies,
    frameworks, entry points, routes, hot files, env vars, middleware,
    schemas, config files, token savings. Empty sections are skipped.
    """
    result = summarize(result, max_dirs=max_dirs)

    lines: list[str] = []
    lines.extend(_render_header(result, include_timestamp))
    lines.extend(_render_structure(result))
    lines.extend(_render_dependencies(result, max_deps))
    lines.extend(_render_frameworks(result))
    lines.extend(_render_entry_points(result))
    lines.extend(_render_routes(result))
    lines.extend(_render_hot_files(result))
    lines.extend(_render_env_vars(result))
    lines.extend(_render_middleware(result))
    lines.extend(_render_schemas(result))
    lines.extend(_render_config_files(result))
    lines.extend(_render_token_savings(result))

    output = "\n".join(lines)
    output_tokens = len(output) // 4
    return output.replace("~calculating", f"~{_round_tokens(output_tokens)} tokens")


def render_json(result: ScanResult) -> str:
    """Render scan result as JSON."""
    data = {
        "project_name": result.project_name,
        "total_files": result.total_files,
        "directories": [
            {
                "path": d.path,
                "file_count": d.file_count,
                "primary_language": d.primary_language,
            }
            for d in result.directories
        ],
        "ecosystems": [
            {
                "name": eco.name,
                "package_manager": eco.package_manager,
                "dependencies": [
                    {"name": d.name, "version": d.version, "category": d.category}
                    for d in eco.dependencies
                ],
                "frameworks": [{"name": f.name} for f in eco.frameworks],
                "entry_points": [
                    {"path": e.path, "kind": e.kind} for e in eco.entry_points
                ],
            }
            for eco in result.ecosystems
        ],
        "config_files": result.config_files,
        "routes": [
            {"method": r.method, "path": r.path, "file": r.file} for r in result.routes
        ],
        "hot_files": result.hot_files,
        "hot_file_counts": result.hot_file_counts,
        "env_vars": [
            {"name": v.name, "file": v.file, "has_default": v.has_default}
            for v in result.env_vars
        ],
        "middleware": [
            {"name": m.name, "kind": m.kind, "file": m.file} for m in result.middleware
        ],
        "schemas": [
            {
                "name": s.name,
                "file": s.file,
                "field_count": s.field_count,
                "framework": s.framework,
            }
            for s in result.schemas
        ],
        "token_savings": {
            "route_tokens": result.token_estimate.route_tokens
            if result.token_estimate
            else 0,
            "hot_file_tokens": result.token_estimate.hot_file_tokens
            if result.token_estimate
            else 0,
            "env_var_tokens": result.token_estimate.env_var_tokens
            if result.token_estimate
            else 0,
            "file_scan_tokens": result.token_estimate.file_scan_tokens
            if result.token_estimate
            else 0,
            "total": result.token_estimate.total if result.token_estimate else 0,
        },
        "estimated_tokens": len(
            render_markdown(
                _copy_result(result),
                include_timestamp=False,
            )
        )
        // 4,
    }
    return json.dumps(data, indent=2)


_VALID_SECTIONS = set(Section)


def _more(lines: list[str], total: int, shown: int) -> None:
    """Append the "...N more" tail when a list was cut at ``shown``."""
    if total > shown:
        lines.append(f"  ...{total - shown} more")


def _section_structure(result: ScanResult) -> list[str]:
    lines = []
    for d in result.directories[:_MAX_DISPLAY_SECTION_ITEMS]:
        lang = f" ({d.primary_language})" if d.primary_language else ""
        lines.append(f"  {d.path:<20} {d.file_count} files{lang}")
    total = len(result.directories) + result.truncated_dirs
    _more(lines, total, min(len(result.directories), _MAX_DISPLAY_SECTION_ITEMS))
    return lines


def _section_deps(result: ScanResult) -> list[str]:
    lines = []
    for eco in result.ecosystems:
        pm = f" ({eco.package_manager})" if eco.package_manager else ""
        lines.append(f"## {eco.name}{pm}")
        for dep in eco.dependencies[:_MAX_DISPLAY_SECTION_ITEMS]:
            ver = f" {dep.version}" if dep.version else ""
            lines.append(f"  - {dep.name}{ver}")
        _more(lines, len(eco.dependencies), _MAX_DISPLAY_SECTION_ITEMS)
        lines.append("")
    return lines


def _section_routes(result: ScanResult) -> list[str]:
    lines = [
        f"  {r.method:<7} {r.path:<30} ({r.file})"
        for r in result.routes[:_MAX_DISPLAY_SECTION_ROUTES]
    ]
    _more(lines, len(result.routes), _MAX_DISPLAY_SECTION_ROUTES)
    return lines


def _section_hot_files(result: ScanResult) -> list[str]:
    graph = result.import_graph
    lines = []
    for hf in result.hot_files[:_MAX_DISPLAY_SECTION_HOT_FILES]:
        if graph and hf in graph.imported_by:
            count = len(graph.imported_by[hf])
        else:
            count = result.hot_file_counts.get(hf, 0)
        lines.append(f"  - {hf} ({count} importers)")
    _more(lines, len(result.hot_files), _MAX_DISPLAY_SECTION_HOT_FILES)
    return lines


def _section_env(result: ScanResult) -> list[str]:
    lines = []
    for v in result.env_vars[:_MAX_DISPLAY_FILES]:
        default = " (has default)" if v.has_default else " (required)"
        lines.append(f"  - {v.name}{default}")
    _more(lines, len(result.env_vars), _MAX_DISPLAY_FILES)
    return lines


def _section_middleware(result: ScanResult) -> list[str]:
    return [f"  - {m.name} [{m.kind}] ({m.file})" for m in result.middleware]


def _section_models(result: ScanResult) -> list[str]:
    lines = []
    for s in result.schemas[:_MAX_DISPLAY_SECTION_ITEMS]:
        fields = f" ({s.field_count} fields)" if s.field_count else ""
        lines.append(f"  {s.name:<16} {s.file}{fields}")
    _more(lines, len(result.schemas), _MAX_DISPLAY_SECTION_ITEMS)
    return lines


def _section_frameworks(result: ScanResult) -> list[str]:
    return [
        f"  - {fw.name} ({', '.join(fw.locations[:3])})" for fw in result.all_frameworks
    ]


_SECTION_RENDERERS = {
    Section.STRUCTURE: _section_structure,
    Section.DEPS: _section_deps,
    Section.ROUTES: _section_routes,
    Section.HOT_FILES: _section_hot_files,
    Section.ENV: _section_env,
    Section.MIDDLEWARE: _section_middleware,
    Section.MODELS: _section_models,
    Section.FRAMEWORKS: _section_frameworks,
}


def render_section(result: ScanResult, section: str) -> str | None:
    """Render a single section of the context map.

    Returns None if the section name is invalid.
    """
    if section not in _VALID_SECTIONS:
        return None
    lines = _SECTION_RENDERERS[Section(section)](result)
    return "\n".join(lines) if lines else "(empty)"
