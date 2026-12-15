"""Unit tests for pattern matching.

Tests code pattern identification, anti-pattern detection,
and improvement suggestions.
"""

from __future__ import annotations

import pytest

# Import the skills we're testing
from parseltongue.analysis.pattern_matching import PatternMatchingSkill


class TestPatternMatchingSkill:
    """Test suite for PatternMatchingSkill."""

    def setup_method(self) -> None:
        """Set up test fixtures before each test."""
        self.skill = PatternMatchingSkill()

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_recognizes_test_patterns(self, sample_test_patterns) -> None:
        """Given test patterns, when skill analyzes, then recognizes testing structures."""
        # Arrange
        test_code = sample_test_patterns["pytest_fixture"]

        # Act
        result = self.skill.recognize_test_patterns(test_code)

        # Assert
        assert "test_pattern" in result["recognized_patterns"]
        assert result["confidence"] > 0.8

        # Should detect pytest fixture
        assert any("fixture" in pattern for pattern in result["patterns"]["pytest"])

        # Should detect test class
        assert "test_class" in result["structures"]
        assert "TestUserService" in result["test_classes"]

        # Should detect setup method
        assert "setup_method" in result["lifecycle_methods"]

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_identifies_ddd_patterns(self) -> None:
        """Given Domain-Driven Design code, when skill analyzes, then identifies DDD patterns."""
        # Arrange
        ddd_code = """
from dataclasses import dataclass
from typing import List
from abc import ABC, abstractmethod

# Entity
@dataclass
class Order:
    id: str
    items: List[OrderItem]
    status: str

    def add_item(self, item: OrderItem) -> None:
        self.items.append(item)

# Value Object
@dataclass(frozen=True)
class Money:
    amount: float
    currency: str

    def __post_init__(self):
        if self.amount < 0:
            raise ValueError("Amount cannot be negative")

# Repository Interface
class OrderRepository(ABC):
    @abstractmethod
    def save(self, order: Order) -> None:
        pass

    @abstractmethod
    def find_by_id(self, order_id: str) -> Order:
        pass

# Domain Service
class OrderService:
    def __init__(self, repository: OrderRepository):
        self.repository = repository

    def place_order(self, order_data: dict) -> Order:
        order = Order(
            id=generate_id(),
            items=[],
            status="pending"
        )
        self.repository.save(order)
        return order

# Aggregate Root
class Customer:
    def __init__(self, id: str, name: str):
        self.id = id
        self.name = name
        self.orders: List[Order] = []

    def place_order(self, order: Order) -> None:
        self.orders.append(order)
        # Domain logic
        if len(self.orders) > 10:
            # Business rule
            raise ValueError("Too many orders")
        """

        # Act
        result = self.skill.recognize_ddd_patterns(ddd_code)

        # Assert
        ddd_patterns = result["ddd_patterns"]

        # Should detect Entity pattern
        assert "entity" in ddd_patterns
        assert "Order" in ddd_patterns["entities"]

        # Should detect Value Object pattern
        assert "value_object" in ddd_patterns
        assert "Money" in ddd_patterns["value_objects"]

        # Should detect Repository pattern
        assert "repository" in ddd_patterns
        assert "OrderRepository" in ddd_patterns["repositories"]

        # Should detect Domain Service pattern
        assert "domain_service" in ddd_patterns
        assert "OrderService" in ddd_patterns["domain_services"]

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_identifies_anti_patterns(self, performance_issues) -> None:
        """Given problematic code, when skill analyzes, then identifies anti-patterns."""
        # Arrange
        anti_patterns = performance_issues

        # Act & Assert for each anti-pattern
        for pattern_name, code in anti_patterns.items():
            result = self.skill.identify_anti_patterns(code)

            if "nested_loops" in pattern_name:
                assert "nested_loops" in result["anti_patterns"]
                assert "performance_issue" in result["severity"]
                assert "O(n²)" in result["description"]

            elif "memory_leak" in pattern_name:
                assert "memory_leak" in result["anti_patterns"]
                assert "growing_collection" in result["description"]

            elif "blocking_io" in pattern_name:
                assert "blocking_async" in result["anti_patterns"]
                assert "event_loop_blocking" in result["description"]

    @pytest.mark.bdd
    @pytest.mark.unit
    def test_suggests_pattern_improvements(self, performance_issues) -> None:
        """Given code with anti-patterns, when skill analyzes, then suggests improvements."""
        # Arrange
        bad_code = performance_issues["nested_loops"]

        # Act
        result = self.skill.suggest_improvements(bad_code)

        # Assert
        suggestions = result["suggestions"]

        # Should suggest optimization
        assert len(suggestions) >= 1

        # Should provide before/after comparison
        for suggestion in suggestions:
            assert "issue" in suggestion
            assert "improvement" in suggestion
            assert "before" in suggestion
            assert "after" in suggestion

        # Should suggest set-based approach for O(n²) problem
        optimization_suggestion = next(
            (s for s in suggestions if "set" in s["improvement"].lower()),
            None,
        )
        assert optimization_suggestion is not None


class TestFindPatternsStrategyDetection:
    """find_patterns names a strategy when __init__ takes a typed callable."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize("annotation", ["Callable", "Protocol", "Strategy"])
    async def test_typed_init_parameter_is_reported_as_strategy(
        self, annotation: str
    ) -> None:
        code = (
            "class Sorter:\n"
            f"    def __init__(self, compare: {annotation}):\n"
            "        self.compare = compare\n"
        )
        result = await PatternMatchingSkill().find_patterns(code)
        strategies = [p for p in result["patterns"] if p["pattern"] == "strategy"]
        assert strategies == [
            {
                "pattern": "strategy",
                "class": "Sorter",
                "line": 1,
                "evidence": f"Parameter 'compare' typed as {annotation}",
            }
        ]

    @pytest.mark.asyncio
    async def test_untyped_init_parameter_is_not_a_strategy(self) -> None:
        code = (
            "class Sorter:\n"
            "    def __init__(self, compare):\n"
            "        self.compare = compare\n"
        )
        result = await PatternMatchingSkill().find_patterns(code)
        assert "strategy" not in [p["pattern"] for p in result["patterns"]]

    @pytest.mark.asyncio
    async def test_non_python_language_returns_a_note_and_no_patterns(self) -> None:
        result = await PatternMatchingSkill().find_patterns("fn main() {}", "rust")
        assert result["patterns"] == []
        assert result["note"] == "Only Python supported, got rust"
