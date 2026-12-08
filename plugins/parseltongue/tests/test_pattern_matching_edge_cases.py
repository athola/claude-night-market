"""Edge-case tests for the pattern-matching mixins.

Covers the empty-input, syntax-error and secondary-detection branches of
``_improvements.py`` and ``_gof.py`` that the main suites skip.
"""

from __future__ import annotations

import pytest

INVALID_SYNTAX = "def broken(:\n    pass"
SYNTAX_ERROR = {"error": "Invalid Python syntax"}


class TestImprovementsEmptyInput:
    """Empty source returns an empty, well-formed result."""

    @pytest.mark.unit
    def test_match_dsl_patterns_returns_zeroed_structures_for_empty_code(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN empty code WHEN matching DSL THEN nothing is reported."""
        result = pattern_matching_skill.match_dsl_patterns("")

        assert result == {
            "dsl_patterns": {},
            "structures": {
                "nested_blocks": 0,
                "route_definitions": 0,
                "validation_rules": 0,
            },
        }

    @pytest.mark.unit
    def test_suggest_improvements_returns_no_suggestions_for_empty_code(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN empty code WHEN suggesting improvements THEN list is empty."""
        assert pattern_matching_skill.suggest_improvements("") == {"suggestions": []}

    @pytest.mark.unit
    def test_validate_pattern_consistency_reports_clean_for_empty_code(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN empty code WHEN validating THEN no mixed patterns flagged."""
        result = pattern_matching_skill.validate_pattern_consistency("")

        assert result["consistency_analysis"] == {
            "mixed_patterns": False,
            "issues": [],
            "recommendations": [],
        }

    @pytest.mark.unit
    def test_recognize_patterns_returns_zero_confidence_for_empty_code(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN empty code WHEN recognizing THEN confidence is zero."""
        assert pattern_matching_skill.recognize_patterns("") == {
            "recognized_patterns": [],
            "confidence": 0.0,
        }

    @pytest.mark.unit
    def test_generate_pattern_documentation_is_empty_for_empty_code(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN empty code WHEN documenting THEN documentation is empty."""
        assert pattern_matching_skill.generate_pattern_documentation("") == {
            "documentation": {}
        }

    @pytest.mark.unit
    def test_compare_pattern_alternatives_is_empty_for_empty_code(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN empty code WHEN comparing THEN every comparison field is empty."""
        result = pattern_matching_skill.compare_pattern_alternatives("", "factory")

        assert result == {
            "comparison": {
                "alternatives": [],
                "comparison_matrix": [],
                "recommendations": {},
            }
        }

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "code,pattern_name",
        [("", "singleton"), ("class A: ...", "")],
        ids=["empty-code", "empty-pattern-name"],
    )
    def test_detect_pattern_variations_is_empty_without_code_or_name(
        self, pattern_matching_skill, code, pattern_name
    ) -> None:
        """GIVEN missing code or pattern name THEN nothing is detected."""
        result = pattern_matching_skill.detect_pattern_variations(code, pattern_name)

        assert result == {"pattern_variations": {}, "trade_offs": {}}


class TestImprovementsSyntaxErrors:
    """Unparseable source surfaces the syntax error instead of raising."""

    @pytest.mark.unit
    def test_validate_pattern_consistency_reports_syntax_error(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN invalid syntax WHEN validating THEN error key is present."""
        result = pattern_matching_skill.validate_pattern_consistency(INVALID_SYNTAX)

        assert result["error"] == SYNTAX_ERROR["error"]
        assert result["consistency_analysis"]["mixed_patterns"] is False

    @pytest.mark.unit
    def test_detect_pattern_variations_ignores_unparseable_singleton(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN invalid syntax WHEN detecting singleton variants THEN none found."""
        result = pattern_matching_skill.detect_pattern_variations(
            INVALID_SYNTAX, "singleton"
        )

        assert result["pattern_variations"] == {}

    @pytest.mark.unit
    def test_recognize_patterns_reports_syntax_error(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN invalid syntax WHEN recognizing THEN error key is present."""
        result = pattern_matching_skill.recognize_patterns(INVALID_SYNTAX)

        assert result["error"] == SYNTAX_ERROR["error"]
        assert result["recognized_patterns"] == []

    @pytest.mark.unit
    def test_generate_pattern_documentation_reports_syntax_error(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN invalid syntax WHEN documenting THEN error key is present."""
        result = pattern_matching_skill.generate_pattern_documentation(INVALID_SYNTAX)

        assert result["error"] == SYNTAX_ERROR["error"]
        assert result["documentation"] == {}

    @pytest.mark.unit
    def test_compare_pattern_alternatives_reports_syntax_error(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN invalid syntax WHEN comparing THEN error is nested in comparison."""
        result = pattern_matching_skill.compare_pattern_alternatives(
            INVALID_SYNTAX, "factory"
        )

        assert result["comparison"]["error"] == SYNTAX_ERROR["error"]
        assert result["comparison"]["alternatives"] == []


class TestImprovementsDetection:
    """Positive and negative detection branches."""

    @pytest.mark.unit
    def test_suggest_improvements_skips_unbounded_growth_when_loop_breaks(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN append plus break WHEN suggesting THEN no growth warning."""
        code = "for x in xs:\n    out.append(x)\n    break\n"

        issues = [
            s["issue"]
            for s in pattern_matching_skill.suggest_improvements(code)["suggestions"]
        ]

        assert "Unbounded list growth" not in issues

    @pytest.mark.unit
    def test_suggest_improvements_flags_append_without_break(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN append without break WHEN suggesting THEN growth is flagged."""
        code = "out = []\nfor x in xs:\n    out.append(x)\n"

        issues = [
            s["issue"]
            for s in pattern_matching_skill.suggest_improvements(code)["suggestions"]
        ]

        assert issues == ["Unbounded list growth"]

    @pytest.mark.unit
    def test_suggest_improvements_flags_nested_loops(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN nested for loops WHEN suggesting THEN quadratic cost is flagged."""
        code = "for a in xs:\n    for b in xs:\n        pass\n"

        issues = [
            s["issue"]
            for s in pattern_matching_skill.suggest_improvements(code)["suggestions"]
        ]

        assert issues == ["Nested loops detected (O(n\u00b2))"]

    @pytest.mark.unit
    def test_match_dsl_patterns_counts_routes_and_validation_rules(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN routes and rules WHEN matching THEN each is counted."""
        code = '"/users" -> list\n"/items" -> show\nname: required\nage: optional\n'

        result = pattern_matching_skill.match_dsl_patterns(code)

        assert result["structures"]["route_definitions"] == 2
        assert result["structures"]["validation_rules"] == 2
        assert result["dsl_patterns"] == {
            "routing_dsl": True,
            "validation_dsl": True,
        }

    @pytest.mark.unit
    def test_match_dsl_patterns_counts_nested_blocks_in_config(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN a config block WHEN matching THEN nested blocks are counted."""
        code = "server { host: a\n inner { port: 1 } }"

        result = pattern_matching_skill.match_dsl_patterns(code)

        assert result["dsl_patterns"]["configuration_dsl"] is True
        assert result["structures"]["nested_blocks"] == 2

    @pytest.mark.unit
    def test_validate_pattern_consistency_flags_data_plus_persistence(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN a class mixing data and persistence THEN SRP violation reported."""
        code = (
            "class Store:\n"
            "    def add_item(self): ...\n"
            "    def save_to_database(self): ...\n"
        )

        analysis = pattern_matching_skill.validate_pattern_consistency(code)[
            "consistency_analysis"
        ]

        assert analysis["mixed_patterns"] is True
        assert analysis["issues"] == ["single_responsibility_violation"]

    @pytest.mark.unit
    def test_validate_pattern_consistency_accepts_data_only_class(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN data methods only WHEN validating THEN class is not flagged."""
        code = "class Store:\n    def add_item(self): ...\n    def get(self): ...\n"

        analysis = pattern_matching_skill.validate_pattern_consistency(code)[
            "consistency_analysis"
        ]

        assert analysis["mixed_patterns"] is False

    @pytest.mark.unit
    def test_detect_pattern_variations_reports_thread_safe_singleton(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN _instance, _lock and __new__ THEN thread-safe variant reported."""
        code = (
            "class Cfg:\n"
            "    _instance = None\n"
            "    _lock = None\n"
            "    def __new__(cls): ...\n"
        )

        variations = pattern_matching_skill.detect_pattern_variations(
            code, "singleton"
        )["pattern_variations"]

        assert set(variations) == {"thread_safe_singleton"}
        assert variations["thread_safe_singleton"]["class"] == "Cfg"

    @pytest.mark.unit
    def test_detect_pattern_variations_reports_classic_singleton_without_lock(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN _instance and __new__ without a lock THEN classic is reported."""
        code = "class Cfg:\n    _instance = None\n    def __new__(cls): ...\n"

        variations = pattern_matching_skill.detect_pattern_variations(
            code, "singleton"
        )["pattern_variations"]

        assert set(variations) == {"classic_singleton"}

    @pytest.mark.unit
    def test_detect_pattern_variations_reports_metaclass_singleton(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN __call__ and _instances THEN metaclass singleton is reported."""
        code = "class Meta(type):\n    _instances = {}\n    def __call__(cls): ...\n"

        variations = pattern_matching_skill.detect_pattern_variations(
            code, "singleton"
        )["pattern_variations"]

        assert set(variations) == {"metaclass_singleton"}

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "body",
        [
            "    _instance = None\n",
            "    def __new__(cls): ...\n",
            "    def __call__(cls): ...\n",
            "    _instances = {}\n",
        ],
        ids=["only-_instance", "only-__new__", "only-__call__", "only-_instances"],
    )
    def test_detect_pattern_variations_needs_both_singleton_markers(
        self, pattern_matching_skill, body
    ) -> None:
        """GIVEN only half of a singleton idiom THEN no variation is reported."""
        code = f"class Cfg:\n{body}"

        result = pattern_matching_skill.detect_pattern_variations(code, "singleton")

        assert result["pattern_variations"] == {}

    @pytest.mark.unit
    def test_detect_pattern_variations_skips_non_singleton_pattern(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN a different pattern name THEN no variation is searched."""
        code = "class Cfg:\n    _instance = None\n    def __new__(cls): ...\n"

        result = pattern_matching_skill.detect_pattern_variations(code, "factory")

        assert result == {"pattern_variations": {}, "trade_offs": {}}

    @pytest.mark.unit
    def test_recognize_patterns_lists_classes_and_functions(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN a class and a function THEN both appear with the class confidence."""
        result = pattern_matching_skill.recognize_patterns(
            "class A:\n    pass\ndef f():\n    pass\n"
        )

        assert result["recognized_patterns"] == ["class:A", "function:f"]
        assert result["confidence"] == pytest.approx(0.6)

    @pytest.mark.unit
    def test_generate_pattern_documentation_documents_repository_and_service(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN Repository and Service classes THEN both patterns documented."""
        code = "class UserRepository:\n    pass\nclass UserService:\n    pass\n"

        docs = pattern_matching_skill.generate_pattern_documentation(code)[
            "documentation"
        ]

        assert set(docs) == {"repository_pattern", "service_pattern"}
        assert "UserRepository" in docs["repository_pattern"]["usage"]

    @pytest.mark.unit
    def test_generate_pattern_documentation_detects_repository_by_methods(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN CRUD-style methods without a Repository name THEN still detected."""
        code = (
            "class Store:\n"
            "    def save(self): ...\n"
            "    def find_by_id(self): ...\n"
            "    def delete(self): ...\n"
        )

        docs = pattern_matching_skill.generate_pattern_documentation(code)[
            "documentation"
        ]

        assert set(docs) == {"repository_pattern"}

    @pytest.mark.unit
    def test_compare_pattern_alternatives_lists_factory_function_and_class(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN a create function and a Factory class THEN both are compared."""
        code = "def create_user():\n    pass\nclass WidgetFactory:\n    pass\n"

        comparison = pattern_matching_skill.compare_pattern_alternatives(
            code, "factory"
        )["comparison"]

        assert {(a["name"], a["type"]) for a in comparison["alternatives"]} == {
            ("create_user", "simple_factory"),
            ("WidgetFactory", "abstract_factory"),
        }
        assert set(comparison["recommendations"]["when_to_use"]) == {
            "simple_factory",
            "abstract_factory",
        }

    @pytest.mark.unit
    def test_compare_pattern_alternatives_ignores_other_pattern_types(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN a non-factory pattern type THEN no alternatives are produced."""
        comparison = pattern_matching_skill.compare_pattern_alternatives(
            "def create_user():\n    pass\n", "observer"
        )["comparison"]

        assert comparison["alternatives"] == []
        assert comparison["recommendations"] == {}


class TestGoFEdgeCases:
    """Empty input, syntax errors and secondary async detections."""

    @pytest.mark.unit
    def test_recognize_gof_patterns_is_empty_for_empty_code(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN empty code WHEN recognizing GoF THEN nothing is found."""
        assert pattern_matching_skill.recognize_gof_patterns("") == {"gof_patterns": {}}

    @pytest.mark.unit
    def test_recognize_gof_patterns_reports_syntax_error(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN invalid syntax WHEN recognizing GoF THEN error key is present."""
        result = pattern_matching_skill.recognize_gof_patterns(INVALID_SYNTAX)

        assert result == {"gof_patterns": {}, **SYNTAX_ERROR}

    @pytest.mark.unit
    def test_recognize_async_patterns_is_empty_for_empty_code(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN empty code WHEN recognizing async THEN nothing is found."""
        assert pattern_matching_skill.recognize_async_patterns("") == {
            "async_patterns": {},
            "pattern_instances": [],
        }

    @pytest.mark.unit
    def test_recognize_async_patterns_collects_fetch_with_helper_beside_retry(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN a fetch_with_* helper and a retry word THEN helper is listed."""
        code = (
            "# retry on failure\n"
            "async def fetch_with_backoff(url):\n"
            "    return await get(url)\n"
        )

        result = pattern_matching_skill.recognize_async_patterns(code)

        assert result["async_patterns"]["retry_pattern"] is True
        assert result["pattern_instances"] == ["fetch_with_backoff"]

    @pytest.mark.unit
    def test_recognize_async_patterns_does_not_duplicate_retry_function(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN fetch_with_retry THEN it is listed once, not twice."""
        code = "async def fetch_with_retry(url):\n    return await get(url)\n"

        result = pattern_matching_skill.recognize_async_patterns(code)

        assert result["pattern_instances"] == ["fetch_with_retry"]

    @pytest.mark.unit
    def test_recognize_async_patterns_flags_batch_processing_with_await(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN batch and await in code THEN batch processing is flagged."""
        code = "async def run_batch(items):\n    await work(items)\n"

        result = pattern_matching_skill.recognize_async_patterns(code)

        assert result["async_patterns"] == {"batch_processing": True}

    @pytest.mark.unit
    def test_recognize_async_patterns_ignores_batch_without_await(
        self, pattern_matching_skill
    ) -> None:
        """GIVEN batch without await THEN batch processing is not flagged."""
        result = pattern_matching_skill.recognize_async_patterns("def run_batch(): ...")

        assert result["async_patterns"] == {}
