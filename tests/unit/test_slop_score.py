"""The CI slop gate scores from the YAML, not from a copy of it.

`slop-check.yml` carried its own inline `TIER1=`/`TIER2=` grep
alternations. `data/languages/en.yaml` is documented as the single
pattern source that `Skill(scribe:slop-detector)` loads at runtime, so
the gate was enforcing a snapshot of it: every Tier 5 category added
since -- spatial copula, negative parallelism, performative honesty and
the rest -- was invisible to CI, and a new one would be too.

These tests pin the property that fixes it. The scorer reads the YAML,
so adding a category to the YAML changes what CI catches with no
workflow edit.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "slop_score.py"

sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "plugins" / "scribe" / "src"))

import slop_score  # noqa: E402 - scripts/ must join sys.path above before this resolves
from slop_score import (  # noqa: E402 - scripts/ must join sys.path above before this resolves
    _legible,
    audit_text,
    load_allowlist,
    load_exclude_patterns,
    score_text,
)

from scribe import pattern_loader  # noqa: E402 - scribe/src must join sys.path above


class TestScoringSourcesFromTheYaml:
    """Feature: the gate and the skill read one pattern source."""

    @pytest.mark.unit
    def test_a_tier1_word_scores(self) -> None:
        """Scenario: the vocabulary tiers still count."""
        assert score_text("This is a comprehensive guide. " * 5).score > 0

    @pytest.mark.unit
    def test_a_tier5_category_scores(self) -> None:
        """Scenario: a structural category the old grep could not see.

        The inline alternation held single words. A regex category like
        litotes cannot be expressed that way, which is why the gate
        never saw one.
        """
        clean = "The parser accepts flat blocks. " * 10
        slopped = clean + "This failure is not uncommon."
        assert score_text(slopped).score > score_text(clean).score

    @pytest.mark.unit
    def test_the_new_negation_categories_reach_the_gate(self) -> None:
        """Scenario: both high-confidence negation categories count."""
        base = "The exporter emits JSON. " * 10
        for phrase in ("This is not uncommon.", "Its value cannot be overstated."):
            assert score_text(base + phrase).score > score_text(base).score

    @pytest.mark.unit
    def test_a_phrase_from_the_phrases_section_scores(self) -> None:
        """Scenario: the phrases section reached no gate before."""
        base = "The exporter emits JSON. " * 10
        result = score_text(base + "When it comes to caching, the exporter waits.")
        assert "phrase" in {finding.category for finding in result.findings}

    @pytest.mark.unit
    def test_a_phrase_another_rule_already_scores_counts_once(self) -> None:
        """Scenario: no phrase is scored twice under two categories.

        "cannot be overstated" is tier5 vacuous negation, and "in the realm
        of" carries the tier1 word "realm". Both stay with that rule.
        """
        base = "The exporter emits JSON. " * 10
        for text in (
            "Its value cannot be overstated.",
            "It goes without saying the cache is warm.",
            "It is in the realm of IO.",
        ):
            categories = [f.category for f in score_text(base + text).findings]
            assert "phrase" not in categories
            assert len(categories) == 1

    @pytest.mark.unit
    def test_an_audit_reports_a_phrase(self) -> None:
        """Scenario: the audit and the gate read the same phrase rules."""
        hits = audit_text("At the end of the day the exporter waits.\n")
        assert [hit.category for hit in hits] == ["phrase"]

    @pytest.mark.unit
    def test_clean_prose_scores_zero(self) -> None:
        """Scenario: plain technical prose is not penalized."""
        text = "The cache stores one entry per transcript path. " * 8
        assert score_text(text).score == 0

    @pytest.mark.unit
    def test_findings_name_their_category(self) -> None:
        """Scenario: the report says which rule fired, not just a number."""
        result = score_text("This failure is not uncommon. " * 10)
        assert "litotes" in {finding.category for finding in result.findings}

    @pytest.mark.unit
    def test_empty_text_is_zero_rather_than_a_division_error(self) -> None:
        """Guard: a file with no words has no score."""
        assert score_text("").score == 0


class TestCodeIsExcluded:
    """Feature: patterns inside code blocks are syntax, not prose."""

    @pytest.mark.unit
    def test_fenced_code_does_not_score(self) -> None:
        """Scenario: a fence mentioning a slop word is not slop."""
        text = "The parser accepts flat blocks. " * 10
        fenced = text + "\n```python\n# comprehensive not uncommon\n```\n"
        assert score_text(fenced).score == score_text(text).score


class TestCommandLine:
    """Feature: the workflow can call it and read a threshold verdict."""

    @pytest.mark.integration
    def test_exits_zero_on_clean_input(self, tmp_path: Path) -> None:
        """Scenario: a clean file passes the gate."""
        doc = tmp_path / "clean.md"
        doc.write_text("The cache stores one entry per transcript path.\n" * 8)
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--threshold", "3.0", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert result.returncode == 0, result.stdout + result.stderr

    @pytest.mark.integration
    def test_exits_nonzero_when_a_file_is_over_threshold(self, tmp_path: Path) -> None:
        """Scenario: a slopped file fails the gate and is named."""
        doc = tmp_path / "slop.md"
        doc.write_text(
            "This comprehensive tapestry cannot be overstated. "
            "It is not uncommon to delve into the intricate.\n"
        )
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--threshold", "3.0", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert result.returncode == 1
        assert "slop.md" in result.stdout


class TestLowConfidenceDoesNotGate:
    """Feature: a merge fails only on findings the repo calls actionable.

    `.claude/rules/slop-scan-for-docs.md` says a `confidence: low`
    finding is surfaced for human decision and never auto-applied.
    Gating on one contradicts that. Measured on this repository, six
    files under `docs/` and `book/src/` sit above the threshold on
    low-confidence categories alone.
    """

    @pytest.mark.unit
    def test_a_low_confidence_category_adds_no_score(self) -> None:
        """Scenario: a medium-confidence anthropomorphism is reported and costs nothing.

        The semicolon splice was the example here until 2026-09-18,
        when its regex narrowed to the unambiguous form and the
        category became high confidence and scored.
        """
        clean = "The exporter emits JSON. " * 10
        soft = clean + "This module is the seam between the two layers."
        assert score_text(soft).score == score_text(clean).score

    @pytest.mark.unit
    def test_a_low_confidence_category_is_still_reported(self) -> None:
        """Scenario: not scoring it is not the same as hiding it."""
        soft = (
            "The exporter emits JSON. " * 10
            + "This module is the seam between the two layers."
        )
        categories = {finding.category for finding in score_text(soft).findings}
        assert "anthropomorphism_medium" in categories

    @pytest.mark.unit
    def test_a_semicolon_splice_now_costs_its_weight(self) -> None:
        """Scenario: the unambiguous splice is scored (2026-09-18)."""
        clean = "The exporter emits JSON. " * 10
        spliced = clean + "The system is fast; it scales."
        assert score_text(spliced).score > score_text(clean).score

    @pytest.mark.unit
    def test_a_high_confidence_category_still_gates(self) -> None:
        """Guard: the exemption is scoped to low confidence only."""
        clean = "The exporter emits JSON. " * 10
        assert (
            score_text(clean + "This is not uncommon.").score > score_text(clean).score
        )


class TestProjectAllowlist:
    """Feature: a word used correctly in this domain can be exempted.

    `Skill(scribe:slop-detector)` module `config-file.md` documents
    `.slop-config.yaml` with an `allowlist` field, for the case its own
    example names: a marker word that is a term of art here. The
    archetypes plugin is built around the word "paradigm", which tier 2
    carries for "paradigm shift".

    `allowlist` and `exclude_patterns` are read. The rest of the
    documented schema is not implemented by this scorer, and a config
    that sets it gets no error and no effect, which is worth knowing
    before relying on it.
    """

    @pytest.mark.unit
    def test_an_allowlisted_word_stops_scoring(self, tmp_path: Path) -> None:
        """Scenario: the exempted word costs nothing."""
        config = tmp_path / ".slop-config.yaml"
        config.write_text("allowlist:\n  - paradigm\n")
        allow = load_allowlist(config)
        text = "The paradigm selector runs first. " * 8
        assert score_text(text, allowlist=allow).score < score_text(text).score

    @pytest.mark.unit
    def test_a_missing_config_is_an_empty_allowlist(self, tmp_path: Path) -> None:
        """Guard: no config file is not an error."""
        assert load_allowlist(tmp_path / "absent.yaml") == frozenset()

    @pytest.mark.unit
    def test_allowlisting_does_not_exempt_other_words(self, tmp_path: Path) -> None:
        """Guard: the exemption is per word, not a blanket off switch."""
        config = tmp_path / ".slop-config.yaml"
        config.write_text("allowlist:\n  - paradigm\n")
        allow = load_allowlist(config)
        assert score_text("This comprehensive guide. " * 8, allowlist=allow).score > 0

    @pytest.mark.unit
    def test_the_repository_config_documents_every_exemption(self) -> None:
        """Scenario: each allowlisted word carries a written reason.

        An allowlist without reasons becomes a place to silence
        findings. A trailing comment per entry keeps the next reader
        able to challenge one.
        """
        config = REPO_ROOT / ".slop-config.yaml"
        assert config.is_file()
        entries = [
            line
            for line in config.read_text().splitlines()
            if line.strip().startswith("- ")
        ]
        assert entries
        for line in entries:
            assert "#" in line, f"allowlist entry has no reason: {line.strip()!r}"


class TestAuditMode:
    """Feature: every named pattern reports a file and a line.

    The gate answers "does this merge". Audit mode answers "where is
    it", which is the question a person fixing slop actually has. The
    default output names a category with no location, so locating each
    hit fell back on reading the repository by hand.

    Audit reports low-confidence and opt-in categories too. Reporting
    is not gating: the score and the exit code are unchanged, so a
    judgment call still costs no merge.
    """

    @pytest.mark.integration
    def test_audit_names_the_file_the_line_and_the_category(
        self, tmp_path: Path
    ) -> None:
        """Scenario: a semicolon splice is located, not just counted."""
        doc = tmp_path / "spliced.md"
        doc.write_text("The exporter emits JSON.\nThe system is fast; it scales.\n")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "spliced.md:2" in result.stdout, result.stdout
        assert "semicolon_splice" in result.stdout

    @pytest.mark.integration
    def test_audit_reports_opt_in_categories(self, tmp_path: Path) -> None:
        """Scenario: negative definition is off by default and still audited.

        The operator asked for "doesn't do this" prose to be findable.
        The category exists and stays out of the default sweep because
        contracts are written in negation. Audit mode is where it runs.
        """
        doc = tmp_path / "negative.md"
        doc.write_text("The parser doesn't handle nested blocks.\n")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert "negative_definition" in result.stdout, result.stdout

    @pytest.mark.integration
    def test_audit_exits_zero_on_a_slopped_file(self, tmp_path: Path) -> None:
        """Guard: auditing reports, it does not gate."""
        doc = tmp_path / "slop.md"
        doc.write_text(
            "This comprehensive tapestry cannot be overstated. "
            "It is not uncommon to delve into the intricate.\n"
        )
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert result.returncode == 0, result.stdout

    @pytest.mark.integration
    def test_audit_reports_negation_density(self, tmp_path: Path) -> None:
        """Scenario: over-reliance on the negative is a document property.

        No single sentence is the defect. `check_negation_density` was
        written for this and was called by nothing outside its own
        tests before audit mode existed.
        """
        doc = tmp_path / "negative.md"
        doc.write_text(
            "The daemon does not retry. The probe cannot reach the host. "
            "The parser will not accept a partial write. "
            "The cache is not warmed at boot. "
            "The exporter does not emit CSV. "
            "The hook never gates the write. "
            "The scheduler does not preempt. "
            "The client cannot resume a dropped stream.\n"
        )
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert "negation density" in result.stdout.lower(), result.stdout

    @pytest.mark.integration
    def test_audit_reports_so_density(self, tmp_path: Path) -> None:
        """Scenario: a page that explains every fact with ", so" is reported.

        The tails are line-wrapped the way 80-column prose wraps them,
        which checks that the audit's text path keeps the newline match.
        """
        doc = tmp_path / "tails.md"
        filler = "The daemon reads the queue and writes one row per event.\n" * 60
        tails = "The index was stale,\nso the lookup missed.\n" * 4
        doc.write_text(filler + tails)
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert "so density" in result.stdout.lower(), result.stdout
        assert "so_connective (medium)" in result.stdout, result.stdout

    @pytest.mark.integration
    def test_line_numbers_survive_a_code_fence(self, tmp_path: Path) -> None:
        """Guard: blanking code must not shift the lines that follow.

        `_prose_only` substitutes code spans with a single space, so an
        offset computed on the cleaned text points at the wrong line
        once a fence has been collapsed.
        """
        doc = tmp_path / "fenced.md"
        doc.write_text(
            "Intro line.\n\n```python\nx = 1\ny = 2\nz = 3\n```\n\n"
            "The system is fast; it scales.\n"
        )
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert "fenced.md:9" in result.stdout, result.stdout

    @pytest.mark.integration
    def test_audit_accepts_a_file_path_not_only_a_directory(
        self, tmp_path: Path
    ) -> None:
        """Scenario: auditing the files a branch changed.

        The gate scans two fixed directories. Auditing a changed-file
        list means passing files, so a directory-only argument would
        send the operator back to copying files into a scratch tree.
        """
        doc = tmp_path / "one.md"
        doc.write_text("The system is fast; it scales.\n")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(doc)],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert "one.md:1" in result.stdout, result.stdout


class TestInvisibleMatchesAreNamed:
    """Feature: a finding you cannot see is a finding you cannot fix.

    Every other category matches text a reader can read back, so the
    report echoes the match and the reader knows what to delete.
    ``invisible_unicode`` matches characters that render as nothing, so
    echoing them prints a blank where the evidence should be, and the
    line number alone does not say which of the 200 columns is wrong or
    which codepoint it is.

    The escape covers any category: a non-printing character reaching
    the report through some other pattern gets named the same way.
    """

    @pytest.mark.unit
    def test_a_zero_width_match_is_reported_as_its_codepoint(self) -> None:
        """Scenario: the match is unreadable, so the report names it."""
        hits = audit_text("The gate\u200b holds.")
        invisible = [h for h in hits if h.category == "invisible_unicode"]
        assert len(invisible) == 1, hits
        assert invisible[0].match == "<U+200B>", invisible[0].match

    @pytest.mark.unit
    def test_a_bidi_override_is_named_in_the_report(self) -> None:
        """Scenario: Trojan Source is legible in the output that finds it."""
        hits = audit_text("total = 1\u202e // benign")
        assert any(h.match == "<U+202E>" for h in hits), hits

    @pytest.mark.unit
    def test_an_astral_tag_character_is_named(self) -> None:
        """Guard: a codepoint above the BMP formats to five hex digits."""
        hits = audit_text("Prompt\U000e0041 carrier.")
        assert any(h.match == "<U+E0041>" for h in hits), hits

    @pytest.mark.unit
    def test_visible_matches_are_left_alone(self) -> None:
        """Guard: escaping applies to non-printing characters only."""
        hits = audit_text("The system is fast; it scales.")
        spliced = [h for h in hits if h.category == "semicolon_splice"]
        assert spliced, hits
        assert "<U+" not in spliced[0].match, spliced[0].match

    @pytest.mark.integration
    def test_the_command_line_prints_the_codepoint(self, tmp_path: Path) -> None:
        """Scenario: the reader of the report sees the name, not a blank."""
        doc = tmp_path / "invisible.md"
        doc.write_text("A line.\nA zero\u200bwidth space hides here.\n")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "invisible.md:2" in result.stdout, result.stdout
        assert "invisible_unicode" in result.stdout, result.stdout
        assert "<U+200B>" in result.stdout, result.stdout


class TestInvisibleUnicodeIsFoundInsideCode:
    """Feature: code spans are where the bidi attack actually lives.

    Every other category is scored on prose only, and correctly: a slop
    word inside a fence is a symbol, not writing. That reasoning does
    not carry to a character with no glyph. A right-to-left override in
    a fenced block is Trojan Source, source that renders in one order
    and compiles in another, and blanking the fence before scanning
    hides the one place it matters most.

    So this category reads the raw document while the rest read prose.
    The line number still has to be right, which is why the raw text is
    scanned rather than the blanked copy the other rules use.
    """

    @pytest.mark.unit
    def test_a_bidi_override_in_a_fence_is_reported(self) -> None:
        """Scenario: Trojan Source hides in the block the scanner skips."""
        doc = "Prose.\n\n```python\ntotal = 1  # \u202e benign\n```\n"
        hits = [h for h in audit_text(doc) if h.category == "invisible_unicode"]
        assert len(hits) == 1, hits
        assert hits[0].match == "<U+202E>"
        assert hits[0].line == 4, hits[0].line

    @pytest.mark.unit
    def test_a_zero_width_space_in_inline_code_is_reported(self) -> None:
        """Scenario: an identifier that greps as one thing and is another."""
        hits = [
            h
            for h in audit_text("Call `foo\u200bbar` to start.")
            if h.category == "invisible_unicode"
        ]
        assert len(hits) == 1, hits

    @pytest.mark.unit
    def test_other_categories_still_ignore_code(self) -> None:
        """Guard: widening the scan for one category widens only that one."""
        doc = "Prose is fine.\n\n```\nThe system is fast; it scales.\n```\n"
        assert not [h for h in audit_text(doc) if h.category == "semicolon_splice"]


class TestTheGateAlsoReadsInsideCode:
    """Feature: the gate and the audit agree on where the hazard is.

    Audit mode answers "where is it" and the gate answers "does this
    merge". If only the audit reads inside a fence, a bidi override in
    a code block is reported to a person who runs `--audit` by hand and
    passes the check that runs on every commit, which is the wrong way
    round for the one category that carries a security defect.
    """

    @pytest.mark.unit
    def test_a_fenced_bidi_override_is_scored(self) -> None:
        """Scenario: the merge gate counts what the audit found."""
        doc = "Prose here to give the document some words.\n\n"
        doc += "```python\ntotal = 1  # \u202e benign\n```\n"
        found = score_text(doc).findings
        assert [f for f in found if f.category == "invisible_unicode"], found

    @pytest.mark.unit
    def test_a_clean_fence_scores_zero(self) -> None:
        """Guard: ordinary code does not become a finding."""
        doc = "Prose here to give the document some words.\n\n"
        doc += "```python\ntotal = 1  # benign\n```\n"
        found = score_text(doc).findings
        assert not [f for f in found if f.category == "invisible_unicode"], found


class TestNamingSurvivesWhitespaceCollapse:
    """Feature: a character is named before anything can swallow it.

    The match display collapses runs of whitespace so a multi-line hit
    prints on one line. `str.split()` counts U+00A0 and the U+2000
    block as whitespace, so collapsing first turns an exotic space into
    an ASCII one and the name never gets a chance to be printed. The
    current category matches no such character, which is exactly why
    this needs a test: the next category that does would inherit a
    silent hole.
    """

    @pytest.mark.unit
    def test_a_non_breaking_space_is_named_not_collapsed(self) -> None:
        """Guard: naming runs before the collapse, not after."""
        assert _legible("\u00a0") == "<U+00A0>"

    @pytest.mark.unit
    def test_ordinary_text_passes_through(self) -> None:
        """Guard: printable characters are untouched."""
        assert _legible("The system is fast; it scales.") == (
            "The system is fast; it scales."
        )

    @pytest.mark.unit
    def test_a_multi_line_match_still_collapses_to_one_line(self) -> None:
        """Guard: the display stays single-line, which is why it collapses.

        `three_fragment_burst` separates its fragments with `\\s+`, so a
        burst written across three lines is one match carrying two
        newlines. Naming first must not cost the collapse.
        """
        hits = [
            h
            for h in audit_text("Focused.\nAligned.\nMeasurable.\n")
            if h.category == "three_fragment_burst"
        ]
        assert hits, "expected a three-fragment burst"
        assert "\n" not in hits[0].match, repr(hits[0].match)
        assert hits[0].match == "Focused. Aligned. Measurable.", hits[0].match


class TestAMissingPathIsLoud:
    """Feature: a path that does not exist fails instead of passing.

    Found by dogfooding this on zsh, which does not word-split an
    unquoted parameter. `--audit $FILES` arrived as one argument holding
    thirteen newline-separated paths, matched no file, and printed
    "audited 0 files, 0 findings": a clean bill of health for a list
    nothing had read. A reporting tool that answers "nothing here" when
    it means "I found no input" is worse than one that crashes.
    """

    @pytest.mark.integration
    def test_a_nonexistent_root_exits_nonzero(self, tmp_path: Path) -> None:
        """Scenario: a typo'd path is an error, not an all-clear."""
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(tmp_path / "absent.md")],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert result.returncode != 0
        assert "absent.md" in result.stdout + result.stderr

    @pytest.mark.integration
    def test_a_newline_joined_argument_is_split(self, tmp_path: Path) -> None:
        """Scenario: a shell handed the whole list as one argument.

        Splitting it is the difference between reading every file and
        silently reading none.
        """
        first = tmp_path / "a.md"
        second = tmp_path / "b.md"
        first.write_text("The system is fast; it scales.\n")
        second.write_text("The result is clear, not clever.\n")
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", f"{first}\n{second}"],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "a.md:1" in result.stdout
        assert "b.md:1" in result.stdout

    @pytest.mark.integration
    def test_the_gate_also_rejects_a_missing_root(self, tmp_path: Path) -> None:
        """Guard: the same trap would silently pass CI."""
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(tmp_path / "no-such-dir")],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        assert result.returncode != 0


