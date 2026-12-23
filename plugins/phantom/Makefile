# Shell settings and the unknown-target guard, shared with every plugin.
ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/base.mk

.PHONY: help install test test-unit lint typecheck format check check-env status \
	docker-build docker-run clean distclean

# phantom's dev tools are an extra, not a dependency group, so it keeps
# its own recipes rather than python.mk's. UV is overridable as there.
UV ?= uv
UV_DEV := $(UV) run --extra dev

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  %-18s %s\n", $$1, $$2}'

install: ## Install phantom with dev dependencies
	$(UV) sync --extra dev

test: ## Run all tests
	$(UV_DEV) python -m pytest tests/ -v --tb=short

test-unit: ## Run unit tests only
	$(UV_DEV) python -m pytest tests/unit/ -v --tb=short

typecheck: ## Run type checking
	$(UV_DEV) mypy src/ tests/

lint: ## Run linter
	$(UV_DEV) ruff check src/ tests/

format: ## Format code
	$(UV_DEV) ruff format src/ tests/

check: lint typecheck test ## Run all checks

check-env: ## Check display environment (fails when a tool is missing)
	$(UV) run python -m phantom.cli --check

status: ## Show project overview
	@echo "Phantom Plugin Status:"
	@echo "Source:   $$(find src/ -name '*.py' 2>/dev/null | wc -l) files"
	@echo "Tests:    $$(find tests/ -name 'test_*.py' 2>/dev/null | wc -l)"

docker-build: ## Build sandboxed Docker image
	@command -v docker >/dev/null 2>&1 || \
		{ echo "docker is required for this target. Install Docker Desktop or your distribution's docker package."; exit 1; }
	docker build -f scripts/Dockerfile -t phantom:latest .

docker-run: ## Run interactive shell in sandbox
	@command -v docker >/dev/null 2>&1 || \
		{ echo "docker is required for this target. Install Docker Desktop or your distribution's docker package."; exit 1; }
	docker run -it --rm \
		-e ANTHROPIC_API_KEY \
		phantom:latest

clean: ## Remove build artifacts (keeps .venv; see distclean)
	rm -rf dist/ *.egg-info .pytest_cache .ruff_cache .mypy_cache

distclean: clean ## Also remove the plugin's .venv
	rm -rf .venv/
