#!/usr/bin/env python3
"""Manage the Memory Palace using a command-line interface.

Provide commands for enabling, disabling, and managing the plugin,
its skills, and associated palaces. It is the primary entrypoint
for administrative tasks.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from memory_palace.corpus.index_analytics import (
    cluster_by_domain,
    corpus_stats,
    load_capture_index,
    rank_promotion_candidates,
)
from memory_palace.corpus.index_promoter import (
    CorpusUnavailableError,
    apply_orphan_prunes,
    apply_promotions,
    apply_title_repairs,
    propose_orphan_prunes,
    propose_promotions,
    propose_title_repairs,
)
from memory_palace.garden_metrics import (
    SECONDS_PER_DAY,
    compute_garden_metrics,
    iso_to_datetime,
)
from memory_palace.migration import PalaceMigrator, migrate_sensory_to_computational
from memory_palace.palace_manager import MemoryPalaceManager
from memory_palace.paths import persistent_root
from memory_palace.project_palace import ProjectPalaceManager, ReviewEntry
from memory_palace.session_history import SessionUnit


@dataclass
class TendingOptions:
    """Define parameters for a garden tending operation.

    The process involves reviewing and maintaining a digital garden by
    identifying stale, overgrown, or archivable content based on time-based
    thresholds.
    """

    path: str | None
    now: str | None
    prune_days: int
    stale_days: int
    archive_days: int
    apply: bool
    archive_export: str | None
    prometheus: bool
    label: str | None


@dataclass
class TendingContext:
    """Hold all data and computed values for a single garden tending run.

    Includes full garden data, a list of plots, a dictionary of computed actions
    (prune, stale, archive), the run timestamp, and the path to the garden file
    being tended.
    """

    data: dict[str, Any]
    plots: list[dict[str, Any]]
    actions: dict[str, list[tuple[str, float | str]]]
    now_dt: datetime
    target_path: Path


class _CLIBase:
    """Shared state and helper signatures for the command mixins.

    Declares the attributes set by ``MemoryPalaceCLI.__init__`` and the
    helpers every command group calls, so each mixin type-checks under
    strict mypy. The concrete implementations are on the coordinator
    (and ``prune_check`` on the palace mixin). These are forward
    declarations only.
    """

    script_dir: Path
    plugin_dir: Path
    config_file: Path
    claude_config: Path

    def _data_root(self) -> Path:
        """Return the root holding user data across plugin versions.

        ``plugin_dir`` is version scoped in an install, so resolving
        captures, backups, and the intake queue from it made these
        commands read a different tree than the hooks write to
        (issue #661). Identity in a source checkout.
        """
        return persistent_root(self.plugin_dir)

    def _manager(self, palaces_dir: str | None = None) -> MemoryPalaceManager:
        """Create a palace manager (implemented by the coordinator)."""
        raise NotImplementedError

    def _palaces_dir(self, override: str | None = None) -> str | None:
        """Resolve the palaces directory (implemented by the coordinator)."""
        raise NotImplementedError

    def print_status(self, message: str) -> None:
        """Print a status message (implemented by the coordinator)."""
        raise NotImplementedError

    def print_success(self, message: str) -> None:
        """Print a success message (implemented by the coordinator)."""
        raise NotImplementedError

    def print_warning(self, message: str) -> None:
        """Print a warning message (implemented by the coordinator)."""
        raise NotImplementedError

    def print_error(self, message: str) -> None:
        """Print an error message (implemented by the coordinator)."""
        raise NotImplementedError

    def prune_check(self, stale_days: int = 90) -> bool:
        """Check for stale palaces (implemented by the palace mixin)."""
        raise NotImplementedError


class _LifecycleMixin(_CLIBase):
    """Plugin enable/disable and status reporting."""

    def is_enabled(self) -> bool:
        """Check if the plugin is enabled in the Claude configuration."""
        if not self.claude_config.exists():
            return False

        try:
            with open(self.claude_config, encoding="utf-8") as f:
                config = json.load(f)

            # Check if memory palace is enabled and permissions are set
            permissions = config.get("permissions", {})
            allow_list = permissions.get("allow", [])

            # Check for memory palace permissions
            plugin_dir_str = str(self.plugin_dir)
            return any(plugin_dir_str in perm for perm in allow_list)
        except (json.JSONDecodeError, KeyError):
            return False

    def enable_plugin(self) -> None:
        """Enable the Memory Palace plugin.

        Add necessary permissions to the Claude configuration file and create the
        palace storage directory.
        """
        self.print_status("Enabling Memory Palace plugin...")

        # validate config directory exists
        self.claude_config.parent.mkdir(parents=True, exist_ok=True)

        # Create or update Claude config
        config: dict[str, Any] = {"permissions": {"allow": [], "deny": [], "ask": []}}

        if self.claude_config.exists():
            try:
                with open(self.claude_config, encoding="utf-8") as f:
                    config = json.load(f)
            except json.JSONDecodeError:
                backup = self.claude_config.with_suffix(".json.bak")
                shutil.copy2(self.claude_config, backup)
                self.print_warning(
                    f"Existing config was invalid, backed up to {backup.name}"
                )

        # Add memory palace permissions
        permissions = config.setdefault("permissions", {})
        allow_list = permissions.setdefault("allow", [])

        plugin_dir_str = str(self.plugin_dir)
        memory_palace_perms = [
            f"Bash({plugin_dir_str}/tools/palace_manager.py*)",
            f"Bash({plugin_dir_str}/tools/memory_palace_cli.py*)",
            f"Read({plugin_dir_str}/**)",
            f"Write({plugin_dir_str}/**)",
            "Bash(mkdir*)",
            "Bash(ls*)",
            "Bash(find*)",
        ]

        for perm in memory_palace_perms:
            if perm not in allow_list:
                allow_list.append(perm)

        permissions["allow"] = allow_list
        config["permissions"] = permissions

        with open(self.claude_config, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)

        # Create palace directory
        palaces_dir = Path.home() / "memory-palaces"
        palaces_dir.mkdir(exist_ok=True)

        self.print_success("Memory Palace plugin enabled!")
        self.print_status(f"Palace storage directory: {palaces_dir}")
        self.print_status(f"Configuration file: {self.config_file}")

    def disable_plugin(self) -> None:
        """Disable the Memory Palace plugin.

        Remove the plugin's permissions from the Claude configuration file.
        """
        self.print_status("Disabling Memory Palace plugin...")

        if not self.claude_config.exists():
            self.print_warning("Plugin doesn't appear to be enabled")
            return

        try:
            with open(self.claude_config, encoding="utf-8") as f:
                config = json.load(f)

            # Remove memory palace permissions
            permissions = config.get("permissions", {})
            allow_list = permissions.get("allow", [])

            plugin_dir_str = str(self.plugin_dir)
            allow_list = [perm for perm in allow_list if plugin_dir_str not in perm]

            permissions["allow"] = allow_list
            config["permissions"] = permissions

            with open(self.claude_config, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=2)

            self.print_success("Memory Palace plugin disabled!")

        except (json.JSONDecodeError, KeyError):
            self.print_error("Error updating configuration")

    def show_status(self) -> None:
        """Show the current status of the plugin."""
        self.print_status("Memory Palace Plugin Status")

        if self.is_enabled():
            self.print_success("Status: ENABLED")
        else:
            self.print_warning("Status: DISABLED")

        self.print_status("Configuration:")

        # Show palace statistics if enabled
        if self.is_enabled():
            self.print_status("Palace Statistics:")
            try:
                index = self._manager().get_master_index()
                stats = index.get("global_stats", {})
                domains = stats.get("domains", {})
                for domain, count in domains.items():
                    self.print_status(f"  {domain}: {count} palaces")
            except (OSError, ValueError) as e:
                self.print_warning(f"Could not get palace statistics: {e}")

            garden_path = Path(
                os.environ.get("GARDEN_FILE", str(self.plugin_dir / "garden.json"))
            )
            if garden_path.exists():
                self.print_status(f"Digital Garden Metrics ({garden_path}):")
                try:
                    compute_garden_metrics(garden_path)
                except (OSError, ValueError) as e:
                    self.print_warning(f"Could not compute garden metrics: {e}")


class _GardenMixin(_CLIBase):
    """Garden metrics and tending (prune/stale/archive)."""

    def garden_metrics(
        self,
        path: str | None = None,
        now: str | None = None,
        output_format: str = "json",
        label: str | None = None,
    ) -> None:
        """Compute and print digital garden metrics."""
        target = path or os.environ.get(
            "GARDEN_FILE", str(self.plugin_dir / "garden.json")
        )
        if not Path(target).exists():
            self.print_warning(f"Garden file not found: {target}")
            return

        self.print_status(f"Computing garden metrics for {target}")
        try:
            metrics = compute_garden_metrics(
                Path(target),
                datetime.fromisoformat(now) if now else None,
            )
            if output_format == "brief":
                avg_days = metrics.get("avg_days_since_tend")
                avg_str = f"{avg_days:.1f}" if avg_days is not None else "n/a"
                print(
                    f"plots={metrics['plots']} "
                    f"link_density={metrics['link_density']:.2f} "
                    f"avg_days_since_tend={avg_str}"
                )
            elif output_format == "prometheus":
                label_val = label or Path(target).stem
                print(f'garden_plots{{garden="{label_val}"}} {metrics["plots"]}')
                print(
                    f'garden_link_density{{garden="{label_val}"}} {metrics["link_density"]}'
                )
                avg_days = metrics.get("avg_days_since_tend")
                if avg_days is not None:
                    print(
                        f'garden_avg_days_since_tend{{garden="{label_val}"}} {avg_days}'
                    )
            else:
                print(json.dumps(metrics, indent=2, default=str))
        except (OSError, ValueError) as e:
            self.print_error(f"Metrics failed: {e}")

    def garden_tend(self, opts: TendingOptions, include_palaces: bool = False) -> None:
        """Report and optionally apply tending actions to a digital garden.

        If include_palaces is True, also check palace health and report
        entries needing cleanup.
        """
        # Check palace health first if requested
        if include_palaces:
            print("Palace Health Check")
            print("=" * 50)
            self.prune_check(stale_days=opts.stale_days)
            print()

        target_env = os.environ.get("GARDEN_FILE", self.plugin_dir / "garden.json")
        target_path = Path(opts.path or target_env)
        if not target_path.exists():
            self.print_warning(f"Garden file not found: {target_path}")
            return

        now_dt = (
            datetime.fromisoformat(opts.now) if opts.now else datetime.now(timezone.utc)
        )
        with target_path.open(encoding="utf-8") as f:
            data = json.load(f)

        plots = data.get("garden", {}).get("plots", [])
        if not plots:
            self.print_warning("No plots found in garden.")
            return

        actions = self._compute_tending_actions(
            plots,
            now_dt,
            opts.prune_days,
            opts.stale_days,
            opts.archive_days,
        )
        ctx = TendingContext(
            data=data,
            plots=plots,
            actions=actions,
            now_dt=now_dt,
            target_path=target_path,
        )
        self._emit_tending_report(ctx, opts)

        if opts.apply:
            self._apply_tending_actions(ctx, opts)

    def _compute_tending_actions(
        self,
        plots: list[dict[str, Any]],
        now_dt: datetime,
        prune_threshold_days: int,
        stale_days: int,
        archive_days: int,
    ) -> dict[str, list[tuple[str, float | str]]]:
        """Compute tending actions based on plot freshness.

        Args:
            plots: A list of plot dictionaries.
            now_dt: The current datetime to compare against.
            prune_threshold_days: The age in days to flag a plot for pruning.
            stale_days: The age in days to flag a plot as stale.
            archive_days: The age in days to flag a plot for archiving.

        Returns:
            A dictionary of actions, with keys "prune", "stale", and "archive".

        """
        actions: dict[str, list[tuple[str, float | str]]] = {
            "prune": [],
            "stale": [],
            "archive": [],
        }

        for plot in plots:
            last = plot.get("last_tended")
            name = plot.get("name", "<unnamed>")
            if not last:
                actions["prune"].append((name, "never tended"))
                continue

            # Offset-less timestamps are UTC, as garden_metrics reads them.
            days = (
                iso_to_datetime(now_dt.isoformat()) - iso_to_datetime(last)
            ).total_seconds() / SECONDS_PER_DAY
            if days >= archive_days:
                actions["archive"].append((name, round(days, 2)))
            elif days >= stale_days:
                actions["stale"].append((name, round(days, 2)))
            elif days >= prune_threshold_days:
                actions["prune"].append((name, round(days, 2)))

        return actions

    def _emit_tending_report(self, ctx: TendingContext, opts: TendingOptions) -> None:
        """Print the tending report to the console.

        Args:
            ctx: The TendingContext for the current run.
            opts: The TendingOptions for the current run.

        """
        self.print_status(f"Tending report for {ctx.target_path}")
        if opts.prometheus:
            return

        if ctx.actions["prune"]:
            for name, age in ctx.actions["prune"]:
                print(f"  PRUNE: {name} ({age} days)")
        if ctx.actions["stale"]:
            for name, age in ctx.actions["stale"]:
                print(f"  STALE: {name} ({age} days)")
        if ctx.actions["archive"]:
            for name, reason in ctx.actions["archive"]:
                print(f"  ARCHIVE: {name} ({reason})")
        if not any(ctx.actions.values()):
            self.print_success("All plots are fresh within cadence.")

    def _apply_tending_actions(self, ctx: TendingContext, opts: TendingOptions) -> None:
        """Apply computed tending actions to the garden file.

        Create a backup of the garden file, then update plots in the garden data
        based on computed actions. Update `last_tended` timestamp for pruned
        plots, and move archived plots to the `compost` list.

        Args:
            ctx: The TendingContext for the current run.
            opts: The TendingOptions for the current run.

        """
        self.print_status("Applying tending actions (backup will be created).")
        backup = Path(str(ctx.target_path) + ".bak")
        shutil.copyfile(ctx.target_path, backup)

        updated_plots: list[dict[str, Any]] = []
        compost = ctx.data.get("garden", {}).setdefault("compost", [])
        archived: list[dict[str, Any]] = []

        archive_names = {name for name, _ in ctx.actions["archive"]}
        prune_names = {name for name, _ in ctx.actions["prune"]}

        for plot in ctx.plots:
            name = plot.get("name", "<unnamed>")
            if name in archive_names:
                plot["archived_at"] = ctx.now_dt.isoformat()
                compost.append(plot)
                archived.append(plot)
                continue
            if name in prune_names:
                plot["last_tended"] = ctx.now_dt.isoformat()
            updated_plots.append(plot)

        ctx.data.setdefault("garden", {})["plots"] = updated_plots
        ctx.data["garden"]["compost"] = compost

        with ctx.target_path.open("w", encoding="utf-8") as file:
            json.dump(ctx.data, file, indent=2)

        if opts.archive_export and archived:
            export_path = Path(opts.archive_export)
            with export_path.open("w", encoding="utf-8") as file:
                json.dump({"archived": archived}, file, indent=2)
            self.print_success(f"Archived plots exported to {export_path}")

        self.print_success(f"Tending applied. Backup saved to {backup}")


class _IndexMixin(_CLIBase):
    """Capture-index reporting, promotion, and orphan pruning."""

    def _capture_index_path(self) -> Path:
        """Resolve the capture index path (hooks/memory-palace-index.yaml)."""
        return self._data_root() / "hooks" / "memory-palace-index.yaml"

    def index_report(self, output_format: str = "text", top: int = 10) -> bool:
        """Report read-only analytics over the capture index.

        Surfaces corpus statistics, the inert-entry ratio, orphaned
        captures, the largest topic clusters, and the top promotion
        candidates. Mutates nothing.
        """
        index_path = self._capture_index_path()
        index = load_capture_index(index_path)
        stats = corpus_stats(index, plugin_root=self._data_root())
        clusters = cluster_by_domain(index)
        candidates = rank_promotion_candidates(index, limit=top)

        if output_format == "json":
            cluster_counts = sorted(
                ((d, len(k)) for d, k in clusters.items()),
                key=lambda item: item[1],
                reverse=True,
            )[:top]
            print(
                json.dumps(
                    {
                        "total": stats.total,
                        "inert_count": stats.inert_count,
                        "inert_ratio": round(stats.inert_ratio, 4),
                        "orphan_count": stats.orphan_count,
                        "by_routing_type": stats.by_routing_type,
                        "by_maturity": stats.by_maturity,
                        "by_importance_bucket": stats.by_importance_bucket,
                        "top_clusters": cluster_counts,
                        "promotion_candidates": [
                            {"key": c.key, "score": c.score, "reasons": c.reasons}
                            for c in candidates
                        ],
                    },
                    indent=2,
                )
            )
            return True

        self.print_status(f"Capture index: {index_path}")
        print(f"  Total entries:   {stats.total}")
        print(
            f"  Inert (default): {stats.inert_count} "
            f"({stats.inert_ratio:.0%} never processed)"
        )
        print(f"  Orphaned files:  {stats.orphan_count}")
        print(
            f"  Empty captures:  {stats.null_capture_count} "
            f"({stats.null_capture_ratio:.0%} captured nothing usable)"
        )
        if stats.by_null_reason:
            print(f"    by reason:     {dict(stats.by_null_reason)}")
        print(f"  By routing_type: {dict(stats.by_routing_type)}")
        print(f"  By maturity:     {dict(stats.by_maturity)}")
        print(f"  By importance:   {dict(stats.by_importance_bucket)}")

        top_clusters = sorted(
            clusters.items(), key=lambda item: len(item[1]), reverse=True
        )[:top]
        print("\n  Largest topic clusters (domain: count):")
        for domain, keys in top_clusters:
            print(f"    {domain}: {len(keys)}")

        print(f"\n  Top {len(candidates)} promotion candidates:")
        for cand in candidates:
            print(f"    [{cand.score:.3f}] {cand.title}")
            print(f"        {', '.join(cand.reasons)}")
        return True

    def index_promote(self, apply: bool = False, top: int = 0) -> bool:
        """Propose (and optionally apply) promotions over the capture index.

        Dry-run by default: prints the promote/archive proposals and
        writes nothing. With ``apply=True`` it creates a timestamped
        backup under ``data/backups/`` and then persists the changes.
        """
        index_path = self._capture_index_path()
        index = load_capture_index(index_path)
        proposals = propose_promotions(index, plugin_root=self._data_root())

        promotes = [p for p in proposals if p.action == "promote"]
        archives = [p for p in proposals if p.action == "archive"]
        self.print_status(f"Capture index: {index_path}")
        print(f"  Proposals: {len(promotes)} promote, {len(archives)} archive")

        shown = proposals if top <= 0 else proposals[:top]
        for proposal in shown:
            print(f"  [{proposal.action.upper()}] {proposal.key}")
            print(f"      changes: {proposal.changes}")
            print(f"      why: {', '.join(proposal.reasons)}")

        if not apply:
            print("\n  DRY RUN - no changes written. Re-run with --apply to commit.")
            return True

        if not proposals:
            self.print_success("Nothing to apply.")
            return True

        backup_dir = self._data_root() / "data" / "backups"
        result = apply_promotions(proposals, index_path, backup_dir=backup_dir)
        self.print_success(
            f"Applied {result.applied} proposals. Backup: {result.backup_path}"
        )
        return True

    def index_retitle(self, apply: bool = False, top: int = 0) -> bool:
        """Propose (and optionally apply) repairs to non-title titles.

        Fixing the capture hook only governs future captures. Entries
        stored before the title shape rules were right keep their bad
        titles forever, so the index still shows "- A loading state" and
        "Response" as page titles (#624). The replacement is the URL
        slug, which is what the hook's own fallback would have produced.

        Dry-run by default: prints the proposals but writes nothing.
        Idempotent, because a repaired title is proposed no further.
        """
        index_path = self._capture_index_path()
        index = load_capture_index(index_path)
        proposals = propose_title_repairs(index)

        self.print_status(f"Capture index: {index_path}")
        print(f"  Titles to repair: {len(proposals)}")
        shown = proposals if top <= 0 else proposals[:top]
        for proposal in shown:
            current = index["entries"].get(proposal.key, {}).get("title", "?")
            print(f"  [RETITLE] {proposal.key}")
            print(f"      from: {current!r}")
            print(f"      to:   {proposal.changes['title']!r}")
        if top > 0 and len(proposals) > top:
            print(f"  ... and {len(proposals) - top} more")

        if not apply:
            print("\n  DRY RUN - no changes written. Re-run with --apply to commit.")
            return True

        if not proposals:
            self.print_success("Nothing to retitle.")
            return True

        backup_dir = self._data_root() / "data" / "backups"
        result = apply_title_repairs(proposals, index_path, backup_dir=backup_dir)
        self.print_success(
            f"Repaired {result.applied} titles. Backup: {result.backup_path}"
        )
        return True

    def index_prune_orphans(self, apply: bool = False, top: int = 0) -> bool:
        """Propose (and optionally apply) hard-deletion of orphan entries.

        Orphans are entries whose ``stored_at`` file no longer exists.
        Dry-run by default: prints the keys that would be deleted but
        writes nothing. With ``apply=True`` it backs up the index, then
        removes both the entry and its hash mapping atomically.
        """
        index_path = self._capture_index_path()
        index = load_capture_index(index_path)
        try:
            keys = propose_orphan_prunes(index, self._data_root())
        except CorpusUnavailableError as exc:
            # Refuse, do not fail. This runs from the pre-commit hook
            # under set -e, so raising here would block every commit made
            # from a worktree, which is the workflow that exposes the
            # missing corpus in the first place.
            self.print_status(f"Capture index: {index_path}")
            self.print_warning(f"Skipping orphan prune: {exc}")
            return True

        self.print_status(f"Capture index: {index_path}")
        print(f"  Orphan entries to prune: {len(keys)}")
        shown = keys if top <= 0 else keys[:top]
        for key in shown:
            stored = index["entries"].get(key, {}).get("stored_at", "?")
            print(f"  [PRUNE] {key}")
            print(f"      stored_at (missing): {stored}")
        if top > 0 and len(keys) > top:
            print(f"  ... and {len(keys) - top} more")

        if not apply:
            print("\n  DRY RUN - no changes written. Re-run with --apply to commit.")
            return True

        if not keys:
            self.print_success("Nothing to prune.")
            return True

        backup_dir = self._data_root() / "data" / "backups"
        result = apply_orphan_prunes(keys, index_path, backup_dir=backup_dir)
        self.print_success(
            f"Pruned {result.applied} orphans. Backup: {result.backup_path}"
        )
        return True


class _PalaceMixin(_CLIBase):
    """Palace lifecycle: create/list/search/prune/sync/export/import."""

    def list_skills(self) -> None:
        """List the available skills in the Memory Palace."""
        self.print_status("Available Memory Palace Skills:")

        skills_dir = self.plugin_dir / "skills"
        if not skills_dir.exists():
            self.print_warning("No skills directory found")
            return

        for skill_dir in skills_dir.iterdir():
            if skill_dir.is_dir():
                skill_file = skill_dir / "SKILL.md"
                if skill_file.exists():
                    # Extract description from skill file
                    try:
                        with open(skill_file, encoding="utf-8") as f:
                            content = f.read()

                        # Extract description from YAML frontmatter
                        for line in content.split("\n"):
                            if line.startswith("description:"):
                                desc = line.split(":", 1)[1].strip().strip('"')
                                self.print_status(f"  {skill_dir.name}: {desc}")
                                break

                    except (OSError, ValueError) as e:
                        self.print_warning(
                            f"Could not read skill {skill_dir.name}: {e}"
                        )

    def create_palace(self, name: str, domain: str, metaphor: str = "building") -> bool:
        """Create a new memory palace with a given name, domain, and metaphor.

        Args:
            name: The name of the palace.
            domain: The knowledge domain of the palace (e.g., "programming").
            metaphor: The architectural metaphor for the palace (e.g., "building").

        Returns:
            True if the palace was created successfully, False otherwise.

        """
        if not name or not domain:
            self.print_error("Usage: create <name> <domain> [metaphor]")
            return False

        self.print_status(f"Creating palace '{name}' in domain '{domain}'...")

        try:
            manager = self._manager()
            manager.create_palace(name, domain, metaphor)
            return True
        except (OSError, ValueError) as e:
            self.print_error(f"Failed to create palace: {e}")
            return False

    def list_palaces(self) -> bool:
        """List all available memory palaces."""
        try:
            palaces = self._manager().list_palaces()
            if palaces:
                print("Available Memory Palaces:")
                print("-" * 60)
                for palace in palaces:
                    print(f"  {palace['id']}: {palace['name']}")
                    print(
                        f"    Domain: {palace['domain']}, Entries: {palace.get('concept_count', 0)}"
                    )
                print("-" * 60)
                print(f"Total: {len(palaces)} palaces")
            else:
                print(
                    "No palaces found. Create one with: /palace create <name> <domain>"
                )
            return True
        except (OSError, ValueError) as e:
            self.print_error(f"Failed to list palaces: {e}")
            return False

    def sync_queue(self, auto_create: bool = False, dry_run: bool = False) -> bool:
        """Sync intake queue into palaces."""
        try:
            queue_path = self._data_root() / "data" / "intake_queue.jsonl"
            results = self._manager().sync_from_queue(
                str(queue_path),
                auto_create=auto_create,
                dry_run=dry_run,
            )

            if dry_run:
                print("DRY RUN - No changes made")
                print("-" * 40)

            print(f"Processed: {results['processed']} items")
            print(f"Skipped: {results['skipped']} items")

            if results["palaces_updated"]:
                print(f"Palaces updated: {', '.join(results['palaces_updated'])}")
            if results["palaces_created"]:
                print(f"Palaces created: {', '.join(results['palaces_created'])}")
            if results["unmatched"]:
                print(f"Unmatched queries: {len(results['unmatched'])}")
                for q in results["unmatched"][:5]:
                    print(f"  - {q}")

            return True
        except FileNotFoundError as e:
            self.print_error(f"Failed to sync queue: file not found: {e}")
            return False
        except json.JSONDecodeError as e:
            self.print_error(f"Failed to sync queue: corrupt JSON: {e}")
            return False

    def prune_check(self, stale_days: int = 90) -> bool:
        """Check palaces for entries needing cleanup."""
        try:
            results = self._manager().prune_check(stale_days=stale_days)

            print("Palace Prune Check")
            print("=" * 50)
            print(f"Palaces checked: {results['palaces_checked']}")
            print()

            if (
                results["total_stale"] == 0
                and results["total_low_quality"] == 0
                and results["total_duplicates"] == 0
            ):
                print("No cleanup needed - all palaces are healthy!")
                return True

            print("Recommendations:")
            print("-" * 50)

            if results["total_stale"] > 0:
                print(f"  Stale entries (>{stale_days} days): {results['total_stale']}")
            if results["total_low_quality"] > 0:
                print(
                    f"  Low quality entries (score<0.3): {results['total_low_quality']}"
                )
            if results["total_duplicates"] > 0:
                print(f"  Duplicate entries: {results['total_duplicates']}")

            print()
            for rec in results.get("recommendations", []):
                print(f"  {rec['palace_name']} ({rec['palace_id']}):")
                if rec["stale"]:
                    print(f"    - {len(rec['stale'])} stale entries")
                if rec["low_quality"]:
                    print(f"    - {len(rec['low_quality'])} low quality entries")

            if results.get("duplicates"):
                print()
                print("  Duplicates found:")
                for dup in results["duplicates"][:5]:
                    print(f"    - '{dup['query']}' in {len(dup['locations'])} places")

            print()
            print("Run '/palace prune --apply' to clean up (requires approval)")
            return True
        except (OSError, ValueError) as e:
            self.print_error(f"Failed to check palaces: {e}")
            return False

    def prune_apply(self, actions: list[str]) -> bool:
        """Apply prune actions after user approval."""
        try:
            manager = self._manager()
            results = manager.prune_check()
            if not results["recommendations"]:
                print("No cleanup needed.")
                return True

            removed = manager.apply_prune(results, actions)
            print("Prune Applied:")
            print(f"  Stale removed: {removed['stale']}")
            print(f"  Low quality removed: {removed['low_quality']}")
            return True
        except (OSError, ValueError) as e:
            self.print_error(f"Failed to apply prune: {e}")
            return False

    def search_palaces(self, query: str, search_type: str = "semantic") -> bool:
        """Search for a query across all memory palaces."""
        if not query:
            self.print_error("Usage: search <query> [semantic|exact|fuzzy]")
            return False

        self.print_status(f"Searching for '{query}'...")

        try:
            manager = self._manager()
            if not manager.list_palaces():
                # Nothing indexed is not "no matches". A search over zero
                # palaces says nothing about the corpus, and reporting it
                # as a miss taught callers that the concept was absent.
                self.print_error("No palaces indexed; nothing was searched")
                return False
            results = manager.search_palaces(query, search_type)
            if results:
                for result in results:
                    print(f"\nPalace: {result['palace_name']} ({result['palace_id']})")
                    for match in result["matches"]:
                        item_id = match.get("concept_id") or match.get(
                            "location_id", "unknown"
                        )
                        print(f"  - [{match['type']}] {item_id}")
            else:
                print(f"No matches found for query: {query}")
            return True
        except FileNotFoundError as e:
            self.print_error(f"Search failed: file not found: {e}")
            return False
        except json.JSONDecodeError as e:
            self.print_error(f"Search failed: corrupt palace file: {e}")
            return False

    def install_skills(self) -> bool:
        """Install the Memory Palace skills into Claude's skill directory."""
        self.print_status("Installing Memory Palace skills...")

        # Find Claude's skills directory
        claude_dir = Path.home() / ".claude"
        skills_dir = None

        # Look for possible skills directories
        for path in claude_dir.rglob("skills"):
            if path.is_dir():
                skills_dir = path
                break

        if not skills_dir:
            self.print_error("Could not find Claude skills directory")
            return False

        memory_palace_skills_dir = skills_dir / "memory-palace"

        # Remove existing installation if present
        if memory_palace_skills_dir.exists():
            shutil.rmtree(memory_palace_skills_dir)

        # Copy skills
        source_skills = self.plugin_dir / "skills"
        if source_skills.exists():
            shutil.copytree(source_skills, memory_palace_skills_dir)
            self.print_success(f"Skills installed to: {memory_palace_skills_dir}")
            return True
        self.print_error("No skills directory found in plugin")
        return False

    def run_palace_manager(self, args: list[str]) -> bool:
        """Handle a subset of palace_manager commands directly."""
        if not args:
            self.print_error("No manager arguments provided")
            return False

        manager = self._manager()
        command = args[0]

        if command == "delete" and len(args) > 1:
            palace_id = args[1]
            if manager.delete_palace(palace_id):
                return True
            self.print_error(f"Palace with ID {palace_id} not found.")
            return False

        if command == "status":
            index = manager.get_master_index()
            stats = index.get("global_stats", {})
            print(f"Total palaces: {stats.get('total_palaces', 0)}")
            print(f"Total concepts: {stats.get('total_concepts', 0)}")
            for domain, count in stats.get("domains", {}).items():
                print(f"  {domain}: {count} palaces")
            return True

        self.print_warning(f"Manager command not supported: {' '.join(args)}")
        return False

    def export_palaces(self, destination: str, palaces_dir: str | None = None) -> None:
        """Export all palaces to a JSON file."""
        self.print_status(f"Exporting palaces to {destination}")
        try:
            manager = self._manager(palaces_dir)
            manager.export_state(destination)
        except FileNotFoundError as e:
            self.print_error(f"Export failed: file not found: {e}")
        except json.JSONDecodeError as e:
            self.print_error(f"Export failed: corrupt palace file: {e}")

    def import_palaces(
        self,
        source: str,
        keep_existing: bool = True,
        palaces_dir: str | None = None,
    ) -> None:
        """Import palaces from a JSON file."""
        self.print_status(f"Importing palaces from {source}")
        try:
            manager = self._manager(palaces_dir)
            manager.import_state(source, keep_existing=keep_existing)
        except FileNotFoundError as e:
            self.print_error(f"Import failed: file not found: {e}")
        except json.JSONDecodeError as e:
            self.print_error(f"Import failed: corrupt JSON in source: {e}")


class _HandoffMixin(_CLIBase):
    """Stage session-handoff units for the Stop hook to record."""

    def handoff_staging_path(self) -> Path:
        """Return the staging file the Stop hook drains.

        Under the persistent root, not the caller's working directory: a
        relative ``data/state/`` written from a project tree is a file the
        hook never reads.
        """
        return self._data_root() / "data" / "state" / "handoff_units.json"

    def handoff_stage(self, text: str) -> None:
        """Validate ``{"units": [...]}`` and add it to the staging file.

        Every unit is checked against ``SessionUnit`` here, where a refusal
        is seen. The Stop hook drops an invalid unit with a log line.
        Nothing is written unless every unit is valid.
        """
        try:
            document = json.loads(text)
        except json.JSONDecodeError as e:
            self.print_error(f"Handoff units are not JSON: {e}")
            return
        units = document.get("units") if isinstance(document, dict) else None
        if not isinstance(units, list) or not units:
            self.print_error('Expected {"units": [...]} with at least one unit')
            return
        problems = []
        for index, unit in enumerate(units):
            try:
                if not isinstance(unit, dict):
                    raise TypeError("a unit must be a JSON object")
                SessionUnit.from_dict(unit)
            except TypeError as e:
                problems.append(f"unit {index}: {e}")
        if problems:
            for problem in problems:
                self.print_error(problem)
            return

        path = self.handoff_staging_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        staged: list[Any] = []
        if path.exists():
            try:
                existing = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                self.print_error(f"Refusing to overwrite unparsable {path}: {e}")
                return
            staged = list(existing.get("units") or [])
        staged.extend(units)
        # Replaced whole, never rewritten in place: the Stop hook claims the
        # file by renaming it, and a rename only ever sees a complete file.
        tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"units": staged}, indent=2), encoding="utf-8")
        os.replace(tmp, path)
        self.print_success(f"Staged {len(units)} unit(s) in {path}")


