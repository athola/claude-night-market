# config/make/python.mk - Python quality check targets
# Requires: common.mk (for RUFF, MYPY, BANDIT, PYTEST, SRC_DIRS variables)
#
# Standardized target names:
#   - type-check (not typecheck)
#   - test-unit (not unit-tests)
#   - security (not security-check)

# Target configuration (override in plugin Makefile as needed)
TEST_DIR ?= tests
PYTEST_TARGETS ?= $(TEST_DIR)/
PYTEST_FLAGS ?= -v

RUFF_TARGETS ?= $(SRC_DIRS)
MYPY_TARGETS ?= $(SRC_DIRS)
BANDIT_TARGETS ?= $(SRC_DIRS)
# A plugin without its own [tool.bandit] table uses the repository's,
# whose skips each carry a reason. Before this, bandit ran with no skips
# there and failed on the subprocess use every plugin shares.
_PYTHON_MK_DIR := $(dir $(lastword $(MAKEFILE_LIST)))
BANDIT_CONFIG ?= $(if $(shell grep -l '^\[tool\.bandit\]' pyproject.toml 2>/dev/null),pyproject.toml,$(_PYTHON_MK_DIR)../../../../pyproject.toml)

TEST_UNIT_TARGETS ?= $(PYTEST_TARGETS)
TEST_UNIT_ARGS ?= $(PYTEST_FLAGS)
TEST_COVERAGE_TARGETS ?= $(PYTEST_TARGETS)
TEST_COVERAGE_ARGS ?= $(PYTEST_FLAGS)
TEST_QUICK_TARGETS ?= $(PYTEST_TARGETS)
TEST_QUICK_ARGS ?= --no-cov --tb=short

COV_DIRS ?= $(SRC_DIRS)
COV_REPORTS ?= --cov-report=term-missing --cov-report=html

COV_ARGS := $(foreach dir,$(COV_DIRS),--cov=$(dir))

.PHONY: format format-check lint type-check typecheck security test-unit unit-tests test-coverage test-quick \
	benchmark clean distclean

format: ## Format code with ruff
	@echo "Formatting code..."
	@$(RUFF) format $(RUFF_TARGETS) || { echo "[FAIL] Ruff format failed"; exit 1; }
	@$(RUFF) check --fix $(RUFF_TARGETS) || { echo "[FAIL] Ruff check failed"; exit 1; }

format-check: ## Check formatting without rewriting files
	@echo "Checking formatting..."
	@$(RUFF) format --check $(RUFF_TARGETS) || { echo "[FAIL] Ruff format check failed"; exit 1; }

lint: ## Run linting checks
	@echo "Running linting..."
	@$(RUFF) check $(RUFF_TARGETS) || { echo "[FAIL] Linting failed"; exit 1; }

type-check: ## Run type checking
	@echo "Running type checking..."
	@$(MYPY) $(MYPY_TARGETS) || { echo "[FAIL] Type checking failed"; exit 1; }
ifneq ($(strip $(TYPECHECK_EXTRA)),)
	@$(TYPECHECK_EXTRA)
endif

# Alias for backwards compatibility
typecheck: type-check

security: ## Run security checks
	@echo "Running security checks..."
	@$(BANDIT) -c $(BANDIT_CONFIG) -r $(BANDIT_TARGETS) || { echo "[FAIL] Security check failed"; exit 1; }
ifneq ($(strip $(SECURITY_EXTRA)),)
	@$(SECURITY_EXTRA)
endif

# TESTING
test-unit: ## Run unit tests only
	@echo "Running unit tests..."
	@$(PYTEST) $(TEST_UNIT_TARGETS) $(TEST_UNIT_ARGS) || { echo "[FAIL] Tests failed"; exit 1; }
ifneq ($(strip $(TEST_UNIT_EXTRA)),)
	@$(TEST_UNIT_EXTRA)
endif

# Alias for backwards compatibility
unit-tests: test-unit

test-coverage: ## Run tests with coverage report
	@echo "Running tests with coverage..."
	@$(PYTEST) $(TEST_COVERAGE_TARGETS) $(TEST_COVERAGE_ARGS) $(COV_ARGS) $(COV_REPORTS)

test-quick: ## Run tests without coverage
	@echo "Running quick tests (no coverage)..."
	@$(PYTEST) $(TEST_QUICK_TARGETS) $(TEST_QUICK_ARGS) || { echo "[FAIL] Tests failed"; exit 1; }

benchmark: ## Run pytest-benchmark tests, if the plugin has any
	@# pytest-benchmark is an optional dev extra. Detect it explicitly so a
	@# real benchmark failure fails the target instead of being reported as a
	@# missing plugin. pytest exit 5 means nothing was collected, not failure.
	@if ! $(UV_RUN) python -c "import pytest_benchmark" 2>/dev/null; then \
		echo "Not applicable: pytest-benchmark is not installed"; \
	else \
		status=0; \
		$(PYTEST) --benchmark-only --benchmark-sort=mean || status=$$?; \
		if [ $$status -eq 5 ]; then \
			echo "Not applicable: no benchmark tests are defined"; \
		elif [ $$status -ne 0 ]; then \
			exit $$status; \
		fi; \
	fi

# One clean for every Python plugin. The paths are literal and relative:
# an overridable variable here would let an exported value redirect
# `rm -rf` out of the plugin. A plugin adds its own files through
# CLEAN_EXTRA, which is kept only when a makefile set it: a value from
# the environment or the command line is dropped for the same reason.
# The find skips .venv, which only distclean removes.
override CLEAN_PATHS := build dist *.egg-info .pytest_cache .ruff_cache .mypy_cache \
	.uv-cache htmlcov .coverage coverage.xml
override CLEAN_EXTRA := $(if $(filter file,$(origin CLEAN_EXTRA)),$(CLEAN_EXTRA))

clean: ## Remove caches and build output (keeps .venv; see distclean)
	@rm -rf $(CLEAN_PATHS) $(CLEAN_EXTRA)
	@find . -path ./.venv -prune -o -type d -name __pycache__ -exec rm -rf {} +
	@find . -path ./.venv -prune -o -type f -name '*.pyc' -exec rm -f {} +

distclean: clean ## Also remove the plugin's .venv
	@rm -rf .venv
