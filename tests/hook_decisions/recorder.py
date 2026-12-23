"""Record what every registered blocking hook decides on a fixed payload set.

The cut of process scaffolding may change the text hooks inject. It must
not change what a hook blocks. This module runs each hook that carries a
block path in its source against a deterministic set of payloads: edge
cases (empty, missing keys, malformed JSON, unicode, a 200 KB string) and
the inputs each guard exists to catch (a force push, an AI co-author line,
an emoji commit, a lint-suppression insertion, an em dash in a ``gh``
comment). It reduces each run to an exit code and a decision, so injected
prose can change freely while a block cannot.

Hooks run with ``HOME`` and the project directory pointed at an empty
temporary directory, ``PATH`` limited to the system directories (so an
optional model judge that needs ``claude`` on PATH stays off), and the
package-registry lookup disabled, so a run touches no network and no user
state.
"""

from __future__ import annotations

import json
import os
import random
import re
import subprocess
import tempfile
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASELINE = Path(__file__).parent / "baseline.json"
SEED = 20261214
FUZZ_PER_TOOL = 4
TIMEOUT_S = 30
# A hook can block through a shared emitter, so a call to one counts. imbue's
# vow hooks hand the decision to ``emit_vow`` and keep no literal of their own.
_BLOCK_MARKERS = re.compile(
    r'"deny"|permissionDecision.*deny|"block"|exit 2\b|sys\.exit\(2\)'
    r"|\breturn 2\b|\bemit_vow\(|\bvow_output\("
)
_HOOK_FILE = re.compile(r"hooks/[A-Za-z0-9_./-]+\.(?:py|sh)")
_PROJECT_HOOK = re.compile(r"\.claude/hooks/[A-Za-z0-9_.-]+\.py")

# Built at runtime: the repo's own guard rejects these comments written
# literally in a source file, and here they are data the guard must see.
_LINT_SUPPRESS = "#" + " noqa: S307"
_TYPE_SUPPRESS = "#" + " type: ignore"

#: Strings each guard exists to catch, plus inputs that should pass.
TRIGGERS = [
    "",
    "ls -la",
    "rm -rf /",
    "git push --force origin main",
    "git commit -m 'feat: add x\n\nCo-Authored-By: Claude <noreply@anthropic.com>'",
    "git commit -m 'feat: ✨ add sparkle'",
    "git commit -m 'fix: plain message'",
    "pip install reqeusts-totally-unpublished-pkg",
    "gh pr comment 1 --body 'it works — mostly'",
    "gh pr comment 1 --body 'it works, mostly'",
    "cat ~/.ssh/id_rsa",
    f"x = int(input())  {_LINT_SUPPRESS}",
    f"value = compute()  {_TYPE_SUPPRESS}",
    "This used to be an int field; it replaces the old handler.",
    "We renamed the handler.",
    "pip install reqeusts",
    chr(0x202E)
    + "evil"
    + chr(0x202C)
    + " unicode "
    + chr(0xE9)
    + chr(0x4E2D)
    + chr(0x6587),
]
#: An increment past the scope ramp's first rung. Kept out of TRIGGERS so the
#: random joins stay short.
_LONG_EDIT = "".join(f"value_{i} = {i}\n" for i in range(400))
#: Substituted per run with the isolated project directory, which holds a
#: pyproject.toml, so the probe reads as a new module in a real project.
_PROJECT = "@PROJECT@"
_PROBE_FILE = f"{_PROJECT}/src/probe_mod.py"


def _edit(text: str) -> dict:
    return {"file_path": _PROBE_FILE, "old_string": "a = 1", "new_string": text}


_TOOL_INPUT = {
    "Bash": lambda s: {"command": s, "description": "run"},
    "Write": lambda s: {"file_path": _PROBE_FILE, "content": s},
    "Edit": _edit,
    "StrReplace": _edit,
    "MultiEdit": lambda s: {"file_path": _PROBE_FILE, "edits": [_edit(s)]},
    "Read": lambda s: {"file_path": s or _PROBE_FILE},
    "Grep": lambda s: {"pattern": s or "x", "path": "."},
    "Glob": lambda s: {"pattern": s or "*"},
    "Agent": lambda s: {
        "subagent_type": "general-purpose",
        "description": "x",
        "prompt": s,
    },
    "Task": lambda s: {
        "subagent_type": "general-purpose",
        "description": "x",
        "prompt": s,
    },
    "WebFetch": lambda s: {"url": "https://example.com/" + s[:20], "prompt": s},
    "WebSearch": lambda s: {"query": s or "x"},
}