class _ReviewRoomMixin(_CLIBase):
    """Read the review chamber for ``/review-room``.

    Capture writes through ``capture_pr_review_knowledge``. These are the
    read side the command documents: which project palaces exist, what a
    chamber holds, and the chamber rendered as markdown.
    """

    def _project_palace(
        self, palace_id: str
    ) -> tuple[ProjectPalaceManager, dict[str, Any] | None]:
        manager = ProjectPalaceManager(str(self.config_file), self._palaces_dir())
        palace = manager.load_project_palace(palace_id)
        if palace is None:
            self.print_error(f"No project palace with id {palace_id!r}")
        return manager, palace

    def review_room(self, args: argparse.Namespace) -> bool:
        """Run one review-room subcommand. Return False when none was named."""
        if args.review_cmd == "palaces":
            self.review_room_palaces()
        elif args.review_cmd == "stats":
            self.review_room_stats(args.palace)
        elif args.review_cmd == "export":
            self.review_room_export(args.palace, args.room)
        else:
            return False
        return True

    def review_room_palaces(self) -> None:
        """Print every project palace as JSON."""
        manager = ProjectPalaceManager(str(self.config_file), self._palaces_dir())
        print(json.dumps(manager.list_project_palaces(), indent=2))

    def review_room_stats(self, palace_id: str) -> None:
        """Print one chamber's counts by room, top entries and top tags."""
        manager, palace = self._project_palace(palace_id)
        if palace is not None:
            print(json.dumps(manager.get_review_chamber_stats(palace_id), indent=2))

    def review_room_export(self, palace_id: str, room: str | None) -> None:
        """Print a chamber's entries as markdown, one section each."""
        _, palace = self._project_palace(palace_id)
        if palace is None:
            return
        subrooms = palace["rooms"]["review-chamber"].get("subrooms", {})
        sections = [
            ReviewEntry.from_dict(entry).to_markdown()
            for name, subroom in subrooms.items()
            if room is None or name == room
            for entry in subroom.get("entries", [])
        ]
        print("\n".join(sections))


