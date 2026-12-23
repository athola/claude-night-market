# Imbue Plugin Makefile
# Review workflow management and evidence logging
#
# Uses shared Make includes from abstract plugin for DRY compliance

.PHONY: help install install-dev test test-integration test-performance test-all \
        test-slow test-parallel format-check clean docs check-all ci \
        dev-setup dev-test dev-check validate-plugin deps deps-report status profile-tests mutation-test \
        demo-catchup demo-feature-review demo-skills plugin-check debug-variables test-feature-review demo-validator demo-citation-verifier \
        demo-justify test-justify

# Override source directories for this plugin
SRC_DIRS := scripts
RUFF_TARGETS := .
MYPY_TARGETS := scripts/
BANDIT_TARGETS := scripts/
COV_DIRS := scripts
COV_REPORTS := --cov-report=html --cov-report=xml --cov-fail-under=85
TEST_UNIT_TARGETS := tests/unit/
TEST_UNIT_ARGS := -v
TEST_COVERAGE_TARGETS := tests/
TEST_COVERAGE_ARGS :=

# Include shared configuration from abstract plugin
ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/common.mk
include $(ABSTRACT_DIR)/config/make/python.mk

# Prevent parallel execution for targets that share resources

# Default target - auto-generated help from ## comments
help: ## Show this help message
	@echo "Imbue Plugin - Make Targets"
	@echo "============================"
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# Installation
install: ## Install the package
	$(UV) sync

install-dev: ## Install development dependencies
	$(UV) sync --group dev

# Testing
test: ## Run all tests
	$(PYTEST) tests/

test-integration: ## Run integration tests only
	$(PYTEST) tests/integration/ -v

test-performance: ## Run performance tests only
	$(PYTEST) tests/performance/ -v -m performance

test-slow: ## Run slow tests
	$(PYTEST) tests/ -v -m slow

test-all: ## Run detailed test suite with coverage
	$(PYTEST) tests/ -v --cov=scripts --cov-report=html --cov-report=term-missing

test-parallel: ## Run tests in parallel for speed
	$(PYTEST) tests/ -n auto

# Documentation
docs: ## Generate documentation
	@echo "Documentation available in tests/README.md"

# Quality Gates
check-all: ## Run all quality checks
	@echo "Running all quality checks..."
	$(MAKE) format-check
	$(MAKE) lint
	$(MAKE) type-check
	$(MAKE) security
	$(MAKE) test-coverage
	@echo "All quality checks passed!"

# CI Pipeline
ci: check-all ## Run CI pipeline (same gates as check-all)
	@echo "CI pipeline completed successfully!"

# Development Workflow
dev-setup: ## Set up development environment
	@echo "Setting up development environment..."
	$(UV) sync --group dev
	$(UV_RUN) pre-commit install
	@echo "Development environment ready!"

dev-test: ## Quick development test (unit tests only, fast feedback)
	$(PYTEST) tests/unit/ -x --tb=short

dev-check: ## Quick development checks (lint + unit tests)
	@echo "Running development checks..."
	$(MAKE) lint
	$(MAKE) dev-test
	@echo "Development checks completed!"

# Performance Profiling
profile-tests: ## Profile test execution times
	$(PYTEST) tests/ --durations=0

# Validation
validate-plugin: ## Run imbue validator on the plugin
	$(UV_RUN) python scripts/imbue_validator.py --root . --report

# Legacy support (existing commands)
deps: ## Install and sync dependencies (legacy)
	$(UV) sync

deps-report: ## Generate detailed dependency report (legacy)
	@echo "Imbue Plugin Dependency Report"
	@echo "==============================="
	@echo "Role: Provides review workflow and evidence logging infrastructure"
	@echo "Used by: other plugins requiring review workflows"
	@echo "External dependencies: None"

status: ## Show project overview
	@echo "Imbue Plugin Status:"
	@echo "Skills:   $$(find skills/ -name 'SKILL.md' 2>/dev/null | wc -l)"
	@echo "Commands: $$(find commands/ -maxdepth 1 -name '*.md' 2>/dev/null | wc -l)"
	@echo "Agents:   $$(find agents/ -name '*.md' 2>/dev/null | wc -l)"
	@echo "Scripts:  $$(find scripts/ -name '*.py' 2>/dev/null | wc -l)"
	@echo "Tests:    $$(find tests/ -name 'test_*.py' 2>/dev/null | wc -l)"

