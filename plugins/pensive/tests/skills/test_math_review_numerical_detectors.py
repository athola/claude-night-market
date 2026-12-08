"""Per-detector tests for the numerical mixin of the math review skill.

Each heuristic gets one snippet that must fire it alone and, where a
nearby snippet could be mistaken for it, one that must not. Results are
compared whole, so a detector that fires on the wrong snippet fails too.
"""

from __future__ import annotations

from typing import Any

import pytest

from pensive.skills.math_review import MathReviewSkill


class _SourceFile:
    """Minimal review context: one file whose text the detectors read."""

    def __init__(self, content: str) -> None:
        self._content = content

    def get_file_content(self, file_path: str) -> str:
        return self._content


def _precision(content: str) -> dict[str, Any]:
    return MathReviewSkill().analyze_numerical_precision(
        _SourceFile(content), "numerics.py"
    )


def _overflow(content: str) -> dict[str, Any]:
    return MathReviewSkill().analyze_integer_overflow(
        _SourceFile(content), "numerics.py"
    )


def _matrix(content: str) -> dict[str, Any]:
    return MathReviewSkill().analyze_matrix_stability(
        _SourceFile(content), "numerics.py"
    )


def _precision_result(
    precision: list[str] | None = None,
    stability: list[str] | None = None,
    comparison: list[str] | None = None,
) -> dict[str, list[str]]:
    return {
        "precision_issues": precision or [],
        "stability_problems": stability or [],
        "comparison_risks": comparison or [],
    }


@pytest.mark.unit
class TestNumericalPrecisionDetectors:
    """Feature: each floating-point hazard is reported once and only for itself."""

    def test_clean_code_reports_nothing(self) -> None:
        """GIVEN code with no float hazard
        WHEN precision is analyzed
        THEN every list is empty
        """
        assert _precision("def add(a, b):\n    return a + b\n") == _precision_result()

    def test_annotated_float_accumulation_in_loop_is_flagged(self) -> None:
        """GIVEN a loop that adds floats and notes precision loss
        WHEN precision is analyzed
        THEN only the loop-accumulation issue is reported
        """
        code = "for x in xs:\n    acc += x  # loses precision\n"

        assert _precision(code) == _precision_result(
            precision=["Float accumulation in loop may cause precision errors"]
        )

    def test_unannotated_accumulation_without_total_is_not_flagged(self) -> None:
        """GIVEN a loop that adds values but never mentions precision
        WHEN precision is analyzed
        THEN nothing is reported
        """
        code = "for x in xs:\n    acc += x\n"

        assert _precision(code) == _precision_result()

    def test_float_total_summed_in_loop_is_flagged(self) -> None:
        """GIVEN total = 0.0 followed by a loop adding to total
        WHEN precision is analyzed
        THEN the summation issue is reported
        """
        code = "total = 0.0\nfor x in xs:\n    total += x\n"

        assert _precision(code) == _precision_result(
            precision=["Summation may accumulate precision errors"]
        )

    def test_direct_float_equality_is_flagged_twice_over(self) -> None:
        """GIVEN a function returning a == b
        WHEN precision is analyzed
        THEN it is both a comparison risk and a precision issue
        """
        code = "def same(a, b):\n    return a == b\n"

        assert _precision(code) == _precision_result(
            precision=["Exact equality comparison on floating-point values"],
            comparison=["Direct floating-point equality comparison detected"],
        )

    def test_unqualified_sqrt_difference_is_flagged_as_unstable(self) -> None:
        """GIVEN sqrt(a) - sqrt(b) on nearby values
        WHEN precision is analyzed
        THEN the cancellation-prone difference is reported
        """
        code = "d = sqrt(x + 1) - sqrt(x)\n"

        assert _precision(code) == _precision_result(
            stability=["Unstable sqrt difference computation detected"]
        )

    def test_sqrt_sum_is_not_flagged_as_cancellation(self) -> None:
        """GIVEN sqrt(a) + sqrt(b), which adds rather than cancels
        WHEN precision is analyzed
        THEN nothing is reported
        """
        assert _precision("s = sqrt(x + 1) + sqrt(x)\n") == _precision_result()

    @pytest.mark.parametrize(
        "code",
        [
            "d = math.sqrt(x + 1) - math.sqrt(x)\n",
            "d = np.sqrt(x + 1) - np.sqrt(x)\n",
        ],
        ids=["math-prefix", "numpy-prefix"],
    )
    def test_module_qualified_sqrt_difference_is_flagged_as_unstable(
        self, code: str
    ) -> None:
        """GIVEN a module-qualified sqrt difference
        WHEN precision is analyzed
        THEN it is reported the same as the bare form
        """
        assert _precision(code) == _precision_result(
            stability=["Unstable sqrt difference computation detected"]
        )

    def test_two_pass_variance_is_flagged_as_unstable(self) -> None:
        """GIVEN sum((x - mean) ** 2 ...) variance
        WHEN precision is analyzed
        THEN the two-pass variance warning is reported
        """
        code = "var = sum((x - mean) ** 2 for x in data) / n\n"

        assert _precision(code) == _precision_result(
            stability=["Two-pass variance calculation may be numerically unstable"]
        )

    def test_tiny_finite_difference_step_is_flagged(self) -> None:
        """GIVEN a step size h = 1e-10
        WHEN precision is analyzed
        THEN the cancellation warning is reported
        """
        code = "h = 1e-10\nslope = (f(x + h) - f(x)) / h\n"

        assert _precision(code) == _precision_result(
            precision=["Very small step size may cause cancellation errors"]
        )

    def test_moderate_step_size_is_not_flagged(self) -> None:
        """GIVEN a step size h = 1e-5
        WHEN precision is analyzed
        THEN nothing is reported
        """
        assert _precision("h = 1e-5\n") == _precision_result()