class TestGateIsUnchangedByAuditMode:
    """Guard: adding a reporting mode must not move the merge bar."""

    @pytest.mark.unit
    def test_opt_in_categories_still_score_nothing(self) -> None:
        """Scenario: negative definition is auditable and never gates."""
        clean = "The exporter emits JSON. " * 10
        negative = clean + "The parser doesn't handle nested blocks."
        assert score_text(negative).score == score_text(clean).score


def _run(
    args: list, cwd: Path = REPO_ROOT, env: dict | None = None
) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
        cwd=cwd,
        env=env,
    )


class TestExcludePatterns:
    """Feature: a document that defines a pattern is not gated on it.

    `config-file.md` documents `exclude_patterns` and the scorer ignored
    it, so the gate could only ever run on `docs` and `book/src`: any
    wider root pulled in the slop-detector modules, the rule files and
    the hookify catalog, each of which quotes every tell it describes.
    The exclusion applies to the gate and the ratchet. Audit mode still
    scans everything, because it exits 0 and has nothing to protect.
    """

    DEFINITION_DOC = "plugins/scribe/skills/slop-detector/SKILL.md"

    @pytest.mark.unit
    def test_exclude_patterns_are_read_from_the_config(self, tmp_path: Path) -> None:
        config = tmp_path / ".slop-config.yaml"
        config.write_text("exclude_patterns:\n  - 'plugins/*/agents/*'\n")
        assert load_exclude_patterns(config) == ("plugins/*/agents/*",)

    @pytest.mark.unit
    def test_a_missing_config_excludes_nothing(self, tmp_path: Path) -> None:
        assert load_exclude_patterns(tmp_path / "absent.yaml") == ()

    @pytest.mark.integration
    def test_the_gate_skips_a_pattern_defining_document(self) -> None:
        """Scenario: the repository config exempts its own definitions."""
        result = _run(["--threshold", "3.0", self.DEFINITION_DOC])
        assert result.returncode == 0, result.stdout
        assert "excluded 1" in result.stdout

    @pytest.mark.integration
    def test_audit_still_reads_an_excluded_document(self) -> None:
        """Guard: "where is it" is answered for every file asked about."""
        result = _run(["--audit", self.DEFINITION_DOC])
        assert result.returncode == 0
        assert f"{self.DEFINITION_DOC}:" in result.stdout


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        env={
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@t",
            "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
            "HOME": str(repo),
        },
    )


