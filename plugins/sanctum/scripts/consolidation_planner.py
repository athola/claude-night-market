#!/usr/bin/env python3
"""Consolidation Planner: Phase 1 triage for doc consolidation.

Finds untracked report-style markdown, splits it into sections, and
routes each section to an existing doc, without calling a model. Phase 2,
the merge, is left to the session.

Usage:
    python consolidation_planner.py scan [--repo-path PATH]
    python consolidation_planner.py analyze FILE [FILE...]
    python consolidation_planner.py plan FILE [--docs-dir PATH] [--json]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

MAX_PREVIEW_LINES = 100
SUPPORTING_THRESHOLD = 2
HIGH_SCORE_THRESHOLD = 2
CONTENT_HIGH_LEN = 500
CONTENT_LOW_LEN = 200
CONTENT_OVERVIEW_LEN = 300
RELEVANCE_MIN_SCORE = 0.5

# Standard locations to exclude from candidate detection
STANDARD_LOCATIONS = {
    "docs/",
    "skills/",
    "modules/",
    "commands/",
    "agents/",
    ".github/",
    "tests/",
    "src/",
}

# Standard file names to exclude
STANDARD_NAMES = {
    "README.md",
    "README",
    "LICENSE.md",
    "LICENSE",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "HISTORY.md",
    "SECURITY.md",
    "CODE_OF_CONDUCT.md",
}

# ALL_CAPS patterns that indicate LLM reports
REPORT_PATTERNS = [
    r".*_REPORT\.md$",
    r".*_ANALYSIS\.md$",
    r".*_REVIEW\.md$",
    r".*_FINDINGS\.md$",
    r".*_AUDIT\.md$",
]

# Strong content markers (any one = candidate)
STRONG_MARKERS = [
    r"^\*?\*?Date\*?\*?:",
    r"^##\s+Executive Summary",
    r"^##\s+Summary$",
    r"^##\s+Findings",
    r"^##\s+Action Items",
    r"^##\s+Recommendations",
    r"^##\s+Conclusion",
]

# Supporting markers (need 2+ to qualify)
SUPPORTING_MARKERS = [
    r"^\|.*\|.*\|",  # Markdown tables
    r"^###\s+(High|Medium|Low)\s+Priority",
    r"^-\s+\[\s*\]",  # Unchecked checkboxes
    r"^##\s+\d+\.",  # Numbered sections
    r"^\*?\*?Scope\*?\*?:",
    r"^\*?\*?Status\*?\*?:",
    r"^(DONE|WARNING|ERROR|OK|FAIL)",  # Status markers
]

# Content category patterns
CATEGORY_PATTERNS = {
    "actionable": [
        r"action\s*items?",
        r"next\s*steps?",
        r"todo",
        r"tasks?",
        r"-\s*\[\s*\]",
    ],
    "decisions": [
        r"decision",
        r"chose|chosen",
        r"tradeoff",
        r"rationale",
        r"why\s+we",
        r"approach",
    ],
    "findings": [
        r"finding",
        r"observation",
        r"analysis",
        r"discovered",
        r"audit",
        r"review\s+result",
    ],
    "metrics": [
        r"\d+%",
        r"before.*after",
        r"improvement",
        r"reduction",
        r"benchmark",
        r"\|\s*\d+\s*\|",
    ],
    "migration": [
        r"migration",
        r"step\s*\d",
        r"how\s+to",
        r"procedure",
        r"```bash",
    ],
    "api_changes": [
        r"api",
        r"breaking\s+change",
        r"deprecat",
        r"endpoint",
        r"interface",
    ],
}


@dataclass
class CandidateFile:
    """A file identified as a consolidation candidate."""

    path: str
    score: int
    reasons: list[str] = field(default_factory=list)


@dataclass
class ContentChunk:
    """An extracted content chunk from a source file."""

    header: str
    content: str
    category: str
    value: str  # high, medium, low
    char_count: int = 0

    def __post_init__(self) -> None:
        """Initialize character count after dataclass creation."""
        self.char_count = len(self.content)


@dataclass
class Route:
    """A routing decision for a content chunk."""

    chunk_header: str
    category: str
    value: str
    destination: str
    strategy: str  # CREATE_NEW, INTELLIGENT_WEAVE, REPLACE_SECTION, APPEND_WITH_CONTEXT, FILE_ISSUE
    rationale: str


@dataclass
class ConsolidationPlan:
    """Complete consolidation plan for user review."""

    source: str
    routes: list[Route]
    skipped: list[dict[str, str]]
    summary: dict[str, int]


def git_untracked_files(repo_path: str = ".") -> list[str]:
    """Get list of untracked files from git status."""
    try:
        git_path = shutil.which("git")
        if not git_path:
            return []

        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        result = subprocess.run(
            # ls-files, not status: its paths are relative to cwd, which is
            # what callers join to repo_path, and it lists every file inside
            # a new directory. -z keeps unusual names verbatim, not C-quoted.
            [git_path, "ls-files", "--others", "--exclude-standard", "-z"],
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=True,
            env=env,
        )
        return [entry for entry in result.stdout.split("\0") if entry]
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []


def is_standard_location(file_path: str) -> bool:
    """Check if file is in a standard documentation location."""
    return any(file_path.startswith(loc) for loc in STANDARD_LOCATIONS)


def is_standard_name(file_path: str) -> bool:
    """Check if file has a standard name."""
    name = Path(file_path).name
    return name in STANDARD_NAMES


def is_allcaps_report(file_path: str) -> bool:
    """Check if file matches ALL_CAPS report patterns."""
    name = Path(file_path).name
    return any(re.match(pattern, name) for pattern in REPORT_PATTERNS)


def count_content_markers(content: str) -> tuple[int, int]:
    """Count strong and supporting markers in content."""
    strong = 0
    supporting = 0

    for pattern in STRONG_MARKERS:
        if re.search(pattern, content, re.MULTILINE | re.IGNORECASE):
            strong += 1

    for pattern in SUPPORTING_MARKERS:
        if re.search(pattern, content, re.MULTILINE):
            supporting += 1

    return strong, supporting


def scan_for_candidates(repo_path: str = ".") -> list[CandidateFile]:
    """Scan repository for consolidation candidates."""
    candidates = []
    untracked = git_untracked_files(repo_path)

    for file_path in untracked:
        # Only markdown files
        if not file_path.endswith(".md"):
            continue

        # Skip standard locations and names
        if is_standard_location(file_path):
            continue
        if is_standard_name(file_path):
            continue

        score = 0
        reasons = []

        # Check naming pattern
        if is_allcaps_report(file_path):
            score += 3
            reasons.append("ALL_CAPS report name")

        # Check content markers
        full_path = Path(repo_path) / file_path
        if full_path.exists():
            try:
                # Read a bounded number of lines to avoid large files
                with open(full_path) as f:
                    lines = []
                    for i, line in enumerate(f):
                        if i >= MAX_PREVIEW_LINES:
                            break
                        lines.append(line)
                    content = "".join(lines)

                strong, supporting = count_content_markers(content)

                if strong > 0:
                    score += 3
                    reasons.append(f"Strong markers: {strong}")

                if supporting >= SUPPORTING_THRESHOLD:
                    score += SUPPORTING_THRESHOLD
                    reasons.append(f"Supporting markers: {supporting}")
            except (OSError, UnicodeDecodeError):
                pass

        # Threshold: score >= HIGH_SCORE_THRESHOLD
        if score >= HIGH_SCORE_THRESHOLD:
            candidates.append(
                CandidateFile(path=file_path, score=score, reasons=reasons),
            )

    return sorted(candidates, key=lambda c: c.score, reverse=True)


# A backtick fence's info string may not hold a backtick.
_FENCE_MARK = re.compile(r"^\s*(`{3,}(?!.*`)|~{3,})")


def _next_fence(fence: str, line: str) -> str:
    """Return the fence marker open after *line*, or "" outside a fence.

    A fence closes only on the same character, at least as long, with
    nothing after it, so a ``` line inside a ```` block stays code.
    """
    match = _FENCE_MARK.match(line)
    if not match:
        return fence
    marker = match.group(1)
    if not fence:
        return marker
    closes = (
        marker[0] == fence[0]
        and len(marker) >= len(fence)
        and not line.strip()[len(marker) :].strip()
    )
    return "" if closes else fence


def extract_chunks(file_path: str) -> list[ContentChunk]:
    """Extract content chunks from a markdown file."""
    path = Path(file_path)
    if not path.exists():
        return []

    content = path.read_text()
    chunks = []
    current_header = None
    current_lines: list[str] = []

    fence = ""
    for line in content.split("\n"):
        fence = _next_fence(fence, line)
        # New section header
        if line.startswith("## ") and not fence:
            if current_header:
                chunk = make_chunk(current_header, current_lines)
                if chunk:
                    chunks.append(chunk)
            current_header = line[3:].strip()
            current_lines = []
        else:
            current_lines.append(line)

    # Don't forget last section
    if current_header:
        chunk = make_chunk(current_header, current_lines)
        if chunk:
            chunks.append(chunk)

    return chunks


def make_chunk(header: str, lines: list[str]) -> ContentChunk | None:
    """Create a ContentChunk from header and lines."""
    content = "\n".join(lines).strip()
    if not content:
        return None

    category = categorize_content(header, content)
    value = score_value(content, category)

    return ContentChunk(header=header, content=content, category=category, value=value)


def categorize_content(header: str, content: str) -> str:
    """Determine content category based on header and content."""
    combined = f"{header}\n{content}".lower()

    for category, patterns in CATEGORY_PATTERNS.items():
        for pattern in patterns:
            if re.search(pattern, combined, re.IGNORECASE):
                return category

    return "findings"  # Default category


def score_value(content: str, category: str) -> str:
    """Score content value as high, medium, or low."""
    # High value indicators
    high_indicators = [
        len(content) > CONTENT_HIGH_LEN,  # Substantial content
        bool(re.search(r"\b\d+\b", content)),  # Contains specific numbers
        bool(re.search(r"```", content)),  # Contains code blocks
        bool(re.search(r"\|.*\|.*\|", content)),  # Contains tables
        bool(re.search(r"-\s*\[\s*\]", content)),  # Contains checkboxes
    ]

    # Low value indicators
    low_indicators = [
        len(content) < CONTENT_LOW_LEN,  # Short content
        "generic" in content.lower(),
        "overview" in content.lower() and len(content) < CONTENT_OVERVIEW_LEN,
        content.lower().startswith("this ") and "review" in content.lower(),
    ]

    high_count = sum(high_indicators)
    low_count = sum(low_indicators)

    if high_count >= SUPPORTING_THRESHOLD:
        return "high"
    if low_count >= SUPPORTING_THRESHOLD:
        return "low"
    return "medium"