@pytest.mark.unit
class TestIntegerOverflowDetectors:
    """Feature: each overflow-prone idiom is reported once and only for itself."""

    def test_clean_code_reports_nothing(self) -> None:
        """GIVEN code with no overflow-prone idiom
        WHEN overflow is analyzed
        THEN every list is empty
        """
        assert _overflow("def add(a, b):\n    return a + b\n") == {
            "overflow_risks": [],
            "unprotected_operations": [],
            "growth_patterns": [],
        }

    def test_recursive_factorial_is_flagged(self) -> None:
        """GIVEN a recursive factorial
        WHEN overflow is analyzed
        THEN it is both an overflow risk and an unprotected operation
        """
        code = "def factorial(n):\n    return n * factorial(n - 1)\n"

        assert _overflow(code) == {
            "overflow_risks": ["Factorial implementation without overflow protection"],
            "unprotected_operations": ["Recursive factorial without bounds checking"],
            "growth_patterns": [],
        }

    def test_factorial_quotient_is_flagged_as_combinatorial_risk(self) -> None:
        """GIVEN factorial(n) and factorial(k) used together
        WHEN overflow is analyzed
        THEN the combinatorial risk is reported
        """
        code = "ways = factorial(n) // factorial(k)\n"

        assert _overflow(code) == {
            "overflow_risks": ["Combinatorial calculation with overflow risk"],
            "unprotected_operations": [],
            "growth_patterns": [],
        }

    def test_unguarded_multiplication_helper_is_flagged(self) -> None:
        """GIVEN unsafe_multiplication returning a * b
        WHEN overflow is analyzed
        THEN it is reported as an unprotected operation
        """
        code = "def unsafe_multiplication(a, b):\n    return a * b\n"

        assert _overflow(code) == {
            "overflow_risks": [],
            "unprotected_operations": ["Direct multiplication without overflow check"],
            "growth_patterns": [],
        }

    def test_repeated_doubling_is_flagged_as_exponential_growth(self) -> None:
        """GIVEN result *= 2 in a loop
        WHEN overflow is analyzed
        THEN it is both a growth pattern and an overflow risk
        """
        code = "for _ in range(n):\n    result *= 2\n"

        assert _overflow(code) == {
            "overflow_risks": ["Exponential growth can overflow quickly"],
            "unprotected_operations": [],
            "growth_patterns": ["Exponential growth pattern (2^n) detected"],
        }

    def test_sum_of_squares_accumulator_is_flagged(self) -> None:
        """GIVEN total += i * i
        WHEN overflow is analyzed
        THEN the sum-of-squares risk is reported
        """
        code = "for i in range(n):\n    total += i * i\n"

        assert _overflow(code) == {
            "overflow_risks": ["Sum of squares may overflow for large inputs"],
            "unprotected_operations": [],
            "growth_patterns": [],
        }


@pytest.mark.unit
class TestMatrixStabilityDetectors:
    """Feature: each unstable linear-algebra call is reported once and alone."""

    def test_clean_code_reports_nothing(self) -> None:
        """GIVEN code that solves a system directly
        WHEN matrix stability is analyzed
        THEN every list is empty
        """
        assert _matrix("x = np.linalg.solve(A, b)\n") == {
            "instability_patterns": [],
            "condition_number_ignored": [],
            "unstable_operations": [],
        }

    def test_explicit_inverse_of_a_is_flagged(self) -> None:
        """GIVEN np.linalg.inv(A)
        WHEN matrix stability is analyzed
        THEN direct inversion is reported
        """
        assert _matrix("x = np.linalg.inv(A) @ b\n") == {
            "instability_patterns": [],
            "condition_number_ignored": [],
            "unstable_operations": ["Direct matrix inversion is numerically unstable"],
        }

    def test_eigvals_call_is_flagged(self) -> None:
        """GIVEN np.linalg.eigvals(...)
        WHEN matrix stability is analyzed
        THEN the symmetry warning is reported
        """
        assert _matrix("w = np.linalg.eigvals(M)\n") == {
            "instability_patterns": [],
            "condition_number_ignored": [],
            "unstable_operations": [
                "Eigenvalue computation without symmetry consideration"
            ],
        }

    def test_inverse_function_without_condition_check_is_flagged(self) -> None:
        """GIVEN a *inverse function calling np.linalg.inv and no cond check
        WHEN matrix stability is analyzed
        THEN the missing condition-number check is reported
        """
        code = "def safe_inverse(M):\n    X = np.linalg.inv(M)\n    return X\n"

        assert _matrix(code) == {
            "instability_patterns": [],
            "condition_number_ignored": [
                "Matrix inversion without condition number check"
            ],
            "unstable_operations": [],
        }

    def test_inverse_function_with_condition_check_is_not_flagged(self) -> None:
        """GIVEN the same function and an np.linalg.cond call elsewhere
        WHEN matrix stability is analyzed
        THEN the condition-number warning is withheld
        """
        code = (
            "def safe_inverse(M):\n"
            "    X = np.linalg.inv(M)\n"
            "    return X\n"
            "\n"
            "kappa = np.linalg.cond(M)\n"
        )

        assert _matrix(code)["condition_number_ignored"] == []