SLOP = (
    "This comprehensive tapestry cannot be overstated. "
    "It is not uncommon to delve into the intricate.\n"
)
CLEAN = "The cache stores one entry per transcript path.\n"


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    return tmp_path


class TestRatchet:
    """Feature: a commit may not make a file worse than it already is.

    About twenty files outside the definition documents already sit over
    the threshold. A whole-file gate on every touched markdown file would
    block an unrelated one-line edit to any of them until someone cleaned
    the whole file, so the commit-time and PR-time gates compare against
    the committed version instead: fail only when the score is over the
    threshold and higher than it was.
    """

    @pytest.mark.integration
    def test_fails_when_slop_is_added_to_a_clean_file(self, repo: Path) -> None:
        doc = repo / "doc.md"
        doc.write_text(CLEAN * 8)
        _git(repo, "add", "doc.md")
        _git(repo, "commit", "-qm", "clean")
        doc.write_text(CLEAN * 8 + SLOP * 4)
        result = _run(["--ratchet", "HEAD", "doc.md"], cwd=repo)
        assert result.returncode == 1, result.stdout
        assert "doc.md" in result.stdout

    @pytest.mark.integration
    def test_passes_when_a_slopped_file_gets_no_worse(self, repo: Path) -> None:
        """Scenario: the one-line edit to a legacy file goes through."""
        doc = repo / "doc.md"
        doc.write_text(SLOP * 4)
        _git(repo, "add", "doc.md")
        _git(repo, "commit", "-qm", "legacy")
        doc.write_text(SLOP * 4 + CLEAN)
        result = _run(["--ratchet", "HEAD", "doc.md"], cwd=repo)
        assert result.returncode == 0, result.stdout

    @pytest.mark.integration
    def test_a_nested_file_is_compared_when_git_dir_is_exported(
        self, repo: Path
    ) -> None:
        """Scenario: a commit hook runs with GIT_DIR set, as in a worktree.

        `git commit` exports GIT_DIR to its hooks. With it set, git takes
        the current directory as the work tree root, so `-C sub show
        HEAD:./doc.md` named a path that does not exist and every nested
        file was gated as new.
        """
        sub = repo / "sub"
        sub.mkdir()
        doc = sub / "doc.md"
        doc.write_text(SLOP * 4)
        _git(repo, "add", "sub/doc.md")
        _git(repo, "commit", "-qm", "legacy")
        doc.write_text(SLOP * 4 + CLEAN)
        env = {**os.environ, "GIT_DIR": str(repo / ".git")}
        result = _run(["--ratchet", "HEAD", "sub/doc.md"], cwd=repo, env=env)
        assert result.returncode == 0, result.stdout
        assert "new file" not in result.stdout

    @pytest.mark.integration
    def test_a_new_file_is_held_to_the_threshold(self, repo: Path) -> None:
        """Scenario: nothing to ratchet against, so the plain gate applies."""
        (repo / "new.md").write_text(SLOP * 4)
        result = _run(["--ratchet", "HEAD", "new.md"], cwd=repo)
        assert result.returncode == 1, result.stdout
        (repo / "fresh.md").write_text(CLEAN * 8)
        result = _run(["--ratchet", "HEAD", "fresh.md"], cwd=repo)
        assert result.returncode == 0, result.stdout

    @pytest.mark.integration
    def test_the_failure_names_both_scores(self, repo: Path) -> None:
        """Scenario: the author sees what the file was and what it became."""
        doc = repo / "doc.md"
        doc.write_text(CLEAN * 8)
        _git(repo, "add", "doc.md")
        _git(repo, "commit", "-qm", "clean")
        doc.write_text(CLEAN * 8 + SLOP * 4)
        result = _run(["--ratchet", "HEAD", "doc.md"], cwd=repo)
        assert "was 0.00" in result.stdout
        assert "--audit" in result.stdout


