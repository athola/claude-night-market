"""Tests for AI slop pattern detection.

Issue #36: Plugin: create scribe, a documentation review/update/generation plugin

Tests verify the slop detection patterns work correctly across
vocabulary, structural, and fiction-specific categories.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

# Add src to path so the runtime pattern source is importable. Tier 5
# tests source their regex from pattern_loader rather than inline
# fixtures, so they fail if the YAML tier5 section is removed
# (de-tautologized per Discussion #542).
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

import time

import slop_score  # noqa: E402 - scripts/ must join sys.path above before this resolves

from scribe.pattern_loader import (
    get_phrase_patterns,
    get_ste_patterns,
    get_sycophantic_patterns,
    get_tier1_words,
    get_tier2_words,
    get_tier5_patterns,
    load_language_patterns,
)


def _tier5_category(name: str) -> dict:
    """Return one Tier 5 category from the English runtime source."""
    patterns = load_language_patterns("en")
    for entry in get_tier5_patterns(patterns):
        if entry["category"] == name:
            return entry
    raise AssertionError(f"tier5 category not found in runtime source: {name}")


def _compile_category(name: str) -> list[re.Pattern]:
    """Compile every regex in a Tier 5 category with its declared flags."""
    entry = _tier5_category(name)
    flags = re.IGNORECASE if entry.get("ignore_case") else 0
    return [re.compile(p, flags) for p in entry["patterns"]]


def _category_hits(name: str, text: str) -> int:
    """Total matches across all regex in a Tier 5 category."""
    return sum(len(p.findall(text)) for p in _compile_category(name))


def _tier5_category_including_optional(name: str) -> dict:
    """Return one Tier 5 category, including the opt-in ones."""
    patterns = load_language_patterns("en")
    for entry in get_tier5_patterns(patterns, include_optional=True):
        if entry["category"] == name:
            return entry
    raise AssertionError(f"tier5 category not found in runtime source: {name}")


def _category_hits_including_optional(name: str, text: str) -> int:
    """Total matches for a category that may be gated off by default."""
    entry = _tier5_category_including_optional(name)
    flags = re.IGNORECASE if entry.get("ignore_case") else 0
    return sum(len(re.compile(p, flags).findall(text)) for p in entry["patterns"])


MODULES = Path(__file__).resolve().parents[1] / "skills" / "slop-detector" / "modules"


def _findings(text: str, category: str) -> list[str]:
    """Matches the gate scorer reports for one category, lowercased."""
    return [
        finding.match.lower()
        for finding in slop_score.score_text(text).findings
        if finding.category == category
    ]


class TestTier1VocabularyPatterns:
    """Feature: Detect highest-confidence AI slop words.

    The subject is the shipped tier1 word list, reached through the gate
    scorer in ``scripts/slop_score.py``.
    """

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("sentence", "word"),
        [
            ("Let's delve into the details.", "delve"),
            ("This creates a rich tapestry of features.", "tapestry"),
            ("A multifaceted problem needs a plan.", "multifaceted"),
            ("The realm of tooling keeps growing.", "realm"),
            ("This comprehensive guide covers setup.", "comprehensive"),
        ],
    )
    def test_shipped_tier1_word_is_scored_in_a_sentence(
        self, sentence: str, word: str
    ) -> None:
        assert _findings(sentence, "tier1") == [word]

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("sentence", "category", "word"),
        [
            ("The team is delving into the logs.", "tier1", "delving"),
            ("This fosters reuse across plugins.", "tier1", "fosters"),
            ("Two caches underpinned the release.", "tier1", "underpinned"),
            ("A new flag empowered every reviewer.", "tier1", "empowered"),
            ("Leveraging the cache halves the run.", "tier2", "leveraging"),
        ],
    )
    def test_an_inflected_form_is_scored(
        self, sentence: str, category: str, word: str
    ) -> None:
        """The lists matched only the bare form, so "delving" passed."""
        assert _findings(sentence, category) == [word]

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "sentence",
        [
            "Run the installer with elevated privileges.",
            "The lock file is unlocked on exit.",
            "An optimized build strips debug symbols.",
            "The parser forged no tokens.",
        ],
    )
    def test_a_term_of_art_inflection_is_not_scored(self, sentence: str) -> None:
        """Forms that are ordinary technical words stay out of the lists."""
        assert _findings(sentence, "tier1") == []
        assert _findings(sentence, "tier2") == []

    @pytest.mark.unit
    def test_tier1_match_ignores_case(self) -> None:
        assert _findings("Tapestry is the wrong word here.", "tier1") == ["tapestry"]

    @pytest.mark.unit
    def test_tier1_word_inside_a_longer_word_is_not_scored(self) -> None:
        assert _findings("Delveworth is a made-up name.", "tier1") == []
        assert _findings("Surrealm is a made-up name.", "tier1") == []

    @pytest.mark.unit
    def test_each_tier1_hit_adds_the_tier1_weight(self) -> None:
        score = slop_score.score_text("delve and tapestry and realm")

        assert [f.weight for f in score.findings] == [slop_score.TIER1_WEIGHT] * 3

    @pytest.mark.unit
    def test_plain_technical_text_has_no_tier1_finding(self) -> None:
        text = "The system processes requests and returns results."

        assert _findings(text, "tier1") == []


class TestPhrasePatterns:
    """Feature: Detect AI slop phrase patterns from the shipped phrase lists."""

    @staticmethod
    def _phrase_hits(category: str, text: str) -> list[str]:
        phrases = get_phrase_patterns(load_language_patterns("en"))
        return [
            entry["pattern"]
            for entry in phrases
            if entry["category"] == category
            and re.search(entry["pattern"], text, re.IGNORECASE)
        ]

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("sentence", "phrase"),
        [
            (
                "In today's fast-paced world, documentation is crucial.",
                "in today's fast-paced world",
            ),
            (
                "In an ever-evolving landscape of technology...",
                "in an ever-evolving landscape",
            ),
            (
                "As technology continues to evolve, so do docs.",
                "as technology continues to evolve",
            ),
        ],
    )
    def test_vapid_opener_is_matched(self, sentence: str, phrase: str) -> None:
        assert self._phrase_hits("vapid_openers", sentence) == [phrase]

    @pytest.mark.unit
    def test_direct_opener_matches_no_phrase_category(self) -> None:
        text = "scribe detects AI patterns in documentation."
        categories = {
            e["category"] for e in get_phrase_patterns(load_language_patterns("en"))
        }

        assert [c for c in categories if self._phrase_hits(c, text)] == []

    @pytest.mark.unit
    def test_vapid_openers_carry_a_score_above_filler(self) -> None:
        score_by_category = {
            e["category"]: e["score"]
            for e in get_phrase_patterns(load_language_patterns("en"))
        }

        assert score_by_category["vapid_openers"] > score_by_category["filler"]


class TestStructuralPatterns:
    """Feature: structural thresholds in the slop-detector modules hold when run.

    punctuation-patterns.md and shape-patterns.md ship shell snippets
    that count em dashes and bullet lines. These tests execute those
    snippets on fixture files and pin the signal tables beside them.
    """

    @staticmethod
    def _module() -> str:
        return "\n".join(
            (MODULES / name).read_text(encoding="utf-8")
            for name in ("punctuation-patterns.md", "shape-patterns.md")
        )

    def _run_snippet(self, heading: str, text: str, tmp_path: Path, var: str) -> int:
        section = re.search(
            rf"^{re.escape(heading)}\n.*?```bash\n(.*?)```",
            self._module(),
            re.M | re.S,
        )
        assert section is not None, f"snippet under {heading!r} not found"
        document = tmp_path / "doc.md"
        document.write_text(text, encoding="utf-8")
        script = f'file="{document}"\n{section.group(1)}\nprintf "%s" "${{{var}}}"'
        result = subprocess.run(
            ["bash", "-c", script], capture_output=True, text=True, check=True
        )
        return int(result.stdout.strip())

    @pytest.mark.unit
    def test_em_dash_snippet_reports_density_per_thousand_words(
        self, tmp_path: Path
    ) -> None:
        words = " ".join(["word"] * 97)
        text = f"{words}—a—b—c\n"  # 100 words, 3 em dashes

        density = self._run_snippet("## Em Dash Analysis", text, tmp_path, "density")

        assert density == 30

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("band", "signal"),
        [
            ("0-1", "Normal"),
            ("2-4", "Elevated"),
            ("5-9", "High AI signal"),
            ("10+", "Very high AI signal"),
        ],
    )
    def test_em_dash_audit_table_maps_density_band_to_signal(
        self, band: str, signal: str
    ) -> None:
        assert f"| {band} | {signal} |" in self._module()

    @pytest.mark.unit
    def test_prevention_mode_targets_zero_em_dashes(self) -> None:
        assert "**Target: zero em-dashes.**" in self._module()

    @pytest.mark.unit
    def test_bullet_snippet_reports_percent_of_lines_that_are_bullets(
        self, tmp_path: Path
    ) -> None:
        text = (
            "# Header\n- one\n- two\n- three\nProse line.\n"
            "- four\n- five\nMore prose.\n"
        )  # 5 bullets of 8 lines

        ratio = self._run_snippet("## Bullet-to-Prose Ratio", text, tmp_path, "ratio")

        assert ratio == 62

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("band", "signal"),
        [
            ("0-30%", "Normal"),
            ("30-50%", "Elevated"),
            ("50-70%", "High (check context)"),
            ("70%+", "Very high AI signal"),
        ],
    )
    def test_bullet_table_maps_ratio_band_to_signal(
        self, band: str, signal: str
    ) -> None:
        assert f"| {band} | {signal} |" in self._module()


class TestFictionPatterns:
    """Feature: fiction-patterns.md lists the cliche beats with scores.

    No code scans fiction; the module is the artifact a model follows.
    """

    @staticmethod
    def _section(heading: str) -> str:
        text = (MODULES / "fiction-patterns.md").read_text(encoding="utf-8")
        match = re.search(
            rf"^### {re.escape(heading)}.*?(?=^##+ |\Z)", text, re.M | re.S
        )
        assert match is not None, f"{heading!r} not in fiction-patterns.md"
        return match.group(0)

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("heading", "score", "phrase"),
        [
            ("Breath Cliches", 3, "breath he didn't know he was holding"),
            ("Breath Cliches", 3, "let out a breath"),
            ("Breath Cliches", 3, "released a breath"),
            ("Emotion Washing", 3, "relief washed over"),
            ("Emotion Washing", 3, "[emotion] washed over"),
            ("Body Protest Metaphors", 2, "muscles screamed in protest"),
        ],
    )
    def test_cliche_is_listed_under_its_scored_heading(
        self, heading: str, score: int, phrase: str
    ) -> None:
        section = self._section(heading)

        assert f"(Score: {score} each)" in section
        assert f'"{phrase}"' in section

    @pytest.mark.unit
    def test_original_emotion_phrasing_is_not_listed_as_a_cliche(self) -> None:
        text = (MODULES / "fiction-patterns.md").read_text(encoding="utf-8")

        assert "shoulders dropped three inches" not in text


class TestSlopScoring:
    """Feature: the gate scorer turns findings into one density score."""

    @pytest.mark.unit
    def test_plain_text_scores_zero(self) -> None:
        text = (
            "The cache holds recent responses. When a request arrives, "
            "the server checks Redis first. Cache hits return in under 5ms."
        )

        assert slop_score.score_text(text).score == 0

    @pytest.mark.unit
    def test_sloppy_text_scores_above_the_ci_threshold(self) -> None:
        text = (
            "In today's fast-paced world, this comprehensive solution "
            "delves into the multifaceted realm of documentation, "
            "leveraging cutting-edge technology to unleash the full "
            "potential of your content tapestry."
        )

        assert slop_score.score_text(text).score > 3.0

    @pytest.mark.unit
    def test_score_is_weighted_hits_per_hundred_words(self) -> None:
        text = "delve " + " ".join(["plain"] * 19)  # one tier1 hit in 20 words

        score = slop_score.score_text(text)

        assert score.words == 20
        assert score.score == pytest.approx(slop_score.TIER1_WEIGHT / 20 * 100)

    @pytest.mark.unit
    def test_slop_in_a_code_fence_is_not_scored(self) -> None:
        text = "Plain prose here.\n\n```\ndelve tapestry realm\n```\n"

        assert slop_score.score_text(text).findings == []

    @pytest.mark.unit
    def test_allowlisted_word_is_not_scored(self) -> None:
        score = slop_score.score_text("delve into it", allowlist=frozenset({"delve"}))

        assert score.findings == []


class TestTier5SpatialCopula:
    """Feature: Detect spatial-copula / animated-inanimate patterns.

    As a documentation maintainer
    I want to detect "lives in", "sits at", "stands as" and similar
    verbs used with inanimate subjects
    So that I can replace them with plain "is/has/uses"
    """

    CATEGORY = "spatial_copula"

    @pytest.mark.unit
    def test_detects_lives_in(self) -> None:
        """Scenario: Detect 'lives in' as spatial copula."""
        assert (
            _category_hits(self.CATEGORY, "The skill lives in `plugins/scribe/`.") == 1
        )

    @pytest.mark.unit
    def test_detects_sits_between(self) -> None:
        """Scenario: Detect 'sits between' as spatial copula."""
        text = "The cache sits between the API and the database."
        assert _category_hits(self.CATEGORY, text) == 1

    @pytest.mark.unit
    def test_detects_stands_as(self) -> None:
        """Scenario: Detect 'stands as' (copula avoidance, not spatial)."""
        text = "The framework stands as a foundation for new work."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_boasts(self) -> None:
        """Scenario: Detect 'boasts' (animation of inanimate)."""
        text = "The library boasts 50 features and excellent docs."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_serves_as(self) -> None:
        """Scenario: Detect 'serves as'."""
        text = "This pattern serves as the basis for the workflow."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_plain_is_passes(self) -> None:
        """Scenario: Plain 'is' does not match."""
        assert _category_hits(self.CATEGORY, "The skill is in plugins/scribe/.") == 0


class TestTier5NegativeParallelism:
    """Feature: Detect negative-parallelism rhetorical scaffolds.

    The strongest 2026 prose tell per cross-source consensus.
    """

    CATEGORY = "negative_parallelism"

    @pytest.mark.unit
    def test_detects_not_just_but(self) -> None:
        """Scenario: Detect 'Not just X, but Y' construction."""
        assert _category_hits(self.CATEGORY, "Not just fast, but elegant.") >= 1

    @pytest.mark.unit
    def test_detects_not_just_but_also(self) -> None:
        """Scenario: Detect 'Not just X, but also Y' variant."""
        assert _category_hits(self.CATEGORY, "Not just fast, but also elegant.") >= 1

    @pytest.mark.unit
    def test_detects_its_not_its(self) -> None:
        """Scenario: Detect 'It's not X, it's Y' construction."""
        text = "It's not a tool, it's a transformation."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_no_no_just(self) -> None:
        """Scenario: Detect 'No X. No Y. Just Z.' construction."""
        assert _category_hits(self.CATEGORY, "No friction. No setup. Just code.") >= 1

    @pytest.mark.unit
    def test_detects_and_thats_okay(self) -> None:
        """Scenario: Detect 'And that's okay.' closing reassurance."""
        text = "Sometimes the tests fail. And that's okay."
        assert _category_hits(self.CATEGORY, text) == 1

    @pytest.mark.unit
    def test_detects_comma_joined_no(self) -> None:
        """Scenario: Detect 'No X, no Y, no Z' comma-joined construction."""
        assert _category_hits(self.CATEGORY, "No friction, no setup, no config.") >= 1

    @pytest.mark.unit
    def test_detects_trailing_negation(self) -> None:
        """Scenario: Detect trailing 'Y, not X' corrective negation."""
        assert _category_hits(self.CATEGORY, "The API is clear, not clever.") >= 1

    @pytest.mark.unit
    def test_detects_trailing_negation_proper_noun(self) -> None:
        """Scenario: Either/or with proper nouns is still slop.

        "Python, not Java" is flagged; the rewrite is "Python
        instead of Java", which keeps the contrast without the tail.
        """
        assert _category_hits(self.CATEGORY, "We use Python, not Java.") >= 1

    @pytest.mark.unit
    def test_detects_copula_led_corrective_with_article(self) -> None:
        """Scenario: 'It's X, not Y' with articles (the reported tic).

        The trailing corrective led by a copula ("It's a tool, not a
        toy") is the most common form seen in generated docs. The bare
        trailing regex misses it because Y carries an article. Sourced
        from the runtime YAML, not an inline fixture.
        """
        assert _category_hits("negative_parallelism", "It's a tool, not a toy.") >= 1

    @pytest.mark.unit
    def test_detects_copula_led_corrective_mid_sentence(self) -> None:
        """Scenario: copula-led corrective with no terminal punctuation.

        "It's fast, not clever, and that matters." has the corrective
        tail mid-sentence; the bare trailing regex needs a sentence-
        final period and so misses it.
        """
        assert (
            _category_hits(
                "negative_parallelism", "It's fast, not clever, and that matters."
            )
            >= 1
        )

    @pytest.mark.unit
    def test_detects_trailing_corrective_with_article(self) -> None:
        """Scenario: trailing 'X, not a Y.' with an article before Y."""
        assert (
            _category_hits("negative_parallelism", "The API is clear, not a gimmick.")
            >= 1
        )

    @pytest.mark.unit
    def test_copula_list_comma_is_not_corrective(self) -> None:
        """Guard: an ordinary list comma must not trip the corrective regex."""
        assert (
            _category_hits(
                "negative_parallelism", "It's a fast, reliable, well-tested tool."
            )
            == 0
        )

    @pytest.mark.unit
    def test_comma_no_ignores_single_no(self) -> None:
        """Scenario: A single 'No X.' is not the comma-joined pattern."""
        assert _category_hits(self.CATEGORY, "No config required.") == 0

    @pytest.mark.unit
    def test_positive_statement_passes(self) -> None:
        """Scenario: Positive statement does not match negative parallelism."""
        assert _category_hits(self.CATEGORY, "The framework is fast and elegant.") == 0