# ---------- Advanced Testing ----------
mutation-test: ## Run mutation testing
	$(MUTMUT) run --paths-to-mutate scripts --tests-dir tests/

# ---------- Demo/Dogfood Targets (LIVE) ----------
demo-catchup: ## Demo catchup workflow (LIVE)
	@echo "=== Imbue Catchup Demo (LIVE) ==="
	@echo ""
	@echo "Branch: $$(git rev-parse --abbrev-ref HEAD)"
	@git log --oneline -5
	@echo ""
	@git diff --stat HEAD~3..HEAD 2>/dev/null || git diff --stat HEAD~1..HEAD
	@echo ""
	@echo "Use /imbue:catchup for full workflow."

demo-validator: validate-plugin ## Demo imbue validator (LIVE, same as validate-plugin)

demo-citation-verifier: ## Demo grounded-finding citation verifier (LIVE)
	@echo "=== Imbue Citation Verifier Demo (LIVE) ==="
	@echo ""
	@findings=$$(mktemp) || exit 1; \
	trap 'rm -f "$$findings"' EXIT; \
	printf '%s\n' \
	  '[' \
	  '  {"id":"REAL","file":"scripts/citation_verifier.py","line":1,"anchor":"#!/usr/bin/env python3"},' \
	  '  {"id":"HALLUCINATED","file":"scripts/citation_verifier.py","line":1,"anchor":"fabricated banner never written here"}' \
	  ']' > "$$findings"; \
	echo "Two findings cite the same file: one real anchor, one fabricated:"; \
	cat "$$findings"; \
	echo ""; \
	rc=0; $(UV_RUN) python scripts/citation_verifier.py \
	  --findings "$$findings" --repo-root . || rc=$$?; \
	[ $$rc -eq 1 ] || { echo "Expected the verifier to reject with exit 1, got $$rc"; exit 1; }
	@echo ""
	@echo ""
	@echo "The fabricated citation was rejected (exit 1). This gate runs in"
	@echo "imbue:review-core Step 5 for every review."

demo-skills: ## List imbue skills
	@echo "=== Imbue Skills ==="
	@for skill in skills/*/SKILL.md; do \
		name=$$(sed -n '1,10s/^name:[[:space:]]*//p' "$$skill"); \
		echo "  - $$name"; \
	done

demo-feature-review: ## Demo feature review with RICE scoring (LIVE)
	@echo "=== Imbue Feature Review Demo (LIVE) ==="
	@echo ""
	@echo "Scanning plugin for feature-related patterns..."
	@echo "Skills with feature triggers:"
	@grep -rl 'feature' skills/ 2>/dev/null | sed -n '1,5p' | sed 's/^/  /'
	@echo ""
	@echo "Recent feature commits:"
	@git log --oneline --all --grep="feat(imbue)" -5 2>/dev/null || echo "  (none found)"
	@echo ""
	@echo "Use /imbue:feature-review for full RICE/WSJF analysis."

test-feature-review: ## Test feature review (runs feature review unit tests)
	$(PYTEST) tests/unit/skills/test_feature_review.py -v

demo-justify: ## Demo /justify's Iron Law audit on this branch (LIVE)
	@echo "=== Imbue Justify Demo (LIVE) ==="
	@echo "Auditing this branch against its merge-base for code without tests..."
	@echo ""
	@rc=0; bash scripts/iron_law_audit.sh || rc=$$?; \
	echo ""; \
	case $$rc in \
	  0) echo "Verdict: pass (each test was committed first or with its code)";; \
	  1) echo "Verdict: violation (an implementation was committed before its test)";; \
	  2) echo "Verdict: inconclusive (an implementation has no test in range, or the base did not resolve)";; \
	  *) echo "Audit script failed with exit $$rc"; exit $$rc;; \
	esac
	@echo "Use /imbue:justify for the full additive-bias review."

test-justify: ## Test /justify (runs the Iron Law audit tests)
	$(PYTEST) tests/unit/validators/test_iron_law_audit.py tests/unit/validators/test_iron_law.py -v

plugin-check: demo-catchup demo-validator demo-citation-verifier demo-skills demo-feature-review demo-justify ## Run all live demos
	@echo ""
	@echo "=== Imbue Plugin Check Complete ==="

# Include local overrides if they exist (before catch-all rule)
Makefile.local:;
-include Makefile.local
