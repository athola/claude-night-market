"""Branch-gap tests for async analysis: function, event-loop and scenario modules.

Each test drives a public analysis function with real code and asserts on
the reported result. Nothing under test is mocked.
"""

from __future__ import annotations

import pytest

INVALID_SYNTAX = "async def broken(:\n    pass"


class TestFunctionAnalysisSyntaxErrors:
    """Unparseable source yields an error key beside an empty result."""

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_analyze_context_managers_reports_syntax_error(
        self, async_analysis_skill
    ) -> None:
        """GIVEN invalid syntax WHEN analyzing context managers THEN error is set."""
        result = await async_analysis_skill.analyze_context_managers(INVALID_SYNTAX)

        assert result == {
            "context_managers": {},
            "error": "Invalid Python syntax",
        }

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_analyze_concurrency_patterns_reports_syntax_error(
        self, async_analysis_skill
    ) -> None:
        """GIVEN invalid syntax WHEN analyzing concurrency THEN error is set."""
        result = await async_analysis_skill.analyze_concurrency_patterns(INVALID_SYNTAX)

        assert result == {
            "concurrency_patterns": {},
            "error": "Invalid Python syntax",
        }


class TestConcurrencyPatternExtraction:
    """Names passed to gather() and task-spawning helpers are reported."""

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_gather_with_direct_call_arguments_lists_each_callee(
        self, async_analysis_skill
    ) -> None:
        """GIVEN gather(fetch(), save()) THEN both callee names are reported."""
        code = (
            "import asyncio\n"
            "async def main():\n"
            "    await asyncio.gather(fetch(), client.save())\n"
        )

        result = await async_analysis_skill.analyze_concurrency_patterns(code)

        patterns = result["concurrency_patterns"]
        assert patterns["main"]["concurrent_operations"] == ["fetch", "save"]
        assert patterns["gather_usage"]["functions"] == ["main"]

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_gather_with_inline_starred_comprehension_names_callee(
        self, async_analysis_skill
    ) -> None:
        """GIVEN gather(*[work(i) for i in xs]) THEN callee is the single operation."""
        code = (
            "import asyncio\n"
            "async def main(xs):\n"
            "    await asyncio.gather(*[work(i) for i in xs])\n"
        )

        result = await async_analysis_skill.analyze_concurrency_patterns(code)

        assert result["concurrency_patterns"]["main"]["concurrent_operations"] == "work"

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_gather_with_variable_comprehension_names_callee(
        self, async_analysis_skill
    ) -> None:
        """GIVEN gather(*tasks) where tasks is a list comp THEN callee is resolved."""
        code = (
            "import asyncio\n"
            "async def main(xs):\n"
            "    tasks = [work(i) for i in xs]\n"
            "    await asyncio.gather(*tasks)\n"
        )

        result = await async_analysis_skill.analyze_concurrency_patterns(code)

        assert result["concurrency_patterns"]["main"]["concurrent_operations"] == "work"

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_gather_with_non_name_callee_reports_no_operation(
        self, async_analysis_skill
    ) -> None:
        """GIVEN gather(handlers[0]()) THEN no callee name can be extracted."""
        code = (
            "import asyncio\n"
            "async def main():\n"
            "    await asyncio.gather(handlers[0]())\n"
        )

        result = await async_analysis_skill.analyze_concurrency_patterns(code)

        patterns = result["concurrency_patterns"]
        assert "main" not in patterns
        assert patterns["gather_usage"]["functions"] == ["main"]

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_gather_return_exceptions_is_reported_as_error_handling(
        self, async_analysis_skill
    ) -> None:
        """GIVEN return_exceptions=True THEN gather error handling is recorded."""
        code = (
            "import asyncio\n"
            "async def main():\n"
            "    await asyncio.gather(a(), return_exceptions=True)\n"
        )

        result = await async_analysis_skill.analyze_concurrency_patterns(code)

        gather = result["concurrency_patterns"]["gather_usage"]
        assert gather["error_handling"] == "return_exceptions"

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_create_task_usage_lists_the_spawning_function(
        self, async_analysis_skill
    ) -> None:
        """GIVEN asyncio.create_task in a function THEN usage names the function."""
        code = (
            "import asyncio\n"
            "async def spawn():\n"
            "    asyncio.create_task(job())\n"
            "async def idle():\n"
            "    pass\n"
        )

        result = await async_analysis_skill.analyze_concurrency_patterns(code)

        patterns = result["concurrency_patterns"]
        assert patterns["create_task_usage"] == {"functions": ["spawn"]}
        assert "gather_usage" not in patterns

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_task_group_usage_lists_the_function_using_it(
        self, async_analysis_skill
    ) -> None:
        """GIVEN TaskGroup() in a function THEN usage names the function."""
        code = (
            "import asyncio\n"
            "async def grouped():\n"
            "    async with asyncio.TaskGroup() as tg:\n"
            "        tg.create_task(job())\n"
        )

        result = await async_analysis_skill.analyze_concurrency_patterns(code)

        assert result["concurrency_patterns"]["task_group_usage"] == {
            "functions": ["grouped"]
        }