def find_existing_docs(docs_dir: str = "docs") -> list[str]:
    """Find existing documentation files."""
    docs_path = Path(docs_dir)
    if not docs_path.exists():
        return []

    return [str(path) for ext in ("md", "rst") for path in docs_path.rglob(f"*.{ext}")]


def compute_relevance(chunk: ContentChunk, doc_path: str) -> float:
    """Compute relevance score between chunk and document."""
    try:
        doc_content = Path(doc_path).read_text().lower()
    except (OSError, UnicodeDecodeError):
        return 0.0

    score = 0.0
    chunk_lower = chunk.header.lower()

    # Header matching
    if chunk_lower in doc_content:
        score += 0.4

    # Keyword overlap (simplified)
    chunk_words = set(re.findall(r"\b\w{4,}\b", chunk.content.lower()))
    doc_words = set(re.findall(r"\b\w{4,}\b", doc_content))

    if chunk_words:
        overlap = len(chunk_words & doc_words) / len(chunk_words)
        score += overlap * 0.3

    # File name relevance: whole header words, with the keyword filter's
    # 4-character floor, so "on" does not match inside "configuration".
    doc_name = Path(doc_path).stem.lower().replace("-", " ").replace("_", " ")
    header_words = set(re.findall(r"\b\w{4,}\b", chunk_lower))
    if header_words & set(doc_name.split()):
        score += 0.2

    return score