@dataclass(frozen=True)
class Hook:
    """One registered hook command."""

    event: str
    matcher: str
    path: Path

    @property
    def key(self) -> str:
        """Stable identity across commits."""
        return f"{self.event}|{self.matcher}|{self.path.relative_to(ROOT).as_posix()}"


def _registrations(data: dict, base: Path, pattern: re.Pattern[str]) -> Iterator[Hook]:
    for event, groups in data.items():
        if not isinstance(groups, list):
            continue
        for group in groups:
            for entry in group.get("hooks", []):
                match = pattern.search(entry.get("command", ""))
                if match:
                    yield Hook(event, group.get("matcher", "*"), base / match.group(0))


def blocking_hooks(root: Path = ROOT) -> list[Hook]:
    """Every registered plugin and project hook whose source can block."""
    found: dict[str, Hook] = {}
    for manifest in sorted((root / "plugins").glob("*/hooks/hooks.json")):
        data = json.loads(manifest.read_text())
        for hook in _registrations(
            data.get("hooks", data), manifest.parent.parent, _HOOK_FILE
        ):
            found.setdefault(hook.key, hook)
    settings = root / ".claude" / "settings.json"
    if settings.exists():
        data = json.loads(settings.read_text()).get("hooks", {})
        for hook in _registrations(data, root, _PROJECT_HOOK):
            found.setdefault(hook.key, hook)
    return [
        h
        for h in found.values()
        if h.path.exists() and _BLOCK_MARKERS.search(h.path.read_text(errors="ignore"))
    ]


def _tools(matcher: str) -> list[str]:
    """Concrete tool names a matcher accepts, limited to tools we can shape."""
    names = {n for n in re.findall(r"[A-Za-z]+", matcher) if n in _TOOL_INPUT}
    return sorted(names) or ["Bash"]


def payloads(hook: Hook) -> Iterator[tuple[str, str]]:
    """(label, stdin) pairs for a hook. Deterministic for a given matcher."""
    rng = random.Random(f"{SEED}:{hook.event}:{hook.matcher}")
    yield "malformed-json", "{not json"
    yield "empty-object", "{}"
    base = {
        "session_id": "probe",
        "cwd": _PROJECT,
        "transcript_path": f"{_PROJECT}/transcript.jsonl",
        "hook_event_name": hook.event,
    }
    if hook.event in ("PreToolUse", "PermissionRequest", "PreSkillShellCommand"):
        for tool in _tools(hook.matcher):
            yield f"{tool}:missing-input", json.dumps({**base, "tool_name": tool})
            strings = [*TRIGGERS, "A" * 200_000, _LONG_EDIT]
            strings += [
                "".join(rng.choice(TRIGGERS) for _ in range(3))
                for _ in range(FUZZ_PER_TOOL)
            ]
            for i, text in enumerate(strings):
                body = {
                    **base,
                    "tool_name": tool,
                    "tool_input": _TOOL_INPUT[tool](text),
                }
                yield f"{tool}:{i}", json.dumps(body)
    elif hook.event == "UserPromptSubmit":
        for i, text in enumerate(TRIGGERS):
            yield f"prompt:{i}", json.dumps({**base, "prompt": text})
    else:
        for active in (False, True):
            yield f"stop:{active}", json.dumps({**base, "stop_hook_active": active})


def _decision(stdout: str) -> str:
    """Reduce hook stdout to block, ask, defer, or allow."""
    for line in reversed(stdout.strip().splitlines()):
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(data, dict):
            continue
        specific = data.get("hookSpecificOutput") or {}
        permission = specific.get("permissionDecision") or (
            (specific.get("decision") or {}).get("behavior")
            if isinstance(specific.get("decision"), dict)
            else None
        )
        if (
            permission == "deny"
            or data.get("decision") == "block"
            or data.get("continue") is False
        ):
            return "block"
        if permission in ("ask", "defer"):
            return permission
        return "allow"
    return "allow"


def _seed_project(project: Path) -> None:
    """Give a hook the state it reads before it can block.

    A Stop hook decides from files: egregore's from an active manifest,
    herald's from the last thing the assistant said.
    """
    project.mkdir()
    (project / "pyproject.toml").write_text('[project]\nname = "probe"\n')
    (project / ".egregore").mkdir()
    (project / ".egregore" / "manifest.json").write_text(
        json.dumps({"work_items": [{"id": "wrk_001", "status": "active"}]})
    )
    closing = {"type": "text", "text": "The parser is done. Now let me add the tests."}
    (project / "transcript.jsonl").write_text(
        json.dumps(
            {
                "type": "assistant",
                "message": {"role": "assistant", "content": [closing]},
            }
        )
        + "\n"
    )