class TestTier5PlusSignConjunction:
    """Feature: Detect plus-sign used as 'and' in prose."""

    CATEGORY = "plus_sign_conjunction"

    @pytest.mark.unit
    def test_detects_plus_in_prose(self) -> None:
        """Scenario: Detect 'hooks + skills' in prose."""
        text = "The plugin uses hooks + skills together."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_plus_in_version_string_acceptable(self) -> None:
        """Scenario: '3.11+' in version context is acceptable.

        The shipped regex requires word-space-plus-space-word, so
        '3.11+' (no surrounding spaces) does not match.
        """
        text = "Requires Python 3.11+ for typing features."
        assert _category_hits(self.CATEGORY, text) == 0

    @pytest.mark.unit
    def test_and_passes(self) -> None:
        """Scenario: Plain 'and' does not match."""
        text = "The plugin uses hooks and skills together."
        assert _category_hits(self.CATEGORY, text) == 0


class TestTier5ArrowConnector:
    """Feature: Detect ASCII and Unicode arrows used as prose connectors."""

    CATEGORY = "arrow_connector"

    @pytest.mark.unit
    def test_category_is_scored_by_default(self) -> None:
        """Scenario: the arrow rule ships enabled with a positive score."""
        entry = _tier5_category(self.CATEGORY)
        assert entry["confidence"] == "high"
        assert entry["score"] >= 1

    @pytest.mark.unit
    def test_detects_ascii_arrow_between_words(self) -> None:
        """Scenario: 'parse -> validate' reads as a prose connector."""
        text = "The hook runs parse -> validate -> write."
        assert _category_hits(self.CATEGORY, text) == 2

    @pytest.mark.unit
    def test_detects_unicode_arrow(self) -> None:
        """Scenario: a Unicode arrow is a connector too."""
        assert _category_hits(self.CATEGORY, "Input → output in one pass.") == 1

    @pytest.mark.unit
    def test_unspaced_ascii_arrow_in_a_signature_passes(self) -> None:
        """Scenario: '->' without surrounding spaces is not matched."""
        assert _category_hits(self.CATEGORY, "Use def f()->int style hints.") == 0

    @pytest.mark.unit
    def test_comparison_operators_pass(self) -> None:
        """Scenario: '>=' and '--' are not arrows."""
        assert _category_hits(self.CATEGORY, "Use a >= b and pass --force.") == 0

    @pytest.mark.unit
    def test_plain_connectors_pass(self) -> None:
        """Scenario: 'to' and 'into' are the recommended rewrites."""
        text = "The parser turns input into tokens, then passes them to the checker."
        assert _category_hits(self.CATEGORY, text) == 0


class TestTier5ThroatClearing:
    """Feature: Detect throat-clearing discourse openers."""

    CATEGORY = "throat_clearing"

    @pytest.mark.unit
    def test_detects_heres_the_thing(self) -> None:
        """Scenario: Detect 'Here's the thing,' opener."""
        text = "Here's the thing, this approach is fragile."
        assert _category_hits(self.CATEGORY, text) == 1

    @pytest.mark.unit
    def test_detects_the_thing_is(self) -> None:
        """Scenario: Detect 'The thing is,' opener."""
        text = "The thing is, this approach is fragile."
        assert _category_hits(self.CATEGORY, text) == 1

    @pytest.mark.unit
    def test_detects_let_that_sink_in(self) -> None:
        """Scenario: Detect 'Let that sink in.'"""
        text = "The system handles 1M req/s. Let that sink in."
        assert _category_hits(self.CATEGORY, text) == 1

    @pytest.mark.unit
    def test_detects_let_me_explain(self) -> None:
        """Scenario: Detect 'Let me explain.' with its full stop."""
        assert _category_hits(self.CATEGORY, "Let me explain. The cache is cold.") == 1

    @pytest.mark.unit
    def test_substantive_opener_passes(self) -> None:
        """Scenario: Substantive opener does not match."""
        text = "The skill processes input and returns findings."
        assert _category_hits(self.CATEGORY, text) == 0

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "Look, this approach is fragile.",
            "The cache is cold. Look, we can warm it.",
            "The cache is cold.\nLook, we can warm it.",
        ],
    )
    def test_detects_look_opener_at_sentence_start(self, text: str) -> None:
        """Scenario: 'Look,' opening a sentence is throat-clearing."""
        assert _category_hits(self.CATEGORY, text) == 1

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "Look at the file before editing.",
            "Take a look, then decide.",
            "Please look, carefully, at the diff.",
            "look, a lowercase mid-sentence word, is not an opener.",
        ],
    )
    def test_look_outside_a_sentence_opener_passes(self, text: str) -> None:
        """Scenario: ordinary uses of 'look' do not match."""
        assert _category_hits(self.CATEGORY, text) == 0