def route_chunk(
    chunk: ContentChunk,
    existing_docs: list[str],
    source_file: str,
    is_ignored: Callable[[str], bool] | None = None,
    planned: Sequence[str] = (),
) -> Route:
    """Determine routing for a single chunk.

    ``is_ignored`` reports whether a path is gitignored. A fallback file
    there is never committed, so the item is routed to an issue instead.
    ``planned`` holds destinations already routed in this plan. They count
    toward the next ADR number, so two decisions do not share one.
    """
    # Find best semantic match
    best_match = None
    best_score = 0.0

    for doc_path in existing_docs:
        if is_ignored is not None and is_ignored(doc_path):
            continue
        relevance = compute_relevance(chunk, doc_path)
        if relevance > best_score and relevance >= RELEVANCE_MIN_SCORE:
            best_match = doc_path
            best_score = relevance

    # Determine destination and strategy
    if best_match:
        return Route(
            chunk_header=chunk.header,
            category=chunk.category,
            value=chunk.value,
            destination=best_match,
            strategy="INTELLIGENT_WEAVE",
            rationale=f"Semantic match (score: {best_score:.2f})",
        )

    # Fallback based on category
    topic = (
        slugify(chunk.header)
        or slugify(Path(source_file).stem.replace("_REPORT", ""))
        or "untitled"
    )
    today = date.today().isoformat()

    fallback_destinations = {
        "actionable": f"docs/plans/{today}-{topic}.md",
        "decisions": (
            f"docs/adr/{_next_adr_number([*existing_docs, *planned]):04d}-{topic}.md"
        ),
        "findings": f"docs/{topic}.md",
        "metrics": "docs/benchmarks.md",
        "migration": "docs/migration-guide.md",
        "api_changes": "CHANGELOG.md",
    }

    destination = fallback_destinations.get(chunk.category, f"docs/{topic}.md")
    if is_ignored is not None and is_ignored(destination):
        return Route(
            chunk_header=chunk.header,
            category=chunk.category,
            value=chunk.value,
            destination="github-issue",
            strategy="FILE_ISSUE",
            rationale=f"{destination} is gitignored: a file there is never committed",
        )

    return Route(
        chunk_header=chunk.header,
        category=chunk.category,
        value=chunk.value,
        destination=destination,
        strategy="CREATE_NEW",
        rationale=f"No semantic match, using {chunk.category} fallback",
    )