class TestWriteTimeHookStaysInsideTheYaml:
    """Feature: the hookify rule warns only on what the audit also reports.

    `warn-slop-in-markdown` inlines its regex because hooks run on a
    Python with no pyyaml. Nothing else keeps that copy aligned with
    `en.yaml`, so a sample the hook flags and the audit does not would
    send an author to a command that finds nothing.
    """

    HOOK_RULE = (
        REPO_ROOT
        / "plugins/hookify/skills/rule-catalog/rules/documentation"
        / "warn-slop-in-markdown.md"
    )
    SAMPLES = [
        "The cache is warm — the probe is not.",
        "The cache is warm -- the probe is not.",
        "The hooks + skills load together.",
        "The system is fast; it scales.",
        "The result is clear, not clever.",
        "It's a tool, not a toy.",
        "The third sends your code, not just a status check.",
        "The value of tests cannot be overstated.",
        "It goes without saying that the hook runs first.",
        "Needless to say, the gate passes.",
        "It is not uncommon for the probe to stall.",
        "The parser never fails to surprise.",
        "The flag is named “verbose” here.",
    ]

    def _hook_pattern(self) -> str:
        frontmatter = self.HOOK_RULE.read_text().split("---")[1]
        conditions = yaml.safe_load(frontmatter)["conditions"]
        return next(c["pattern"] for c in conditions if c["field"] == "new_text")

    @pytest.mark.unit
    def test_every_hook_sample_is_also_an_audit_finding(self) -> None:
        pattern = self._hook_pattern()
        for sample in self.SAMPLES:
            assert re.search(pattern, sample, re.MULTILINE), f"hook misses: {sample!r}"
            assert audit_text(sample), f"audit misses what the hook flags: {sample!r}"