class MemoryPalaceCLI(
    _LifecycleMixin,
    _GardenMixin,
    _IndexMixin,
    _PalaceMixin,
    _HandoffMixin,
    _ReviewRoomMixin,
):
    """Provide the main entrypoint for all command-line operations."""

    def __init__(self) -> None:
        """Initialize the Memory Palace CLI."""
        self.script_dir = Path(__file__).parent
        self.plugin_dir = self.script_dir.parent
        self.config_file = self.plugin_dir / "config" / "settings.json"
        self.claude_config = Path.home() / ".claude" / "settings.json"
        # Set by print_error and read by main() to pick the exit status. The
        # 22 print_error call sites all report a real failure ("Failed to
        # create palace", "Search failed"), but each one returned normally and
        # the process exited 0, so callers could not tell them from a clean run.
        self.had_error = False

    def _palaces_dir(self, override: str | None = None) -> str | None:
        """Resolve the palaces directory from override or environment."""
        return override or os.environ.get("PALACES_DIR")

    def _manager(self, palaces_dir: str | None = None) -> MemoryPalaceManager:
        """Create a palace manager with optional directory override."""
        return MemoryPalaceManager(
            str(self.config_file), self._palaces_dir(palaces_dir)
        )

    def print_status(self, message: str) -> None:
        """Print a status message to the console."""
        print(f"[STATUS] {message}")

    def print_success(self, message: str) -> None:
        """Print a success message to the console."""
        print(f"[OK] {message}")

    def print_warning(self, message: str) -> None:
        """Print a warning message to the console."""
        print(f"[WARN] {message}")

    def print_error(self, message: str) -> None:
        """Print an error message and record that this run failed."""
        self.had_error = True
        print(f"[ERROR] {message}")

    def migrate_graph(self, palaces_dir: str | None) -> None:
        """Load every palace JSON into the knowledge graph (idempotent)."""
        manager = self._manager(palaces_dir)
        report = PalaceMigrator(manager.graph).migrate_all(str(manager.palaces_dir))
        for problem in report.errors:
            self.print_error(problem)
        self.print_status(
            f"Migrated {report.palaces} palace(s): {report.rooms} rooms, "
            f"{report.concepts} concepts, {report.synapses} synapses"
        )

    def migrate_encoding(self, palaces_dir: str | None, *, apply: bool = False) -> None:
        """Convert palace files from sensory to computational encoding.

        Reports by default and writes only under ``apply``, matching
        every other write-capable subcommand here.
        """
        manager = self._manager(palaces_dir)
        target = Path(manager.palaces_dir)
        report = migrate_sensory_to_computational(target, apply=apply)

        for path, reason in report.skipped:
            self.print_error(f"skipped {path.name}: {reason}")

        verb = "Rewrote" if apply else "Would rewrite"
        self.print_status(
            f"Scanned {report.scanned} palace file(s) under {target}: "
            f"{verb} {len(report.rewritten)}, "
            f"{len(report.unchanged)} already converted, "
            f"{len(report.skipped)} skipped"
        )
        for path in report.rewritten:
            self.print_status(f"  {verb.lower()}: {path.name}")
        if not apply and report.rewritten:
            self.print_status("Re-run with --apply to write these changes")