def _next_adr_number(existing_docs: list[str]) -> int:
    """Return the number after the highest ``docs/adr/NNNN-*.md`` present.

    A dated name such as ``2026-11-17-foo.md`` is not numbered: its year
    would otherwise read as ADR 2026.
    """
    numbers = [
        int(m.group(1))
        for doc in existing_docs
        if (
            m := re.search(
                r"adr/(\d{4})-(?!\d{2}-\d{2}-)[^/]+\.md$", doc.replace("\\", "/")
            )
        )
    ]
    return max(numbers, default=0) + 1


def git_ignored(repo: str) -> Callable[[str], bool]:
    """Return a probe for whether ``repo``'s ignore rules exclude a path.

    Outside a git repository nothing is ignored, so the probe says False.
    Each answer is cached: a plan asks about every doc once per chunk.
    """
    answers: dict[str, bool] = {}

    def probe(path: str) -> bool:
        if path not in answers:
            answers[path] = _check_ignore(repo, path)
        return answers[path]

    return probe


def _check_ignore(repo: str, path: str) -> bool:
    try:
        result = subprocess.run(
            ["git", "-C", repo, "check-ignore", "-q", path],
            capture_output=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    # 0: ignored, 1: not ignored, 128: not a repository
    return result.returncode == 0


def slugify(text: str) -> str:
    """Convert text to kebab-case slug."""
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = text.strip("-")
    return text[:50]


def generate_plan(source_file: str, docs_dir: str = "docs") -> ConsolidationPlan:
    """Generate complete consolidation plan for a source file."""
    chunks = extract_chunks(source_file)
    existing_docs = find_existing_docs(docs_dir)
    # existing_docs are cwd-relative, so the probe runs from the cwd; from
    # the docs dir's parent, `pkg/docs/x.md` named `pkg/pkg/docs/x.md`.
    is_ignored = git_ignored(str(Path.cwd()))

    routes = []
    skipped = []

    for chunk in chunks:
        if chunk.value == "low":
            skipped.append({"header": chunk.header, "reason": "Low value content"})
            continue

        route = route_chunk(
            chunk,
            existing_docs,
            source_file,
            is_ignored,
            planned=[r.destination for r in routes],
        )
        routes.append(route)

    summary = {
        "total_chunks": len(chunks),
        "routed": len(routes),
        "skipped": len(skipped),
        "new_files": sum(1 for r in routes if r.strategy == "CREATE_NEW"),
        "issues": sum(1 for r in routes if r.strategy == "FILE_ISSUE"),
        "updates": sum(
            1 for r in routes if r.strategy not in ("CREATE_NEW", "FILE_ISSUE")
        ),
    }

    return ConsolidationPlan(
        source=source_file,
        routes=routes,
        skipped=skipped,
        summary=summary,
    )


def format_plan_markdown(plan: ConsolidationPlan) -> str:
    """Format consolidation plan as markdown for user review."""
    lines = ["# Consolidation Plan", "", f"## Source: {plan.source}", ""]

    if plan.routes:
        lines.extend(
            [
                "### Content to Consolidate",
                "",
                "| Chunk | Category | Value | Destination | Strategy |",
                "|-------|----------|-------|-------------|----------|",
            ],
        )
        for route in plan.routes:
            lines.append(
                f"| {route.chunk_header} | {route.category} | {route.value} | "
                f"`{route.destination}` | {route.strategy} |",
            )
        lines.append("")

    if plan.skipped:
        lines.extend(
            ["### Skipped (Low Value)", "", "| Chunk | Reason |", "|-------|--------|"],
        )
        for item in plan.skipped:
            lines.append(f"| {item['header']} | {item['reason']} |")
        lines.append("")

    lines.extend(
        [
            "### Summary",
            "",
            f"- Total chunks: {plan.summary['total_chunks']}",
            f"- To consolidate: {plan.summary['routed']}",
            f"- New files: {plan.summary['new_files']}",
            f"- Updates: {plan.summary['updates']}",
            f"- Skipped: {plan.summary['skipped']}",
            "",
            "### Post-Consolidation",
            f"- Delete: `{plan.source}`",
            "",
            "---",
            "**Proceed with consolidation? [Y/n]**",
        ],
    )

    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Consolidation planner for doc-consolidation skill",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser(
        "scan", help="Scan for consolidation candidates"
    )
    scan_parser.add_argument("--repo-path", default=".", help="Repository path")
    scan_parser.add_argument("--json", action="store_true", help="Output as JSON")

    analyze_parser = subparsers.add_parser(
        "analyze", help="Analyze files and generate chunks"
    )
    analyze_parser.add_argument("files", nargs="+", help="Files to analyze")
    analyze_parser.add_argument("--json", action="store_true", help="Output as JSON")

    plan_parser = subparsers.add_parser("plan", help="Generate consolidation plan")
    plan_parser.add_argument("file", help="Source file to plan")
    plan_parser.add_argument(
        "--docs-dir", default="docs", help="Documentation directory"
    )
    plan_parser.add_argument("--json", action="store_true", help="Output as JSON")

    return parser