class TestPythonCommentsAreScanned:
    """The scorer reaches a comment and a docstring, and only those.

    Every Tier 5 category this repository wrote reached markdown only,
    because the collector globbed ``*.md``. Half of what Anthropic
    issue #65961 reports lives in a comment, so the categories were
    written and then never pointed at the text that carries the
    behavior.

    The projection blanks every non-prose line rather than extracting
    the prose into a new string. That keeps the line count, so a
    finding still names the line a reader must open.
    """

    @pytest.mark.unit
    def test_a_docstring_finding_reports_its_real_line(self, tmp_path: Path) -> None:
        """Scenario: A residue docstring is located, not merely counted."""
        module = tmp_path / "sample.py"
        module.write_text(
            '"""Parse a record.\n\nThis used to be an int field.\n"""\n',
            encoding="utf-8",
        )
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(module)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert "temporal_residue" in completed.stdout
        assert f"{module}:3" in completed.stdout

    @pytest.mark.unit
    def test_code_outside_a_comment_is_not_scored(self, tmp_path: Path) -> None:
        """Guard: an identifier is not prose.

        A variable named ``robust_seamless_handler`` is a name the
        author chose. Scoring it would report a slop finding against
        code the scanner was never asked to review.
        """
        module = tmp_path / "code.py"
        module.write_text(
            "robust_seamless_handler = None\ncomprehensive = ['actionable']\n",
            encoding="utf-8",
        )
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(module)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert "0 findings" in completed.stdout

    @pytest.mark.unit
    def test_a_doctest_line_is_not_scored(self, tmp_path: Path) -> None:
        """Guard: ``>>>`` is executable example code, not prose."""
        module = tmp_path / "doctest_sample.py"
        module.write_text(
            '"""Check a record.\n'
            "\n"
            '>>> parse("x") is not just a stub, but a record\n'
            "True\n"
            '"""\n',
            encoding="utf-8",
        )
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(module)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert "0 findings" in completed.stdout

    @pytest.mark.unit
    def test_a_directory_sweep_skips_python_without_the_flag(
        self, tmp_path: Path
    ) -> None:
        """Scenario: The markdown gate CI runs does not change shape.

        A tree of docstrings turned on at once would fail the existing
        threshold on text nobody was asked to review, so a directory
        root stays markdown until ``--python`` says otherwise.
        """
        (tmp_path / "mod.py").write_text(
            "# This used to be an int field.\n", encoding="utf-8"
        )
        without = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert "temporal_residue" not in without.stdout

        with_flag = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", "--python", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert "temporal_residue" in with_flag.stdout

    @pytest.mark.unit
    def test_the_contrastive_comment_from_issue_65961_is_caught(
        self, tmp_path: Path
    ) -> None:
        """Scenario: The complaint that prompted this work is detected.

        "if commenting on a proto string field that is replacing an int
        field, do not comment that 'this is not an int field'". The
        category that catches it, ``negative_parallelism``, already
        existed at high confidence and default-on. It had simply never
        been pointed at a comment.
        """
        module = tmp_path / "proto.py"
        module.write_text(
            '# This is a string field, not an int field.\ncontribution_id = ""\n',
            encoding="utf-8",
        )
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(module)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert "negative_parallelism" in completed.stdout


class TestCFamilyCommentsAreScanned:
    """Rust, Kotlin and TypeScript comments reach the scorer as Python's do.

    Reviewers on agent-written changes asked for doc comments to be
    rewritten because they described code the change had removed. That
    text sat in `///` and `/** */` comments the scorer never read, and
    the residue category that names it could not fire.
    """

    @staticmethod
    def _audit(path: Path) -> str:
        return _run(["--audit", str(path)]).stdout

    @pytest.mark.unit
    def test_a_rust_doc_comment_finding_reports_its_real_line(
        self, tmp_path: Path
    ) -> None:
        """Scenario: residue in a `///` comment is located, not merely counted."""
        source = tmp_path / "header.rs"
        source.write_text(
            "use std::net::Ipv4Addr;\n"
            "\n"
            "/// Parses a header line.\n"
            "/// This used to be a tuple.\n"
            "fn pause() {}\n",
            encoding="utf-8",
        )
        out = self._audit(source)
        assert "temporal_residue" in out
        assert f"{source}:4" in out

    @pytest.mark.unit
    def test_a_kotlin_block_comment_is_read_without_its_stars(
        self, tmp_path: Path
    ) -> None:
        """Scenario: a KDoc block reaches the scorer, its gutter stripped."""
        source = tmp_path / "Report.kt"
        source.write_text(
            "/**\n"
            " * Reports a failed action.\n"
            " * This replaces the old listener callback.\n"
            " */\n"
            "fun report() {}\n",
            encoding="utf-8",
        )
        out = self._audit(source)
        assert "temporal_residue" in out
        assert f"{source}:3" in out

    @pytest.mark.unit
    def test_code_and_strings_outside_a_comment_are_not_scored(
        self, tmp_path: Path
    ) -> None:
        """Guard: an identifier is not prose, and `//` in a URL opens no comment."""
        source = tmp_path / "fetch.ts"
        source.write_text(
            'const robustSeamless = "https://comprehensive.example/robust";\n'
            "const actionable = `// not a comment, seamless`;\n",
            encoding="utf-8",
        )
        assert "0 findings" in self._audit(source)

    @pytest.mark.unit
    def test_a_single_quoted_js_string_opens_no_comment(self, tmp_path: Path) -> None:
        """Guard: in JavaScript and TypeScript a `'` delimits a string."""
        source = tmp_path / "links.ts"
        source.write_text(
            "const u = 'https://x.dev/comprehensive';\n", encoding="utf-8"
        )
        assert "0 findings" in self._audit(source)

    @pytest.mark.unit
    def test_a_multiline_string_keeps_later_comments_on_their_lines(self) -> None:
        """Guard: a template literal spanning lines moves no comment off its line.

        The scanner counts newlines inside a string as it skips it. Missing
        one would shift every later finding up a line.
        """
        source = "const t = `first\n// not a comment\nlast`;\n// real note\n"
        lines = slop_score._comment_prose(source, single_quote_strings=True).split("\n")
        assert lines[1] == ""
        assert lines[3] == "real note"

    @pytest.mark.unit
    def test_an_escaped_quote_does_not_end_the_string(self) -> None:
        """Guard: `\\"` inside a string leaves the scanner in the string."""
        source = 'let s = "a \\" // still a string";\n// note\n'
        lines = slop_score._comment_prose(source).split("\n")
        assert lines[0] == ""
        assert lines[1] == "note"

    @pytest.mark.unit
    def test_a_backslash_newline_in_a_string_keeps_later_lines_true(self) -> None:
        """An escaped newline is still a line: skipping the pair counted none."""
        source = 'let a = "x \\\ny"; // C\nlet b = 1; // D\n'
        lines = slop_score._comment_prose(source).split("\n")
        assert lines[1] == "C"
        assert lines[2] == "D"

    @pytest.mark.unit
    def test_a_backslash_crlf_continues_a_javascript_string(self) -> None:
        source = 'let a = "x \\\r\ny"; // C\r\nlet b = 1; // D\r\n'
        lines = slop_score._comment_prose(source, single_quote_strings=True).split("\n")
        assert lines[1].strip() == "C"

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "source",
        [
            "<p>don't</p>\n// one\n// two\n",
            "const re = /'/;\n// one\n// two\n",
        ],
    )
    def test_a_stray_single_quote_hides_no_later_line(self, source: str) -> None:
        """A JavaScript quoted string ends at its line, so an apostrophe in
        JSX text or a regex literal cannot swallow the comments after it.
        """
        lines = slop_score._comment_prose(source, single_quote_strings=True).split("\n")
        assert lines[1:3] == ["one", "two"]

    @pytest.mark.unit
    def test_the_projection_keeps_every_line(self) -> None:
        """Guard: blanking, not extracting, keeps finding lines true."""
        source = 'let a = "x"; // trailing note\n/* one\n   two */\nlet b = 1;\n'
        prose = slop_score._comment_prose(source)
        assert prose.count("\n") == source.count("\n")
        lines = prose.split("\n")
        assert "trailing note" in lines[0]
        assert "let" not in lines[0]
        assert "two" in lines[2]
        assert lines[3] == ""

    @pytest.mark.unit
    def test_a_short_rust_file_is_floored_out_of_the_gate(self, tmp_path: Path) -> None:
        """Scenario: the Python word floor holds for any code file's comments."""
        source = tmp_path / "short.rs"
        source.write_text("/// A comprehensive helper.\nfn h() {}\n", encoding="utf-8")
        completed = _run(["--threshold", "3.0", str(source)])
        assert "under the 150-word floor, not scored" in completed.stdout
        assert completed.returncode == 0

    @pytest.mark.integration
    def test_the_ratchet_base_is_projected_like_the_working_copy(
        self, repo: Path
    ) -> None:
        """Guard: both sides of the ratchet read comments only.

        A base read whole counts every identifier as prose, so it scores
        worse than the projected working copy and a file that got worse
        would pass.
        """
        source = repo / "lib.rs"
        committed = "/// Reads a record.\nlet robust = comprehensive;\n"
        source.write_text(committed, encoding="utf-8")
        _git(repo, "add", "lib.rs")
        _git(repo, "commit", "-qm", "base")
        base = slop_score._base_text(source, "HEAD")
        assert base == slop_score._comment_prose(committed)
        assert "robust" not in base