class TestTier5ThreeFragmentBurst:
    """Feature: Detect three-fragment-burst patterns."""

    CATEGORY = "three_fragment_burst"

    @pytest.mark.unit
    def test_detects_three_word_burst(self) -> None:
        """Scenario: Detect 'Focused. Aligned. Measurable.'"""
        text = "Our principles are simple. Focused. Aligned. Measurable."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_fast_reliable_cheap(self) -> None:
        """Scenario: Detect 'Fast. Reliable. Cheap.'"""
        assert _category_hits(self.CATEGORY, "Pick two. Fast. Reliable. Cheap.") >= 1

    @pytest.mark.unit
    def test_normal_short_sentences_no_match(self) -> None:
        """Scenario: Normal short sentences with content don't match.

        The burst regex needs three single-capitalized-word sentences
        in a row; these are multi-word sentences.
        """
        text = (
            "The cache works well. It returns results quickly. We added it last week."
        )
        assert _category_hits(self.CATEGORY, text) == 0


class TestEmDashReachesTheScorer:
    """Feature: Em dashes are scored by the gate and reported by the audit.

    The em dash is not a tier5 YAML category: `scripts/slop_score.py`
    adds it as a rule of its own, so the scorer is the subject here.
    """

    @pytest.mark.unit
    def test_any_em_dash_is_an_audit_finding(self) -> None:
        """Scenario: even one em dash is reported, with its line."""
        hits = slop_score.audit_text("The system handles requests—and returns.\n")
        em_dash_hits = [hit for hit in hits if hit.category == "em_dash"]
        assert [(hit.match, hit.line) for hit in em_dash_hits] == [("\u2014", 1)]

    @pytest.mark.unit
    def test_an_em_dash_adds_to_the_gate_score(self) -> None:
        """Scenario: the gate counts the em dash."""
        dashed = slop_score.score_text("The system handles requests—quickly.")
        plain = slop_score.score_text("The system handles requests quickly.")
        assert dashed.score > plain.score

    @pytest.mark.unit
    def test_text_without_em_dashes_has_no_em_dash_finding(self) -> None:
        """Scenario: zero em dashes means no em_dash finding."""
        hits = slop_score.audit_text("The system handles requests and returns.\n")
        assert [hit for hit in hits if hit.category == "em_dash"] == []


class TestTier5SmartQuotes:
    """Feature: Detect smart quotes outside code blocks."""

    CATEGORY = "smart_quotes"

    @pytest.mark.unit
    def test_detects_curly_double_quotes(self) -> None:
        """Scenario: Detect curly double quotes (“”)."""
        text = "The skill returns a “finding” for each match."
        assert _category_hits(self.CATEGORY, text) == 2

    @pytest.mark.unit
    def test_detects_curly_single_quotes(self) -> None:
        """Scenario: Detect curly single quotes (‘’)."""
        text = "The flag ‘--strict’ enables prevention mode."
        assert _category_hits(self.CATEGORY, text) == 2

    @pytest.mark.unit
    def test_detects_curly_apostrophe(self) -> None:
        """Scenario: A curly apostrophe in a contraction is a finding."""
        assert _category_hits(self.CATEGORY, "It’s fine.") == 1

    @pytest.mark.unit
    def test_straight_quotes_pass(self) -> None:
        """Scenario: Straight quotes do not match."""
        text = 'The skill returns a "finding" for each match.'
        assert _category_hits(self.CATEGORY, text) == 0


class TestTier5ContrastiveParallelism:
    """Feature: Detect affirmative contrastive parallelism (antithesis).

    Contrastive negation ("not X, but Y") is covered by
    TestTier5NegativeParallelism. This class covers the affirmative
    sibling: two parallel clauses set in opposition with no "not"
    anchor ("Less config, more code"; "Where others X, we Y"). These
    are judgment-level tells: keep them only when the contrast carries
    information that survives removal.

    The regex is sourced from the runtime pattern loader
    (data/languages/en.yaml § tier5.contrastive_parallelism), not from
    an inline fixture, so removing it from the YAML breaks these tests.
    """

    CATEGORY = "contrastive_parallelism"

    @pytest.mark.unit
    def test_category_is_low_confidence(self) -> None:
        """Scenario: Affirmative antithesis never auto-applies."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "low"

    @pytest.mark.unit
    def test_detects_less_more(self) -> None:
        """Scenario: Detect 'Less X, more Y' comparative antithesis."""
        assert _category_hits(self.CATEGORY, "Less config, more code.") == 1

    @pytest.mark.unit
    def test_detects_more_less(self) -> None:
        """Scenario: Detect 'More X, less Y' comparative antithesis."""
        assert _category_hits(self.CATEGORY, "More haste, less speed.") == 1

    @pytest.mark.unit
    def test_less_more_ignores_no_comma(self) -> None:
        """Scenario: 'more X and less Y' (no comma) is not the pattern.

        Plain comparatives joined by "and" are ordinary prose, not the
        antithesis scaffold. Requiring the comma keeps the match tight.
        """
        assert (
            _category_hits(self.CATEGORY, "We added more tests and less mocking.") == 0
        )

    @pytest.mark.unit
    def test_detects_where_contrast(self) -> None:
        """Scenario: Detect 'Where others X, we Y' rhetorical contrast."""
        text = "Where others add complexity, we remove it."
        assert _category_hits(self.CATEGORY, text) == 1

    @pytest.mark.unit
    def test_where_locative_with_noun_passes(self) -> None:
        """Scenario: Locative 'where' with a noun subject does not match.

        The pronoun guard means "Where the config is stored, the
        system reads it" is left alone (subject is "the system").
        """
        text = "Where the config is stored, the system reads it."
        assert _category_hits(self.CATEGORY, text) == 0

    @pytest.mark.unit
    def test_positive_statement_passes(self) -> None:
        """Scenario: A direct positive statement matches no pattern."""
        text = "The config is small and the code is short."
        assert _category_hits(self.CATEGORY, text) == 0


class TestTier5SemicolonSplice:
    """Feature: Detect prose semicolons that read more naturally rephrased.

    Newer models reach for the semicolon as a sophistication marker,
    splicing two independent clauses where a period, "and" or "but"
    reads more naturally. The policy
    is "semicolons in prose only when absolutely necessary", so this
    category surfaces every prose semicolon for human judgment rather
    than auto-rewriting: a list whose items carry internal commas is a
    legitimate keep, a spliced clause is not.

    The regex is sourced from the runtime pattern loader
    (data/languages/en.yaml § tier5.semicolon_splice), not from an
    inline fixture, so removing it from the YAML breaks these tests.
    """

    CATEGORY = "semicolon_splice"

    @pytest.mark.unit
    def test_category_is_scored(self) -> None:
        """Scenario: an unambiguous splice counts toward the gate.

        The category was low confidence while it matched every prose
        semicolon. Since 2026-09-18 the regex names the splice and
        leaves comma-bearing lists alone, so what it matches is scored.
        """
        assert _tier5_category(self.CATEGORY)["confidence"] == "high"

    @pytest.mark.unit
    def test_detects_clause_splice(self) -> None:
        """Scenario: Detect a semicolon joining two independent clauses."""
        text = "The system is fast; it handles a million requests."
        assert _category_hits(self.CATEGORY, text) == 1

    @pytest.mark.unit
    def test_detects_imperative_splice(self) -> None:
        """Scenario: Detect a semicolon between two imperatives."""
        text = "Run the tests; they validate the change."
        assert _category_hits(self.CATEGORY, text) == 1

    @pytest.mark.unit
    def test_period_passes(self) -> None:
        """Scenario: Two sentences split by a period do not match."""
        text = "The system is fast. It handles a million requests."
        assert _category_hits(self.CATEGORY, text) == 0

    @pytest.mark.unit
    def test_conjunction_passes(self) -> None:
        """Scenario: A coordinating conjunction does not match."""
        text = "The system is fast and it handles a million requests."
        assert _category_hits(self.CATEGORY, text) == 0


class TestTier5PerformativeHonesty:
    """Feature: Detect performative-candor honesty framings.

    Covers the "Honest X" headline trope and adverbial honesty
    throat-clearing ("to be honest", "Honestly,", "full disclosure").
    These read as manufactured authenticity. High confidence per the
    2025-2026 update: broader matching, with the false-positive risk
    in dialogue and affiliate-SEO accepted. Regexes are scoped to
    framing nouns and discourse-marker forms so ordinary uses such
    as "an honest mistake" still pass.

    Sourced from data/languages/en.yaml section tier5.performative_honesty.
    """

    CATEGORY = "performative_honesty"

    @pytest.mark.unit
    def test_category_is_high_confidence(self) -> None:
        """Scenario: Honesty findings are high-confidence (aggressive mode)."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "high"

    @pytest.mark.unit
    def test_detects_to_be_honest(self) -> None:
        """Scenario: Detect 'to be honest' adverbial opener."""
        assert _category_hits(self.CATEGORY, "To be honest, I didn't expect it.") >= 1

    @pytest.mark.unit
    def test_detects_honestly_comma(self) -> None:
        """Scenario: Detect sentence-initial 'Honestly,'."""
        assert _category_hits(self.CATEGORY, "Honestly, the results surprised us.") >= 1

    @pytest.mark.unit
    def test_detects_honest_review_headline(self) -> None:
        """Scenario: Detect 'An Honest Review' affiliate-SEO headline."""
        assert _category_hits(self.CATEGORY, "An Honest Review of the new model.") >= 1

    @pytest.mark.unit
    def test_detects_the_honest_truth_about(self) -> None:
        """Scenario: Detect 'The Honest Truth About' framing."""
        assert _category_hits(self.CATEGORY, "The Honest Truth About async Rust.") >= 1

    @pytest.mark.unit
    def test_detects_real_talk(self) -> None:
        """Scenario: Detect 'Real talk:' pseudo-authenticity opener."""
        assert _category_hits(self.CATEGORY, "Real talk: the API is fine.") >= 1

    @pytest.mark.unit
    def test_honest_mistake_passes(self) -> None:
        """Guard: 'an honest mistake' is not a framing noun."""
        assert _category_hits(self.CATEGORY, "That was an honest mistake.") == 0

    @pytest.mark.unit
    def test_honest_answer_passes(self) -> None:
        """Guard: 'an honest answer' is not a framing noun."""
        assert _category_hits(self.CATEGORY, "She gave an honest answer.") == 0

    @pytest.mark.unit
    def test_bare_honest_passes(self) -> None:
        """Guard: 'honest' as a plain adjective is not flagged."""
        assert _category_hits(self.CATEGORY, "He did an honest day's work.") == 0