def _add_zero_arg_commands(subparsers: Any) -> None:
    """Register subcommands that take no arguments."""
    subparsers.add_parser("enable", help="Enable the memory palace plugin")
    subparsers.add_parser("disable", help="Disable the memory palace plugin")
    subparsers.add_parser("status", help="Show plugin status and statistics")
    subparsers.add_parser("skills", help="List available skills")
    subparsers.add_parser("install", help="Install skills into Claude")
    subparsers.add_parser("list", help="List all memory palaces")


def _add_garden_command(subparsers: Any) -> None:
    """Register the ``garden`` subcommand and its metrics/tend forms."""
    garden_parser = subparsers.add_parser("garden", help="Digital garden utilities")
    garden_sub = garden_parser.add_subparsers(dest="garden_cmd", help="Garden commands")

    metrics = garden_sub.add_parser("metrics", help="Compute digital garden metrics")
    metrics.add_argument(
        "--path",
        help="Path to garden JSON (default: GARDEN_FILE or ./garden.json)",
    )
    metrics.add_argument(
        "--now",
        help="Override timestamp (ISO 8601) for reproducible runs",
    )
    metrics.add_argument(
        "--format",
        choices=["json", "brief", "prometheus"],
        default="json",
        help="Output format",
    )
    metrics.add_argument("--label", help="Prometheus label (defaults to file stem)")

    tend = garden_sub.add_parser(
        "tend",
        help="Report tending actions based on freshness cadence",
    )
    tend.add_argument(
        "--path",
        help="Path to garden JSON (default: GARDEN_FILE or ./garden.json)",
    )
    tend.add_argument("--now", help="Override timestamp (ISO 8601)")
    tend.add_argument(
        "--prune-days",
        type=int,
        default=2,
        help="Days since tend to flag for quick prune",
    )
    tend.add_argument(
        "--stale-days",
        type=int,
        default=7,
        help="Days since tend to flag as stale",
    )
    tend.add_argument(
        "--archive-days",
        type=int,
        default=30,
        help="Days since tend to flag for archive",
    )
    tend.add_argument(
        "--apply",
        action="store_true",
        help=(
            "Write back updates: set last_tended for pruned plots and "
            "move archived plots to compost"
        ),
    )
    tend.add_argument(
        "--archive-export",
        help="Path to write archived plots (JSON) when applying",
    )
    tend.add_argument(
        "--prometheus",
        action="store_true",
        help="Emit tending counts in Prometheus format",
    )
    tend.add_argument(
        "--label",
        help="Prometheus garden label (defaults to file stem)",
    )
    tend.add_argument(
        "--palaces",
        action="store_true",
        help="Also check palace health and report entries needing cleanup",
    )