class TestPythonWordFloor:
    """A short docstring's score measures its denominator.

    The score is weighted hits per 100 words. A tier 1 hit is worth 3,
    so under roughly 100 words a single finding can put a file over a
    3.0 threshold on its own. Measured over six plugins, a module with
    14 words of docstring and one finding scored 21.43 while a
    1029-word ADR carrying twelve scored 1.55.

    The floor gates only. `--audit` still reports every finding,
    because a finding is true however much prose surrounds it.
    """

    @pytest.mark.unit
    def test_a_short_python_file_is_floored_out_of_the_gate(
        self, tmp_path: Path
    ) -> None:
        """Scenario: One hit in a one-line docstring does not gate."""
        module = tmp_path / "short.py"
        module.write_text('"""A comprehensive helper."""\n', encoding="utf-8")
        completed = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--threshold",
                "3.0",
                "--python",
                str(tmp_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert "under the 150-word floor, not scored" in completed.stdout
        assert "short.py" not in completed.stdout
        assert completed.returncode == 0

    @pytest.mark.unit
    def test_a_long_python_file_still_gates(self, tmp_path: Path) -> None:
        """Scenario: Past the floor, the score means what it always did."""
        module = tmp_path / "long.py"
        filler = " ".join(["the parser reads a record and returns it"] * 30)
        module.write_text(
            '"""' + filler + " This is a comprehensive and robust seamless"
            " comprehensive robust comprehensive solution." + '"""\n',
            encoding="utf-8",
        )
        completed = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--threshold",
                "3.0",
                "--python",
                str(tmp_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert "long.py" in completed.stdout
        assert completed.returncode == 1

    @pytest.mark.unit
    def test_a_short_markdown_file_is_not_floored(self, tmp_path: Path) -> None:
        """Guard: the floor is Python only.

        A one-line module docstring is ordinary. A 14-word README is a
        finding in itself, so markdown keeps the behavior it had and
        the `docs book/src` gate is untouched.
        """
        doc = tmp_path / "short.md"
        doc.write_text(
            "A comprehensive robust seamless actionable solution.\n",
            encoding="utf-8",
        )
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--threshold", "3.0", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert "short.md" in completed.stdout
        assert "word floor" not in completed.stdout
        assert completed.returncode == 1

    @pytest.mark.unit
    def test_audit_reports_a_finding_below_the_floor(self, tmp_path: Path) -> None:
        """Guard: the floor gates, it does not hide.

        A finding is true however little prose surrounds it. Only the
        ratio needs a denominator worth dividing by.
        """
        module = tmp_path / "tiny.py"
        module.write_text('"""A comprehensive helper."""\n', encoding="utf-8")
        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", "--python", str(tmp_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert "comprehensive" in completed.stdout
        assert "1 findings" in completed.stdout


class TestDoubleBacktickCodeIsStripped:
    """RST marks code with two backticks and the scorer must see that.

    The single-backtick alternative consumes an opening pair as an
    empty span, leaving the code between them bare. Docstrings across
    this repository use the RST convention, so a formula reached the
    scorer as prose and its plus sign scored as a conjunction.
    """

    @pytest.mark.unit
    def test_a_formula_in_double_backticks_does_not_score(self) -> None:
        """Scenario: Arithmetic marked as code is code."""
        text = "The ratio ``(n_i - n_j) / (n_i + n_j + n_k)`` bounds it."
        result = score_text(text, allowlist=load_allowlist())
        categories = {finding.category for finding in result.findings}
        assert "plus_sign_conjunction" not in categories

    @pytest.mark.unit
    def test_a_plus_conjunction_outside_code_still_scores(self) -> None:
        """Guard: the fix strips code, it does not disable the category."""
        text = "ADR + architecture documentation analysis for the review."
        result = score_text(text, allowlist=load_allowlist())
        categories = {finding.category for finding in result.findings}
        assert "plus_sign_conjunction" in categories

    @pytest.mark.unit
    def test_single_backtick_code_is_still_stripped(self) -> None:
        """Guard: the added alternative did not displace the old one."""
        text = "Call `a + b` when the counter advances past the mark."
        result = score_text(text, allowlist=load_allowlist())
        categories = {finding.category for finding in result.findings}
        assert "plus_sign_conjunction" not in categories


class TestDoubleDashReachesTheGate:
    """The spaced double dash is scored, not merely audited.

    `.claude/rules/slop-scan-for-docs.md` rule 2a calls it a
    high-confidence tell and an always-fix. It was registered in
    `_audit_rules()` only, and `.github/workflows/slop-check.yml`
    invokes gate and ratchet mode and never `--audit`, so the category
    had no enforcement path anywhere in the pipeline.
    """

    @pytest.mark.unit
    def test_the_gate_rules_carry_double_dash(self) -> None:
        """Scenario: a scored run can see the category at all."""
        text = "The gate runs -- and the audit runs too."
        result = score_text(text, allowlist=load_allowlist())
        categories = {finding.category for finding in result.findings}
        assert "double_dash" in categories

    @pytest.mark.unit
    def test_a_table_cell_separator_is_not_flagged(self) -> None:
        """Guard: `| -- |` is markdown table syntax, not punctuation."""
        text = "| col | col |\n| -- | -- |\n| a | b |\n"
        result = score_text(text, allowlist=load_allowlist())
        categories = {finding.category for finding in result.findings}
        assert "double_dash" not in categories

    @pytest.mark.unit
    def test_a_shell_end_of_options_marker_inside_code_is_not_flagged(
        self,
    ) -> None:
        """Guard: `--` is a real shell separator and belongs in code."""
        text = "Run `git log -- path` to scope it.\n"
        result = score_text(text, allowlist=load_allowlist())
        categories = {finding.category for finding in result.findings}
        assert "double_dash" not in categories


class TestGateAndAuditSharePatterns:
    """The two rule lists cannot drift apart again.

    GIVEN `double_dash` existed in `_audit_rules` and not in `_rules`
    WHEN CI runs gate and ratchet mode and never `--audit`
    THEN the category had no enforcement path, and the two lists
    being written out separately is what allowed that.
    """

    @pytest.mark.unit
    def test_both_rule_lists_use_the_same_compiled_double_dash(self) -> None:
        """Scenario: one pattern object, referenced twice.

        Identity, not equality. Two regexes with the same source can
        be edited apart; one object cannot.
        """
        gate = {name: rx for name, rx, _ in slop_score._rules()}
        audit = {name: rx for name, rx, _ in slop_score._audit_rules()}
        assert "double_dash" in gate, "the gate must carry the category at all"
        assert gate["double_dash"] is audit["double_dash"], (
            "gate and audit hold different double_dash objects, so an "
            "edit to one leaves the other behind"
        )

    @pytest.mark.unit
    def test_every_gate_category_is_also_audited(self) -> None:
        """Guard: the audit is a superset of the gate.

        The audit exists to locate what the gate scored. A category
        the gate can fail on but the audit cannot show would leave a
        contributor with a failing build and no line number.
        """
        gate = {name for name, _, _ in slop_score._rules()}
        audit = {name for name, _, _ in slop_score._audit_rules()}
        assert gate <= audit, (
            f"categories scored but not locatable: {sorted(gate - audit)}"
        )


def test_no_exclude_scores_a_path_the_config_excludes() -> None:
    """The planted control is excluded from the ratchet and must still be scorable."""
    fixture = REPO_ROOT / "tests" / "fixtures" / "slop" / "planted.md"
    hidden = subprocess.run(
        [sys.executable, str(SCRIPT), "--threshold", "3.0", str(fixture)],
        capture_output=True,
        text=True,
        check=False,
    )
    seen = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--threshold",
            "3.0",
            "--no-exclude",
            str(fixture),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert hidden.returncode == 0, hidden.stdout
    assert seen.returncode != 0, seen.stdout


class TestScoringIsLinearOnPunctuationFreeText:
    """Feature: the commit path cannot be stalled by a wide table.

    As a contributor running the pre-commit hook
    I want scoring to finish in about the time reading the file takes
    So that a glossary or a wide markdown table does not hang the commit.

    The ``semicolon_splice`` runs excluded sentence punctuation but not
    newlines, so on a document with no ``.`` or ``,`` a single run
    spanned the whole file and the engine retried it from every start
    position. A 94KB table of unpunctuated rows took 9.9 seconds.
    """

    @staticmethod
    def _punctuation_free_markdown(target_chars: int) -> str:
        row = "| alpha beta gamma delta | epsilon zeta eta theta | iota kappa |\n"
        return "# Glossary\n\n" + row * (target_chars // len(row))

    @pytest.mark.unit
    def test_a_100kb_punctuation_free_file_scores_quickly(self) -> None:
        """
        Scenario: a wide table with no sentence punctuation
        Given roughly 100KB of markdown carrying no period or comma
        When score_text runs
        Then it finishes well inside the pre-commit budget
        """
        body = self._punctuation_free_markdown(100_000)
        assert len(body) > 100_000 - len(body) // 10

        start = time.perf_counter()
        score_text(body)
        elapsed = time.perf_counter() - start

        # The defect measured 9.9s here and the bounded pattern measures
        # well under 0.2s, so the bound discriminates with wide margin
        # while leaving room for a loaded machine.
        assert elapsed < 2.0, f"scoring took {elapsed:.2f}s"

    @pytest.mark.unit
    def test_a_semicolon_with_no_terminator_scores_quickly(self) -> None:
        """
        Scenario: the worst case, a semicolon and nothing to anchor the end
        Given the same text with one semicolon and no sentence terminator
        Then scoring still finishes inside the budget
        """
        body = self._punctuation_free_markdown(100_000).replace(
            "| iota kappa |", "| iota; kappa |", 1
        )

        start = time.perf_counter()
        score_text(body)
        elapsed = time.perf_counter() - start

        assert elapsed < 2.0, f"scoring took {elapsed:.2f}s"


class TestFileCountCeiling:
    """``--max-over`` gates a directory by how many files exceed the bar.

    Scoring ``plugins/`` whole would fail any edit while files sit over
    the threshold, and the changed-file ratchet never re-scores a file
    nobody edits, so a scorer change could push untouched files over
    unseen. The ceiling holds the count instead.
    """

    @staticmethod
    def _tree(tmp_path: Path, sloppy: int) -> Path:
        slop = "This comprehensive, robust, seamless approach empowers users. " * 20
        for index in range(sloppy):
            (tmp_path / f"sloppy{index}.md").write_text(slop, encoding="utf-8")
        (tmp_path / "clean.md").write_text("The parser reads one line.\n" * 20)
        return tmp_path

    def test_a_count_at_the_ceiling_passes(self, tmp_path: Path) -> None:
        root = self._tree(tmp_path, 2)
        assert slop_score.main([str(root), "--max-over", "2"]) == 0

    def test_a_count_above_the_ceiling_fails(self, tmp_path: Path) -> None:
        root = self._tree(tmp_path, 3)
        assert slop_score.main([str(root), "--max-over", "2"]) == 1

    def test_a_drop_passes_and_asks_for_the_ceiling_to_be_lowered(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        root = self._tree(tmp_path, 1)
        assert slop_score.main([str(root), "--max-over", "2"]) == 0
        assert "lower --max-over to 1" in capsys.readouterr().out

    def test_max_over_with_ratchet_is_refused_not_ignored(self, tmp_path: Path) -> None:
        """--ratchet returns before the ceiling is read, so both is a mistake."""
        root = self._tree(tmp_path, 1)
        with pytest.raises(SystemExit) as exit_info:
            slop_score.main([str(root), "--max-over", "2", "--ratchet", "HEAD"])
        assert exit_info.value.code == 2

    def test_a_dot_worktrees_checkout_is_not_scored(self, tmp_path: Path) -> None:
        nested = tmp_path / ".worktrees" / "feature"
        nested.mkdir(parents=True)
        self._tree(nested, 3)
        (tmp_path / "clean.md").write_text("The parser reads one line.\n" * 20)
        assert slop_score.main([str(tmp_path), "--max-over", "0"]) == 0

    @pytest.mark.integration
    def test_the_ci_ceiling_equals_the_plugins_count(self) -> None:
        """A ceiling above the real count is slack nobody granted."""
        workflow = (REPO_ROOT / ".github" / "workflows" / "slop-check.yml").read_text(
            encoding="utf-8"
        )
        match = re.search(r"--max-over (\d+)[^\n]*\n?[^\n]*plugins", workflow)
        assert match, "slop-check.yml must gate plugins/ with --max-over"
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--threshold",
                "3.0",
                "--top",
                "0",
                "--max-over",
                match.group(1),
                "plugins",
            ],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )
        counted = re.search(r"(\d+) files over 3\.0", result.stdout)
        assert counted, result.stdout
        assert int(counted.group(1)) == int(match.group(1))


class TestLanguageCalibration:
    """A language's calibration factor scales its score.

    pattern_loader carried a factor per language (German 0.85, French
    0.80, ...) that the language-handling module documents, and scoring
    never applied it. The rule cache also ignored the language, so the
    second language scored in one process reused the first's patterns.
    """

    def test_the_factor_scales_the_score(self, monkeypatch: pytest.MonkeyPatch) -> None:
        text = "Wir müssen das ganzheitlich und nachhaltig betrachten. " * 20
        monkeypatch.setitem(pattern_loader.LANGUAGE_CALIBRATION, "de", 1.0)
        full = slop_score.score_text(text, language="de").score
        monkeypatch.setitem(pattern_loader.LANGUAGE_CALIBRATION, "de", 0.5)
        half = slop_score.score_text(text, language="de").score

        assert full > 0
        assert half == pytest.approx(full * 0.5)

    def test_each_language_scores_with_its_own_patterns(self) -> None:
        """English rules applied to German text find English words only."""
        text = "Wir müssen das ganzheitlich und nachhaltig betrachten. " * 20
        english = slop_score.score_text(text, language="en")
        german = slop_score.score_text(text, language="de")

        assert {f.category for f in german.findings} != {
            f.category for f in english.findings
        }

    def test_english_is_unchanged(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """English is the baseline: factor 1.0, the merge gate's numbers hold."""
        text = "This seamless, robust solution leverages synergy. " * 10
        calibrated = slop_score.score_text(text, language="en").score
        monkeypatch.setitem(pattern_loader.LANGUAGE_CALIBRATION, "en", 1.0)

        assert calibrated > 0
        assert calibrated == slop_score.score_text(text, language="en").score

    @pytest.mark.parametrize("mode", [[], ["--audit"]])
    def test_the_lang_flag_reaches_scoring(
        self, mode: list, tmp_path: Path, capsys: pytest.CaptureFixture
    ) -> None:
        """Both the report and --audit score in the language --lang names."""
        doc = tmp_path / "bericht.md"
        doc.write_text("Wir müssen das ganzheitlich und nachhaltig betrachten. " * 20)

        outputs = {}
        for lang in ("en", "de"):
            slop_score.main([*mode, "--lang", lang, str(doc)])
            outputs[lang] = capsys.readouterr().out

        assert outputs["en"] != outputs["de"]

    def test_auto_detects_the_language_of_each_file(self) -> None:
        """--lang auto picks German patterns for a German document."""
        german = (
            "Der Bericht ist nicht fertig und die Daten sind mit der Zeit alt. " * 10
        )
        assert slop_score._language_for(german, "auto") == "de"
        assert slop_score._language_for(german, "fr") == "fr"
        assert slop_score._language_for("The report is ready.", "auto") == "en"


def test_a_uv_cache_tree_is_not_scanned(tmp_path) -> None:
    """GIVEN a directory sweep over a plugin holding a uv cache
    WHEN the prose files are collected
    THEN files under .uv-cache are skipped, since they are third-party
    package sources a plugin directory carries but never tracks.
    """
    (tmp_path / ".uv-cache" / "pkg").mkdir(parents=True)
    (tmp_path / ".uv-cache" / "pkg" / "notes.md").write_text("x\n")
    (tmp_path / "README.md").write_text("x\n")
    found = slop_score._iter_markdown([str(tmp_path)])
    assert [p.name for p in found] == ["README.md"]


def test_the_audit_footer_points_at_the_rewrite_guidance(tmp_path, capsys) -> None:
    """GIVEN the rewrite guidance moved into a path-scoped rule module, which
    loads only when a session reads a matching file, never on a Bash run
    WHEN an audit finishes
    THEN its footer names that module, so a session auditing by Bash can
    read it before fixing
    """
    doc = tmp_path / "doc.md"
    doc.write_text("It's a tool, not a toy.\n")

    slop_score.main(["--audit", str(doc)])

    assert ".claude/rules/slop/sentence-fixes.md" in capsys.readouterr().out


class TestAuditFixHints:
    """`--audit` prints a one-line fix under each high-confidence finding.

    A medium or low finding prints none, because a person decides whether
    it is a defect at all.
    """

    def test_every_high_confidence_category_has_a_fix(self) -> None:
        """GIVEN the categories `--audit` reports at high confidence
        WHEN their fixes are looked up
        THEN each has a non-empty one-line fix
        """
        high = {cat for cat, _, conf in slop_score._audit_rules() if conf == "high"}
        fixes = slop_score.audit_fixes()
        assert sorted(cat for cat in high if not fixes.get(cat)) == []
        assert all("\n" not in fixes[cat] for cat in high)

    def test_the_vague_attribution_fix_forbids_inventing_a_source(self) -> None:
        """GIVEN a claim credited to "experts"
        WHEN its fix is read
        THEN it says to name a source you hold or cut, never to invent one
        """
        fix = slop_score.audit_fixes()["vague_attribution"].lower()
        assert "cut" in fix
        assert "never invent" in fix

    def test_audit_prints_a_fix_under_high_findings_only(self, tmp_path: Path) -> None:
        """GIVEN a file with a high tier1 hit and a medium ", so" tail
        WHEN it is audited
        THEN the tier1 line is followed by its fix and the medium line is not
        """
        doc = tmp_path / "doc.md"
        doc.write_text(
            "A comprehensive guide.\n\nThe index was stale, so the lookup missed.\n",
            encoding="utf-8",
        )
        run = subprocess.run(
            [sys.executable, str(SCRIPT), "--audit", str(doc)],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
            check=False,
        )
        lines = run.stdout.splitlines()
        tier1 = next(i for i, line in enumerate(lines) if "tier1" in line)
        medium = next(i for i, line in enumerate(lines) if "(medium)" in line)
        assert lines[tier1 + 1].strip().startswith("fix:")
        assert not lines[medium + 1].strip().startswith("fix:")


class TestPathsWithSpaces:
    """A real path holding a space is one path, not several."""

    def _gate(self, *paths: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--threshold", "3.0", *paths],
            capture_output=True,
            text=True,
            check=False,
            cwd=REPO_ROOT,
        )

    def test_a_file_name_with_a_space_is_scored(self, tmp_path: Path) -> None:
        """Pre-commit passes each staged name as its own argument."""
        doc = tmp_path / "sp dir" / "my notes.md"
        doc.parent.mkdir()
        doc.write_text("The cache stores one entry per transcript path.\n" * 8)
        result = self._gate(str(doc))
        assert result.returncode == 0, result.stdout + result.stderr

    def test_a_newline_separated_list_is_still_split(self, tmp_path: Path) -> None:
        """Zsh passes an unquoted $FILES as one newline-joined argument."""
        first = tmp_path / "a.md"
        second = tmp_path / "b.md"
        for doc in (first, second):
            doc.write_text("The cache stores one entry per transcript path.\n" * 8)
        result = self._gate(f"{first}\n{second}")
        assert result.returncode == 0, result.stdout + result.stderr

    def test_a_long_newline_joined_list_does_not_crash(self, tmp_path: Path) -> None:
        """Over the 4096-byte path limit, stat raises instead of returning False."""
        docs = []
        for i in range(400):
            doc = tmp_path / f"doc-with-a-long-enough-name-{i:04d}.md"
            doc.write_text("The cache stores one entry per transcript path.\n" * 8)
            docs.append(str(doc))
        result = self._gate("\n".join(docs))
        assert result.returncode == 0, result.stdout[-400:] + result.stderr[-400:]


class TestLiteralPrefilter:
    """A literal rule whose text is absent from a body is not run on it."""

    def test_every_vocabulary_rule_carries_a_needle(self) -> None:
        """tier1, tier2 and sycophantic rules are literals, so all qualify."""
        literal = {"tier1", "tier2", "sycophantic"}
        for rules in (slop_score._rules(), slop_score._audit_rules()):
            for category, regex, _ in rules:
                if category in literal:
                    assert regex in slop_score._NEEDLES, (category, regex.pattern)

    @pytest.mark.parametrize("root", ["docs", "book/src", "plugins/scribe"])
    def test_scores_and_findings_equal_the_unfiltered_scan(
        self, root: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """GIVEN a real corpus THEN the filter changes no score or finding."""
        texts = [
            Path(path).read_text(encoding="utf-8", errors="replace")
            for path in slop_score._iter_markdown([str(REPO_ROOT / root)])
        ]
        texts.append("A ROBUST plan, a robuſt plan, and a seamleſs one.")
        filtered = [(slop_score.score_text(t), slop_score.audit_text(t)) for t in texts]
        monkeypatch.setattr(slop_score, "_NEEDLES", {})
        unfiltered = [
            (slop_score.score_text(t), slop_score.audit_text(t)) for t in texts
        ]
        assert filtered == unfiltered

    def test_pytest_cache_readmes_are_not_scored(self, tmp_path: Path) -> None:
        """pytest writes an untracked README.md into every .pytest_cache."""
        cache = tmp_path / ".pytest_cache"
        cache.mkdir()
        (cache / "README.md").write_text("A robust cache.\n")
        (tmp_path / "doc.md").write_text("The parser reads one line.\n")
        found = slop_score._iter_markdown([str(tmp_path)])
        assert [Path(p).name for p in found] == ["doc.md"]