class TestTestingAndEventLoop:
    """Edge cases for testing-pattern and event-loop analysis."""

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_analyze_testing_patterns_reports_syntax_error(
        self, async_analysis_skill
    ) -> None:
        """GIVEN invalid syntax WHEN analyzing testing patterns THEN error is set."""
        result = await async_analysis_skill.analyze_testing_patterns(INVALID_SYNTAX)

        assert result == {
            "testing_analysis": {},
            "error": "Invalid Python syntax",
        }

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_analyze_event_loop_usage_is_empty_for_empty_code(
        self, async_analysis_skill
    ) -> None:
        """GIVEN empty code WHEN analyzing the event loop THEN analysis is empty."""
        result = await async_analysis_skill.analyze_event_loop_usage("")

        assert result == {"event_loop_analysis": {}}

    @pytest.mark.unit
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "close_call",
        [
            "loop.close()",
            "self.event_loop.close()",
            "asyncio.get_event_loop().close()",
            "asyncio.new_event_loop().close()",
            "asyncio.get_running_loop().close()",
        ],
    )
    async def test_loop_close_forms_count_as_proper_cleanup(
        self, async_analysis_skill, close_call
    ) -> None:
        """GIVEN a loop-like receiver closed THEN proper_loop_close is True."""
        result = await async_analysis_skill.analyze_event_loop_usage(close_call)

        cleanup = result["event_loop_analysis"]["cleanup_patterns"]
        assert cleanup["proper_loop_close"] is True

    @pytest.mark.unit
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "close_call",
        [
            "handle.close()",
            "self.stream.close()",
            "make_file().close()",
            "close()",
            "files[0].close()",
        ],
    )
    async def test_non_loop_close_is_not_counted_as_loop_cleanup(
        self, async_analysis_skill, close_call
    ) -> None:
        """GIVEN a non-loop receiver closed THEN proper_loop_close stays False."""
        result = await async_analysis_skill.analyze_event_loop_usage(close_call)

        cleanup = result["event_loop_analysis"]["cleanup_patterns"]
        assert cleanup["proper_loop_close"] is False

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_analyze_event_loop_usage_counts_calls_and_callbacks(
        self, async_analysis_skill
    ) -> None:
        """GIVEN loop lookups and callbacks THEN each is counted or listed."""
        code = (
            "a = asyncio.get_event_loop()\n"
            "b = asyncio.get_event_loop()\n"
            "c = asyncio.new_event_loop()\n"
            "d = asyncio.get_running_loop()\n"
            "a.call_soon(f)\n"
            "a.call_at(1, f)\n"
        )

        analysis = (await async_analysis_skill.analyze_event_loop_usage(code))[
            "event_loop_analysis"
        ]

        assert analysis["loop_management"] == {
            "get_event_loop_usage": 2,
            "new_event_loop_usage": 1,
            "get_running_loop_usage": 1,
        }
        assert analysis["callback_usage"] == ["call_soon", "call_at"]


class TestValidateBestPractices:
    """Compliance scoring and recommendations."""

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_validate_best_practices_scores_zero_for_empty_code(
        self, async_analysis_skill
    ) -> None:
        """GIVEN empty code WHEN validating THEN score is zero with no practices."""
        result = await async_analysis_skill.validate_best_practices("")

        assert result == {"validation": {"good_practices": {}, "compliance_score": 0.0}}

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_validate_best_practices_reports_syntax_error(
        self, async_analysis_skill
    ) -> None:
        """GIVEN invalid syntax WHEN validating THEN error is nested in validation."""
        result = await async_analysis_skill.validate_best_practices(INVALID_SYNTAX)

        assert result["validation"]["error"] == "Invalid Python syntax"
        assert result["validation"]["compliance_score"] == 0.0

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_validate_best_practices_recommends_all_four_fixes_for_bare_code(
        self, async_analysis_skill
    ) -> None:
        """GIVEN code with no good practice THEN all four recommendations appear."""
        result = await async_analysis_skill.validate_best_practices(
            "async def f():\n    return 1\n"
        )

        validation = result["validation"]
        assert validation["good_practices"] == {}
        assert validation["compliance_score"] == 0.0
        assert validation["recommendations"] == [
            "Use async context managers for resources",
            "Add try/except blocks for error handling",
            "Ensure resources are properly cleaned up",
            "Consider concurrent processing with asyncio.gather",
        ]

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_validate_best_practices_awards_full_score_when_all_present(
        self, async_analysis_skill
    ) -> None:
        """GIVEN context manager, try/except, cleanup and gather THEN score is 1.0."""
        code = (
            "import asyncio\n"
            "class Res:\n"
            "    async def __aenter__(self): return self\n"
            "    async def __aexit__(self, *a): return None\n"
            "async def main():\n"
            "    try:\n"
            "        async with Res():\n"
            "            await asyncio.gather(a(), b())\n"
            "    except ValueError:\n"
            "        pass\n"
        )

        validation = (await async_analysis_skill.validate_best_practices(code))[
            "validation"
        ]

        assert validation["compliance_score"] == pytest.approx(1.0)
        assert validation["recommendations"] == []