def _add_index_command(subparsers: Any) -> None:
    """Register the ``index`` subcommand for capture-index analytics."""
    index_parser = subparsers.add_parser(
        "index", help="Analyze the web-capture index (read-only)"
    )
    index_sub = index_parser.add_subparsers(dest="index_cmd", help="Index commands")

    report = index_sub.add_parser(
        "report", help="Corpus stats, inert ratio, clusters, candidates"
    )
    report.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="Output format",
    )
    report.add_argument(
        "--top",
        type=int,
        default=10,
        help="How many clusters/candidates to show",
    )

    promote = index_sub.add_parser(
        "promote", help="Propose promote/archive actions (dry-run by default)"
    )
    promote.add_argument(
        "--apply",
        action="store_true",
        help="Persist changes after a timestamped backup (default: dry-run)",
    )
    promote.add_argument(
        "--top",
        type=int,
        default=0,
        help="Limit how many proposals to print (0 = all)",
    )

    retitle = index_sub.add_parser(
        "retitle",
        help="Repair stored titles that are not titles (dry-run by default)",
    )
    retitle.add_argument(
        "--apply",
        action="store_true",
        help="Persist repairs after a timestamped backup (default: dry-run)",
    )
    retitle.add_argument(
        "--top",
        type=int,
        default=0,
        help="Limit how many repairs to print (0 = all)",
    )

    prune = index_sub.add_parser(
        "prune-orphans",
        help="Hard-delete entries whose backing file is gone (dry-run by default)",
    )
    prune.add_argument(
        "--apply",
        action="store_true",
        help="Persist deletions after a timestamped backup (default: dry-run)",
    )
    prune.add_argument(
        "--top",
        type=int,
        default=0,
        help="Limit how many orphans to print (0 = all)",
    )