class TestTier5SophisticationMarker:
    """Feature: Detect 'prior art' and adjacent sophistication markers.

    Flags the collocations AI reaches for to sound rigorous in non-
    academic prose: surveying prior art, standing on the shoulders
    of, a body of work, state of the art. Bare "prior art" is NOT
    matched: legitimate patent and academic uses lack the collocation
    trigger and pass. High confidence per the 2025-2026 update; IP-
    adjacent repos can disable the category via .slop-config.yaml.

    Sourced from data/languages/en.yaml section tier5.sophistication_marker.
    """

    CATEGORY = "sophistication_marker"

    @pytest.mark.unit
    def test_category_is_high_confidence(self) -> None:
        """Scenario: Sophistication-marker findings are high-confidence."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "high"

    @pytest.mark.unit
    def test_detects_survey_prior_art(self) -> None:
        """Scenario: Detect 'survey the prior art' collocation."""
        assert _category_hits(self.CATEGORY, "We survey the prior art first.") >= 1

    @pytest.mark.unit
    def test_detects_standing_on_shoulders(self) -> None:
        """Scenario: Detect 'standing on the shoulders of' cliche."""
        text = "We stand on the shoulders of giants."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_state_of_the_art(self) -> None:
        """Scenario: Detect 'state of the art' as a vague authority boost."""
        assert _category_hits(self.CATEGORY, "It is state of the art.") >= 1

    @pytest.mark.unit
    def test_detects_body_of_work(self) -> None:
        """Scenario: Detect 'extensive body of work' padding."""
        text = "An extensive body of work supports this."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_patent_prior_art_passes(self) -> None:
        """Guard: a real patent sentence has no collocation trigger."""
        text = "The examiner cited prior art in rejecting claim 1."
        assert _category_hits(self.CATEGORY, text) == 0

    @pytest.mark.unit
    def test_prior_art_search_passes(self) -> None:
        """Guard: 'prior art search' is a legitimate patent term."""
        text = "Run a prior art search before filing."
        assert _category_hits(self.CATEGORY, text) == 0


class TestTier5ParticipialTail:
    """Feature: Detect comma-led present-participle fake-analysis tails.

    AI appends ', highlighting', ', underscoring', ', paving the way
    for' to sentences to manufacture analysis. Requires a leading
    comma so a sentence that merely uses the word does not trip.

    Sourced from data/languages/en.yaml section tier5.participial_tail.
    """

    CATEGORY = "participial_tail"

    @pytest.mark.unit
    def test_category_is_high_confidence(self) -> None:
        """Scenario: Participial-tail findings are high-confidence."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "high"

    @pytest.mark.unit
    def test_detects_highlighting_tail(self) -> None:
        """Scenario: Detect ', highlighting' participial tack-on."""
        text = "The team shipped early, highlighting the new API."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_underscoring_tail(self) -> None:
        """Scenario: Detect ', underscoring' significance tack-on."""
        text = "Latency dropped, underscoring the rewrite's value."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_paving_the_way_tail(self) -> None:
        """Scenario: Detect ', paving the way for' cliche tack-on."""
        text = "The merger closed, paving the way for expansion."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_word_without_comma_passes(self) -> None:
        """Guard: 'highlighting' with no leading comma is not a tail."""
        assert _category_hits(self.CATEGORY, "Highlighting is a display verb.") == 0


class TestTier5EmphasisCrutch:
    """Feature: Detect manufactured-importance emphasis terminators.

    'Full stop.', 'Make no mistake', 'Read that again.' are crutches
    AI uses to stamp authority or drama onto a sentence.

    Sourced from data/languages/en.yaml section tier5.emphasis_crutch.
    """

    CATEGORY = "emphasis_crutch"

    @pytest.mark.unit
    def test_category_is_high_confidence(self) -> None:
        """Scenario: Emphasis-crutch findings are high-confidence."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "high"

    @pytest.mark.unit
    def test_detects_full_stop(self) -> None:
        """Scenario: Detect 'Full stop.' authority terminator."""
        assert _category_hits(self.CATEGORY, "This is broken. Full stop.") >= 1

    @pytest.mark.unit
    def test_detects_make_no_mistake(self) -> None:
        """Scenario: Detect 'Make no mistake' dramatic declarative."""
        assert _category_hits(self.CATEGORY, "Make no mistake, this matters.") >= 1

    @pytest.mark.unit
    def test_detects_read_that_again(self) -> None:
        """Scenario: Detect 'Read that again.' emphasis crutch."""
        assert _category_hits(self.CATEGORY, "Revenue doubled. Read that again.") >= 1

    @pytest.mark.unit
    def test_full_stop_without_period_passes(self) -> None:
        """Guard: 'full stop' not terminating a sentence is not the crutch."""
        text = "The bus came to a full stop at the light."
        assert _category_hits(self.CATEGORY, text) == 0


class Test2026VocabularyAndPhraseExtensions:
    """Feature: 2025-2026 vocabulary and phrase additions are loadable.

    Guards the tier1 word additions and the rlhf_hedge phrase
    subcategory. Sources the lists from the runtime pattern loader so
    a dropped entry fails here rather than silently leaving a gap.
    """

    @pytest.mark.unit
    def test_new_tier1_words_present(self) -> None:
        """Scenario: The 2026 vocabulary additions are in the tier1 lists."""
        patterns = load_language_patterns("en")
        words: set[str] = set()
        for category in patterns["tier1"].values():
            if isinstance(category, list):
                words.update(w.lower() for w in category)
        for word in (
            "underpin",
            "unravel",
            "demystify",
            "invaluable",
            "esteemed",
            "unwavering",
            "relentless",
            "enlightening",
            "plethora",
        ):
            assert word in words, f"missing tier1 word: {word}"

    @pytest.mark.unit
    def test_throat_clearing_new_openers_present(self) -> None:
        """Scenario: The new throat-clearing openers are wired in."""
        text = "In this guide, we will explore the basics."
        assert _category_hits("throat_clearing", text) >= 1

    @pytest.mark.unit
    def test_rlhf_hedge_phrases_present(self) -> None:
        """Scenario: The rlhf_hedge phrase subcategory is loadable."""
        patterns = load_language_patterns("en")
        hedge = patterns["phrases"].get("rlhf_hedge", {})
        phrase_list = [p.lower() for p in hedge.get("patterns", [])]
        assert "while it is true that" in phrase_list
        assert "it could be argued that" in phrase_list


class TestTier5SpatialCopulaBareForm:
    """Feature: The spatial copula regex covers plural/bare verb forms.

    Issue #646 predicted that ``live in`` already matches via the
    ``lives?`` alternation, making that phrase a documentation-only
    change. This test pins the prediction so a later regex edit that
    drops the optional ``s`` fails loudly.

    Sourced from data/languages/en.yaml section tier5.spatial_copula.
    """

    CATEGORY = "spatial_copula"

    @pytest.mark.unit
    def test_detects_bare_form_live_in(self) -> None:
        """Scenario: Detect the plural/bare 'live in' form."""
        text = "The configs live in the repo root."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_inflected_form_lives_in(self) -> None:
        """Scenario: Detect the singular 'lives in' form."""
        text = "The config lives in the repo root."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_bare_form_sit_between(self) -> None:
        """Scenario: Detect the bare 'sit between' form."""
        text = "Adapters sit between storage and the domain."
        assert _category_hits(self.CATEGORY, text) >= 1


class TestTier5Anthropomorphism:
    """Feature: Detect human agency attributed to non-human subjects.

    Issue #646: giving code, systems, and documents mental states,
    volition, or bodies. High-confidence tier covers mental-state and
    body verbs, which have no literal reading when the subject is a
    module or a cache.

    Sourced from data/languages/en.yaml section tier5.anthropomorphism.
    """

    CATEGORY = "anthropomorphism"

    @pytest.mark.unit
    def test_category_is_high_confidence(self) -> None:
        """Scenario: The high tier is marked high-confidence."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "high"

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The scheduler wants to run these in order.",
            "The parser understands nested blocks.",
            "This module knows about the auth layer.",
            "The cache decides what to evict.",
            "The type system tries to help you here.",
            "The linter believes this is unreachable.",
            "The store remembers the last offset.",
            "The resolver forgets stale entries.",
            "The compiler cares about alignment here.",
            "The router is aware of every mounted path.",
            "The client refuses malformed payloads.",
            "The allocator is smart enough to coalesce.",
            "The handler reaches into the request context.",
            "The migration walks the dependency tree.",
            "The gateway speaks to the billing service.",
        ],
    )
    def test_detects_mental_state_and_body_verbs(self, text: str) -> None:
        """Scenario: Non-human subjects taking human-agency verbs."""
        assert _category_hits(self.CATEGORY, text) >= 1, text

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The observer pattern decouples the two sides.",
            # Corpus audit (1445 files): "agent" names an intentional
            # system in this domain, so it belongs with the terms of
            # art rather than the technical subject nouns.
            "The agent tries to end its turn.",
            "An agent decides whether to escalate.",
            "Iterator::next advances the cursor.",
            "Call handler.handle to dispatch the event.",
            "Future::poll returns Pending until ready.",
            "The supervisor restarts the child process.",
            "A zombie process lingers until reaped.",
            "The heartbeat fires every thirty seconds.",
            "She knows the codebase better than anyone.",
            "The reviewer wants a second opinion.",
            "Users understand the tradeoff.",
        ],
    )
    def test_ignores_terms_of_art_and_human_subjects(self, text: str) -> None:
        """Scenario: Domain terms and real human subjects do not fire."""
        assert _category_hits(self.CATEGORY, text) == 0, text


