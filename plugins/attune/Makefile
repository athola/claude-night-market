# Attune Plugin Makefile
# Project initialization and workflow automation
#
# Uses shared Make includes from abstract plugin for DRY compliance

.PHONY: help dev-setup clean status debug-variables \
	test test-integration test-verbose \
	demo-init demo-brainstorm demo-skills demo-attune demo-attune-commands \
	test-attune plugin-check demo-validate test-validate

# Plugin-specific variables (must be before include)
SRC_DIRS := scripts tests
RUFF_TARGETS := scripts/ tests/
MYPY_TARGETS := scripts/
BANDIT_TARGETS := scripts/
COV_DIRS := scripts
PYTEST_TARGETS := tests/

# Include shared configuration from abstract plugin
ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/common.mk
include $(ABSTRACT_DIR)/config/make/python.mk

# ---------- Help ----------
help: ## Show this help message
	@echo "Attune Plugin - Make Targets"
	@echo "============================="
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

# ---------- Setup ----------
dev-setup: ## Install development dependencies
	@echo "Installing development dependencies..."
	$(UV) sync --all-extras
	$(UV_RUN) pre-commit install

# ---------- Testing ----------
# test-unit and test-coverage come from python.mk; test is defined below.
test-integration: ## Run integration tests only
	@echo "Running integration tests..."
	$(PYTEST) $(PYTEST_TARGETS) -v -m integration

test-verbose: ## Run tests with verbose output
	@echo "Running tests with verbose output..."
	$(PYTEST) $(PYTEST_TARGETS) -vv --tb=short

# ---------- Maintenance ----------
status: ## Show project overview
	@echo "Attune Plugin Status:"
	@echo "Skills:   $$(find skills/ -name 'SKILL.md' 2>/dev/null | wc -l)"
	@echo "Commands: $$(find commands/ -maxdepth 1 -name '*.md' 2>/dev/null | wc -l)"
	@echo "Agents:   $$(find agents/ -name '*.md' 2>/dev/null | wc -l)"
	@echo "Tests:    $$(find tests/ -name 'test_*.py' 2>/dev/null | wc -l)"

# ---------- Demo/Dogfood Targets ----------
demo-validate: ## Run /attune:validate's checker on this repository (LIVE)
	@echo "=== Attune Validate Demo (LIVE) ==="
	@echo "Validating the repository root this plugin ships in..."
	@rc=0; $(UV_RUN) python scripts/validate_project.py --path ../.. || rc=$$?; \
	case $$rc in \
	  0) echo "Verdict: every check passed";; \
	  3) echo "Verdict: warnings only (see recommendations above)";; \
	  2) echo "Verdict: a critical check failed"; exit 2;; \
	  *) echo "Validator failed with exit $$rc"; exit $$rc;; \
	esac

test-validate: ## Test /attune:validate (runs the project validator tests)
	$(PYTEST) tests/test_validate_project.py -v

demo-init: ## Demo project initialization workflow
	@echo "=== Attune Project Init Demo ==="
	@echo "Demonstrating project-init skill workflow..."
	@echo ""
	@echo "Step 1: Available project templates"
	@echo "  - CLI tool (cli-tool-example.md)"
	@echo "  - Data pipeline (data-pipeline-example.md)"
	@echo "  - Library (library-example.md)"
	@echo "  - Microservices (microservices-example.md)"
	@echo ""
	@echo "Step 2: Skill modules"
	@for module in skills/project-init-playbook/modules/*.md; do \
		name=$$(basename "$$module" .md); \
		echo "  - $$name"; \
	done
	@echo ""
	@echo "Step 3: Commands available"
	@echo "  /attune:project-init      - Initialize new project"
	@echo "  /attune:specify   - Create project specification"
	@echo "  /attune:blueprint      - Generate project plan"
	@echo ""
	@echo "Init demo complete. Use /attune:project-init to start a new project."

demo-brainstorm: ## Demo brainstorming workflow
	@echo "=== Attune Brainstorm Demo ==="
	@echo "Demonstrating project-brainstorming skill..."
	@echo ""
	@echo "Step 1: Brainstorming phases"
	@echo "  1. Problem definition"
	@echo "  2. Solution exploration"
	@echo "  3. Architecture decisions"
	@echo "  4. Implementation planning"
	@echo ""
	@echo "Step 2: Available agents"
	@for agent in agents/*.md; do \
		name=$$(basename "$$agent" .md); \
		echo "  - $$name"; \
	done
	@echo ""
	@echo "Step 3: Integration with other skills"
	@echo "  -> project-specification (output)"
	@echo "  -> project-planning (next step)"
	@echo "  -> project-execution (final step)"
	@echo ""
	@echo "Brainstorm demo complete. Use /attune:brainstorm to start ideation."

demo-skills: ## Validate attune skill structure
	@echo "=== Attune Skills Demo ==="
	@echo "Project workflow skills:"
	@for skill in skills/*/SKILL.md; do \
		name=$$(sed -n '1,10s/^name:[[:space:]]*//p' "$$skill"); \
		echo "  - $$name"; \
	done
	@echo ""
	@echo "Skill coverage:"
	@fail=0; for skill in project-init-playbook project-brainstorming project-specification project-planning project-execution architecture-aware-init makefile-generation precommit-setup workflow-setup; do \
		if [ -f "skills/$$skill/SKILL.md" ]; then \
			printf '  %-24s [OK]\n' "$$skill:"; \
		else \
			printf '  %-24s [X]\n' "$$skill:"; fail=1; \
		fi; \
	done; exit $$fail

demo-attune: ## Demo attune command
	@echo "=== attune Demo ==="
	@echo ""
	@echo "Command: /attune:validate"
	@echo "Plugin: attune"
	@echo ""
	@echo "This demonstrates attune usage."
	@echo "Execute manually in Claude Code for full functionality."
	@echo ""
	@echo "Use /attune:validate for full workflow."

demo-attune-commands: demo-attune ## Run all attune documented command demos
	@echo ""
	@echo "=== Attune All Commands Demo Complete ==="

test: lint type-check ## Run all tests
	$(PYTEST) $(PYTEST_TARGETS)

test-attune: ## No automated test for /attune (exits 1)
	@echo "No automated test for /attune; run it by hand."
	@exit 1

plugin-check: demo-init demo-brainstorm demo-skills ## Run all demo workflows
	@echo ""
	@echo "=== Attune Plugin Check Complete ==="

# Include local overrides if they exist (before catch-all rule)
Makefile.local:;
-include Makefile.local