def _add_bundle_commands(subparsers: Any) -> None:
    """Register the export/import bundle commands."""
    export_parser = subparsers.add_parser(
        "export", help="Export all palaces to a bundle"
    )
    export_parser.add_argument(
        "--destination", required=True, help="Destination JSON path"
    )
    export_parser.add_argument("--palaces-dir", help="Override palaces directory")

    import_parser = subparsers.add_parser("import", help="Import palaces from a bundle")
    import_parser.add_argument("--source", required=True, help="Source bundle JSON")
    import_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing palaces with same IDs",
    )
    import_parser.add_argument("--palaces-dir", help="Override palaces directory")


def _add_create_command(subparsers: Any) -> None:
    """Register the ``create`` subcommand."""
    create_parser = subparsers.add_parser("create", help="Create a new memory palace")
    create_parser.add_argument("name", help="Palace name")
    create_parser.add_argument("domain", help="Palace domain")
    create_parser.add_argument(
        "--metaphor", default="building", help="Architectural metaphor"
    )


def _add_sync_command(subparsers: Any) -> None:
    """Register the ``sync`` subcommand."""
    sync_parser = subparsers.add_parser("sync", help="Sync intake queue into palaces")
    sync_parser.add_argument(
        "--auto-create",
        action="store_true",
        help="Create new palaces for unmatched domains",
    )
    sync_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without applying",
    )


