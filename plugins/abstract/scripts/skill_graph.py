"""Skill graph extractor for the claude-night-market marketplace.

Builds a directed graph of `Skill(plugin:name)` references across all SKILL.md
files in a plugins tree. Surfaces hubs (high inbound), orchestrators (high
outbound), and isolates (zero degree).

Used by `abstract:skill-graph-audit` (the skill wrapper) and any tooling
that needs the marketplace federation graph.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import yaml as _yaml  # type: ignore[import-untyped]  # PyYAML ships no type stubs in dev deps
except ImportError:  # pragma: no cover - PyYAML is in dev deps
    _yaml = None  # type: ignore[assignment]  # None sentinel: callers branch on `_yaml is None`

# Matches Skill(plugin:name) and Skill(name) anywhere in text.
_SKILL_REF_RE = re.compile(r"Skill\(\s*([a-zA-Z0-9_-]+)(?::([a-zA-Z0-9_-]+))?\s*\)")

# Matches a kebab-case bare skill name (no path separators, no extension).
_BARE_SKILL_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]*$")

# Frontmatter array fields whose entries are skill references.
#
# `dependencies:` lists sibling skill references. Bare names resolve to the
# same-plugin skill (the canonical declaration used by hubs like
# archetypes:architecture-paradigms and tome:research).
#
# `modules:` lists local module file basenames within the skill's own
# directory (e.g. `modules/tdd-methodology.md`). Bare names are NEVER
# skill references in this field. Only fully-qualified `plugin:name`
# entries count, which is rare but legal.
# Map of frontmatter field -> whether bare names resolve to skill refs.
# `dependencies:` allows bare names (sibling-skill shorthand).
# `modules:` only counts fully-qualified `plugin:name` entries.
# `orchestrates:` is the hub spelling of the same claim: tome:research
# and pensive:unified-review list the skills they dispatch under it
# rather than under `dependencies:`. Both declare "this skill loads that
# one", and only the verb differs. Reading one and not the other left every
# skill a hub drives counted as an uncalled library.
_FRONTMATTER_DEP_FIELDS: tuple[tuple[str, bool], ...] = (
    ("dependencies", True),
    ("orchestrates", True),
    ("modules", False),
)

# Valid values for the `role:` frontmatter field, per the taxonomy in
# docs/skill-integration-guide.md#skill-role-taxonomy.
VALID_ROLES = frozenset({"entrypoint", "library", "hook-target"})


@dataclass(frozen=True)
class SkillNode:
    """A skill in the marketplace graph.

    `role` reflects the taxonomy in
    docs/skill-integration-guide.md#skill-role-taxonomy:
    `entrypoint` (user-invoked), `library` (loaded by other skills),
    or `hook-target` (invoked by hooks). Empty string means unset:
    legacy skills that predate the role: convention.
    """

    plugin: str
    name: str
    path: Path
    description: str = ""
    role: str = ""
    # Raw SKILL.md text, read once by _discover_skills so that reference
    # extraction does not re-read every file (three reads per skill before).
    text: str = ""
    # Parsed frontmatter, kept so the audit does not reparse it per check.
    frontmatter: dict[str, Any] = field(default_factory=dict, compare=False)

    def __str__(self) -> str:
        """Return the canonical 'plugin:name' identifier."""
        return f"{self.plugin}:{self.name}"


@dataclass
class SkillGraph:
    """Directed graph of skills and their Skill() references.

    The four collections (``nodes``, ``edges``, ``outbound``,
    ``inbound``) are mutually consistent: every key in ``outbound``
    appears in ``nodes``, every ``(a, b)`` in ``edges`` corresponds
    to ``b in outbound[a]`` and ``a in inbound[b]``. I14 (PR #470
    review): prefer the ``add_node`` / ``add_edge`` mutators below
    over direct collection mutation. They update all four fields in
    lockstep so a misplaced ``.add()`` cannot desynchronise the
    invariant. Direct attribute access is preserved for read-only
    consumers (``hubs``, ``isolates``, ``dangling`` walks) and for
    legacy call sites. New code should use the mutators.
    """

    nodes: dict[str, SkillNode] = field(default_factory=dict)
    edges: set[tuple[str, str]] = field(default_factory=set)
    # outbound[src] -> set of dst node keys
    outbound: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    # inbound[dst] -> set of src node keys
    inbound: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))

    def add_node(self, node: SkillNode) -> None:
        """Register a node. Idempotent."""
        self.nodes[str(node)] = node

    def add_edge(self, src_key: str, dst_key: str) -> None:
        """Add a directed edge maintaining all four collections in lockstep.

        Skips no-op self-edges. Endpoints are NOT auto-registered.
        Callers should ``add_node`` for any endpoint they intend to
        also be a node, but dangling endpoints are intentional (the
        ``dangling`` audit identifies them).
        """
        if src_key == dst_key:
            return
        self.edges.add((src_key, dst_key))
        self.outbound[src_key].add(dst_key)
        self.inbound[dst_key].add(src_key)


def extract_skill_references(skill_md: Path) -> set[tuple[str | None, str]]:
    """Extract all Skill() references from a SKILL.md file.

    Returns a set of (plugin, name) tuples. plugin is None for unqualified refs.
    Self-references (a skill referencing itself in examples) are not filtered
    here. The caller decides.
    """
    return _refs_from_text(skill_md.read_text(encoding="utf-8", errors="replace"))


def _refs_from_text(text: str) -> set[tuple[str | None, str]]:
    """Extract Skill() references from already-read SKILL.md text."""
    refs: set[tuple[str | None, str]] = set()
    for match in _SKILL_REF_RE.finditer(text):
        first, second = match.group(1), match.group(2)
        if second:
            # plugin:name form
            refs.add((first, second))
        else:
            # unqualified form
            refs.add((None, first))
    return refs


_FRONTMATTER_BLOCK_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)


def _parse_frontmatter(text: str) -> dict[str, Any]:
    """Parse a SKILL.md YAML frontmatter block to a dict.

    Returns {} on missing or malformed frontmatter so callers can treat
    absence and parse failure uniformly. PyYAML is required (declared in
    plugins/abstract/scripts deps). The import-time fallback path keeps
    the script importable in environments without it.

    ``abstract.frontmatter.FrontmatterProcessor`` is the plugin's parser,
    and this copy is deliberate: pre-commit runs this script through
    ``scripts/check_skill_graph_drift.py`` under the system ``python3``,
    which may lack PyYAML, and ``abstract.frontmatter`` imports it
    unconditionally.
    """
    m = _FRONTMATTER_BLOCK_RE.match(text)
    if not m:
        return {}
    if _yaml is None:
        return {}
    try:
        # libyaml's loader when built in: same safe subset, several times faster.
        if hasattr(_yaml, "CSafeLoader"):
            data = _yaml.load(m.group(1), Loader=_yaml.CSafeLoader)
        else:
            data = _yaml.safe_load(m.group(1))
    except _yaml.YAMLError as exc:
        print(
            f"skill_graph: malformed YAML frontmatter ({exc})",
            file=sys.stderr,
        )
        return {}
    return data if isinstance(data, dict) else {}


def _is_local_module_path(item: str) -> bool:
    """True if a frontmatter list entry is a local file path, not a skill ref.

    `modules:` entries like `modules/usage.md` are local files and must
    not produce phantom edges. Anything containing a path separator or a
    file extension qualifies.
    """
    return "/" in item or item.endswith(".md")


def _resolve_dep_to_skill_ref(
    item: Any, default_plugin: str, *, allow_bare: bool
) -> tuple[str, str] | None:
    """Map a frontmatter dep entry to a (plugin, name) tuple, or None.

    Accepts Any because YAML frontmatter can produce non-string list
    entries (ints, nested dicts) when authors mistype. The function
    coerces gracefully rather than raising.

    `allow_bare` distinguishes how to interpret bare-name entries:
    - True (used for `dependencies:`): bare name -> (default_plugin, name),
      the canonical sibling-skill declaration.
    - False (used for `modules:`): bare names refer to local module files,
      not skills. Only fully-qualified `plugin:name` entries count.

    Rules:
    - `plugin:name` form -> (plugin, name) regardless of allow_bare
    - bare kebab-case name -> (default_plugin, name) iff allow_bare
    - file-path-shaped entry -> None (local module file, not a skill)
    - anything else (non-string, whitespace, malformed) -> None
    """
    # Reject early for non-string, empty, or path-shaped entries.
    if not isinstance(item, str):
        return None
    stripped = item.strip()
    if not stripped or _is_local_module_path(stripped):
        return None
    # Qualified plugin:name form takes precedence and works in any field.
    if ":" in stripped:
        plugin, _, name = stripped.partition(":")
        plugin, name = plugin.strip(), name.strip()
        return (plugin, name) if (plugin and name) else None
    # Bare names only count where the field's semantics permit them.
    if allow_bare and _BARE_SKILL_NAME_RE.match(stripped):
        return (default_plugin, stripped)
    return None


def _fm_refs(fm: dict[str, Any], default_plugin: str) -> set[tuple[str, str]]:
    """Extract skill references declared in frontmatter dep arrays.

    Two fields contribute, with different bare-name semantics:

    - `dependencies:` -- bare names resolve to same-plugin sibling skills
      (the canonical hub-loads-sibling pattern).
    - `modules:` -- bare names refer to local module file basenames in
      the skill's own ``modules/`` directory and are NOT skill refs.
      Only fully-qualified ``plugin:name`` entries in this field
      contribute edges.

    File-path entries (e.g. ``modules/usage.md``) are filtered out
    everywhere.
    """
    refs: set[tuple[str, str]] = set()
    for field_name, allow_bare in _FRONTMATTER_DEP_FIELDS:
        items = fm.get(field_name) or []
        if not isinstance(items, list):
            continue
        for item in items:
            resolved = _resolve_dep_to_skill_ref(
                item, default_plugin, allow_bare=allow_bare
            )
            if resolved is not None:
                refs.add(resolved)
    return refs


def _discover_skills(plugins_root: Path) -> list[SkillNode]:
    """Find all SKILL.md files under plugins_root and build SkillNodes."""
    nodes: list[SkillNode] = []
    for skill_md in plugins_root.glob("*/skills/*/SKILL.md"):
        # The glob fixes the shape: (<plugin>, "skills", <name>, "SKILL.md").
        plugin, _, name, _ = skill_md.relative_to(plugins_root).parts
        text = skill_md.read_text(encoding="utf-8", errors="replace")
        fm = _parse_frontmatter(text)
        # frontmatter name overrides directory name if present
        fm_name = str(fm.get("name") or "") or name
        description = str(fm.get("description") or "")
        role = str(fm.get("role") or "")
        if role and role not in VALID_ROLES:
            role = ""  # ignore unknown role values rather than error
        nodes.append(
            SkillNode(
                plugin=plugin,
                name=fm_name,
                path=skill_md,
                description=description,
                role=role,
                text=text,
                frontmatter=fm,
            )
        )
    return nodes


def build_graph(plugins_root: Path) -> SkillGraph:
    """Build the skill graph from a plugins root directory.

    Edges come from two sources:

    1. Inline `Skill(plugin:name)` invocations in SKILL.md prose (the
       canonical runtime call site).
    2. Frontmatter `dependencies:` and `modules:` arrays (the canonical
       declarative dependency, used by hubs that load siblings without
       inline calls).

    Both forms produce the same edge shape. Consumers (hubs, isolates,
    dangling-ref classification) do not need to distinguish them.
    """
    graph = SkillGraph()
    nodes = _discover_skills(plugins_root)
    for node in nodes:
        graph.add_node(node)

    for node in nodes:
        src_key = str(node)
        # Inline Skill() refs, from the text _discover_skills already read.
        inline_refs = _refs_from_text(node.text)
        # Frontmatter declarative deps. Bare names resolve to same-plugin.
        fm_refs = _fm_refs(node.frontmatter, default_plugin=node.plugin)
        # Merge: inline refs may have None plugin (unqualified, ignored
        # below). Frontmatter refs always have a concrete plugin.
        all_refs: set[tuple[str | None, str]] = set(inline_refs)
        all_refs.update(fm_refs)
        for plugin, name in all_refs:
            if plugin is None:
                continue  # skip unqualified inline refs
            graph.add_edge(src_key, f"{plugin}:{name}")
    return graph


def _rank(adjacency: dict[str, set[str]], top_n: int) -> list[tuple[str, int]]:
    """Return top-N keys by neighbour count, descending, ties by key."""
    counts = [(key, len(neighbours)) for key, neighbours in adjacency.items()]
    counts.sort(key=lambda x: (-x[1], x[0]))
    return counts[:top_n]


def rank_hubs(graph: SkillGraph, top_n: int = 10) -> list[tuple[str, int]]:
    """Return top-N skills by inbound reference count, descending."""
    return _rank(graph.inbound, top_n)


def rank_orchestrators(graph: SkillGraph, top_n: int = 10) -> list[tuple[str, int]]:
    """Return top-N skills by outbound reference count, descending."""
    return _rank(graph.outbound, top_n)


def detect_isolates(graph: SkillGraph) -> list[str]:
    """Return skills with no entry path of any kind.

    Per the taxonomy in
    docs/skill-integration-guide.md#skill-role-taxonomy, an isolate is a
    skill with zero inbound, zero outbound, AND no declared role. Skills
    that declare role: library / entrypoint / hook-target have a known
    entry path and are reported in their own bins (uncalled_libraries
    and classify_by_role) rather than conflated with genuine orphans.

    Sorted alphabetically for deterministic output.
    """
    isolates = []
    for key, node in graph.nodes.items():
        if node.role:
            continue  # role-declared skills are not legacy isolates
        if not graph.inbound.get(key) and not graph.outbound.get(key):
            isolates.append(key)
    return sorted(isolates)


def detect_uncalled_libraries(graph: SkillGraph) -> list[str]:
    """Return library skills (`role: library`) with zero inbound edges.

    A library exists to be loaded by other skills. Zero inbound is a
    legitimate smell signal: either the library is genuinely dead,
    or its callers load it through a path the audit cannot see (in
    which case the caller should declare the dep in frontmatter).

    Sorted alphabetically for deterministic output.
    """
    uncalled = [
        key
        for key, node in graph.nodes.items()
        if node.role == "library" and not graph.inbound.get(key)
    ]
    return sorted(uncalled)


# shared-utility-consumer-rule.md: names that claim a utility role, the
# consumers such a skill must earn, and the grace period to earn them in.
_UTILITY_NAME = re.compile(r"(-core|-shared|-patterns)$|^shared-")
# archetypes' paradigm skills carry the paradigm's own name ("Functional
# Core"), which is not a claim to be shared scaffolding.
_PARADIGM_PREFIX = "architecture-paradigm-"
MIN_UTILITY_CONSUMERS = 2
UTILITY_GRACE_DAYS = 30


# --follow walks the whole history for one path; a pre-commit run must
# not wait on it indefinitely.
GIT_TIMEOUT_S = 30


def _git_added_at(skill_md: Path) -> datetime | None:
    """When git first saw ``skill_md``, or None when git cannot say.

    A refusal (not a repository, dubious ownership) or a missing binary is
    reported on stderr: either one would otherwise look like a skill git
    has no history for.
    """
    try:
        log = subprocess.run(
            [
                "git",
                "log",
                "--diff-filter=A",
                "--follow",
                "--format=%ct",
                "--",
                skill_md.name,
            ],
            cwd=skill_md.parent,
            capture_output=True,
            text=True,
            check=False,
            timeout=GIT_TIMEOUT_S,
        )
    except FileNotFoundError:
        sys.stderr.write("skill_graph: git unavailable; skill ages are unknown\n")
        return None
    except subprocess.TimeoutExpired:
        sys.stderr.write(f"skill_graph: git log timed out for {skill_md}\n")
        return None
    if log.returncode != 0:
        sys.stderr.write(f"skill_graph: git log failed: {log.stderr.strip()}\n")
        return None
    added = log.stdout.split()
    if not added:
        return None
    return datetime.fromtimestamp(int(added[-1]), tz=timezone.utc)


def detect_unearned_utilities(
    graph: SkillGraph,
    plugins_root: Path,
    added_at: Callable[[Path], datetime | None] = _git_added_at,
    now: datetime | None = None,
) -> list[str]:
    """Return utility-named skills past their grace period with too few consumers.

    A consumer is a skill whose ``Skill()`` reference or frontmatter
    dependency names it, or a command or agent file that mentions
    ``plugin:name``. A skill whose frontmatter carries
    ``fold_back_exception`` has a documented second-consumer plan and is
    skipped. One with no recorded add date is skipped too: its age is
    unknown, not old.
    """
    if _yaml is None:
        # Frontmatter dependencies are most of the inbound edges, so
        # without PyYAML every utility would look unconsumed.
        return []
    now = now or datetime.now(timezone.utc)
    prose = [
        path.read_text(encoding="utf-8", errors="replace")
        for kind in ("commands", "agents")
        for path in plugins_root.glob(f"*/{kind}/*.md")
    ]
    unearned = []
    undated = 0
    for key, node in graph.nodes.items():
        if not _UTILITY_NAME.search(node.name) or node.name.startswith(
            _PARADIGM_PREFIX
        ):
            continue
        if "fold_back_exception" in node.frontmatter:
            continue
        # Count consumers before dating: git log --follow is the costly
        # step, and a skill with enough consumers passes at any age.
        mention = re.compile(rf"(?<![\w-]){re.escape(key)}(?![\w-])")
        consumers = len(graph.inbound.get(key, ())) + sum(
            1 for text in prose if mention.search(text)
        )
        if consumers >= MIN_UTILITY_CONSUMERS:
            continue
        added = added_at(node.path)
        if added is None:
            undated += 1
            continue
        if (now - added).days >= UTILITY_GRACE_DAYS:
            unearned.append(key)
    if undated:
        sys.stderr.write(
            f"skill_graph: {undated} utility-named skill(s) not judged: "
            "git gave no add date\n"
        )
    return sorted(unearned)


def classify_by_role(graph: SkillGraph) -> dict[str, list[str]]:
    """Bin skills by declared role, with `unset` for legacy skills.

    Returns a dict with keys `entrypoint`, `library`, `hook-target`, and
    `unset`. Each value is an alphabetically-sorted list of skill keys.
    Useful for role-specific quality thresholds and per-role reporting.
    """
    bins: dict[str, list[str]] = {role: [] for role in VALID_ROLES}
    bins["unset"] = []
    for key, node in graph.nodes.items():
        bin_key = node.role if node.role in VALID_ROLES else "unset"
        bins[bin_key].append(key)
    for skills in bins.values():
        skills.sort()
    return bins


# Plugins that exist in the marketplace ecosystem but are not in this repo.
# References to these are external and should not be flagged as bugs.
KNOWN_EXTERNAL_PLUGINS = frozenset(
    {
        "superpowers",
        "superpowers-chrome",
        "superpowers-developing-for-claude-code",
        "superpowers-lab",
        "elements-of-style",
        "claude-md-management",
        "code-review-mode",
        "code-simplifier",
        "documentation-mode",
        "feature-dev",
        "frontend-design",
        "interface-design",
        "plugin-dev",
        "plugin-developer",
        "pr-review-toolkit",
        "ralph-wiggum",
    }
)

# Patterns indicating template placeholder text (not a real reference).
# Matches both suffix forms (`-NAME`) and bare placeholder words (`name`).
_PLACEHOLDER_RE = re.compile(
    r"(?:-(NAME|FOO|BAR|XXX|TODO|EXAMPLE)$)|^(name|skill-name|plugin-name)$"
)


def _is_placeholder(plugin: str, name: str) -> bool:
    """True if either side of the reference looks like template text."""
    if _PLACEHOLDER_RE.search(name) or _PLACEHOLDER_RE.search(plugin):
        return True
    return plugin.lower() in {"plugin", "your-plugin"}


def classify_dangling_refs(
    graph: SkillGraph,
) -> dict[str, list[tuple[str, str]]]:
    """Classify dangling references into bug, external, or placeholder.

    Returns a dict with keys 'bugs', 'external', 'placeholders'.
    """
    bugs: list[tuple[str, str]] = []
    external: list[tuple[str, str]] = []
    placeholders: list[tuple[str, str]] = []
    for src, dst in sorted(graph.edges):
        if dst in graph.nodes:
            continue
        plugin, _, name = dst.partition(":")
        if _is_placeholder(plugin, name):
            placeholders.append((src, dst))
        elif plugin in KNOWN_EXTERNAL_PLUGINS:
            external.append((src, dst))
        else:
            bugs.append((src, dst))
    return {"bugs": bugs, "external": external, "placeholders": placeholders}


def generate_report(plugins_root: Path, top_n: int = 10) -> dict:
    """Generate a report dict suitable for JSON serialization."""
    graph = build_graph(plugins_root)
    classified = classify_dangling_refs(graph)
    by_role = classify_by_role(graph)
    uncalled_libs = detect_uncalled_libraries(graph)
    unearned = detect_unearned_utilities(graph, plugins_root)
    return {
        "marketplace": str(plugins_root),
        "totals": {
            "skills": len(graph.nodes),
            "edges": len(graph.edges),
            "isolates": len(detect_isolates(graph)),
            "uncalled_libraries": len(uncalled_libs),
            "dangling_bugs": len(classified["bugs"]),
            "dangling_external": len(classified["external"]),
            "dangling_placeholders": len(classified["placeholders"]),
            "role_entrypoint": len(by_role["entrypoint"]),
            "role_library": len(by_role["library"]),
            "role_hook_target": len(by_role["hook-target"]),
            "role_unset": len(by_role["unset"]),
        },
        "hubs": [{"skill": k, "inbound": n} for k, n in rank_hubs(graph, top_n)],
        "orchestrators": [
            {"skill": k, "outbound": n} for k, n in rank_orchestrators(graph, top_n)
        ],
        "isolates": detect_isolates(graph),
        "uncalled_libraries": uncalled_libs,
        "unearned_utilities": unearned,
        "by_role": by_role,
        "dangling_refs": {
            "bugs": [{"source": s, "target": t} for s, t in classified["bugs"]],
            "external": [{"source": s, "target": t} for s, t in classified["external"]],
            "placeholders": [
                {"source": s, "target": t} for s, t in classified["placeholders"]
            ],
        },
    }


def _append_section(lines: list[str], header: str, items: list[str]) -> None:
    """Append a blank line, ``header`` and indented ``items``, if any."""
    if not items:
        return
    lines.append("")
    lines.append(header)
    lines.extend(f"  {item}" for item in items)


def _format_text_report(report: dict) -> str:
    """Render a JSON-shaped report as a human-readable text block."""
    lines: list[str] = []
    t = report["totals"]
    lines.append(f"Marketplace: {report['marketplace']}")
    lines.append(
        f"  Skills: {t['skills']} | Edges: {t['edges']} | "
        f"Isolates: {t['isolates']} | "
        f"Uncalled libraries: {t['uncalled_libraries']} | "
        f"Dangling: {t['dangling_bugs']} bugs, "
        f"{t['dangling_external']} external, "
        f"{t['dangling_placeholders']} placeholders"
    )
    lines.append(
        f"  Roles: {t['role_entrypoint']} entrypoint | "
        f"{t['role_library']} library | "
        f"{t['role_hook_target']} hook-target | "
        f"{t['role_unset']} unset"
    )
    lines.append("")
    lines.append("Top hubs (inbound references):")
    for h in report["hubs"]:
        lines.append(f"  {h['skill']:50s} <- {h['inbound']}")
    lines.append("")
    lines.append("Top orchestrators (outbound references):")
    for o in report["orchestrators"]:
        lines.append(f"  {o['skill']:50s} -> {o['outbound']}")
    isolates = report["isolates"]
    _append_section(lines, f"Isolates -- no entry path ({len(isolates)}):", isolates)
    uncalled = report["uncalled_libraries"]
    _append_section(
        lines,
        f"Uncalled libraries -- role: library, zero inbound ({len(uncalled)}):",
        uncalled,
    )
    unearned = report["unearned_utilities"]
    _append_section(
        lines,
        f"Utility skills short of {MIN_UTILITY_CONSUMERS} consumers after "
        f"{UTILITY_GRACE_DAYS} days ({len(unearned)}):",
        unearned,
    )
    bugs = report["dangling_refs"]["bugs"]
    _append_section(
        lines,
        f"Dangling references -- BUGS ({len(bugs)}):",
        [f"{d['source']} -> {d['target']}" for d in bugs],
    )
    ext = report["dangling_refs"]["external"]
    _append_section(
        lines,
        f"Dangling references -- external plugins ({len(ext)}):",
        [f"{d['source']} -> {d['target']}" for d in ext],
    )
    return "\n".join(lines)


def main() -> int:
    """CLI entry point: emit a graph report for a plugins tree."""
    if _yaml is None:
        print(
            "skill_graph: PyYAML is missing, so frontmatter dependencies are "
            "skipped and the graph is incomplete. Run it with "
            "`uv run --with pyyaml python`.",
            file=sys.stderr,
        )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--plugins-root",
        type=Path,
        default=Path("plugins"),
        help="Root directory containing plugin folders (default: plugins)",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=10,
        help="Top N for hubs/orchestrators (default: 10)",
    )
    parser.add_argument(
        "--format",
        choices=["json", "text"],
        default="text",
        help="Output format (default: text)",
    )
    parser.add_argument("--output", type=Path, help="Write to file instead of stdout")
    args = parser.parse_args()

    report = generate_report(args.plugins_root, top_n=args.top_n)

    if args.format == "json":
        out = json.dumps(report, indent=2, default=str)
    else:
        out = _format_text_report(report)

    if args.output:
        args.output.write_text(out)
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
