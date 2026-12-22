"""Knowledge store persistence for the gauntlet plugin."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

try:
    import yaml

    _YAML_AVAILABLE = True
except ImportError:
    _YAML_AVAILABLE = False

from gauntlet.models import KnowledgeEntry


class KnowledgeStore:
    """Persists and queries KnowledgeEntry records."""

    def __init__(self, gauntlet_dir: Path) -> None:
        """Bind the store to *gauntlet_dir*, deriving the knowledge and annotation paths."""
        self._dir = gauntlet_dir
        self._knowledge_path = gauntlet_dir / "knowledge.json"
        self._annotations_dir = gauntlet_dir / "annotations"

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def load(self, include_annotations: bool = False) -> list[KnowledgeEntry]:
        """Load entries from knowledge.json.

        If include_annotations is True, also load YAML files from the
        annotations/ subdirectory.
        """
        entries: list[KnowledgeEntry] = []

        if self._knowledge_path.exists():
            try:
                raw: Any = json.loads(self._knowledge_path.read_text())
            except (json.JSONDecodeError, OSError) as exc:
                print(
                    f"gauntlet: cannot read {self._knowledge_path}: {exc}",
                    file=sys.stderr,
                )
                raw = []
            if not isinstance(raw, list):
                print(
                    f"gauntlet: {self._knowledge_path}: expected a list, "
                    f"found {type(raw).__name__}",
                    file=sys.stderr,
                )
                raw = []
            errors: list[str] = []
            for item in raw:
                if not isinstance(item, dict):
                    errors.append(f"expected an object, found {type(item).__name__}")
                    continue
                try:
                    entries.append(KnowledgeEntry.from_dict(item))
                except (KeyError, TypeError, ValueError) as exc:
                    errors.append(repr(exc))
            if errors:
                print(
                    f"gauntlet: {self._knowledge_path}: skipped {len(errors)} "
                    f"invalid entries; the first: {errors[0]}",
                    file=sys.stderr,
                )

        if include_annotations:
            entries.extend(self._load_annotations())

        return entries

    def save(self, entries: list[KnowledgeEntry]) -> None:
        """Write entries to knowledge.json."""
        self._dir.mkdir(parents=True, exist_ok=True)
        payload = [e.to_dict() for e in entries]
        self._knowledge_path.write_text(json.dumps(payload, indent=2))

    # ------------------------------------------------------------------
    # Query
    # ------------------------------------------------------------------

    def query(
        self,
        files: list[str] | None = None,
        categories: list[str] | None = None,
        tags: list[str] | None = None,
        min_difficulty: int = 1,
        max_difficulty: int = 4,
    ) -> list[KnowledgeEntry]:
        """Return entries matching all supplied filters.

        Loads with annotations included.
        """
        entries = self.load(include_annotations=True)
        result: list[KnowledgeEntry] = []

        for entry in entries:
            if not (min_difficulty <= entry.difficulty <= max_difficulty):
                continue

            if files is not None:
                matched = any(
                    f == entry.module or f in entry.related_files for f in files
                )
                if not matched:
                    continue

            if categories is not None and entry.category not in categories:
                continue

            if tags is not None:
                if not set(tags).intersection(set(entry.tags)):
                    continue

            result.append(entry)

        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load_annotations(self) -> list[KnowledgeEntry]:
        """Parse YAML annotation files into KnowledgeEntry objects."""
        if not _YAML_AVAILABLE:
            return []

        if not self._annotations_dir.exists():
            return []

        entries: list[KnowledgeEntry] = []
        for yaml_path in sorted(self._annotations_dir.glob("*.yaml")):
            try:
                data = yaml.safe_load(yaml_path.read_text())
            except (OSError, yaml.YAMLError):
                continue
            if not isinstance(data, dict) or not data:
                continue
            difficulty = data.get("difficulty", 1)
            if isinstance(difficulty, float) and difficulty.is_integer():
                difficulty = int(difficulty)
            if isinstance(difficulty, bool) or not isinstance(difficulty, int):
                continue

            module = data.get("module", "")
            concept = data.get("concept", "")
            entry_id = (
                "curated-"
                + hashlib.sha256(f"{module}:{concept}".encode()).hexdigest()[:12]
            )

            try:
                entry = KnowledgeEntry(
                    id=entry_id,
                    category=data.get("category", "business_logic"),
                    module=module,
                    concept=concept,
                    detail=data.get("detail", ""),
                    difficulty=difficulty,
                    extracted_at=data.get("extracted_at", ""),
                    source="curated",
                    related_files=data.get("related_files", []),
                    tags=data.get("tags", []),
                    consumers=data.get("consumers", []),
                )
            except (TypeError, ValueError):
                continue
            entries.append(entry)

        return entries
