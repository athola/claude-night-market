#!/usr/bin/env python3
"""Meta-evaluation of evaluation-related skills and frameworks.

This script validates that evaluation-related skills follow their own quality
standards, preventing cargo cult patterns and ensuring recursive validation.

Checks:
- Evaluation skills have tests validating their quality criteria
- Documentation follows the standards it defines
- Verification steps exist after code examples
- Anti-cargo cult patterns are enforced
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None

try:
    from sanctum.validators import parse_frontmatter as _parse_frontmatter_canonical
except ImportError:
    _parse_frontmatter_canonical = None

# Evaluation thresholds (configurable)
MIN_CODE_BLOCK_LINES = 3  # Skip language annotation check for blocks shorter than this


class MetaEvaluator:
    """Validate that evaluation skills meet their own standards."""

    # Evaluation skills from the inventory
    EVALUATION_SKILLS = {
        # Abstract plugin
        "abstract": [
            "skills-eval-playbook",
            "hooks-eval-playbook",
            "modular-skills",
            "subagent-testing",
        ],
        # Imbue plugin
        "imbue": [
            "proof-of-work",
            "review-core",
            "structured-output",
        ],
        # Leyline plugin
        "leyline": [
            "evaluation-framework",
            "testing-quality-standards",
        ],
        # Pensive plugin (review skills)
        "pensive": [
            "test-review-playbook",
            "api-review-playbook",
            "architecture-review-playbook",
            "bug-review-playbook",
        ],
        # Sanctum plugin (validation skills)
        "sanctum": ["pr-review-playbook", "test-updates", "git-workspace-review"],
        # Parseltongue plugin (testing skills)
        "parseltongue": ["python-testing", "python-performance"],
        # Conserve plugin (quality skills)
        "conserve": ["code-quality-principles", "context-optimization"],
    }

    # Thresholds for quality checks
    CODE_BLOCK_VERIFICATION_THRESHOLD = 2
    PASS_RATE_WARNING_THRESHOLD = 50
    PASS_RATE_CAUTION_THRESHOLD = 80

    def __init__(
        self,
        plugins_root: Path,
        verbose: bool = False,
        evaluation_skills: dict[str, list[str]] | None = None,
    ):
        """Initialize evaluator with path to plugins root directory.

        ``evaluation_skills`` replaces the class-level skill inventory so a
        caller can scope evaluation without editing the constant. When it is
        omitted the class default ``EVALUATION_SKILLS`` is used.
        """
        self.plugins_root = plugins_root
        self.verbose = verbose
        self.issues: list[dict[str, Any]] = []
        if evaluation_skills is not None:
            self.EVALUATION_SKILLS = evaluation_skills

    def check_file_exists(self, skill_path: Path) -> bool:
        """Check if skill SKILL.md exists."""
        return (skill_path / "SKILL.md").exists()

    def read_skill_content(self, skill_path: Path) -> str | None:
        """Read skill content from SKILL.md."""
        skill_file = skill_path / "SKILL.md"
        try:
            with skill_file.open(encoding="utf-8") as f:
                return f.read()
        except (OSError, UnicodeDecodeError) as e:
            if self.verbose:
                print(f"[ERROR] Failed to read {skill_file}: {e}")
            return None

    def check_verification_steps(self, content: str, skill_name: str) -> bool:
        """Check if code examples include verification steps."""
        # Look for code blocks
        code_blocks = re.findall(r"```[\w]*\n([^`]+)```", content, re.MULTILINE)

        if not code_blocks:
            return True  # No code blocks to verify

        # Check for verification patterns after code blocks
        content_lower = content.lower()
        has_verification = "verification" in content_lower or "verify" in content_lower

        exceeds_threshold = len(code_blocks) > self.CODE_BLOCK_VERIFICATION_THRESHOLD
        if not has_verification and exceeds_threshold:
            self.issues.append(
                {
                    "type": "missing_verification",
                    "skill": skill_name,
                    "severity": "medium",
                    "message": (
                        f"Skill has {len(code_blocks)} code blocks"
                        " but no verification steps"
                    ),
                    "fix": (
                        'Add "**Verification:** Run `command` to verify" after examples'
                    ),
                }
            )
            return False

        return True

    def check_concrete_quick_start(self, content: str, skill_name: str) -> bool:
        """Check if Quick Start has concrete commands."""
        # Look for Quick Start section
        quick_start_match = re.search(
            r"## Quick Start\s+(.*?)(?=##|\Z)", content, re.DOTALL | re.IGNORECASE
        )

        if not quick_start_match:
            return True  # No Quick Start section

        quick_start_content = quick_start_match.group(1)

        # Check for concrete indicators (code blocks, commands)
        has_concrete = (
            "```" in quick_start_content
            or "python" in quick_start_content.lower()
            or "bash" in quick_start_content.lower()
            or "`" in quick_start_content
        )

        # Check for abstract indicators (should, configure, set up)
        is_abstract = (
            "should " in quick_start_content.lower()
            or "configure " in quick_start_content.lower()
        ) and "python" not in quick_start_content.lower()

        if is_abstract and not has_concrete:
            self.issues.append(
                {
                    "type": "abstract_quick_start",
                    "skill": skill_name,
                    "severity": "high",
                    "message": (
                        "Quick Start uses abstract descriptions"
                        " instead of concrete commands"
                    ),
                    "fix": "Replace 'Configure X' with 'Run `command` to configure X'",
                }
            )
            return False

        return True

    def check_quality_criteria_defined(self, content: str, skill_name: str) -> bool:
        """Check if evaluation skill defines quality criteria."""
        # Look for quality-related terms
        quality_terms = [
            "quality",
            "criteria",
            "standard",
            "threshold",
            "metric",
            "scor",
            "evaluat",
        ]

        content_lower = content.lower()
        has_quality = any(term in content_lower for term in quality_terms)

        if not has_quality:
            self.issues.append(
                {
                    "type": "missing_quality_criteria",
                    "skill": skill_name,
                    "severity": "high",
                    "message": (
                        "Evaluation skill doesn't define quality criteria or scoring"
                    ),
                    "fix": (
                        "Add quality criteria, scoring rubric, or evaluation thresholds"
                    ),
                }
            )
            return False

        return True

    def check_anti_cargo_cult(self, content: str, skill_name: str) -> bool:
        """Check if skill documents anti-cargo-cult patterns."""
        # For evaluation skills, check if they warn about common anti-patterns
        anti_pattern_terms = [
            "anti-pattern",
            "cargo cult",
            "testing theater",
            "abstract",
            "verification",
        ]

        content_lower = content.lower()
        has_anti_cargo_cult = any(term in content_lower for term in anti_pattern_terms)

        if not has_anti_cargo_cult:
            # Only report as issue in verbose mode (low severity)
            if self.verbose:
                self.issues.append(
                    {
                        "type": "missing_anti_cargo_cult",
                        "skill": skill_name,
                        "severity": "low",
                        "message": (
                            "Evaluation skill doesn't document anti-cargo-cult patterns"
                        ),
                        "fix": (
                            "Add section warning against testing theater"
                            " and abstract documentation"
                        ),
                    }
                )
            return False

        return True

    def check_tests_exist(self, plugin: str, skill: str) -> bool:
        """Check if skill has corresponding test file."""
        # Convert skill name (with hyphens) to test file name (with underscores)
        test_name = skill.replace("-", "_")

        # Look for test file patterns
        test_patterns = [
            self.plugins_root
            / plugin
            / "tests"
            / "unit"
            / "skills"
            / f"test_{test_name}.py",
            self.plugins_root / plugin / "tests" / f"test_{test_name}.py",
            self.plugins_root / plugin / "tests" / "unit" / f"test_{test_name}.py",
        ]

        for test_path in test_patterns:
            if test_path.exists():
                return True

        # For critical evaluation skills, missing tests is a high severity issue
        critical_skills = {
            "abstract": [
                "skills-eval-playbook",
                "hooks-eval-playbook",
                "modular-skills",
            ],
            "imbue": ["proof-of-work"],
            "leyline": ["evaluation-framework", "testing-quality-standards"],
        }

        if plugin in critical_skills and skill in critical_skills[plugin]:
            self.issues.append(
                {
                    "type": "missing_tests",
                    "skill": f"{plugin}:{skill}",
                    "severity": "high",
                    "message": "Critical evaluation skill lacks BDD test validation",
                    "fix": (
                        f"Create tests/unit/skills/test_{skill}.py with quality checks"
                    ),
                }
            )
            return False

        return True

    def _parse_frontmatter(self, content: str) -> dict[str, Any]:
        """Parse YAML frontmatter from skill content."""
        if _parse_frontmatter_canonical is not None:
            result = _parse_frontmatter_canonical(content)
            return result if result is not None else {}

        fm_match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
        if not fm_match:
            return {}
        if yaml is None:
            raw = fm_match.group(1)
            modules: list[str] = []
            in_modules = False
            for line in raw.splitlines():
                if line.startswith("modules:"):
                    in_modules = True
                    continue
                if in_modules:
                    stripped = line.strip()
                    if stripped.startswith("- "):
                        modules.append(stripped[2:].strip())
                    elif stripped and not stripped.startswith("-"):
                        in_modules = False
            return {"modules": modules} if modules else {}
        try:
            return yaml.safe_load(fm_match.group(1)) or {}
        except yaml.YAMLError:
            return {}

    def _resolve_module_path(self, skill_path: Path, module_entry: str) -> Path | None:
        """Resolve a frontmatter module entry to an existing path.

        Handles two conventions:
        - Full relative path: ``modules/validation-protocols.md``
        - Bare name (no extension, no slash): ``unit-testing``
          resolved as ``modules/<name>.md``

        Returns the resolved Path if it exists, otherwise None.
        """
        candidate = skill_path / module_entry
        if candidate.exists():
            return candidate
        # Bare-name fallback: treat as modules/<name>.md
        if "/" not in module_entry and not module_entry.endswith(".md"):
            fallback = skill_path / "modules" / f"{module_entry}.md"
            if fallback.exists():
                return fallback
        return None

    def check_module_references(
        self, skill_path: Path, frontmatter: dict[str, Any], skill_name: str
    ) -> bool:
        """Check module references in frontmatter and for orphaned module files."""
        modules_listed: list[str] = frontmatter.get("modules", []) or []
        passed = True

        # Resolve each listed entry and collect the canonical paths found.
        resolved_paths: set[Path] = set()
        for module_entry in modules_listed:
            resolved = self._resolve_module_path(skill_path, module_entry)
            if resolved is None:
                self.issues.append(
                    {
                        "type": "missing_module_file",
                        "skill": skill_name,
                        "severity": "medium",
                        "message": (
                            f"Module listed in frontmatter not found: {module_entry}"
                        ),
                        "fix": (
                            f"Create the file for '{module_entry}' or remove it from"
                            " the modules: list in frontmatter"
                        ),
                    }
                )
                passed = False
            else:
                resolved_paths.add(resolved.resolve())

        # Check for .md files in modules/ that are NOT covered by the frontmatter list.
        modules_dir = skill_path / "modules"
        if modules_dir.is_dir():
            for md_file in sorted(modules_dir.glob("*.md")):
                if md_file.resolve() not in resolved_paths:
                    rel = md_file.relative_to(skill_path)
                    self.issues.append(
                        {
                            "type": "unlisted_module_file",
                            "skill": skill_name,
                            "severity": "low",
                            "message": (
                                f"Module file exists but not listed in frontmatter:"
                                f" {rel}"
                            ),
                            "fix": (
                                f"Add {rel} to the modules: list in frontmatter"
                                " or remove the file"
                            ),
                        }
                    )
                    passed = False

        return passed

    def check_code_examples(self, content: str, skill_name: str) -> bool:
        """Check that fenced code blocks have language annotations."""
        # Match fenced code blocks: opening fence, optional language, newline, body,
        # closing fence
        pattern = re.compile(r"^```(\w*)\n(.*?)^```", re.MULTILINE | re.DOTALL)
        passed = True

        for match in pattern.finditer(content):
            lang = match.group(1)
            body = match.group(2)
            line_count = len(body.splitlines())

            # Skip very short blocks
            if line_count < MIN_CODE_BLOCK_LINES:
                continue

            if not lang:
                self.issues.append(
                    {
                        "type": "unannotated_code_block",
                        "skill": skill_name,
                        "severity": "low",
                        "message": (
                            f"Code block ({line_count} lines) missing language"
                            " annotation"
                        ),
                        "fix": (
                            "Add a language tag after the opening fence,"
                            " e.g. ```python or ```bash"
                        ),
                    }
                )
                passed = False

        return passed

    def check_cross_references(
        self, skill_path: Path, content: str, skill_name: str
    ) -> bool:
        """Check that relative markdown links point to files that exist."""
        # Match [text](path) where path is not an http/https URL
        link_pattern = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
        passed = True

        for match in link_pattern.finditer(content):
            link_target = match.group(2)

            # Skip absolute URLs and anchor-only links
            if link_target.startswith(("http://", "https://", "#")):
                continue

            # Strip anchor fragment from path
            path_part = link_target.split("#")[0]
            if not path_part:
                continue

            full_path = skill_path / path_part
            if not full_path.exists():
                self.issues.append(
                    {
                        "type": "broken_cross_reference",
                        "skill": skill_name,
                        "severity": "medium",
                        "message": f"Broken internal link: {link_target}",
                        "fix": (
                            f"Fix the link target or create the missing file:"
                            f" {path_part}"
                        ),
                    }
                )
                passed = False

        return passed

    def evaluate_skill(self, plugin: str, skill: str) -> dict[str, Any]:
        """Evaluate a single evaluation skill."""
        skill_path = self.plugins_root / plugin / "skills" / skill

        results: dict[str, Any] = {
            "plugin": plugin,
            "skill": skill,
            "path": str(skill_path),
            "checks": {},
            "issues": [],
        }

        # Check if skill exists
        if not self.check_file_exists(skill_path):
            results["checks"]["exists"] = False
            self.issues.append(
                {
                    "type": "missing_skill",
                    "skill": f"{plugin}:{skill}",
                    "severity": "critical",
                    "message": "Skill directory not found",
                    "fix": "Create skill directory with SKILL.md",
                }
            )
            return results

        results["checks"]["exists"] = True

        # Read content
        content = self.read_skill_content(skill_path)
        if content is None:
            return results

        results["checks"].update(
            self._run_content_checks(content, skill_path, plugin, skill)
        )

        return results

    def _run_content_checks(
        self, content: str, skill_path: Path, plugin: str, skill: str
    ) -> dict[str, bool]:
        """Run every content-level check and return their pass/fail flags.

        Each check may append to ``self.issues``, so the call order below is
        also the order issues are reported in.
        """
        skill_name = f"{plugin}:{skill}"
        frontmatter = self._parse_frontmatter(content)
        return {
            "verification": self.check_verification_steps(content, skill_name),
            "concrete_quick_start": self.check_concrete_quick_start(
                content, skill_name
            ),
            "quality_criteria": self.check_quality_criteria_defined(
                content, skill_name
            ),
            "anti_cargo_cult": self.check_anti_cargo_cult(content, skill_name),
            "code_examples": self.check_code_examples(content, skill_name),
            "tests_exist": self.check_tests_exist(plugin, skill),
            "module_references": self.check_module_references(
                skill_path, frontmatter, skill_name
            ),
            "cross_references": self.check_cross_references(
                skill_path, content, skill_name
            ),
        }

    def _issues_by_skill(self) -> dict[str, list[dict[str, Any]]]:
        """Group ``self.issues`` by their ``skill`` key in one pass."""
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for issue in self.issues:
            grouped[issue["skill"]].append(issue)
        return grouped

    def evaluate_all(self) -> dict[str, Any]:
        """Evaluate all evaluation skills."""
        all_results: dict[str, Any] = {
            "skills_evaluated": 0,
            "skills_passed": 0,
            "skills_with_issues": 0,
            "total_issues": 0,
            "by_severity": {"critical": 0, "high": 0, "medium": 0, "low": 0},
            "results": [],
        }

        evaluated_names: list[str] = []
        for plugin, skills in self.EVALUATION_SKILLS.items():
            for skill in skills:
                result = self.evaluate_skill(plugin, skill)
                all_results["results"].append(result)
                all_results["skills_evaluated"] += 1
                evaluated_names.append(f"{plugin}:{skill}")

        issues_by_skill = self._issues_by_skill()
        for skill_name in evaluated_names:
            skill_issues = issues_by_skill.get(skill_name, [])
            if skill_issues:
                all_results["skills_with_issues"] += 1
                all_results["total_issues"] += len(skill_issues)
                for issue in skill_issues:
                    severity = issue.get("severity", "low")
                    all_results["by_severity"][severity] += 1
            else:
                all_results["skills_passed"] += 1

        return all_results

    def print_results(self, results: dict[str, Any]) -> None:
        """Print evaluation results."""
        print("\n" + "=" * 60)
        print("META-EVALUATION RESULTS")
        print("=" * 60)

        # Show which plugins are being evaluated
        plugins_evaluated = list(self.EVALUATION_SKILLS.keys())
        print(f"\nPlugins: {', '.join(plugins_evaluated)}")

        # Summary
        print(f"\nSkills Evaluated: {results['skills_evaluated']}")
        print(f"Skills Passed: {results['skills_passed']}")
        print(f"Skills with Issues: {results['skills_with_issues']}")
        print(f"\nTotal Issues: {results['total_issues']}")

        # By severity
        print("\nIssues by Severity:")
        for severity, count in results["by_severity"].items():
            if count > 0:
                print(f"  {severity.upper()}: {count}")

        # Individual skill results
        if self.verbose or results["total_issues"] > 0:
            print("\n" + "=" * 60)
            print("DETAILED RESULTS")
            print("=" * 60)

            issues_by_skill = self._issues_by_skill()
            for result in results["results"]:
                skill_name = f"{result['plugin']}:{result['skill']}"
                skill_issues = issues_by_skill.get(skill_name, [])

                if skill_issues:
                    print(f"\n{skill_name}:")
                    for issue in skill_issues:
                        severity = issue.get("severity", "low").upper()
                        print(f"  [{severity}] {issue['message']}")
                        if "fix" in issue:
                            print(f"    → Fix: {issue['fix']}")

    def print_summary(self, results: dict[str, Any]) -> None:
        """Print summary and recommendations."""
        print("\n" + "=" * 60)
        print("SUMMARY & RECOMMENDATIONS")
        print("=" * 60)

        if results["total_issues"] == 0:
            print("\n✅ All evaluation skills meet quality standards!")
            print("\nRecursive validation is working correctly.")
            return

        # Critical issues
        if results["by_severity"]["critical"] > 0:
            critical_count = results["by_severity"]["critical"]
            print(f"\n🔴 CRITICAL: {critical_count} critical issues found")
            print("   These indicate evaluation skills are missing or broken.")
            print("   Action: Create or fix these skills immediately.")

        # High issues
        if results["by_severity"]["high"] > 0:
            print(f"\n🟠 HIGH: {results['by_severity']['high']} high-priority issues")
            print("   These indicate quality standards are not being met.")
            print(
                "   Action: Add missing quality criteria, tests, or concrete examples."
            )

        # Medium issues
        if results["by_severity"]["medium"] > 0:
            medium_count = results["by_severity"]["medium"]
            print(f"\n🟡 MEDIUM: {medium_count} medium-priority issues")
            print("   These affect navigation and documentation quality.")
            print("   Action: include verification steps after code examples.")

        # Low issues
        if results["by_severity"]["low"] > 0:
            print(f"\n🔵 LOW: {results['by_severity']['low']} low-priority issues")
            print("   These are improvements to anti-cargo-cult documentation.")
            print("   Action: Add anti-pattern warnings to prevent cargo cult.")

        # Pass rate
        pass_rate = (
            (results["skills_passed"] / results["skills_evaluated"] * 100)
            if results["skills_evaluated"] > 0
            else 0
        )
        print(f"\nPass Rate: {pass_rate:.1f}%")

        if pass_rate < self.PASS_RATE_WARNING_THRESHOLD:
            print("\n⚠️  WARNING: Less than half of evaluation skills meet standards.")
            print("   Recursive validation is broken.")
            print("   Priority: Address critical and high issues immediately.")
        elif pass_rate < self.PASS_RATE_CAUTION_THRESHOLD:
            print("\n⚠️  CAUTION: Many evaluation skills need improvement.")
            print("   Priority: Address high and medium issues.")
        else:
            print("\n✓ GOOD: Most evaluation skills meet quality standards.")
            print("   Continue improving remaining issues.")


def main() -> None:
    """Run meta-evaluation and print results."""
    parser = argparse.ArgumentParser(
        description="Meta-evaluation of evaluation-related skills"
    )
    parser.add_argument(
        "--plugins-root",
        type=Path,
        default=Path.cwd() / "plugins",
        help="Root directory containing plugins (default: ./plugins)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Show detailed results for all skills",
    )
    parser.add_argument(
        "--plugin",
        help="Evaluate specific plugin only",
    )

    args = parser.parse_args()

    # Validate plugins root
    if not args.plugins_root.exists():
        print(f"[ERROR] Plugins root not found: {args.plugins_root}")
        sys.exit(1)

    # If specific plugin requested, scope the inventory to it
    inventory = MetaEvaluator.EVALUATION_SKILLS
    evaluation_skills: dict[str, list[str]] | None = None
    if args.plugin:
        if args.plugin in inventory:
            evaluation_skills = {args.plugin: inventory[args.plugin]}
        else:
            print(f"[WARN] Plugin {args.plugin} not in evaluation skills inventory")
            print(f"Available plugins: {list(inventory.keys())}")

    evaluator = MetaEvaluator(
        args.plugins_root,
        verbose=args.verbose,
        evaluation_skills=evaluation_skills,
    )

    # Run evaluation
    results = evaluator.evaluate_all()

    # Print results
    evaluator.print_results(results)
    evaluator.print_summary(results)

    # Exit code based on results
    if results["by_severity"]["critical"] > 0:
        sys.exit(1)  # Critical issues
    elif results["by_severity"]["high"] > 0:
        sys.exit(1)  # High priority issues
    elif results["total_issues"] > 0:
        sys.exit(0)  # Issues exist but not critical
    else:
        sys.exit(0)  # All clean


if __name__ == "__main__":
    main()