class TestComplexScenarios:
    """Cache, cleanup and improvement-suggestion branches."""

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_analyze_complex_scenarios_is_empty_for_empty_code(
        self, async_analysis_skill
    ) -> None:
        """GIVEN empty code WHEN analyzing scenarios THEN analysis is empty."""
        assert await async_analysis_skill.analyze_complex_scenarios("") == {
            "complex_analysis": {}
        }

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_cache_anti_pattern_is_not_reported_without_cache_word(
        self, async_analysis_skill
    ) -> None:
        """GIVEN code with no cache mention THEN no cache analysis is added."""
        result = await async_analysis_skill.analyze_complex_scenarios(
            "async def f():\n    return 1\n"
        )

        assert "cache_anti_pattern" not in result["complex_analysis"]

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_cache_with_lock_is_reported_as_preventing_stampede(
        self, async_analysis_skill
    ) -> None:
        """GIVEN a cache guarded by a Lock THEN stampede prevention is reported."""
        code = (
            "import asyncio\n"
            "cache = {}\n"
            "lock = asyncio.Lock()\n"
            "async def get(k):\n"
            "    async with lock:\n"
            "        return cache.get(k)\n"
        )

        result = await async_analysis_skill.analyze_complex_scenarios(code)

        assert result["complex_analysis"]["cache_anti_pattern"] == {
            "prevents_cache_stampede": True,
            "uses_futures": False,
        }

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_unguarded_cache_is_reported_as_stampede_prone(
        self, async_analysis_skill
    ) -> None:
        """GIVEN a bare cache with no lock or future THEN stampede is not prevented."""
        code = "cache = {}\nasync def get(k):\n    return cache.get(k)\n"

        result = await async_analysis_skill.analyze_complex_scenarios(code)

        assert (
            result["complex_analysis"]["cache_anti_pattern"]["prevents_cache_stampede"]
            is False
        )

    @pytest.mark.unit
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "code",
        [
            "def broken(:\n    pass",
            "cache = {\ndef broken(:\n    pass",
        ],
        ids=["without-cache-word", "with-cache-word"],
    )
    async def test_unparseable_code_reports_no_cleanup(
        self, async_analysis_skill, code
    ) -> None:
        """GIVEN invalid syntax THEN cleanup reports no finally blocks or cleanup."""
        result = await async_analysis_skill.analyze_complex_scenarios(code)

        analysis = result["complex_analysis"]
        assert analysis["resource_cleanup"] == {
            "error_cleanup": False,
            "finally_blocks": 0,
        }
        assert "cache_anti_pattern" not in analysis

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_suggest_improvements_reports_syntax_error(
        self, async_analysis_skill
    ) -> None:
        """GIVEN invalid syntax WHEN suggesting THEN error accompanies empty list."""
        result = await async_analysis_skill.suggest_improvements(INVALID_SYNTAX)

        assert result == {"improvements": [], "error": "Invalid Python syntax"}

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_suggest_improvements_flags_sequential_await_loop(
        self, async_analysis_skill
    ) -> None:
        """GIVEN an awaiting loop THEN a performance improvement is suggested."""
        code = (
            "async def run(items):\n"
            "    for item in items:\n"
            "        await process(item)\n"
        )

        result = await async_analysis_skill.suggest_improvements(code)

        categories = [entry["category"] for entry in result["improvements"]]
        assert categories == ["performance"]

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_suggest_improvements_flags_unsynchronized_shared_state(
        self, async_analysis_skill
    ) -> None:
        """GIVEN an unlocked shared counter THEN a race-condition fix is suggested."""
        code = (
            "class Counter:\n"
            "    count = 0\n"
            "    async def increment(self):\n"
            "        self.count += 1\n"
        )

        result = await async_analysis_skill.suggest_improvements(code)

        categories = [entry["category"] for entry in result["improvements"]]
        assert "race_condition" in categories

    @pytest.mark.unit
    @pytest.mark.asyncio
    async def test_suggest_improvements_is_quiet_for_clean_code(
        self, async_analysis_skill
    ) -> None:
        """GIVEN code with no issue THEN no improvement is suggested."""
        result = await async_analysis_skill.suggest_improvements(
            "async def f():\n    return 1\n"
        )

        assert result == {"improvements": []}