class TestTier5AnthropomorphismMedium:
    """Feature: Detect metaphorical predicates and agency verbs.

    Issue #646 medium tier: surfaced for human judgment, not
    auto-rewritten, because several have legitimate literal uses.

    Sourced from data/languages/en.yaml tier5.anthropomorphism_medium.
    """

    CATEGORY = "anthropomorphism_medium"

    @pytest.mark.unit
    def test_category_is_medium_confidence(self) -> None:
        """Scenario: The medium tier is marked medium-confidence."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "medium"

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "That interface is the seam between storage and domain.",
            "This adapter is the boundary for all IO.",
            "The registry is the glue holding the plugins together.",
            "The config drives retry behavior.",
            "The API rides on top of the transport layer.",
            "The scheduler rides on the event loop.",
            "That was a real fix, not a workaround.",
            "This does real work on every request.",
        ],
    )
    def test_detects_metaphorical_predicates(self, text: str) -> None:
        """Scenario: Metaphor and emphasis-crutch predicates fire."""
        assert _category_hits(self.CATEGORY, text) >= 1, text

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "Pass a real number to the constructor.",
            "The pipeline is data-driven end to end.",
            "A data driven approach beats guessing.",
            "He drives to work every morning.",
            "She drives the roadmap for this quarter.",
            "The system runs in real time.",
            "A real user reported this crash.",
            "Test with real data before shipping.",
            # Corpus audit: "real work" after a preposition means a
            # non-synthetic workload, contrasted with a test fixture.
            # That is a literal distinction, not an emphasis crutch.
            "Run the gate on real work before enabling it.",
            "Claude B uses the skill for real work.",
            "It knows this is a test rather than real work.",
            # "boundary" modifying a following noun is not a
            # metaphorical predicate nominative.
            "Its spine is the boundary distinction.",
            "This is the seam alignment problem.",
        ],
    )
    def test_ignores_literal_and_domain_uses(self, text: str) -> None:
        """Scenario: Literal senses and fixed compounds do not fire."""
        assert _category_hits(self.CATEGORY, text) == 0, text


class TestTier5AnthropomorphismLow:
    """Feature: Generalized agency verbs are gated off by default.

    Issue #646 low tier: ``handles``, ``manages``, ``owns``, ``talks
    to``, ``sees`` are load-bearing in systems prose. They must be
    available for an opt-in run but must never fire in a default run.

    Sourced from data/languages/en.yaml tier5.anthropomorphism_low.
    """

    CATEGORY = "anthropomorphism_low"

    @pytest.mark.unit
    def test_absent_from_default_run(self) -> None:
        """Scenario: A default load excludes the opt-in category."""
        patterns = load_language_patterns("en")
        names = {e["category"] for e in get_tier5_patterns(patterns)}
        assert self.CATEGORY not in names

    @pytest.mark.unit
    def test_present_when_optional_requested(self) -> None:
        """Scenario: An opt-in load includes the category."""
        patterns = load_language_patterns("en")
        entries = get_tier5_patterns(patterns, include_optional=True)
        names = {e["category"] for e in entries}
        assert self.CATEGORY in names

    @pytest.mark.unit
    def test_category_is_low_confidence(self) -> None:
        """Scenario: The opt-in tier is marked low-confidence."""
        patterns = load_language_patterns("en")
        entry = next(
            e
            for e in get_tier5_patterns(patterns, include_optional=True)
            if e["category"] == self.CATEGORY
        )
        assert entry["confidence"] == "low"

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The service handles retries internally.",
            "The pool manages its own connections.",
            "The module owns the schema definition.",
            "The worker talks to the queue directly.",
            "The validator sees the raw payload.",
        ],
    )
    def test_opt_in_run_detects_agency_verbs(self, text: str) -> None:
        """Scenario: With the flag on, agency verbs are reported."""
        patterns = load_language_patterns("en")
        entry = next(
            e
            for e in get_tier5_patterns(patterns, include_optional=True)
            if e["category"] == self.CATEGORY
        )
        flags = re.IGNORECASE if entry["ignore_case"] else 0
        hits = sum(len(re.compile(p, flags).findall(text)) for p in entry["patterns"])
        assert hits >= 1, text


class TestTier5SignificanceCluster:
    """Feature: Detect manufactured historical significance.

    'stands as a testament to', 'marks a turning point', 'left an
    indelible mark' inflate importance the surrounding facts should
    carry on their own.

    Sourced from data/languages/en.yaml section tier5.significance_cluster.
    """

    CATEGORY = "significance_cluster"

    @pytest.mark.unit
    def test_category_is_high_confidence(self) -> None:
        """Scenario: Significance-cluster findings are high-confidence."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "high"

    @pytest.mark.unit
    def test_detects_testament(self) -> None:
        """Scenario: Detect 'stands as a testament to'."""
        text = "The release stands as a testament to the team's rigor."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_turning_point(self) -> None:
        """Scenario: Detect 'marks a turning point'."""
        assert _category_hits(self.CATEGORY, "This marks a turning point.") >= 1

    @pytest.mark.unit
    def test_detects_indelible_mark(self) -> None:
        """Scenario: Detect 'indelible mark'."""
        text = "The project left an indelible mark on the ecosystem."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_setting_the_stage(self) -> None:
        """Scenario: Detect 'setting the stage for'."""
        text = "The refactor, setting the stage for future work, landed."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_shaping_the_future(self) -> None:
        """Scenario: Detect 'shaping the future of'."""
        assert _category_hits(self.CATEGORY, "Shaping the future of search.") >= 1

    @pytest.mark.unit
    def test_detects_underscores_the_importance(self) -> None:
        """Scenario: Detect 'underscores the importance of'."""
        text = "This underscores the importance of testing."
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_pivotal_role(self) -> None:
        """Scenario: Detect 'plays a pivotal role'."""
        assert _category_hits(self.CATEGORY, "Caching plays a pivotal role.") >= 1

    @pytest.mark.unit
    def test_literal_stage_direction_passes(self) -> None:
        """Guard: A literal stage is not the significance cluster."""
        text = "The crew was setting the stage lights before the show."
        assert _category_hits(self.CATEGORY, text) == 0

    @pytest.mark.unit
    def test_literal_will_and_testament_passes(self) -> None:
        """Guard: A legal testament is not the inflation pattern."""
        assert _category_hits(self.CATEGORY, "He signed his last testament.") == 0


class TestTier5LoopVocabulary:
    """Feature: Detect loop/cascade metaphor vocabulary.

    'unpack' for explain, 'surface' as a verb for raise/report, 'a
    quiet shift', 'the signal here is' are metaphors that read as
    insight while deferring the actual claim.

    Sourced from data/languages/en.yaml section tier5.loop_vocabulary.
    """

    CATEGORY = "loop_vocabulary"

    @pytest.mark.unit
    def test_category_is_medium_confidence(self) -> None:
        """Scenario: Loop-vocabulary findings are surfaced, not auto-fixed."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "medium"

    @pytest.mark.unit
    def test_detects_unpack_metaphor(self) -> None:
        """Scenario: Detect 'unpack' used for 'explain'."""
        assert _category_hits(self.CATEGORY, "Let's unpack this design.") >= 1

    @pytest.mark.unit
    def test_detects_quiet_shift(self) -> None:
        """Scenario: Detect 'a quiet shift' standing in for the named shift."""
        assert _category_hits(self.CATEGORY, "There is a quiet shift here.") >= 1

    @pytest.mark.unit
    def test_detects_signal_here_is(self) -> None:
        """Scenario: Detect 'the signal here is' for 'the point is'."""
        assert _category_hits(self.CATEGORY, "The signal here is latency.") >= 1

    @pytest.mark.unit
    def test_literal_unpacking_passes(self) -> None:
        """Guard: Literal unpacking (tuples, archives) is not the metaphor."""
        text = "The function unpacks the tuple into three variables."
        assert _category_hits(self.CATEGORY, text) == 0


def _ste_hits(category: str, text: str) -> int:
    """Count matches for one STE category, sourced from the runtime YAML."""
    patterns = load_language_patterns("en")
    for entry in get_ste_patterns(patterns, include_optional=True):
        if entry["category"] == category:
            flags = re.IGNORECASE if entry.get("ignore_case") else 0
            return sum(
                len(re.findall(pattern, text, flags)) for pattern in entry["patterns"]
            )
    raise AssertionError(f"ste category not found in runtime source: {category}")


class TestSTESemicolons:
    """ASD-STE100 rule 8.1 bans the semicolon outright.

    This is stricter than the house ``semicolon_splice`` rule, which
    only flags a semicolon joining two independent clauses.
    """

    CATEGORY = "semicolons"

    @pytest.mark.unit
    def test_detects_a_splicing_semicolon(self) -> None:
        assert _ste_hits(self.CATEGORY, "The system is fast; it scales.") >= 1

    @pytest.mark.unit
    def test_detects_a_list_semicolon_the_house_rule_permits(self) -> None:
        """The house rule keeps this one. STE does not."""
        text = "Use red, which is hot; blue, which is cold; and green."
        assert _ste_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_prose_without_semicolons_passes(self) -> None:
        assert _ste_hits(self.CATEGORY, "The system is fast. It scales.") == 0


class TestSTEBannedTenses:
    """STE permits simple tenses only: no perfect, no continuous."""

    CATEGORY = "banned_tenses"

    @pytest.mark.unit
    def test_detects_present_perfect(self) -> None:
        assert _ste_hits(self.CATEGORY, "The build has finished already.") >= 1

    @pytest.mark.unit
    def test_detects_past_perfect(self) -> None:
        assert _ste_hits(self.CATEGORY, "The job had failed before we saw it.") >= 1

    @pytest.mark.unit
    def test_detects_continuous(self) -> None:
        assert _ste_hits(self.CATEGORY, "The daemon is running the migration.") >= 1

    @pytest.mark.unit
    def test_simple_present_passes(self) -> None:
        assert _ste_hits(self.CATEGORY, "The daemon runs the migration.") == 0

    @pytest.mark.unit
    def test_simple_past_passes(self) -> None:
        assert _ste_hits(self.CATEGORY, "The build finished at noon.") == 0


class TestSTEContractions:
    """STE spells words out. Contractions are not approved forms."""

    CATEGORY = "contractions"

    @pytest.mark.unit
    def test_detects_negative_contraction(self) -> None:
        assert _ste_hits(self.CATEGORY, "Do not worry, it won't break.") >= 1

    @pytest.mark.unit
    def test_detects_pronoun_contraction(self) -> None:
        assert _ste_hits(self.CATEGORY, "It's ready and we'll ship it.") >= 2

    @pytest.mark.unit
    def test_possessive_apostrophe_passes(self) -> None:
        """A possessive is not a contraction."""
        assert _ste_hits(self.CATEGORY, "The daemon's log file grew.") == 0

    @pytest.mark.unit
    def test_expanded_forms_pass(self) -> None:
        assert _ste_hits(self.CATEGORY, "It is ready and we will ship it.") == 0


class TestSTEPassiveVoice:
    """STE requires the active voice in procedures."""

    CATEGORY = "passive_voice"

    @pytest.mark.unit
    def test_detects_passive_with_agent(self) -> None:
        text = "The migration was executed by the daemon."
        assert _ste_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_detects_agentless_passive(self) -> None:
        assert _ste_hits(self.CATEGORY, "The file is removed automatically.") >= 1

    @pytest.mark.unit
    def test_active_voice_passes(self) -> None:
        assert _ste_hits(self.CATEGORY, "The daemon executes the migration.") == 0


class TestTier5Litotes:
    """Feature: Detect double negation used where a positive form exists.

    "not uncommon", "not unlike", "never fails to" say a positive thing
    through two negations, which costs the reader a step and buys
    nothing. The positive form always exists, so these are safe to
    rewrite rather than merely surface.

    Sourced from data/languages/en.yaml section tier5.litotes.
    """

    CATEGORY = "litotes"

    @pytest.mark.unit
    def test_category_is_high_confidence(self) -> None:
        """Scenario: Litotes findings are high-confidence."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "high"

    @pytest.mark.unit
    def test_category_is_enabled_by_default(self) -> None:
        """Scenario: The positive rewrite is unambiguous, so it runs by default."""
        assert _tier5_category(self.CATEGORY)["default_enabled"] is True

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "This failure mode is not uncommon in production.",
            "The syntax is not unlike Python's.",
            "The change is not unreasonable.",
            "The cost is not insignificant.",
            "It never fails to surface the same bug.",
            "The argument is not without merit.",
        ],
    )
    def test_detects_double_negation(self, text: str) -> None:
        """Scenario: A negated negative is flagged for positive rewrite."""
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The key was not until 2.1.85 recognized by the harness.",
            "The gate does not sit in the matcher group.",
            "The value is not inside the cache file.",
            "This does not include the hook subset.",
            "The estimate is not intended to be exact.",
        ],
    )
    def test_plain_negation_is_not_litotes(self, text: str) -> None:
        """Guard: 'not' before a word starting un-/in- is not double negation.

        A stem list rather than a bare ``not\\s+(?:un|in)\\w+`` is what
        keeps "not until", "not inside" and "not include" out. Those
        three appear throughout this repository's own prose.
        """
        assert _category_hits(self.CATEGORY, text) == 0