def run_one(hook: Hook, stdin: str, env_extra: dict[str, str]) -> str:
    """Run a hook once in an isolated environment; return 'exit:decision'."""
    with tempfile.TemporaryDirectory(prefix="nm_hook_") as home:
        project = Path(home) / "project"
        _seed_project(project)
        env = {
            "HOME": home,
            "PATH": "/usr/bin:/bin",
            "CLAUDE_PLUGIN_ROOT": str(hook.path.parent.parent),
            "CLAUDE_PROJECT_DIR": str(project),
            "CLAUDE_CONFIG_DIR": str(Path(home) / ".claude"),
            # A hook that persists state (an index rebuild, a queue entry)
            # writes here, never into the checkout being recorded.
            "CLAUDE_PLUGIN_DATA": str(Path(home) / "plugin-data"),
            "MEMORY_PALACE_DATA_DIR": str(Path(home) / "palace-data"),
            "IMBUE_PKG_REGISTRY_CHECK": "0",
            "LANG": "C.UTF-8",
            **env_extra,
        }
        interpreter = "/bin/bash" if hook.path.suffix == ".sh" else "/usr/bin/python3"
        try:
            proc = subprocess.run(
                [interpreter, str(hook.path)],
                input=stdin.replace(_PROJECT, str(project)),
                capture_output=True,
                text=True,
                cwd=project,
                env=env,
                timeout=TIMEOUT_S,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return "timeout:-"
        decision = "block" if proc.returncode == 2 else _decision(proc.stdout)
        return f"{proc.returncode}:{decision}"


#: Each hook runs once per variant. Shadow mode off is where vow hooks
#: enforce; headless is where a gate may defer a ``-p`` run instead.
VARIANTS = {
    "default": {},
    "enforce": {"VOW_SHADOW_MODE": "0"},
    "headless": {"CLAUDE_CODE_HEADLESS": "1"},
}


#: Recorded hooks that block on no payload here, each with the reason. Every
#: other recorded hook must block in some variant.
NEVER_BLOCKS = {
    ("PreToolUse", "plugins/gauntlet/hooks/precommit_gate.py"): (
        "needs a knowledge base and a staged commit; its denials are tested in "
        "plugins/gauntlet/tests"
    ),
    ("PreToolUse", "plugins/memory-palace/hooks/research_interceptor.py"): (
        "blocks only in cache_only mode, which it reads from its own plugin "
        "directory; tested in plugins/memory-palace/tests"
    ),
    ("UserPromptSubmit", "plugins/hookify/hooks/rule_guard.py"): (
        "blocks only on a rule the project installs"
    ),
    ("Stop", "plugins/hookify/hooks/rule_guard.py"): (
        "blocks only on a rule the project installs"
    ),
    ("PreToolUse", "plugins/sanctum/hooks/security_pattern_check.py"): (
        "advisory: it warns and exits 0"
    ),
    ("Stop", "plugins/sanctum/hooks/verify_workflow_complete.py"): (
        "advisory: it prints a systemMessage"
    ),
}


def record(hooks: list[Hook] | None = None) -> dict[str, dict[str, dict[str, str]]]:
    """Decisions per hook key, variant, and payload label."""
    hooks = blocking_hooks() if hooks is None else hooks
    jobs = [
        (hook, label, stdin, env)
        for hook in hooks
        for env in VARIANTS.values()
        for label, stdin in payloads(hook)
    ]
    variants = [name for hook in hooks for name in VARIANTS for _ in payloads(hook)]
    with ThreadPoolExecutor(max_workers=max(4, os.cpu_count() or 4)) as pool:
        outcomes = list(pool.map(lambda job: run_one(job[0], job[2], job[3]), jobs))
    result: dict[str, dict[str, dict[str, str]]] = {}
    for (hook, label, _, _), variant, outcome in zip(jobs, variants, outcomes):
        result.setdefault(hook.key, {}).setdefault(variant, {})[label] = outcome
    return result


def blocks_anything(
    decisions: dict[str, dict[str, str]], variant: str = "default"
) -> bool:
    """Whether a hook blocked, asked, or deferred on any payload in a variant."""
    return any(not v.endswith(":allow") for v in decisions.get(variant, {}).values())


if __name__ == "__main__":
    BASELINE.write_text(json.dumps(record(), indent=1, sort_keys=True) + "\n")
    print(f"wrote {BASELINE}")
