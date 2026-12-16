"""Data models for the gauntlet plugin."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

# ---------------------------------------------------------------------------
# Graph enums
# ---------------------------------------------------------------------------

_MAX_QUALIFIED_NAME_LEN = 255

# Codepoints below this are ASCII control characters, stripped from names.
_MIN_PRINTABLE_CODEPOINT = 0x20

# Shared 1-4 difficulty scale used by KnowledgeEntry, Challenge, AnswerRecord.
_MIN_DIFFICULTY = 1
_MAX_DIFFICULTY = 4


class NodeKind(str, Enum):
    """Kinds of structural nodes in the code graph."""

    FILE = "File"
    CLASS = "Class"
    FUNCTION = "Function"
    TYPE = "Type"
    TEST = "Test"

    def __str__(self) -> str:
        """Serialize as the raw string value (e.g. ``"File"``) for storage."""
        return self.value


class EdgeKind(str, Enum):
    """Relationship types between graph nodes."""

    CALLS = "CALLS"
    IMPORTS_FROM = "IMPORTS_FROM"
    INHERITS = "INHERITS"
    CONTAINS = "CONTAINS"
    IMPLEMENTS = "IMPLEMENTS"
    # Direction: implementation_node -> test_node
    # (source is the code being tested, target is the test function)
    TESTED_BY = "TESTED_BY"

    def __str__(self) -> str:
        """Serialize as the raw string value (e.g. ``"CALLS"``) for storage."""
        return self.value


class Resolution(str, Enum):
    """How GraphStore.resolve_call_targets found a CALLS target.

    UNRESOLVED covers an edge that module did not resolve: a declared edge
    (imports, containment), a call left external, or a row written before
    the column existed.
    """

    UNRESOLVED = ""
    EXACT = "exact"
    NAME_GUESS = "name_guess"

    def __str__(self) -> str:
        """Serialize as the raw string value for storage."""
        return self.value

    @classmethod
    def from_stored(cls, raw: object) -> Resolution:
        """Parse a stored value; NULL is UNRESOLVED, an unknown one NAME_GUESS.

        An unknown value comes from a graph a newer plugin wrote. Raising
        made that graph unreadable here, and UNRESOLVED would list the
        caller as confirmed, so it reads as a guess.
        """
        if raw is None:
            return cls.UNRESOLVED
        try:
            return cls(raw)
        except ValueError:
            return cls.NAME_GUESS


# ---------------------------------------------------------------------------
# Graph data models
# ---------------------------------------------------------------------------


# Deletes every code point below the printable floor. ``str.translate``
# runs in C: a graph build sanitizes 3.5M names, and the per-character
# generator this replaces was most of the build's Python time.
_CONTROL_CHARS_TABLE = dict.fromkeys(range(_MIN_PRINTABLE_CODEPOINT))


def _sanitize_name(name: str) -> str:
    """Strip control characters and enforce max length."""
    return name.translate(_CONTROL_CHARS_TABLE)[:_MAX_QUALIFIED_NAME_LEN]


@dataclass
class GraphNode:
    """A structural code entity (file, class, function, type, test)."""

    kind: NodeKind
    qualified_name: str
    file_path: str
    line_start: int
    line_end: int
    language: str = ""
    parent_name: str = ""
    params: dict[str, str] = field(default_factory=dict)
    return_type: str = ""
    modifiers: list[str] = field(default_factory=list)
    is_test: bool = False
    file_hash: str = ""

    def __post_init__(self) -> None:
        """Sanitize the qualified name and reject a negative or inverted line range."""
        self.qualified_name = _sanitize_name(self.qualified_name)
        if self.line_start < 0 or self.line_end < self.line_start:
            msg = f"invalid line range: {self.line_start}-{self.line_end}"
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a dictionary."""
        return {
            "kind": str(self.kind),
            "qualified_name": self.qualified_name,
            "file_path": self.file_path,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "language": self.language,
            "parent_name": self.parent_name,
            "params": self.params,
            "return_type": self.return_type,
            "modifiers": self.modifiers,
            "is_test": self.is_test,
            "file_hash": self.file_hash,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GraphNode:
        """Deserialize from a dictionary."""
        return cls(
            kind=NodeKind(data["kind"]),
            qualified_name=data["qualified_name"],
            file_path=data["file_path"],
            line_start=data["line_start"],
            line_end=data["line_end"],
            language=data.get("language", ""),
            parent_name=data.get("parent_name", ""),
            params=data.get("params", {}),
            return_type=data.get("return_type", ""),
            modifiers=data.get("modifiers", []),
            is_test=data.get("is_test", False),
            file_hash=data.get("file_hash", ""),
        )

    def params_json(self) -> str:
        """Return params as JSON string for SQLite storage."""
        return json.dumps(self.params) if self.params else ""

    def modifiers_json(self) -> str:
        """Return modifiers as JSON string for SQLite storage."""
        return json.dumps(self.modifiers) if self.modifiers else ""


@dataclass
class GraphEdge:
    """A relationship between two graph nodes."""

    kind: EdgeKind
    source_qn: str
    target_qn: str
    file_path: str = ""
    line: int = 0
    resolution: Resolution = Resolution.UNRESOLVED

    def __post_init__(self) -> None:
        """Sanitize both endpoint names and reject an empty source or target."""
        self.source_qn = _sanitize_name(self.source_qn)
        self.target_qn = _sanitize_name(self.target_qn)
        if not self.source_qn:
            msg = "source_qn must not be empty"
            raise ValueError(msg)
        if not self.target_qn:
            msg = "target_qn must not be empty"
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a dictionary."""
        return {
            "kind": str(self.kind),
            "source_qn": self.source_qn,
            "target_qn": self.target_qn,
            "file_path": self.file_path,
            "line": self.line,
            "resolution": str(self.resolution),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GraphEdge:
        """Deserialize from a dictionary."""
        return cls(
            kind=EdgeKind(data["kind"]),
            source_qn=data["source_qn"],
            target_qn=data["target_qn"],
            file_path=data.get("file_path", ""),
            line=data.get("line", 0),
            resolution=Resolution.from_stored(data.get("resolution")),
        )


class ChallengeResult(str, Enum):
    """Possible outcomes of evaluating a challenge answer."""

    PASS = "pass"
    PARTIAL = "partial"
    FAIL = "fail"

    def __str__(self) -> str:
        """Serialize as the raw string value ('pass'/'partial'/'fail') for storage."""
        return self.value


class ChallengeType(str, Enum):
    """Fixed set of challenge exercise types."""

    MULTIPLE_CHOICE = "multiple_choice"
    EXPLAIN_WHY = "explain_why"
    TRACE = "trace"
    SPOT_BUG = "spot_bug"
    DEPENDENCY_MAP = "dependency_map"
    CODE_COMPLETION = "code_completion"
    IMPACT_PREDICTION = "impact_prediction"
    DEPENDENCY_TRACE = "dependency_trace"

    def __str__(self) -> str:
        """Serialize as the raw string value (e.g. ``"trace"``) for storage."""
        return self.value


@dataclass
class KnowledgeEntry:
    """A single unit of knowledge extracted from the codebase."""

    id: str
    category: str
    module: str
    concept: str
    detail: str
    difficulty: int  # 1-4
    extracted_at: str
    source: str
    related_files: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    consumers: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Reject a difficulty outside 1-4, and normalize the list fields.

        A hand-written annotation says ``related_files: a.py``, which YAML
        reads as a string. Kept as one, ``f in related_files`` would match
        any substring of the path, so a lone string becomes a one-item
        list and anything else that is not a list of strings is refused.
        """
        if not _MIN_DIFFICULTY <= self.difficulty <= _MAX_DIFFICULTY:
            msg = f"difficulty must be 1-4, got {self.difficulty}"
            raise ValueError(msg)
        for name in ("related_files", "tags", "consumers"):
            value = getattr(self, name)
            if isinstance(value, str):
                setattr(self, name, [value])
            elif not isinstance(value, list) or not all(
                isinstance(item, str) for item in value
            ):
                msg = f"{name} must be a list of strings, got {value!r}"
                raise TypeError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> KnowledgeEntry:
        """Deserialize from a dictionary."""
        return cls(
            id=data["id"],
            category=data["category"],
            module=data["module"],
            concept=data["concept"],
            detail=data["detail"],
            related_files=data.get("related_files", []),
            difficulty=data["difficulty"],
            tags=data.get("tags", []),
            extracted_at=data["extracted_at"],
            source=data["source"],
            consumers=data.get("consumers", []),
        )


@dataclass
class Challenge:
    """A single challenge question generated from a KnowledgeEntry."""

    id: str
    type: ChallengeType
    knowledge_entry_id: str
    difficulty: int  # 1-4
    prompt: str
    context: str
    answer: str
    hints: list[str] = field(default_factory=list)
    scope_files: list[str] = field(default_factory=list)
    options: list[str] | None = None

    def __post_init__(self) -> None:
        """Reject a difficulty outside the supported 1-4 scale."""
        if not _MIN_DIFFICULTY <= self.difficulty <= _MAX_DIFFICULTY:
            msg = f"difficulty must be 1-4, got {self.difficulty}"
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "type": self.type,
            "knowledge_entry_id": self.knowledge_entry_id,
            "difficulty": self.difficulty,
            "prompt": self.prompt,
            "context": self.context,
            "answer": self.answer,
            "options": self.options,
            "hints": self.hints,
            "scope_files": self.scope_files,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Challenge:
        """Deserialize from a dictionary."""
        return cls(
            id=data["id"],
            type=ChallengeType(data["type"]),
            knowledge_entry_id=data["knowledge_entry_id"],
            difficulty=data["difficulty"],
            prompt=data["prompt"],
            context=data["context"],
            answer=data["answer"],
            hints=data.get("hints", []),
            scope_files=data.get("scope_files", []),
            options=data.get("options"),
        )


@dataclass
class AnswerRecord:
    """A record of a developer's answer to a challenge."""

    challenge_id: str
    knowledge_entry_id: str
    challenge_type: ChallengeType
    category: str
    difficulty: int  # 1-4
    result: ChallengeResult
    answered_at: str = ""

    def __post_init__(self) -> None:
        """Reject a difficulty outside the supported 1-4 scale."""
        if not _MIN_DIFFICULTY <= self.difficulty <= _MAX_DIFFICULTY:
            msg = f"difficulty must be 1-4, got {self.difficulty}"
            raise ValueError(msg)

    def score(self) -> float:
        """Return a numeric score: pass=1.0, partial=0.5, fail=0.0."""
        if self.result == "pass":
            return 1.0
        if self.result == "partial":
            return 0.5
        return 0.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "challenge_id": self.challenge_id,
            "knowledge_entry_id": self.knowledge_entry_id,
            "challenge_type": self.challenge_type,
            "category": self.category,
            "difficulty": self.difficulty,
            "result": self.result,
            "answered_at": self.answered_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AnswerRecord:
        """Deserialize from a dictionary."""
        return cls(
            challenge_id=data["challenge_id"],
            knowledge_entry_id=data["knowledge_entry_id"],
            challenge_type=ChallengeType(data["challenge_type"]),
            category=data["category"],
            difficulty=data["difficulty"],
            result=ChallengeResult(data["result"]),
            answered_at=data["answered_at"],
        )


@dataclass
class DeveloperProgress:
    """Tracks a developer's challenge history and performance metrics."""

    developer_id: str
    history: list[AnswerRecord] = field(default_factory=list)
    last_seen: dict[str, str] = field(default_factory=dict)
    streak: int = 0

    def overall_accuracy(self) -> float:
        """Return mean score across all answer records."""
        if not self.history:
            return 0.0
        return sum(r.score() for r in self.history) / len(self.history)

    def category_accuracy(self, category: str) -> float:
        """Return mean score for a specific knowledge category."""
        records = [r for r in self.history if r.category == category]
        if not records:
            return 0.0
        return sum(r.score() for r in records) / len(records)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "developer_id": self.developer_id,
            "history": [r.to_dict() for r in self.history],
            "last_seen": self.last_seen,
            "streak": self.streak,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DeveloperProgress:
        """Deserialize from a dictionary."""
        return cls(
            developer_id=data["developer_id"],
            history=[AnswerRecord.from_dict(r) for r in data.get("history", [])],
            last_seen=data.get("last_seen", {}),
            streak=data.get("streak", 0),
        )


class Difficulty(str, Enum):
    """Difficulty tier aligned with LeetCode/NeetCode ratings."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    EXTRA_HARD = "extra_hard"

    def __str__(self) -> str:
        """Serialize as the raw string value (e.g. ``"hard"``) for storage."""
        return self.value

    def to_numeric(self) -> int:
        """Map to 1-4 scale for Challenge compatibility."""
        return {
            Difficulty.EASY: 1,
            Difficulty.MEDIUM: 2,
            Difficulty.HARD: 3,
            Difficulty.EXTRA_HARD: 4,
        }[self]


@dataclass
class BankProblem:
    """A standalone DSA or system design problem from the problem bank."""

    id: str
    title: str
    category: str
    difficulty: Difficulty
    prompt: str
    hints: list[str] = field(default_factory=list)
    solution_outline: str = ""
    tags: list[str] = field(default_factory=list)
    neetcode_id: str = ""
    challenge_type: str = "explain_why"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "difficulty": str(self.difficulty),
            "prompt": self.prompt,
            "hints": self.hints,
            "solution_outline": self.solution_outline,
            "tags": self.tags,
            "neetcode_id": self.neetcode_id,
            "challenge_type": self.challenge_type,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BankProblem:
        """Deserialize from a dictionary."""
        return cls(
            id=data["id"],
            title=data["title"],
            category=data["category"],
            difficulty=Difficulty(data["difficulty"]),
            prompt=data["prompt"],
            hints=data.get("hints", []),
            solution_outline=data.get("solution_outline", ""),
            tags=data.get("tags", []),
            neetcode_id=data.get("neetcode_id", ""),
            challenge_type=data.get("challenge_type", "explain_why"),
        )


_MAX_STAGE = 5

# A stage is complete once accuracy and volume both clear these bars.
_STAGE_ADVANCE_ACCURACY_THRESHOLD = 0.8
_STAGE_ADVANCE_MIN_CHALLENGES = 10


@dataclass
class OnboardingProgress:
    """Tracks a developer's progress through the five onboarding stages."""

    developer_id: str
    current_stage: int = 1
    stage_scores: dict[int, float] = field(default_factory=dict)
    stage_challenge_count: dict[int, int] = field(default_factory=dict)
    entries_mastered: list[str] = field(default_factory=list)
    graduated: bool = False

    def can_advance(self) -> bool:
        """Return True when accuracy >= 80% across 10+ challenges in the current stage."""
        score = self.stage_scores.get(self.current_stage, 0.0)
        count = self.stage_challenge_count.get(self.current_stage, 0)
        return (
            score >= _STAGE_ADVANCE_ACCURACY_THRESHOLD
            and count >= _STAGE_ADVANCE_MIN_CHALLENGES
        )

    def advance(self) -> None:
        """Move to the next stage, or graduate if already on the final stage.

        Raises ValueError if can_advance() precondition is not met.
        """
        if not self.can_advance():
            msg = (
                f"Cannot advance from stage {self.current_stage}: requirements not met"
            )
            raise ValueError(msg)
        if self.current_stage >= _MAX_STAGE:
            self.graduated = True
        else:
            self.current_stage += 1

    def __post_init__(self) -> None:
        """Reject a current_stage outside the valid 1-``_MAX_STAGE`` range."""
        if not 1 <= self.current_stage <= _MAX_STAGE:
            msg = f"current_stage must be 1-{_MAX_STAGE}, got {self.current_stage}"
            raise ValueError(msg)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> OnboardingProgress:
        """Deserialize from a dictionary."""
        return cls(
            developer_id=data["developer_id"],
            current_stage=data.get("current_stage", 1),
            stage_scores={int(k): v for k, v in data.get("stage_scores", {}).items()},
            stage_challenge_count={
                int(k): v for k, v in data.get("stage_challenge_count", {}).items()
            },
            entries_mastered=data.get("entries_mastered", []),
            graduated=data.get("graduated", False),
        )