def _add_prune_command(subparsers: Any) -> None:
    """Register the ``prune`` subcommand."""
    prune_parser = subparsers.add_parser("prune", help="Check/apply palace cleanup")
    prune_parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply prune actions (requires prior check)",
    )
    prune_parser.add_argument(
        "--stale-days",
        type=int,
        default=90,
        help="Days before entry is considered stale (default: 90)",
    )


def _add_search_command(subparsers: Any) -> None:
    """Register the ``search`` subcommand."""
    search_parser = subparsers.add_parser("search", help="Search across all palaces")
    search_parser.add_argument("query", help="Search query")
    search_parser.add_argument(
        "--type",
        default="semantic",
        choices=["semantic", "exact", "fuzzy"],
        help="Search type",
    )


def _add_migrate_command(subparsers: Any) -> None:
    """Register the ``migrate`` subcommand and its two targets."""
    migrate_parser = subparsers.add_parser(
        "migrate", help="One-shot migrations of stored palace data"
    )
    migrate_sub = migrate_parser.add_subparsers(
        dest="migrate_cmd", help="What to migrate"
    )
    graph = migrate_sub.add_parser(
        "graph", help="Load palace JSON files into knowledge_graph.db (safe to rerun)"
    )
    graph.add_argument(
        "--palaces-dir", default=None, help="Override the palaces directory"
    )
    encoding = migrate_sub.add_parser(
        "encoding",
        help=(
            "Convert palace files from sensory_encoding to "
            "computational_encoding (default: dry run)"
        ),
    )
    encoding.add_argument(
        "--palaces-dir", default=None, help="Override the palaces directory"
    )
    encoding.add_argument(
        "--apply",
        action="store_true",
        help="Rewrite the palace files in place (default: report only)",
    )


