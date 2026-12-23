# Archetypes Plugin Makefile
# Architecture paradigm patterns and templates (markdown-only plugin)
#
# This is a minimal Makefile for a markdown-only plugin

.PHONY: help status clean demo-paradigms demo-skills plugin-check debug-variables \
	typecheck type-check lint format test

# Include shared configuration for markdown-only plugins
ABSTRACT_DIR := ../abstract
include $(ABSTRACT_DIR)/config/make/markdown-only.mk

UV ?= uv

# Default target
help: ## Show this help message
	@echo "Archetypes Plugin - Make Targets"
	@echo "================================="
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo ""
	@echo "Note: This is a markdown-only plugin (no Python code)"

# ---------- Info ----------
status: ## Show project overview
	@echo "Archetypes Plugin Status:"
	@echo "Skills: $$(find skills/ -name 'SKILL.md' 2>/dev/null | wc -l)"
	@echo "Total markdown: $$(find . -name '*.md' 2>/dev/null | wc -l) files"

# ---------- Maintenance ----------
clean: ## Clean any generated files
	@echo "Nothing to clean (markdown-only plugin)"

# ---------- Quality ----------
.PHONY: typecheck type-check lint format test
typecheck type-check: ## No-op: no Python code to check
	@echo "No type checking needed (markdown-only plugin)"

lint format: ## No-op: no code to lint/format
	@echo "No $@ needed (markdown-only plugin)"

# The skills are markdown, but tests/ checks their content. This target
# was a no-op that printed "No test needed" over 31 passing tests.
test: ## Run the paradigm content tests
	@$(UV) run python -m pytest tests/ --quiet

# ---------- Demo/Dogfood Targets ----------
demo-paradigms: ## List available architecture paradigms
	@echo "=== Archetypes Paradigms Demo ==="
	@echo "Available architecture paradigms:"
	@echo ""
	@for skill in skills/*/SKILL.md; do \
		name=$$(sed -n '1,10s/^name:[[:space:]]*//p' "$$skill"); \
		echo "  - $$name"; \
	done
	@echo ""
	@echo "Total paradigms: $$(find skills/ -name 'SKILL.md' 2>/dev/null | wc -l)"

demo-skills: ## Validate archetypes skill structure
	@echo "=== Archetypes Skills Demo ==="
	@echo "Checking skill frontmatter..."
	@echo ""
	@fail=0; for skill in skills/*/SKILL.md; do \
		name=$$(basename $$(dirname $$skill)); \
		has_name=$$(grep -c '^name:' "$$skill" 2>/dev/null || true); \
		has_desc=$$(grep -c '^description:' "$$skill" 2>/dev/null || true); \
		if [ "$$has_name" -gt 0 ] && [ "$$has_desc" -gt 0 ]; then \
			echo "  [OK] $$name"; \
		else \
			echo "  [X] $$name (missing frontmatter)"; fail=1; \
		fi; \
	done; exit $$fail
	@echo ""
	@echo "Skills validation complete."

plugin-check: demo-paradigms demo-skills status ## Run all demo workflows
	@echo ""
	@echo "=== Archetypes Plugin Check Complete ==="

# Include local overrides if they exist (before catch-all rule)
Makefile.local:;
-include Makefile.local