class TestTier5VacuousNegation:
    """Feature: Detect negation clichés that assert importance and stop.

    "cannot be overstated" and "it goes without saying" are filler in
    negative dress: they claim weight without supplying any, and the
    sentence reads the same with them deleted.

    Sourced from data/languages/en.yaml section tier5.vacuous_negation.
    """

    CATEGORY = "vacuous_negation"

    @pytest.mark.unit
    def test_category_is_high_confidence(self) -> None:
        """Scenario: Vacuous-negation findings are high-confidence."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "high"

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The importance of this cannot be overstated.",
            "Its value cannot be overemphasized.",
            "The risk is not to be underestimated.",
            "It goes without saying that tests matter.",
            "Needless to say, the build broke.",
            "Shipping this was no small feat.",
            "It is not hard to see why this fails.",
        ],
    )
    def test_detects_vacuous_negation(self, text: str) -> None:
        """Scenario: A negation cliché carrying no information is flagged."""
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The estimate cannot be verified from this machine.",
            "The hook cannot reach the registry, so it warns.",
            "This claim is not supported by the measurement.",
        ],
    )
    def test_substantive_negation_passes(self, text: str) -> None:
        """Guard: negation that carries a real fact is not the cliché."""
        assert _category_hits(self.CATEGORY, text) == 0


class TestTier5NegativeDefinition:
    """Feature: Surface behavior described only by what it will not do.

    "the parser doesn't handle nested blocks" leaves the reader to infer
    what it does handle. The positive form is usually shorter and always
    more useful.

    This is the category that must stay opt-in. Precise negation is how
    contracts, invariants and trust boundaries are correctly written,
    and this repository's own rule files are built out of "do not use
    for", "must not", and "never". A default-on version would bury a
    real finding under hundreds of correct sentences, which is the
    failure mode ``anthropomorphism_low`` was gated off for.

    Sourced from data/languages/en.yaml section tier5.negative_definition.
    """

    CATEGORY = "negative_definition"

    @pytest.mark.unit
    def test_category_is_opt_in(self) -> None:
        """Scenario: The category stays out of a default sweep."""
        entry = _tier5_category_including_optional(self.CATEGORY)
        assert entry["default_enabled"] is False

    @pytest.mark.unit
    def test_category_is_low_confidence(self) -> None:
        """Scenario: Hits are surfaced for judgment, never auto-rewritten."""
        entry = _tier5_category_including_optional(self.CATEGORY)
        assert entry["confidence"] == "low"

    @pytest.mark.unit
    def test_default_sweep_excludes_the_category(self) -> None:
        """Scenario: A routine run does not load it."""
        patterns = load_language_patterns("en")
        default_categories = {
            entry["category"] for entry in get_tier5_patterns(patterns)
        }
        assert self.CATEGORY not in default_categories

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The parser doesn't handle nested blocks.",
            "The exporter does not support CSV.",
            "The daemon is unable to recover from a partial write.",
            "The probe fails to detect a stale session.",
            "This helper cannot handle Unicode paths.",
        ],
    )
    def test_detects_negative_definition(self, text: str) -> None:
        """Scenario: Capability stated only in the negative is surfaced."""
        assert _category_hits_including_optional(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The write must not follow a symlink.",
            "Do not use this for ops; use night-market-operations.",
            "The hook never gates anything when the key is misplaced.",
        ],
    )
    def test_imperative_and_invariant_negation_passes(self, text: str) -> None:
        """Guard: prohibitions and invariants are precision, not slop.

        These three shapes carry the repository's trust boundaries. A
        pattern that caught them would make the category unusable even
        as an opt-in.
        """
        assert _category_hits_including_optional(self.CATEGORY, text) == 0


class TestContrastiveNegationTrailing:
    """The trailing corrective that survives proofreading.

    Review on PR #662 flagged `README.md`: "The third sends your code,
    not just a status check." The `negative_parallelism` bare-trailing
    regex needs the sentence to end one word after "not", so a three-word
    tail slips through. Every AI-writing source that names contrastive
    negation names this surface form, so the miss was in the regex rather
    than in the category.

    Forms covered here come from the cross-source sweep run for that
    review: the mid-sentence "X, not just Y" tail, "isn't just X, but Y",
    "more than X, it's Y", and "not about X, it's about Y".
    """

    @pytest.mark.unit
    def test_detects_mid_sentence_not_just_tail(self) -> None:
        """Scenario: the exact README sentence that review flagged."""
        assert (
            _category_hits(
                "contrastive_negation_trailing",
                "The third sends your code, not just a status check.",
            )
            >= 1
        )

    @pytest.mark.unit
    def test_detects_not_just_tail_mid_clause(self) -> None:
        """Scenario: the tail continues into another clause, no period."""
        assert (
            _category_hits(
                "contrastive_negation_trailing",
                "It runs the tool, not just a description of it, and reports.",
            )
            >= 1
        )

    @pytest.mark.unit
    def test_detects_isnt_just_but_form(self) -> None:
        """Scenario: 'isn't just X, but Y' correction."""
        assert (
            _category_hits(
                "contrastive_negation_trailing",
                "This isn't just a linter, but a whole review harness.",
            )
            >= 1
        )

    @pytest.mark.unit
    def test_detects_more_than_copula_form(self) -> None:
        """Scenario: 'more than X, it's Y' elevation."""
        assert (
            _category_hits(
                "contrastive_negation_trailing",
                "It is more than a document, it's a co-editing surface.",
            )
            >= 1
        )

    @pytest.mark.unit
    def test_detects_not_about_it_is_about_form(self) -> None:
        """Scenario: 'not about X, it's about Y' reframing."""
        assert (
            _category_hits(
                "contrastive_negation_trailing",
                "This is not about looking modern, it's about being usable.",
            )
            >= 1
        )

    @pytest.mark.unit
    def test_plain_exclusion_is_not_flagged(self) -> None:
        """Guard: 'not' carrying a fact is left alone.

        "The probe does not run" states a behavior. Only the corrective
        scaffold, where a negated half exists to set up an affirmed half,
        is the tell.
        """
        assert (
            _category_hits(
                "contrastive_negation_trailing",
                "The probe does not run, because gemini authenticates by key.",
            )
            == 0
        )

    @pytest.mark.unit
    def test_comparative_more_than_is_not_flagged(self) -> None:
        """Guard: an ordinary comparison must not trip the elevation regex."""
        assert (
            _category_hits(
                "contrastive_negation_trailing",
                "The sweep found more than fifteen files across seven plugins.",
            )
            == 0
        )


class TestContrastiveScaffold:
    """ "Rather than" and "instead of" as a definitional frame.

    Review on PR #662 asked that "does X instead of Y" and "does X rather
    than Y" be caught. The research run for it does not support treating
    either as an AI tell on its own: no source in the contrastive-negation
    literature names them, and both are ordinary English connectives. This
    repository writes "rather than" 504 times and "instead of" 299 times
    in its own markdown, almost all correctly, including in the rule files
    that define house style.

    So the category ships the way ``negative_definition`` does: off by
    default, low confidence, surfaced for a human and never scored toward
    the merge gate. It is scoped to the verb-phrase scaffold, where the
    connective joins two actions to define one by the other, rather than
    to the bare connective.

    Sourced from data/languages/en.yaml section tier5.contrastive_scaffold.
    """

    CATEGORY = "contrastive_scaffold"

    @pytest.mark.unit
    def test_category_is_opt_in(self) -> None:
        """Scenario: The category stays out of a default sweep."""
        entry = _tier5_category_including_optional(self.CATEGORY)
        assert entry["default_enabled"] is False

    @pytest.mark.unit
    def test_category_is_low_confidence(self) -> None:
        """Scenario: Hits are surfaced for judgment, never scored."""
        entry = _tier5_category_including_optional(self.CATEGORY)
        assert entry["confidence"] == "low"

    @pytest.mark.unit
    def test_default_sweep_excludes_the_category(self) -> None:
        """Scenario: A routine run does not load it."""
        patterns = load_language_patterns("en")
        default_categories = {
            entry["category"] for entry in get_tier5_patterns(patterns)
        }
        assert self.CATEGORY not in default_categories

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The gate reports the failure rather than swallowing it.",
            "It raises instead of falling back to a guess.",
            "The probe records the version rather than inferring it.",
        ],
    )
    def test_detects_verb_phrase_scaffold(self, text: str) -> None:
        """Scenario: Two actions joined to define one by the other."""
        assert _category_hits_including_optional(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "Use rg rather than grep for file search.",
            "Pass argv instead of a joined string.",
            "Prefer a frozen dataclass rather than a dict.",
        ],
    )
    def test_noun_comparison_is_not_flagged(self, text: str) -> None:
        """Guard: a recommendation between two nouns is ordinary prose.

        Rewriting one loses the alternative the reader needed.
        """
        assert _category_hits_including_optional(self.CATEGORY, text) == 0


class TestTier5OverExplanation:
    """Feature: narration wrapped around a fix, in place of the fix.

    A changelog entry, a commit body or a PR description that explains
    its own reasoning at length costs the reader more than the change
    it describes. The tells are connectives that promise a consequence
    and then restate the sentence before them: "in order to", "this
    ensures that", "the reason for this is".

    Low confidence and opt-in on purpose. "In order to" is correct in a
    sentence that genuinely states a purpose, and the boundary between
    useful rationale and narration is a judgment a person makes. This
    category surfaces candidates; it never rewrites and never gates.

    Sourced from data/languages/en.yaml section tier5.over_explanation.
    """

    CATEGORY = "over_explanation"

    @pytest.mark.unit
    def test_category_is_opt_in(self) -> None:
        """Scenario: a routine sweep does not carry it."""
        entry = _tier5_category_including_optional(self.CATEGORY)
        assert entry["default_enabled"] is False

    @pytest.mark.unit
    def test_category_is_low_confidence(self) -> None:
        """Scenario: hits are surfaced for judgment, never auto-rewritten."""
        entry = _tier5_category_including_optional(self.CATEGORY)
        assert entry["confidence"] == "low"

    @pytest.mark.unit
    def test_default_sweep_excludes_the_category(self) -> None:
        """Guard: the merge bar does not move."""
        patterns = load_language_patterns("en")
        default_categories = {
            entry["category"] for entry in get_tier5_patterns(patterns)
        }
        assert self.CATEGORY not in default_categories

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "In order to fix the race, the lock now wraps the write.",
            "This ensures that the cache stays consistent across restarts.",
            "This means that the exporter now emits one row per session.",
            "The reason for this is that the probe ran before the daemon.",
            "The hook was rewritten, which allows us to drop the retry loop.",
            "It is important to note that the flag defaults to off.",
        ],
    )
    def test_detects_narration(self, text: str) -> None:
        """Scenario: the connective promises a consequence and restates."""
        assert _category_hits_including_optional(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The lock now wraps the write, closing the race.",
            "Run the migration in order.",
            "The cache stays consistent across restarts.",
            "Order matters here: the probe must run after the daemon.",
        ],
    )
    def test_a_stated_fix_passes(self, text: str) -> None:
        """Guard: stating what changed is the target shape, not the tell."""
        assert _category_hits_including_optional(self.CATEGORY, text) == 0


