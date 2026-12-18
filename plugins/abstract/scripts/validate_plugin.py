#!/usr/bin/env python3
"""Validate Claude Code plugin structure.

Validate plugin structure against official Claude Code documentation.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from abstract.hook_events import (  # noqa: E402 - sys.path set on the line above
    HOOK_EVENTS,
)

# Constants
FRONTMATTER_PARTS_MIN = 3
# A plugin-relative script in a hook command: the token after the variable.
_PLUGIN_ROOT_SCRIPT = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/([^\s\"']+)")
MIN_ARGS = 2  # Script name + plugin directory


class Colors:
    """ANSI color codes for terminal output."""

    RED = "\033[91m"
    YELLOW = "\033[93m"
    GREEN = "\033[92m"
    BLUE = "\033[94m"
    BOLD = "\033[1m"
    END = "\033[0m"


def _extract_object_literal(content: str, start: int) -> str | None:
    """Return the ``{...}`` literal beginning at or after ``start``.

    Brace matching rather than a regex, because a workflow's meta block nests
    (``phases`` is an array of objects) and the shipped official scripts are
    minified onto one line. Braces inside string literals are not tracked; a
    meta block that carries one would be misread, which no observed script
    does.
    """
    opened = content.find("{", start)
    if opened == -1:
        return None
    depth = 0
    for index in range(opened, len(content)):
        char = content[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return content[opened : index + 1]
    return None


def _drop_dot_slash(path: str) -> str:
    """Drop one leading ``./`` from a plugin.json path.

    ``str.lstrip("./")`` would strip a character set and turn
    ``./.extra/x`` into ``extra/x``.
    """
    return path[2:] if path.startswith("./") else path


class PluginValidator:
    """Validate Claude Code plugin structure."""

    def __init__(self, plugin_path: Path) -> None:
        """Initialize validator with plugin path."""
        self.plugin_path = plugin_path.resolve()
        self.config: dict[str, Any] | None = None
        self.issues: dict[str, list[str]] = {
            "critical": [],
            "warnings": [],
            "recommendations": [],
            "info": [],
        }

    def validate(self) -> int:
        """Run all validation checks.

        Returns:
            Exit code (0 for success, 1 for failures)

        """
        self._validate_plugin_json_exists()

        if self.config is not None:
            self._validate_plugin_name()
            self._validate_recommended_fields()
            self._validate_paths()
            self._validate_hooks_json()
            self._validate_dependencies()
            self._validate_directory_structure()
            self._validate_skills()
            self._validate_workflows()
            self._validate_claude_config()

        self._print_report()
        return 1 if self.issues["critical"] else 0

    def _validate_plugin_json_exists(self) -> None:
        """Validate that .claude-plugin/plugin.json exists."""
        json_path = self.plugin_path / ".claude-plugin" / "plugin.json"

        if not json_path.exists():
            # Check if it's in the wrong location
            wrong_path = self.plugin_path / "plugin.json"
            if wrong_path.exists():
                self.issues["critical"].append(
                    "plugin.json found at root but should be at "
                    ".claude-plugin/plugin.json",
                )
                self.issues["info"].append(
                    "Run: mkdir -p .claude-plugin && mv plugin.json .claude-plugin/",
                )
            else:
                self.issues["critical"].append(".claude-plugin/plugin.json not found")
            return

        try:
            with open(json_path) as f:
                data = json.load(f)
            if not isinstance(data, dict):
                self.issues["critical"].append(
                    "plugin.json must contain a JSON object at the top level",
                )
                return
            self.config = data
            self.issues["info"].append(
                "[OK] .claude-plugin/plugin.json exists and is valid JSON",
            )
        except json.JSONDecodeError as e:
            self.issues["critical"].append(f"plugin.json is not valid JSON: {e}")

    def _require_config(self) -> dict[str, Any]:
        """Return loaded config or raise if missing."""
        if self.config is None:
            msg = "plugin.json not loaded"
            raise RuntimeError(msg)
        return self.config

    def _validate_plugin_name(self) -> None:
        """Validate plugin name follows kebab-case convention."""
        config = self._require_config()

        if "name" not in config:
            self.issues["critical"].append("Missing required field: name")
            return

        name = config["name"]
        if not isinstance(name, str):
            self.issues["critical"].append(
                "Plugin name must be a string (kebab-case)",
            )
            return

        # Check kebab-case format
        if not re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", name):
            self.issues["critical"].append(
                f"Invalid plugin name: '{name}' "
                "(must be kebab-case: lowercase with hyphens)",
            )
            self.issues["info"].append(
                "Example valid names: 'my-plugin', 'ai-assistant', 'code-helper'",
            )
        else:
            self.issues["info"].append(
                f"[OK] Plugin name '{name}' follows kebab-case convention",
            )

    def _validate_recommended_fields(self) -> None:
        """Check for recommended metadata fields."""
        config = self._require_config()
        recommended = {
            "version": "Semantic version (e.g., '1.0.0')",
            "description": "Clear description of plugin functionality",
            "author": "Author name or object with name/email",
            "license": "License identifier (e.g., 'MIT')",
            "keywords": "Array of discovery keywords (e.g., ['git', 'workflow'])",
        }

        for field, description in recommended.items():
            if field not in config:
                self.issues["recommendations"].append(
                    f"Missing recommended field: {field} - {description}",
                )

        # Validate version format if present
        if "version" in config:
            version = config["version"]
            if not isinstance(version, str):
                self.issues["warnings"].append(
                    "Version should be a string following semantic versioning",
                )
                return
            if not re.match(r"^\d+\.\d+\.\d+", version):
                self.issues["warnings"].append(
                    f"Version '{version}' should follow semantic versioning "
                    "(e.g., '1.0.0')",
                )

    def _validate_paths(self) -> None:
        """Validate path references in plugin.json."""
        config = self._require_config()
        path_fields = ["skills", "commands", "agents", "workflows"]

        for field in path_fields:
            if field not in config:
                continue

            value = config[field]

            # Handle both string and list formats
            if isinstance(value, str):
                paths = [value]
            elif isinstance(value, list):
                paths = [p for p in value if isinstance(p, str)]
            else:
                paths = []

            for path in paths:
                self._validate_path_entry(field, path)

        self._validate_hooks_path(config)

    def _validate_path_entry(self, field: str, path: str) -> None:
        """Validate a single path entry."""
        # Check relative path format
        if not path.startswith("./") and not path.startswith(field + "/"):
            self.issues["warnings"].append(
                f"{field} path should use relative format: {path}",
            )

        # Check if referenced path exists
        clean_path = _drop_dot_slash(path)
        check_paths = [
            self.plugin_path / clean_path,
            self.plugin_path / f"{clean_path}.md",
            self.plugin_path / clean_path / "SKILL.md",
        ]

        if not any(p.exists() for p in check_paths):
            self.issues["critical"].append(
                f"Referenced {field} path not found: {path}",
            )

    def _validate_hooks_path(self, config: dict[str, Any]) -> None:
        """Validate hooks path reference."""
        if "hooks" not in config:
            return

        hooks_value = config["hooks"]

        # Detect explicit hooks.json refs in the hooks array
        # (hooks.json is auto-loaded and should not be listed in the array)
        # Note: string format "hooks": "./hooks/hooks.json" is the legacy
        # path reference which is valid and handled below.
        if isinstance(hooks_value, list):
            for ref in hooks_value:
                if isinstance(ref, str):
                    clean = _drop_dot_slash(ref).rstrip("/")
                    if clean == "hooks/hooks.json":
                        self.issues["critical"].append(
                            f"Duplicate hooks.json ref: '{ref}' is auto-loaded "
                            "by Claude Code and must not be listed explicitly "
                            "in plugin.json hooks array",
                        )

        if not isinstance(hooks_value, str):
            return

        clean_path = _drop_dot_slash(hooks_value)
        hooks_path = self.plugin_path / clean_path

        if not hooks_path.exists():
            self.issues["critical"].append(
                f"Referenced hooks path not found: {hooks_value}",
            )
            return

        # Validate hooks.json is valid JSON
        try:
            with open(hooks_path, encoding="utf-8") as f:
                hooks_data = json.load(f)
            if not isinstance(hooks_data, (dict, list)):
                self.issues["warnings"].append(
                    "hooks.json should contain a JSON object or array",
                )
            else:
                msg = f"[OK] hooks path '{hooks_value}' exists and is valid JSON"
                self.issues["info"].append(msg)
        except json.JSONDecodeError as e:
            self.issues["critical"].append(
                f"hooks.json is not valid JSON: {e}",
            )

    def _validate_hooks_json(self) -> None:
        """Check the auto-loaded hooks.json: event names and script paths.

        An unknown event never fires, and a missing script fails on every
        event it is registered for, so the first is a warning and the
        second is critical.
        """
        hooks_json = self.plugin_path / "hooks" / "hooks.json"
        if not hooks_json.is_file():
            return
        try:
            data = json.loads(hooks_json.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            self.issues["critical"].append(
                f"hooks/hooks.json is not valid JSON: {e}",
            )
            return
        if isinstance(data, dict) and "hooks" not in data:
            return
        events = data.get("hooks") if isinstance(data, dict) else None
        if not isinstance(events, dict):
            # Claude Code reads "hooks" as an object keyed by event name.
            # Any other shape registers none of the plugin's hooks.
            found = events if isinstance(data, dict) else data
            self.issues["critical"].append(
                'hooks/hooks.json: "hooks" must be an object keyed by event '
                f"name, got {type(found).__name__}",
            )
            return
        for event, groups in events.items():
            if event not in HOOK_EVENTS:
                self.issues["warnings"].append(
                    f"hooks.json: unknown event type '{event}'",
                )
            for group in groups if isinstance(groups, list) else []:
                handlers = group.get("hooks") if isinstance(group, dict) else None
                for handler in handlers if isinstance(handlers, list) else []:
                    command = (
                        handler.get("command") if isinstance(handler, dict) else None
                    )
                    if isinstance(command, str):
                        self._check_hook_scripts(event, command)
        self.issues["info"].append(
            f"[OK] hooks.json: {len(events)} events and scripts checked",
        )

    def _check_hook_scripts(self, event: str, command: str) -> None:
        """Flag each ${CLAUDE_PLUGIN_ROOT} path in a command that is absent."""
        for rel in _PLUGIN_ROOT_SCRIPT.findall(command):
            if not (self.plugin_path / rel).exists():
                self.issues["critical"].append(
                    f"Hook script not found for {event}: {rel}",
                )

    def _validate_dependencies(self) -> None:
        """Validate dependencies the way Claude Code loads them.

        Claude Code requires an array of plugin names: ``claude plugin
        validate`` (2.1.292) rejects an object with "expected array,
        received object". Versioned ranges belong in metadata.json.
        """
        config = self._require_config()
        if "dependencies" not in config:
            return

        deps = config["dependencies"]
        if not isinstance(deps, list):
            self.issues["critical"].append(
                "dependencies must be an array of plugin names; Claude Code "
                "rejects any other shape (put version ranges in metadata.json)",
            )
            return

        for dep in deps:
            if not isinstance(dep, str):
                self.issues["warnings"].append(
                    f"dependencies entry {dep!r} should be a plugin name string",
                )

    def _validate_directory_structure(self) -> None:
        """Validate plugin directory structure."""
        config = self._require_config()
        # Check that component directories exist if referenced
        if config.get("skills"):
            if not (self.plugin_path / "skills").exists():
                self.issues["warnings"].append(
                    "Plugin references skills but skills/ directory is missing",
                )

        if config.get("commands"):
            if not (self.plugin_path / "commands").exists():
                self.issues["warnings"].append(
                    "Plugin references commands but commands/ directory is missing",
                )

        if "agents" in config and config.get("agents"):
            if not (self.plugin_path / "agents").exists():
                self.issues["warnings"].append(
                    "Plugin references agents but agents/ directory is missing",
                )

        # Check that component directories are at plugin root, not in .claude-plugin
        for dirname in ["skills", "commands", "agents", "hooks", "workflows"]:
            wrong_location = self.plugin_path / ".claude-plugin" / dirname
            if wrong_location.exists():
                self.issues["critical"].append(
                    f"{dirname}/ should be at plugin root, not inside .claude-plugin/",
                )
                self.issues["info"].append(f"Run: mv .claude-plugin/{dirname} ./")

        # Detect deprecated skills/shared/ directory pattern
        shared_dir = self.plugin_path / "skills" / "shared"
        if shared_dir.exists() and shared_dir.is_dir():
            shared_modules = list(shared_dir.rglob("*.md"))
            if shared_modules:
                self.issues["warnings"].append(
                    f"Deprecated pattern: skills/shared/ directory found with "
                    f"{len(shared_modules)} module(s). Move shared modules into "
                    "skill-specific modules/ directories instead.",
                )

    def _validate_skills(self) -> None:
        """Validate skill files and structure."""
        config = self._require_config()
        if "skills" not in config:
            return

        skills_list = config["skills"]
        if not isinstance(skills_list, list):
            self.issues["warnings"].append(
                "skills should be a JSON list; no skill was validated",
            )
            return

        for skill_path in skills_list:
            if not isinstance(skill_path, str):
                continue
            clean_path = _drop_dot_slash(skill_path)

            # Check for YAML frontmatter
            possible_paths = [
                self.plugin_path / f"{clean_path}.md",
                self.plugin_path / clean_path / "SKILL.md",
            ]

            skill_file = next((p for p in possible_paths if p.exists()), None)

            if skill_file:
                self._validate_skill_file(skill_file, skill_path)

    def _validate_skill_file(self, skill_file: Path, skill_path: str) -> None:
        """Validate individual skill file."""
        try:
            with open(skill_file) as f:
                content = f.read()

            # Check for YAML frontmatter
            if not content.startswith("---"):
                self.issues["warnings"].append(
                    f"Skill {skill_path} should start with YAML frontmatter (---)",
                )
                return

            # Extract frontmatter
            parts = content.split("---", 2)
            if len(parts) < FRONTMATTER_PARTS_MIN:
                self.issues["warnings"].append(
                    f"Skill {skill_path} has incomplete YAML frontmatter",
                )
                return

            # Check for required frontmatter fields
            frontmatter = parts[1]
            if "name:" not in frontmatter:
                self.issues["warnings"].append(
                    f"Skill {skill_path} missing 'name' in frontmatter",
                )
            if "description:" not in frontmatter:
                self.issues["recommendations"].append(
                    f"Skill {skill_path} missing 'description' in frontmatter",
                )

        except Exception as e:
            self.issues["warnings"].append(f"Error validating skill {skill_path}: {e}")

    def _validate_workflows(self) -> None:
        """Validate dynamic-workflow scripts, when the plugin ships any.

        A plugin may ship workflow scripts in ``workflows/`` at its root; the
        directory is discovered by convention, so its absence is not a finding
        and most plugins will never have one.

        Syntax is checked structurally and never by shelling out to
        ``node --check``. A workflow script opens with ``export const meta``
        and ends with a top-level ``return``, which cannot both be legal in an
        ES module, so a correct script is reported as a syntax error by any
        naive check. The runtime extracts ``meta`` and runs the body inside an
        async function.
        """
        workflows_dir = self.plugin_path / "workflows"
        if not workflows_dir.is_dir():
            return

        for script in sorted(workflows_dir.glob("*.js")):
            self._validate_workflow_script(script)

    _META_DECL = re.compile(r"^export\s+const\s+meta\s*=", re.MULTILINE)

    def _validate_workflow_script(self, script: Path) -> None:
        """Check one workflow script's meta block."""
        name = script.name
        try:
            content = script.read_text()
        except OSError as exc:
            self.issues["critical"].append(f"workflows/{name}: cannot be read ({exc})")
            return

        match = self._META_DECL.search(content)
        if match is None:
            self.issues["critical"].append(
                f"workflows/{name}: no `export const meta` declaration, "
                "so the workflow cannot be loaded",
            )
            return

        # Only comments and blank lines may precede it. The runtime tolerates a
        # leading comment block but not a statement.
        preamble = content[: match.start()]
        for line in preamble.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith(("//", "/*", "*", "*/")):
                self.issues["critical"].append(
                    f"workflows/{name}: code precedes `export const meta`; "
                    "meta must be the first statement",
                )
                break

        meta = _extract_object_literal(content, match.end())
        if meta is None:
            self.issues["critical"].append(
                f"workflows/{name}: `meta` is not an object literal",
            )
            return

        for field in ("name", "description"):
            if not re.search(rf"\b{field}\s*:", meta):
                self.issues["critical"].append(
                    f"workflows/{name}: meta is missing `{field}`",
                )

    def _validate_claude_config(self) -> None:
        """Flag a ``claude`` block in plugin.json, which Claude Code ignores.

        ``claude plugin validate`` reports it as an unknown field. The block
        is read from metadata.json instead.
        """
        config = self._require_config()
        if "claude" in config:
            self.issues["warnings"].append(
                "plugin.json 'claude' is not a manifest field and Claude Code "
                "ignores it; move it to .claude-plugin/metadata.json",
            )

    def _print_report(self) -> None:
        """Print validation report."""
        name = self.config.get("name", "unknown") if self.config else "unknown"
        print(f"\n{Colors.BOLD}Plugin Validation Report: {name}{Colors.END}\n")

        # Critical issues
        if self.issues["critical"]:
            print(f"{Colors.RED}{Colors.BOLD}Critical Issues:{Colors.END}")
            for issue in self.issues["critical"]:
                print(f"  {Colors.RED}FAIL{Colors.END} {issue}")
            print()

        # Warnings
        if self.issues["warnings"]:
            print(f"{Colors.YELLOW}{Colors.BOLD}Warnings:{Colors.END}")
            for issue in self.issues["warnings"]:
                print(f"  {Colors.YELLOW}[WARN]{Colors.END} {issue}")
            print()

        # Recommendations
        if self.issues["recommendations"]:
            print(f"{Colors.BLUE}{Colors.BOLD}Recommendations:{Colors.END}")
            for issue in self.issues["recommendations"]:
                print(f"  {Colors.BLUE}→{Colors.END} {issue}")
            print()

        # Info messages
        if self.issues["info"]:
            print(f"{Colors.GREEN}{Colors.BOLD}Info:{Colors.END}")
            for info in self.issues["info"]:
                print(f"  {Colors.GREEN}OK{Colors.END} {info}")
            print()

        # Summary
        if not self.issues["critical"] and not self.issues["warnings"]:
            print(f"{Colors.GREEN}{Colors.BOLD}OK Plugin validation passed{Colors.END}")
        elif self.issues["critical"]:
            print(f"{Colors.RED}{Colors.BOLD}FAIL Plugin validation failed{Colors.END}")
        else:
            print(f"{Colors.YELLOW}{Colors.BOLD}[WARN] Plugin has warnings{Colors.END}")


def main() -> int:
    """Run the plugin validator CLI."""
    if len(sys.argv) < MIN_ARGS:
        print(f"Usage: {sys.argv[0]} <plugin-directory>", file=sys.stderr)
        return 1

    plugin_path = Path(sys.argv[1]).expanduser()

    if not plugin_path.exists():
        print(f"Error: Path does not exist: {plugin_path}", file=sys.stderr)
        return 1

    if not plugin_path.is_dir():
        print(f"Error: Path is not a directory: {plugin_path}", file=sys.stderr)
        return 1

    validator = PluginValidator(plugin_path)
    return validator.validate()


if __name__ == "__main__":
    sys.exit(main())
