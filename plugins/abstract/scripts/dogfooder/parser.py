"""Makefile parsing and target analysis for the dogfooder package."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, cast

import yaml


def load_target_catalog() -> dict[str, Any]:
    """Load the Makefile target catalog from YAML data.

    Returns:
        Dictionary containing essential_targets, recommended_targets,
        convenience_targets, and skip_dirs lists.

    """
    # When imported as a package, __file__ is dogfooder/parser.py,
    # so we go up two levels to reach the plugin root, then into data/.
    script_dir = Path(__file__).parent.parent
    catalog_path = script_dir.parent / "data" / "makefile_target_catalog.yaml"

    with catalog_path.open(encoding="utf-8") as f:
        catalog = yaml.safe_load(f)
        return cast("dict[str, Any]", catalog)


class DocumentationCommandExtractor:
    """Extract documented commands from READMEs and documentation."""

    # Pattern for slash commands in documentation
    # A command may carry its plugin's namespace (`/plugin:cmd`). The
    # namespace is captured on its own so the command name is the part
    # after the colon, and the caller can tell one plugin's command from
    # another's.
    _SLASH = r"/(?:(?P<ns>[\w-]+):)?(?P<cmd>[\w-]+)"
    COMMAND_PATTERNS = [
        rf"`{_SLASH}(?:\s+(?P<args>[^\n`]+))?`",  # `/-command args`
        rf"```bash\s*{_SLASH}(?P<args>[^\n]*)",  # Code blocks with /-commands
        rf"^\s*{_SLASH}",  # Lines starting with /-command
        rf"\[\\\?`{_SLASH}",  # Escaped commands
    ]

    # Pattern for CLI tool invocations
    CLI_PATTERNS = [
        r"`claude\s+([^\n`]+)`",  # `claude command args`
        r"```bash\s+claude\s+([^\n]+)",  # Code blocks
    ]

    def __init__(self, root_dir: Path):
        self.root_dir = root_dir

    def extract_from_file(self, filepath: Path) -> list[dict[str, Any]]:
        """Extract commands from a single file."""
        commands = []
        seen: set[tuple[str, int, str]] = set()  # (command/invocation, line, type)
        content = filepath.read_text()

        # Extract slash commands
        for pattern in self.COMMAND_PATTERNS:
            for match in re.finditer(pattern, content, re.MULTILINE):
                cmd = match.group("cmd")
                args = match.groupdict().get("args") or ""
                line_num = content[: match.start()].count("\n") + 1
                cmd_key = (cmd, line_num, "slash-command")

                if cmd_key not in seen:
                    seen.add(cmd_key)
                    commands.append(
                        {
                            "type": "slash-command",
                            "command": cmd,
                            "namespace": match.group("ns"),
                            "args": args.strip() if args else "",
                            "source": str(filepath.relative_to(self.root_dir)),
                            "line": line_num,
                        }
                    )

        # Extract CLI invocations
        for pattern in self.CLI_PATTERNS:
            for match in re.finditer(pattern, content, re.MULTILINE):
                invocation = match.group(1)
                line_num = content[: match.start()].count("\n") + 1
                inv_key = (invocation.strip(), line_num, "cli-invocation")

                if inv_key not in seen:
                    seen.add(inv_key)
                    commands.append(
                        {
                            "type": "cli-invocation",
                            "invocation": invocation.strip(),
                            "source": str(filepath.relative_to(self.root_dir)),
                            "line": line_num,
                        }
                    )

        return commands


class MakefileAnalyzer:
    """Analyze existing Makefile targets."""

    def __init__(self, makefile_path: Path):
        self.makefile_path = makefile_path
        self.targets = self._parse_targets()

    def _parse_targets(self) -> dict[str, dict[str, Any]]:
        """Parse targets from Makefile."""
        targets: dict[str, dict[str, Any]] = {}

        if not self.makefile_path.exists():
            return targets

        content = self.makefile_path.read_text()

        # Find target definitions
        for match in re.finditer(r"^([a-zA-Z][\w-]*)\s*:", content, re.MULTILINE):
            target_name = match.group(1)
            line_num = content[: match.start()].count("\n") + 1

            # Extract description (## comment)
            line_start = content.rfind("\n", 0, match.start()) + 1
            line_end = content.find("\n", match.start())
            line_content = content[line_start:line_end]
            description = ""

            desc_match = re.search(r"##\s*(.+)", line_content)
            if desc_match:
                description = desc_match.group(1)

            targets[target_name] = {
                "name": target_name,
                "line": line_num,
                "description": description,
            }

        return targets

    def get_missing_targets(self, required_targets: set[str]) -> set[str]:
        """Return required targets absent, or present only as the exit-1 stub.

        The generator writes ``test-<cmd>`` as a recipe that fails by
        design; counting it as coverage reported a command as tested.
        """
        covered = {
            name
            for name, target in self.targets.items()
            if not target["description"].startswith("No automated test for")
        }
        return required_targets - covered