class TestInvisibleUnicode:
    """Characters that occupy a document without appearing in it.

    Three distinct hazards share one shape. A bidi override reorders
    what a reader sees without changing what a compiler reads, which is
    the Trojan Source attack. A tag character is a deprecated codepoint
    with no rendering, which makes it a carrier for instructions aimed
    at a model rather than a person. A zero-width space silently breaks
    an exact-match assertion, a YAML key, or a grep pattern.

    None of them announce themselves in a diff, a terminal, or a code
    review, which is why a detector is the only thing that finds them.

    Scoped to codepoints with no legitimate use in this content. The
    emoji joiners are deliberately absent: U+200D and U+FE0F build
    ordinary emoji sequences, U+200C is required in Persian and several
    Indic scripts, and a category that fires on a warning sign in a
    README is one nobody keeps running.

    Every fixture below is an escape rather than a literal character,
    and has to stay one. bandit's B613 fails any Python source file
    carrying a bidirectional control, which is correct: a test file
    full of literal overrides is the hazard it describes. The escape
    produces the same codepoint at runtime and leaves the file ASCII.

    Sourced from data/languages/en.yaml section tier5.invisible_unicode.
    """

    CATEGORY = "invisible_unicode"

    @pytest.mark.unit
    def test_category_is_high_confidence(self) -> None:
        """Scenario: a hit is a defect, not a judgment call."""
        entry = _tier5_category(self.CATEGORY)
        assert entry["confidence"] == "high"

    @pytest.mark.unit
    def test_default_sweep_carries_the_category(self) -> None:
        """Guard: an opt-in security check is one nobody opts into."""
        patterns = load_language_patterns("en")
        assert self.CATEGORY in {
            entry["category"] for entry in get_tier5_patterns(patterns)
        }

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("codepoint", "why"),
        [
            ("\u200b", "zero width space breaks an exact-match assertion"),
            ("\u00ad", "soft hyphen splits a word only when it wraps"),
            ("\u200e", "left-to-right mark"),
            ("\u200f", "right-to-left mark"),
            ("\u202e", "right-to-left override is Trojan Source"),
            ("\u202d", "left-to-right override"),
            ("\u2066", "left-to-right isolate"),
            ("\u2069", "pop directional isolate"),
            ("\u2060", "word joiner"),
            ("\u2062", "invisible times"),
            ("\ufff9", "interlinear annotation anchor"),
            ("\U000e0041", "tag character, a model-directed carrier"),
            ("\U000e007f", "cancel tag"),
            ("\ufdd0", "noncharacter, never valid in interchange"),
            ("\ufffe", "noncharacter"),
        ],
    )
    def test_detects_the_codepoint(self, codepoint: str, why: str) -> None:
        """Scenario: the character sits in prose and renders as nothing."""
        assert _category_hits(self.CATEGORY, f"The gate{codepoint} holds.") >= 1, why

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("text", "why"),
        [
            ("A warning sign: ⚠\ufe0f see below.", "VS16 renders an emoji"),
            ("Family: \U0001f468\u200d\U0001f469\u200d\U0001f467", "ZWJ sequence"),
            ("Persian needs \u200c between letters.", "ZWNJ is a real letter join"),
            ("Plain ASCII prose with no tricks.", "the ordinary case"),
            ("An em dash lives here: — and that is a different rule.", "em dash"),
        ],
    )
    def test_legitimate_text_is_not_flagged(self, text: str, why: str) -> None:
        """Guard: a check that fires on a README emoji gets turned off."""
        assert _category_hits(self.CATEGORY, text) == 0, why

    @pytest.mark.unit
    def test_a_leading_byte_order_mark_is_not_a_finding(self) -> None:
        """Guard: U+FEFF opens a file legitimately; mid-file it does not."""
        assert _category_hits(self.CATEGORY, "\ufeffThe file starts here.") == 0
        assert _category_hits(self.CATEGORY, "Mid\ufefffile is a defect.") >= 1


class TestTemporalResidue:
    """Session state leaking into an artifact that documents state.

    The model narrates the change it just made in a place whose reader
    needs to know what the thing is now. Anthropic issue #65961 names
    the mechanism: comments "making references to the chat with Claude
    itself, leaking its chain of thoughts".

    This is the third kind of negation in the catalog and the other two
    do not reach it. ``negative_definition`` negates capability,
    ``negative_parallelism`` negates by contrast, and this negates a
    prior state.

    The negative cases carry the whole design. Temporal narration in
    rationale documentation is correct and this repository's rules
    require it, so a pattern set that flagged an incident-citing
    comment would be unusable even as an opt-in.

    Sourced from data/languages/en.yaml section tier5.temporal_residue.
    """

    CATEGORY = "temporal_residue"

    @pytest.mark.unit
    def test_category_is_opt_in(self) -> None:
        """Scenario: The category stays out of a default sweep."""
        entry = _tier5_category_including_optional(self.CATEGORY)
        assert entry["default_enabled"] is False

    @pytest.mark.unit
    def test_category_is_low_confidence(self) -> None:
        """Scenario: Hits are surfaced for judgment, never auto-rewritten."""
        entry = _tier5_category_including_optional(self.CATEGORY)
        assert entry["confidence"] == "low"

    @pytest.mark.unit
    def test_default_sweep_excludes_the_category(self) -> None:
        """Scenario: A routine run does not load it."""
        patterns = load_language_patterns("en")
        default_categories = {
            entry["category"] for entry in get_tier5_patterns(patterns)
        }
        assert self.CATEGORY not in default_categories

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "This used to be an int field.",
            "The payload no longer accepts a bare string.",
            "The result is no longer a tuple.",
            "The flag was formerly a comma-separated list.",
            "This handler replaces the old dispatch path.",
            "Reads the manifest instead of the previous inline config.",
            "The old timeout value was doubled here.",
            "This was called handle_v1 before the rename.",
        ],
    )
    def test_detects_temporal_residue(self, text: str) -> None:
        """Scenario: A change event narrated where state belongs."""
        assert _category_hits_including_optional(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            # Rationale citing the incident a guard exists for. Required
            # by bounded-autonomy.md and prefer-invariants-over-
            # fallbacks.md, and measured in this repository at
            # plugins/minister/src/minister/dora_metrics.py:169.
            "Issue #527: None input maps to N/A, which stopped the"
            " silent misclassification.",
            "The request was dropped in silence because argparse"
            " consumed it positionally.",
            # Current-state description that happens to use a temporal
            # word without narrating an edit.
            "A frontmatter that no longer parses fails here.",
            "The lock is released once the writer has finished.",
            # Prohibitions and invariants, the shape negative_definition
            # is gated off to protect.
            "The write must not follow a symlink.",
            "The hook never gates anything when the key is misplaced.",
        ],
    )
    def test_rationale_and_current_state_pass(self, text: str) -> None:
        """Guard: rationale is not residue.

        Residue is temporal narration in interface documentation. The
        same words in rationale documentation record why a guard
        exists, which this repository's rules require. A pattern that
        caught these would make the category unusable.
        """
        assert _category_hits_including_optional(self.CATEGORY, text) == 0


class TestSycophanticSectionIsReachable:
    """A YAML section with no getter is dead data.

    ``sycophantic`` shipped with six patterns at score 3 and no getter, so
    nothing in the pipeline could reach it, while
    ``skills/slop-detector/modules/language-handling.md`` advertised
    English as "Full (Tier 1-4, phrases, fiction, sycophantic)". The code
    was honest and the documentation was not: "I'd be happy to" passed
    every gate this repository runs.
    """

    def test_the_getter_returns_every_shipped_pattern(self) -> None:
        """Each phrase in the YAML reaches a caller."""
        patterns = load_language_patterns("en")
        found = get_sycophantic_patterns(patterns)
        phrases = {entry["pattern"] for entry in found}
        assert "I'd be happy to" in phrases
        assert len(found) == len(patterns["sycophantic"]["patterns"])
        assert all(entry["category"] == "sycophantic" for entry in found)
        assert all(entry["score"] == 3 for entry in found)

    def test_every_yaml_section_with_patterns_has_a_reader(self) -> None:
        """The general guard: a scored section nothing reads is dead data.

        Listing the readers explicitly is what makes adding a section
        without wiring it fail here rather than ship silently.
        """
        patterns = load_language_patterns("en")
        scored_sections = {
            name
            for name, body in patterns.items()
            if isinstance(body, dict) and "score" in body and "patterns" in body
        }
        readable = {"sycophantic"}
        unreachable = scored_sections - readable
        assert not unreachable, (
            f"these YAML sections carry a score and patterns but no getter "
            f"reaches them, so they are dead data: {sorted(unreachable)}"
        )


class TestTier5NegatedAlternative:
    """A negation followed by "instead of" or "rather than" in one clause.

    The bare connectives stay in the opt-in, low-confidence
    ``contrastive_scaffold`` because this repository uses them correctly
    hundreds of times. The negated form ("never guesses instead of
    measuring") is the antithesis shape asked for on 2026-09-18: the
    sentence defines the thing by what it refuses to do.
    """

    CATEGORY = "negated_alternative"

    @pytest.mark.unit
    def test_never_verb_instead_of(self) -> None:
        assert (
            _category_hits(
                self.CATEGORY, "The gate never guesses instead of measuring."
            )
            >= 1
        )

    @pytest.mark.unit
    def test_does_not_rather_than(self) -> None:
        assert (
            _category_hits(
                self.CATEGORY, "It does not retry rather than report the failure."
            )
            >= 1
        )

    @pytest.mark.unit
    def test_contracted_negation(self) -> None:
        assert (
            _category_hits(
                self.CATEGORY, "It doesn't fail silently instead of raising."
            )
            >= 1
        )

    @pytest.mark.unit
    def test_a_plain_recommendation_is_not_matched(self) -> None:
        """ "Use rg rather than grep" recommends; nothing is negated."""
        assert (
            _category_hits(self.CATEGORY, "Use rg rather than grep for file search.")
            == 0
        )

    @pytest.mark.unit
    def test_a_negative_definition_without_an_alternative_is_not_matched(self) -> None:
        assert (
            _category_hits(self.CATEGORY, "The parser does not support nested blocks.")
            == 0
        )

    @pytest.mark.unit
    def test_the_negation_must_be_in_the_same_clause(self) -> None:
        """A sentence boundary between the negation and the connective breaks the scaffold."""
        text = "It does not retry. Use the cache instead of the network."
        assert _category_hits(self.CATEGORY, text) == 0

    @pytest.mark.unit
    def test_it_is_scored_by_the_gate(self) -> None:
        assert _tier5_category(self.CATEGORY)["confidence"] == "high"
        assert _tier5_category(self.CATEGORY)["score"] >= 1


