"""Tests for Claude-backed problem variation generation."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import anthropic
from anthropic.types import TextBlock, ThinkingBlock

from gauntlet.challenges import (
    _generate_problem_variation,
    _is_valid_variation,
    anthropic_variation_provider,
    generate_bank_challenge,
    get_variation_provider,
    set_variation_provider,
)
from gauntlet.models import BankProblem, Difficulty

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_DEFAULT_PROMPT = "Given an array, return the maximum value."


def _make_problem(prompt: str = _DEFAULT_PROMPT) -> BankProblem:
    """Create a minimal BankProblem fixture for use in tests."""
    return BankProblem(
        id="test-001",
        title="Test Problem",
        category="arrays-and-hashing",
        difficulty=Difficulty.EASY,
        prompt=prompt,
        hints=["Use a loop"],
        solution_outline="Iterate once, track max.",
        tags=["arrays"],
    )


def _make_anthropic_response(text: str) -> MagicMock:
    """Build a mock anthropic Messages response with a real TextBlock."""
    response = MagicMock()
    response.content = [TextBlock(type="text", text=text)]
    return response


# ---------------------------------------------------------------------------
# _is_valid_variation
# ---------------------------------------------------------------------------


class TestIsValidVariation:
    """Unit tests for the _is_valid_variation predicate."""

    def test_empty_string_is_invalid(self):
        assert _is_valid_variation("") is False

    def test_short_string_is_invalid(self):
        assert _is_valid_variation("short") is False

    def test_nineteen_chars_is_invalid(self):
        # Boundary: exactly 19 chars, no imperative verb or "?"
        assert _is_valid_variation("a" * 19) is False

    def test_question_mark_makes_valid(self):
        assert _is_valid_variation("What is the correct answer here?") is True

    def test_return_keyword_makes_valid(self):
        assert _is_valid_variation("Given an array, return the maximum value.") is True

    def test_write_keyword_makes_valid(self):
        assert _is_valid_variation("Write a function that sums a list.") is True

    def test_implement_keyword_makes_valid(self):
        assert _is_valid_variation("Implement a stack using two queues.") is True

    def test_given_keyword_makes_valid(self):
        assert _is_valid_variation("Given a binary tree, find the depth.") is True

    def test_find_keyword_makes_valid(self):
        assert _is_valid_variation("Find all pairs that sum to target k.") is True

    def test_design_keyword_makes_valid(self):
        assert _is_valid_variation("Design a rate limiter for an API endpoint.") is True

    def test_no_keywords_no_question_is_invalid(self):
        # Long enough but no imperative verb and no "?"
        text = "A" * 30
        assert _is_valid_variation(text) is False

    def test_leading_trailing_whitespace_handled(self):
        assert _is_valid_variation("  Given a list, return the sum.  ") is True


# ---------------------------------------------------------------------------
# _generate_problem_variation
# ---------------------------------------------------------------------------


class TestGenerateProblemVariation:
    """Unit tests for _generate_problem_variation with a mocked Anthropic client."""

    def test_returns_varied_problem_on_success(self):
        problem = _make_problem()
        varied_text = "Given a sequence of integers, return the largest element."

        mock_response = _make_anthropic_response(varied_text)

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            result = _generate_problem_variation(problem)

        assert result.prompt == varied_text
        assert result.id == problem.id
        assert result.difficulty == problem.difficulty
        assert result.title == problem.title
        assert result.hints == problem.hints
        assert result.solution_outline == problem.solution_outline

    def test_calls_correct_model(self, monkeypatch):
        monkeypatch.delenv("GAUNTLET_VARIATION_MODEL", raising=False)
        problem = _make_problem()
        varied_text = "Given a list, return the maximum element."

        mock_response = _make_anthropic_response(varied_text)

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            _generate_problem_variation(problem)

        call_kwargs = mock_client.messages.create.call_args
        assert call_kwargs.kwargs["model"] == "claude-haiku-5-5"

    def test_env_overrides_the_variation_model(self, monkeypatch):
        """GAUNTLET_VARIATION_MODEL picks the model, read at call time.

        The default is a Claude model id. A key or gateway serving other
        models needs another id without a code change.
        """
        monkeypatch.setenv("GAUNTLET_VARIATION_MODEL", "glm-5.1")
        mock_response = _make_anthropic_response("Return the largest element.")

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            _generate_problem_variation(_make_problem())

        sent = mock_client.messages.create.call_args.kwargs
        assert sent["model"] == "glm-5.1"
        assert sent["thinking"] is anthropic.omit

    def test_empty_env_keeps_the_default_model(self, monkeypatch):
        monkeypatch.setenv("GAUNTLET_VARIATION_MODEL", "")
        mock_response = _make_anthropic_response("Return the largest element.")

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            _generate_problem_variation(_make_problem())

        sent = mock_client.messages.create.call_args.kwargs["model"]
        assert sent == "claude-haiku-5-5"

    def test_fallback_to_the_original_is_logged(self, caplog):
        """A failed variation says so instead of serving the seed silently."""
        problem = _make_problem()

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.side_effect = RuntimeError("no such model")

            with caplog.at_level("WARNING", logger="gauntlet.challenges"):
                result = _generate_problem_variation(problem)

        assert result is problem
        assert "using original" in caplog.text

    def test_request_never_sends_sampling_parameters(self):
        """Given a variation request, it carries no temperature, top_p or top_k.

        API version 2026-10-21, the anthropic 2.x default, rejects any of
        the three with a 400 on every model.
        """
        mock_response = _make_anthropic_response("Return the largest element.")

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            _generate_problem_variation(_make_problem())

        sent = mock_client.messages.create.call_args.kwargs
        assert not {"temperature", "top_p", "top_k"} & sent.keys()

    def test_turns_thinking_off_for_the_rewrite(self):
        """Keep the whole output budget for the rewritten prompt.

        Haiku 5.5 thinks by default, and thinking counts toward
        max_tokens. A one-paragraph rewrite gains nothing from it, and at
        1024 tokens a long think can leave no room for the answer.
        """
        problem = _make_problem()
        mock_response = _make_anthropic_response("Given a list, return its maximum.")

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            _generate_problem_variation(problem)

        call_kwargs = mock_client.messages.create.call_args
        assert call_kwargs.kwargs["thinking"] == {"type": "disabled"}

    def test_reads_the_text_block_after_a_thinking_block(self):
        """A thinking block ahead of the text is not a missing answer.

        Models from Haiku 5.5 on can open a response with a thinking
        block. Reading only content[0] treated every such response as
        no text and fell back to the seed problem without saying so.
        """
        problem = _make_problem()
        varied_text = "Given a sequence of numbers, return the largest one."
        response = MagicMock()
        response.content = [
            ThinkingBlock(type="thinking", thinking="Rephrase it.", signature="sig"),
            TextBlock(type="text", text=varied_text),
        ]

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = response

            result = _generate_problem_variation(problem)

        assert result.prompt == varied_text

    def test_falls_back_on_api_exception(self):
        problem = _make_problem()

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.side_effect = RuntimeError("network error")

            result = _generate_problem_variation(problem)

        assert result is problem

    def test_falls_back_on_anthropic_api_error(self):
        problem = _make_problem()

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.side_effect = Exception("APIStatusError")

            result = _generate_problem_variation(problem)

        assert result is problem

    def test_falls_back_when_response_is_not_text_block(self):
        problem = _make_problem()
        # A MagicMock content block does not pass isinstance(_, TextBlock)
        non_text_block = MagicMock()
        response = MagicMock()
        response.content = [non_text_block]

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = response

            result = _generate_problem_variation(problem)

        assert result is problem

    def test_falls_back_when_validation_fails(self):
        problem = _make_problem()
        # Response that fails validation (too short, no imperative verb, no "?")
        invalid_text = "nope"

        mock_response = _make_anthropic_response(invalid_text)

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            result = _generate_problem_variation(problem)

        assert result is problem

    def test_strips_whitespace_from_variation(self):
        problem = _make_problem()
        varied_text = "  Given a sorted array, return the index of target.  "

        mock_response = _make_anthropic_response(varied_text)

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            result = _generate_problem_variation(problem)

        assert result.prompt == varied_text.strip()

    def test_prompt_includes_original_problem(self):
        problem = _make_problem("Given an array, return the maximum value.")
        varied_text = "Given a list of numbers, find the largest."

        mock_response = _make_anthropic_response(varied_text)

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            _generate_problem_variation(problem)

        messages = mock_client.messages.create.call_args.kwargs["messages"]
        assert problem.prompt in messages[0]["content"]


# ---------------------------------------------------------------------------
# generate_bank_challenge (integration with variation)
# ---------------------------------------------------------------------------


class TestGenerateBankChallenge:
    """Integration tests for generate_bank_challenge with variation logic."""

    def test_returns_challenge_with_varied_prompt(self):
        problem = _make_problem()
        varied_text = "Given a list, implement a function to find the max element."

        mock_response = _make_anthropic_response(varied_text)

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = mock_response

            challenge = generate_bank_challenge(problem)

        assert challenge.prompt == varied_text

    def test_returns_challenge_with_original_prompt_on_failure(self):
        problem = _make_problem()

        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.side_effect = Exception("timeout")

            challenge = generate_bank_challenge(problem)

        assert challenge.prompt == problem.prompt


# ---------------------------------------------------------------------------
# Provider injection API
# ---------------------------------------------------------------------------


class TestVariationProviderInjection:
    """Tests for the pluggable VariationProvider registration API.

    The provider pattern lets skills running with an LLM in-loop register
    a callable that uses the parent LLM directly instead of round-tripping
    through the Anthropic API. The tests below pin down the contract:
    default provider preserves Anthropic-SDK behavior, custom providers
    short-circuit the SDK, None provider disables variation entirely,
    provider errors fall back to the seed problem.
    """

    def setup_method(self) -> None:
        # Snapshot the current provider so tests can mutate it freely
        # without leaking state across cases.
        self._saved_provider = get_variation_provider()

    def teardown_method(self) -> None:
        set_variation_provider(self._saved_provider)

    def test_default_provider_is_anthropic(self):
        # By default the module wires up the Anthropic SDK provider so
        # existing call sites work with no explicit registration.
        assert get_variation_provider() is anthropic_variation_provider

    def test_custom_provider_short_circuits_anthropic(self):
        # A registered provider takes the call instead of the SDK; the
        # anthropic.Anthropic constructor must not be invoked.
        problem = _make_problem()
        varied = "Given a sequence, write code that returns the maximum element."

        def fake_provider(_template: str, _problem: BankProblem) -> str:
            return varied

        set_variation_provider(fake_provider)
        with patch("anthropic.Anthropic") as mock_cls:
            result = _generate_problem_variation(problem)

        assert result.prompt == varied
        mock_cls.assert_not_called()

    def test_provider_receives_prompt_template_and_problem(self):
        # The provider sees the full template plus the problem, so it can
        # format whatever message it needs for its own LLM channel.
        problem = _make_problem(prompt="seed prompt body")
        captured: dict[str, object] = {}

        def capturing_provider(template: str, p: BankProblem) -> str:
            captured["template"] = template
            captured["problem"] = p
            return "Implement a function that returns the max value."

        set_variation_provider(capturing_provider)
        _generate_problem_variation(problem)

        assert "{problem}" in captured["template"]  # type: ignore[operator] - dict[str, object] str-membership
        assert captured["problem"] is problem

    def test_provider_returning_none_falls_back_to_seed(self):
        # Returning None is the explicit "no variation available" signal;
        # the seed problem must come back unchanged.
        problem = _make_problem()

        def none_provider(_template: str, _problem: BankProblem) -> None:
            return None

        set_variation_provider(none_provider)
        result = _generate_problem_variation(problem)

        assert result is problem

    def test_provider_returning_invalid_text_falls_back(self):
        # Validation still applies: a provider that returns a too-short
        # string is rejected and the seed problem is used.
        problem = _make_problem()
        set_variation_provider(lambda _t, _p: "short")
        result = _generate_problem_variation(problem)
        assert result is problem

    def test_provider_raising_falls_back_to_seed(self):
        # Provider errors must not propagate; the call site has to remain
        # robust because it runs inside a precommit hook.
        problem = _make_problem()

        def boom(_template: str, _problem: BankProblem) -> str:
            raise RuntimeError("provider explosion")

        set_variation_provider(boom)
        result = _generate_problem_variation(problem)
        assert result is problem

    def test_none_provider_disables_variation(self):
        # Setting the provider to None disables variation entirely; no
        # Anthropic call, seed prompt returned verbatim.
        problem = _make_problem()
        set_variation_provider(None)
        with patch("anthropic.Anthropic") as mock_cls:
            result = _generate_problem_variation(problem)

        assert result is problem
        mock_cls.assert_not_called()

    def test_anthropic_provider_returns_text_from_response(self):
        # The reference Anthropic provider unwraps a TextBlock and
        # returns the text. Smoke test that the wiring still works.
        problem = _make_problem()
        varied_text = "Implement a function that returns the largest item."
        with patch("anthropic.Anthropic") as mock_cls:
            mock_client = MagicMock()
            mock_cls.return_value = mock_client
            mock_client.messages.create.return_value = _make_anthropic_response(
                varied_text
            )
            out = anthropic_variation_provider("template {problem}", problem)
        assert out == varied_text
