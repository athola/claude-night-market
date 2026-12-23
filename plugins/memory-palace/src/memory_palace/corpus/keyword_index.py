"""Keyword indexing for memory palace corpus entries.

Extracts and indexes keywords from knowledge corpus entries (markdown files with YAML frontmatter)
to enable fast keyword-based lookup without requiring embeddings or external dependencies.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from memory_palace.corpus._frontmatter import parse_entry_frontmatter, split_entry
from memory_palace.corpus.content_features import _STOP_WORDS

# libyaml is optional in PyYAML wheels; the pure-Python classes accept
# the same documents.
_HAS_LIBYAML = hasattr(yaml, "CSafeLoader")
_SAFE_DUMPER: Any = getattr(yaml, "CSafeDumper", yaml.SafeDumper)

#: Capture statuses that mean no person has read the entry yet.
UNREVIEWED_STATUSES = frozenset({"pending", "pending_review"})


def is_unreviewed(metadata: dict[str, Any] | None) -> bool:
    """Say whether an entry's frontmatter marks it as unread by a person.

    The web capture hooks write ``status: pending_review`` and
    ``auto_generated: true``. A note a person filed carries neither.
    """
    if not metadata:
        return False
    status = str(metadata.get("status") or "").strip().lower()
    return status in UNREVIEWED_STATUSES or metadata.get("auto_generated") is True


MIN_WORD_LEN = 3


class KeywordIndexer:
    """Extract and index keywords from palace entries for fast lookup.

    This indexer processes markdown files with YAML frontmatter, extracting keywords from:
    - YAML tags
    - Title and metadata fields
    - Key concepts from content (headings, emphasized text)

    The index is stored as YAML for human readability and ease of inspection.
    """

    def __init__(self, corpus_dir: str, index_dir: str) -> None:
        """Initialize the keyword indexer.

        Args:
            corpus_dir: Directory containing knowledge corpus markdown files
            index_dir: Directory where index files will be stored

        """
        self.corpus_dir = Path(corpus_dir)
        self.index_dir = Path(index_dir)
        self.index_file = self.index_dir / "keyword-index.yaml"
        # (mtime_ns, size) of the file self.index was read from; None when
        # self.index did not come from the file as it stands.
        self._loaded_stamp: tuple[int, int] | None = None
        self.index: dict[str, Any] = {
            "entries": {},
            "keywords": defaultdict(list),
            "metadata": {},
        }

    def extract_keywords(
        self, entry_path: Path, content: str | None = None
    ) -> list[str]:
        """Extract keywords from a single knowledge entry.

        Args:
            entry_path: Path to the markdown file.
            content: File content string. When provided, skips disk read.

        Returns:
            List of extracted keywords (lowercase, deduplicated)

        """
        keywords: set[str] = set()

        try:
            if content is None:
                content = entry_path.read_text(encoding="utf-8")

            # Split frontmatter and content
            metadata, body = split_entry(content)

            if metadata:
                # Extract from tags
                if "tags" in metadata and isinstance(metadata["tags"], list):
                    keywords.update(str(tag).lower() for tag in metadata["tags"])

                # Extract from the name fields. Hand-authored notes carry
                # `title`, and the web-capture hooks carry `topic`. Reading
                # only one of them leaves the captured corpus searchable
                # by body headings alone.
                for name_field in ("title", "topic"):
                    if name_field in metadata:
                        name = str(metadata[name_field]).lower()
                        name_words = re.findall(rf"\b[a-z]{{{MIN_WORD_LEN},}}\b", name)
                        keywords.update(name_words)

                # Extract from palace/district
                if "palace" in metadata:
                    palace_words = re.findall(
                        rf"\b[a-z]{{{MIN_WORD_LEN},}}\b",
                        str(metadata["palace"]).lower(),
                    )
                    keywords.update(palace_words)

                if "district" in metadata:
                    district_words = re.findall(
                        rf"\b[a-z]{{{MIN_WORD_LEN},}}\b",
                        str(metadata["district"]).lower(),
                    )
                    keywords.update(district_words)

            if body != content:
                # Extract from content (only if frontmatter was found)
                # Get headings (## Something)
                headings = re.findall(r"^#{1,3}\s+(.+)$", body, re.MULTILINE)
                for heading in headings:
                    heading_words = re.findall(r"\b[a-z]{3,}\b", heading.lower())
                    keywords.update(heading_words)

                # Get emphasized terms (**term** or *term*)
                emphasized = re.findall(r"\*\*([^*]+)\*\*|\*([^*]+)\*", body)
                for match in emphasized:
                    term = match[0] or match[1]
                    term_words = re.findall(r"\b[a-z]{3,}\b", term.lower())
                    keywords.update(term_words)

                # Extract key technical terms (hyphenated, camelCase)
                technical_terms = re.findall(r"\b[a-z]+(?:-[a-z]+)+\b", body.lower())
                keywords.update(technical_terms)

                # Extract significant noun phrases (consecutive capitalized words)
                # Helps catch phrases like "Gradient Descent" or "Machine Learning"
                noun_phrases = re.findall(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b", body)
                for phrase in noun_phrases:
                    # Add both the phrase and individual words
                    phrase_words = re.findall(r"\b[a-z]{3,}\b", phrase.lower())
                    keywords.update(phrase_words)

        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            # File read errors are expected in some tests. Treat as no keywords.
            return []

        # Remove common stop words
        stop_words = _STOP_WORDS
        keywords = {k for k in keywords if k not in stop_words}

        return sorted(keywords)

    def build_index(self, save: bool = True, reviewed_only: bool = False) -> None:
        """Build the complete keyword index from all corpus entries.

        Scans the corpus directory for markdown files, extracts keywords from each,
        and creates both forward (entry -> keywords) and reverse (keyword -> entries) indexes.

        Args:
            save: Persist the built index to disk. Pass ``False`` to compute
                the index without writing, so a caller can inspect the result
                and decide. ``build_indexes.py`` uses this to refuse writing an
                empty index over a populated one.
            reviewed_only: Leave out entries no person has read (see
                ``is_unreviewed``). The index the research interceptor serves
                from is built this way, so unread web text never reaches a
                session as cached knowledge.

        """
        entries = {}
        keyword_to_entries = defaultdict(list)

        # Find all markdown files in corpus directory (including subdirectories)
        md_files = sorted(self.corpus_dir.rglob("*.md"))

        for md_file in md_files:
            if md_file.name.lower() == "readme.md":
                continue
            # Create entry ID from filename
            relative = md_file.relative_to(self.corpus_dir)
            relative_str = relative.as_posix()
            # The relative path itself is the id. Mapping "/" onto any
            # character a file name may contain collides a nested file with
            # a flat one: "-" collided "foo/bar.md" with "foo-bar.md", and
            # "--" with "foo--bar.md". Two files cannot share a path, so the
            # path cannot collide, and a flat file's id is still its stem.
            entry_id = relative_str.removesuffix(".md")

            # Read file once and pass content to both keyword extraction and
            # frontmatter parsing to avoid a second disk read.
            file_content = md_file.read_text(encoding="utf-8")

            title = entry_id
            tags = []

            metadata = parse_entry_frontmatter(file_content)
            if reviewed_only and is_unreviewed(metadata):
                continue
            keywords = self.extract_keywords(md_file, content=file_content)
            if metadata:
                title = metadata.get("title", title)
                tags = metadata.get("tags", [])

            # Store entry data
            entries[entry_id] = {
                "file": str(md_file.relative_to(self.corpus_dir.parent)),
                "keywords": keywords,
                "title": title,
                "tags": tags,
            }

            # Build reverse index
            for keyword in keywords:
                keyword_to_entries[keyword].append(entry_id)

        # Update index. It no longer matches the file until saved and reloaded.
        self._loaded_stamp = None
        self.index = {
            "entries": entries,
            "keywords": dict(keyword_to_entries),
            "metadata": {
                "total_entries": len(entries),
                "total_keywords": len(keyword_to_entries),
                "last_updated": datetime.now(timezone.utc).isoformat(),
            },
        }

        if save:
            self.save_index()

    def save_index(self) -> None:
        """Save the index to disk as YAML."""
        self.index_dir.mkdir(parents=True, exist_ok=True)

        with open(self.index_file, "w", encoding="utf-8") as f:
            yaml.dump(
                self.index,
                f,
                Dumper=_SAFE_DUMPER,
                default_flow_style=False,
                sort_keys=False,
            )

    @property
    def _json_copy(self) -> Path:
        return self.index_file.with_name(self.index_file.name + ".json")

    def _read_json_copy(self, stamp: tuple[int, int]) -> dict[str, Any] | None:
        """Return the JSON copy of the index, if taken from this same file."""
        try:
            saved = json.loads(self._json_copy.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(saved, dict) or saved.get("stamp") != list(stamp):
            return None
        index = saved.get("index")
        return index if isinstance(index, dict) else None

    def _write_json_copy(self, stamp: tuple[int, int], index: Any) -> None:
        """Keep a JSON copy only when JSON gives back exactly what YAML did.

        A YAML date, or a key that is not a string, would come back from
        JSON as something else, so such an index gets no copy.
        """
        try:
            text = json.dumps({"stamp": list(stamp), "index": index})
        except (TypeError, ValueError):
            return
        if json.loads(text)["index"] != index:
            return
        tmp = self._json_copy.with_name(self._json_copy.name + ".tmp")
        try:
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, self._json_copy)
        except OSError as exc:
            logging.getLogger(__name__).debug("keyword index copy not kept: %s", exc)

    def load_index(self) -> None:
        """Load the index from disk, unless it is already loaded as it stands.

        The libyaml loader reads a 400-capture index (3.5 MB) in about
        0.5 s where the pure-Python one takes 5.8 s, which is longer than
        the 3 s the interceptor hook is given. So the file is parsed once
        per change: this object keeps the stamp it read, and a JSON copy
        beside the file serves the next process, which is how the hooks
        run.
        """
        if not self.index_file.exists():
            return
        stat = self.index_file.stat()
        stamp = (stat.st_mtime_ns, stat.st_size)
        if stamp == self._loaded_stamp:
            return
        loaded = self._read_json_copy(stamp)
        if loaded is None:
            with open(self.index_file, encoding="utf-8") as f:
                loaded = (
                    yaml.load(f, Loader=yaml.CSafeLoader)
                    if _HAS_LIBYAML
                    else yaml.safe_load(f)
                )
            self._write_json_copy(stamp, loaded)
        self.index = loaded or {
            "entries": {},
            "keywords": {},
            "metadata": {},
        }
        self._loaded_stamp = stamp

    def vocabulary(self) -> dict[str, Any]:
        """Return the keyword-to-entries map, loading the index if needed."""
        if not self.index.get("keywords"):
            self.load_index()
        keywords = self.index.get("keywords") or {}
        return keywords if isinstance(keywords, dict) else {}

    def search(self, query: str | list[str]) -> list[dict[str, Any]]:
        """Search the index by keyword(s).

        Args:
            query: Single keyword string or list of keywords for AND search

        Returns:
            List of matching entries with their metadata

        Note:
            Keyword search uses AND logic (all keywords must match) and requires
            exact term matching with no stemming. For example, "writing" will not
            match "write". Keywords are normalized to lowercase during indexing.

        """
        if not self.index.get("keywords"):
            self.load_index()

        # Normalize query to list
        keywords = (
            [query.lower()] if isinstance(query, str) else [k.lower() for k in query]
        )

        # Find entries matching ALL keywords (AND logic)
        matching_entry_ids = None

        for keyword in keywords:
            entry_ids = set(self.index.get("keywords", {}).get(keyword, []))

            if matching_entry_ids is None:
                matching_entry_ids = entry_ids
            else:
                matching_entry_ids &= entry_ids

        if matching_entry_ids is None:
            return []

        # Collect entry details
        results = []
        for entry_id in matching_entry_ids:
            if entry_id in self.index.get("entries", {}):
                entry_data = self.index["entries"][entry_id].copy()
                entry_data["entry_id"] = entry_id
                results.append(entry_data)

        return results