class TestTier5NegativeParallelismLongTail:
    """ "X, not Y" where Y is a possessive or a short phrase (2026-09-18).

    The bare-trailing regex ended one word after "not", so "reads
    records, not the model's judgment." was unmatched while "a control,
    not a finding." was. The tail may now run a few words, but never
    into a reason clause: "not because X" states a cause and stays.
    """

    @pytest.mark.unit
    def test_possessive_tail_is_matched(self) -> None:
        text = "The verifier reads records, not the model's judgment."
        assert _category_hits("negative_parallelism", text) >= 1

    @pytest.mark.unit
    def test_short_phrase_tail_is_matched(self) -> None:
        text = "It ships a record, not a summary of the run."
        assert _category_hits("negative_parallelism", text) >= 1

    @pytest.mark.unit
    def test_a_reason_clause_after_not_is_left_alone(self) -> None:
        text = "The probe stopped early, not because it failed."
        assert _category_hits("negative_parallelism", text) == 0


class TestTier5SemicolonSpliceScored:
    """The unambiguous splice scores; the comma-bearing list does not.

    Until 2026-09-18 every prose semicolon was surfaced at low
    confidence and none counted toward the gate. The two clauses of a
    splice carry no commas of their own, which is what separates them
    from the one case the house rule keeps: a list whose items carry
    internal commas.
    """

    CATEGORY = "semicolon_splice"

    @pytest.mark.unit
    def test_a_splice_of_two_clauses_scores(self) -> None:
        text = "The cache warms on the first read; later reads come from memory."
        assert _category_hits(self.CATEGORY, text) >= 1
        assert _tier5_category(self.CATEGORY)["confidence"] == "high"

    @pytest.mark.unit
    def test_a_splice_across_a_wrapped_line_scores(self) -> None:
        text = (
            "The cache warms on the first read; later reads\ncome from memory instead."
        )
        assert _category_hits(self.CATEGORY, text) >= 1

    @pytest.mark.unit
    def test_a_list_with_internal_commas_does_not_score(self) -> None:
        text = (
            "Use red, which is hot; blue, which is cold; and green, which is neither."
        )
        assert _category_hits(self.CATEGORY, text) == 0

    @pytest.mark.unit
    def test_a_capitalized_continuation_does_not_score(self) -> None:
        """ "; See also" and "; Figure 2" are references, not spliced clauses."""
        assert (
            _category_hits(
                self.CATEGORY, "Results improved; See Table 2 for the breakdown."
            )
            == 0
        )


class TestTier5SoConnective:
    """Feature: surface the ", so" consequence tail.

    "The index was stale, so the lookup missed" states a fact and then
    appends its consequence with a comma and "so". One of these is
    ordinary English. Measured over this repository's commit bodies the
    rate rose from 0 per 1000 words in January 2026 to 8.9 in September,
    against 0.18 in the curated book. The per-document overuse measure
    is ``scribe.connectives.check_so_density``. This category marks each
    instance for a reader to judge, at medium confidence, and never
    scores.

    Sourced from data/languages/en.yaml section tier5.so_connective.
    """

    CATEGORY = "so_connective"

    @pytest.mark.unit
    def test_category_runs_in_the_default_sweep(self) -> None:
        patterns = load_language_patterns("en")
        default_categories = {
            entry["category"] for entry in get_tier5_patterns(patterns)
        }
        assert self.CATEGORY in default_categories

    @pytest.mark.unit
    def test_category_is_surfaced_and_never_scored(self) -> None:
        """A single ", so" is correct English. No hit moves the gate."""
        assert _tier5_category(self.CATEGORY)["confidence"] == "medium"

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The index was stale, so the lookup missed.",
            "The probe runs first, so a failure surfaces before the write.",
            "Nothing modeled a sequence of stops, so nothing caught it.",
            "The flag is off by default, so CI never sees it.",
            "We moved the check, so that the hook fails closed.",
            "The parser was rewritten, So the old tests fail.",
        ],
    )
    def test_detects_consequence_tail(self, text: str) -> None:
        assert _category_hits(self.CATEGORY, text) == 1

    @pytest.mark.unit
    def test_detects_a_tail_wrapped_across_lines(self) -> None:
        text = "The cache warmed on first read,\nso later reads came from memory."
        assert _category_hits(self.CATEGORY, text) == 1

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "text",
        [
            "The so-called fast path skips validation.",
            "The results, so far, match the baseline.",
            "It helps, so much as it helps anything.",
            "Keep the lock, so long as the writer holds it.",
            "The cache is, so to speak, a second index.",
            "Move the check so that the hook fails closed.",
            "Say so when you justify it.",
            "If the build breaks, say so.",
        ],
    )
    def test_ignores_other_uses_of_so(self, text: str) -> None:
        assert _category_hits(self.CATEGORY, text) == 0


class TestP0PatternsAreScored:
    """The rule calls identity leaks and AI citation artifacts P0, yet no
    pattern carried them, so a doc holding one scored 0 (SCR-3).
    """

    @pytest.mark.parametrize(
        "text",
        [
            "As a large language model, I cannot help with that.",
            "As of my training cutoff, the API was stable.",
            "I cannot provide legal advice here.",
        ],
    )
    def test_identity_leak_phrase_is_scored(self, text: str) -> None:
        assert _category_hits("identity_leak", text) == 1

    @pytest.mark.parametrize(
        "text",
        [
            "The study found this. :contentReference[oaicite:0]{index=0}",
            "See the result turn0search3 for details.",
            "Cited here oai_citation:1 in the draft.",
        ],
    )
    def test_ai_artifact_is_scored(self, text: str) -> None:
        assert _category_hits("ai_artifact", text) >= 1

    def test_ordinary_prose_is_not_an_identity_leak(self) -> None:
        assert _category_hits("identity_leak", "As a team we cannot provide SLAs.") == 0


class TestTier3LowPatternFixes:
    """SCR-4 and SCR-6."""

    @pytest.mark.parametrize("unit", ["It is a ", "Where a "])
    def test_unpunctuated_run_scans_in_linear_time(self, unit: str) -> None:
        """`[\\w\\s]+?` scanned to the next comma from every start: 3.5 s on
        96 KB with no punctuation (SCR-4).
        """
        text = unit * 12000
        start = time.perf_counter()
        _category_hits("negative_parallelism", text)
        _category_hits("contrastive_parallelism", text)
        # Fixed: ~0.04 s. Unbounded: ~3.4 s on the same machine.
        assert time.perf_counter() - start < 1.5

    @pytest.mark.parametrize("text", ["Add 1 + 1 to get two.", "Let a + b equal c."])
    def test_plus_sign_in_arithmetic_is_not_a_conjunction(self, text: str) -> None:
        """The rule allows `+` in math; `\\w\\s\\+\\s\\w` scored it (SCR-6)."""
        assert _category_hits("plus_sign_conjunction", text) == 0

    def test_plus_sign_joining_words_is_still_scored(self) -> None:
        assert (
            _category_hits("plus_sign_conjunction", "Tests + docs ship together.") == 1
        )


def test_one_contrastive_sentence_is_scored_once() -> None:
    """The copula-led and bare-trailing patterns both matched "It's a tool,
    not a toy." and each added the category score (SCR-8).
    """
    result = slop_score.score_text("It's a tool, not a toy. " + "word " * 200)
    hits = [f for f in result.findings if f.category == "negative_parallelism"]
    assert len(hits) == 1


def test_words_the_rule_calls_tier_1_are_scored_as_tier_1() -> None:
    """slop-scan-for-docs.md names these tier 1; actionable and seamless
    sat in tier 2 and myriad/empower were absent (SCR-3).
    """
    patterns = load_language_patterns("en")
    tier1 = set(get_tier1_words(patterns))
    assert {"myriad", "empower", "actionable", "seamless"} <= tier1
    assert not {"actionable", "seamless"} & set(get_tier2_words(patterns))


class TestAntiSlopSkillGaps:
    """Feature: phrases the unslop and stop-slop skills flag that the catalog
    missed (tome session c63a2875, 2026-11-29).
    """

    @pytest.mark.parametrize("word", ["supercharge", "democratize", "vibrant"])
    def test_an_inflated_word_is_tier_1(self, word: str) -> None:
        """GIVEN a word unslop's rule 7 or the house banned list names
        WHEN prose uses it
        THEN the gate scores it as tier 1
        """
        assert _findings(f"Our {word} plan. " + "word " * 120, "tier1") == [word]

    @pytest.mark.parametrize(
        "word", ["world-class", "game-changer", "future-proof", "enterprise-grade"]
    )
    def test_a_marketing_buzzword_is_tier_2(self, word: str) -> None:
        """GIVEN a buzzword of the cutting-edge and state-of-the-art kind
        WHEN prose uses it
        THEN the gate scores it beside them, as tier 2
        """
        assert _findings(f"Our {word} plan. " + "word " * 120, "tier2") == [word]

    def test_a_chatbot_sign_off_is_sycophantic(self) -> None:
        """GIVEN a document that ends the way a chat reply does
        WHEN it is scored
        THEN the sign-off is a sycophantic hit (unslop rule 20)
        """
        assert _findings("Done. I hope this helps!", "sycophantic") == [
            "hope this helps"
        ]

    def test_heres_the_thing_with_a_colon_is_throat_clearing(self) -> None:
        """GIVEN the colon form unslop lists, beside the comma form already caught
        WHEN it opens a sentence
        THEN it is a throat-clearing hit
        """
        assert _category_hits("throat_clearing", "Here's the thing: it fails.") == 1

    @pytest.mark.parametrize(
        "text",
        [
            "Experts believe the cache helps.",
            "Industry reports suggest adoption is rising.",
            "Some critics argue the API is too wide.",
        ],
    )
    def test_an_unnamed_authority_is_a_vague_attribution(self, text: str) -> None:
        """GIVEN a claim credited to nobody in particular (unslop rule 5)
        WHEN it is scored
        THEN it is a vague-attribution hit, to name the source or cut it
        """
        assert _category_hits("vague_attribution", text) == 1

    def test_a_named_source_is_not_a_vague_attribution(self) -> None:
        """GIVEN the authority is named
        WHEN it is scored
        THEN nothing fires
        """
        assert _category_hits("vague_attribution", "Knuth argues the opposite.") == 0


class TestAntiSlopGapRefinements:
    """Feature: the red team's probe of the new patterns (2026-11-29)."""

    def test_observers_as_the_observer_pattern_are_not_an_attribution(self) -> None:
        """GIVEN "observers", a design-pattern term of art in this repo
        WHEN a sentence says what observers do
        THEN no vague-attribution hit fires
        """
        text = "Observers say nothing until the subject notifies them."
        assert _category_hits("vague_attribution", text) == 0

    def test_hope_this_helps_without_i_is_sycophantic(self) -> None:
        """GIVEN the bare sign-off
        WHEN it ends a document
        THEN it is a sycophantic hit, like the "I hope" form
        """
        assert _findings("Done. Hope this helps!", "sycophantic") == ["hope this helps"]

    def test_world_class_without_a_hyphen_is_tier_2(self) -> None:
        """GIVEN the open spelling
        WHEN prose uses it
        THEN it scores like the hyphenated form
        """
        assert _findings("A world class team. " + "word " * 120, "tier2") == [
            "world class"
        ]