def _add_manager_command(subparsers: Any) -> None:
    """Register the ``manager`` passthrough subcommand."""
    manager_parser = subparsers.add_parser(
        "manager", help="Run palace manager directly"
    )
    manager_parser.add_argument(
        "manager_args",
        nargs=argparse.REMAINDER,
        help="Arguments to pass to palace_manager.py",
    )


def _add_handoff_command(subparsers: Any) -> None:
    """Register ``handoff stage`` for the session-handoff skill."""
    handoff_parser = subparsers.add_parser(
        "handoff", help="Stage session-handoff units for +recall"
    )
    handoff_sub = handoff_parser.add_subparsers(
        dest="handoff_cmd", help="Handoff commands"
    )
    stage = handoff_sub.add_parser(
        "stage", help='Stage {"units": [...]} for the Stop hook to record'
    )
    stage.add_argument(
        "--file",
        default="-",
        help="JSON file holding the units, or - for stdin (default)",
    )


def _add_review_room_command(subparsers: Any) -> None:
    """Register the read side of ``/review-room``."""
    review = subparsers.add_parser(
        "review-room", help="Read project palace review chambers"
    )
    review_sub = review.add_subparsers(dest="review_cmd", help="Review room commands")
    review_sub.add_parser("palaces", help="List project palaces as JSON")
    stats = review_sub.add_parser("stats", help="Counts for one review chamber")
    stats.add_argument("--palace", required=True, help="Project palace id")
    export = review_sub.add_parser("export", help="Render a chamber as markdown")
    export.add_argument("--palace", required=True, help="Project palace id")
    export.add_argument("--room", help="Only this room, e.g. decisions")


def build_parser() -> argparse.ArgumentParser:
    """Construct and return the CLI argument parser.

    Each subcommand is registered by a dedicated ``_add_*_command``
    helper so this function stays a thin coordinator (C-46).
    """
    parser = argparse.ArgumentParser(
        description="Memory Palace Plugin CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s enable                 # Enable the plugin
  %(prog)s create 'Code Fortress' programming --metaphor fortress
  %(prog)s search 'Rust ownership'
  %(prog)s status                 # Show current status
        """,
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    _add_zero_arg_commands(subparsers)
    _add_garden_command(subparsers)
    _add_index_command(subparsers)
    _add_bundle_commands(subparsers)
    _add_create_command(subparsers)
    _add_sync_command(subparsers)
    _add_prune_command(subparsers)
    _add_search_command(subparsers)
    _add_migrate_command(subparsers)
    _add_manager_command(subparsers)
    _add_handoff_command(subparsers)
    _add_review_room_command(subparsers)
    return parser


def main() -> None:
    """CLI entrypoint."""
    cli = MemoryPalaceCLI()
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    def handle_garden() -> None:
        if args.garden_cmd == "metrics":
            cli.garden_metrics(args.path, args.now, args.format, args.label)
        elif args.garden_cmd == "tend":
            cli.garden_tend(
                TendingOptions(
                    path=args.path,
                    now=args.now,
                    prune_days=args.prune_days,
                    stale_days=args.stale_days,
                    archive_days=args.archive_days,
                    apply=args.apply,
                    archive_export=args.archive_export,
                    prometheus=args.prometheus,
                    label=args.label,
                ),
                include_palaces=getattr(args, "palaces", False),
            )
        else:
            parser.print_help()

    def handle_index() -> None:
        if args.index_cmd == "report":
            cli.index_report(output_format=args.format, top=args.top)
        elif args.index_cmd == "promote":
            cli.index_promote(apply=args.apply, top=args.top)
        elif args.index_cmd == "retitle":
            cli.index_retitle(apply=args.apply, top=args.top)
        elif args.index_cmd == "prune-orphans":
            cli.index_prune_orphans(apply=args.apply, top=args.top)
        else:
            parser.print_help()

    def handle_migrate() -> None:
        if args.migrate_cmd == "graph":
            cli.migrate_graph(args.palaces_dir)
        elif args.migrate_cmd == "encoding":
            cli.migrate_encoding(args.palaces_dir, apply=args.apply)
        else:
            parser.print_help()

    def handle_handoff() -> None:
        if args.handoff_cmd == "stage":
            source = args.file
            text = (
                sys.stdin.read()
                if source == "-"
                else Path(source).read_text(encoding="utf-8")
            )
            cli.handoff_stage(text)
        else:
            parser.print_help()

    handlers = {
        "enable": cli.enable_plugin,
        "disable": cli.disable_plugin,
        "status": cli.show_status,
        "skills": cli.list_skills,
        "install": cli.install_skills,
        "create": lambda: cli.create_palace(args.name, args.domain, args.metaphor),
        "list": cli.list_palaces,
        "sync": lambda: cli.sync_queue(
            auto_create=getattr(args, "auto_create", False),
            dry_run=getattr(args, "dry_run", False),
        ),
        "prune": lambda: (
            cli.prune_apply(["stale", "low_quality"])
            if getattr(args, "apply", False)
            else cli.prune_check(stale_days=getattr(args, "stale_days", 90))
        ),
        "search": lambda: cli.search_palaces(args.query, args.type),
        "garden": handle_garden,
        "index": handle_index,
        "migrate": handle_migrate,
        "handoff": handle_handoff,
        "review-room": lambda: None if cli.review_room(args) else parser.print_help(),
        "export": lambda: cli.export_palaces(args.destination, args.palaces_dir),
        "import": lambda: cli.import_palaces(
            args.source,
            keep_existing=not args.overwrite,
            palaces_dir=args.palaces_dir,
        ),
        "manager": lambda: cli.run_palace_manager(args.manager_args),
    }

    handler = handlers.get(args.command)
    if handler:
        handler()
    else:
        parser.print_help()

    if cli.had_error:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