def _run_scan(args: argparse.Namespace) -> None:
    candidates = scan_for_candidates(args.repo_path)
    if args.json:
        print(json.dumps([asdict(c) for c in candidates], indent=2))
    elif candidates:
        for c in candidates:
            print(f"{c.path} (score={c.score}): {', '.join(c.reasons)}")
    else:
        # Silence read as a crash or a wrong --repo-path.
        print(f"No consolidation candidates among untracked files in {args.repo_path}")


def _run_analyze(args: argparse.Namespace) -> None:
    all_chunks: list[ContentChunk] = []
    for file_path in args.files:
        all_chunks.extend(extract_chunks(file_path))
    if args.json:
        print(json.dumps([asdict(c) for c in all_chunks], indent=2))
    else:
        for chunk in all_chunks:
            print(f"## {chunk.header} ({chunk.category}, {chunk.value})")


def _run_plan(args: argparse.Namespace) -> None:
    plan = generate_plan(args.file, args.docs_dir)
    if args.json:
        plan_dict = {
            "source": plan.source,
            "routes": [asdict(r) for r in plan.routes],
            "skipped": plan.skipped,
            "summary": plan.summary,
        }
        print(json.dumps(plan_dict, indent=2))
    else:
        print(format_plan_markdown(plan))


def main() -> int:
    """Plan document consolidation."""
    args = _build_parser().parse_args()
    {"scan": _run_scan, "analyze": _run_analyze, "plan": _run_plan}[args.command](args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
