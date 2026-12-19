# Claude Night Market - Root Makefile
# Delegates to plugin Makefiles for build operations

# PROMPT and FILES reach conjure's delegate targets as data. GNU make 4
# expands a command-line variable whenever a $(shell ...) builds its
# environment, so this must come before the first one (see conjure's
# Makefile for the same guard).
override PROMPT := $(value PROMPT)
override FILES := $(value FILES)
export PROMPT FILES

# Default shell with error handling
SHELL := /bin/bash
.SHELLFLAGS := -euo pipefail -c

# .SHELLFLAGS arrived in GNU make 3.82. Stock macOS ships 3.81 from the
# Xcode command line tools, which parses the assignment above and ignores
# it. 3.81 does honor flags written into SHELL itself, so for the releases
# that ignore .SHELLFLAGS the flags go there, and every make runs recipes
# under -euo pipefail. The filter names the releases that ignore the
# assignment, so a make newer than 4.x keeps the plain form.
ifneq ($(filter 3.7% 3.80 3.81,$(firstword $(MAKE_VERSION))),)
SHELL := /bin/bash -euo pipefail
endif

# Plugin directories
PLUGINS_DIR := plugins

# All plugin directories for iteration (auto-detected)
PLUGIN_MAKEFILES := $(wildcard $(PLUGINS_DIR)/*/Makefile)
ALL_PLUGINS := $(patsubst %/Makefile,%,$(PLUGIN_MAKEFILES))
# GNU coreutils timeout is not on stock macOS. perl is. Without a terminal
# the fallback signals the whole process group, so a hung check's pytest
# children die with it instead of running on orphaned: perl leads its own
# group, runs the check in it, and on the alarm sends TERM to every member.
# On a terminal perl stays in the foreground group, because Ctrl-C signals
# only that group, and the alarm sends TERM to the check's own process. A
# check killed by a signal exits 128 plus the signal, as a shell reports it.
TIMEOUT_180 := $(if $(shell command -v timeout 2>/dev/null),timeout 180,perl -e '$$g=!-t STDIN; $$SIG{ALRM}=sub{$$SIG{TERM}="IGNORE"; kill "TERM", $$g ? -$$$$ : $$p; exit 124}; setpgrp if $$g; alarm shift; defined($$p=fork) or die "fork: $$!"; $$p or exec @ARGV or exit 127; waitpid $$p, 0; exit($$? & 127 ? 128 + ($$? & 127) : $$? >> 8)' 180)
# GNU coreutils sha256sum is not on stock macOS; shasum -a 256 is everywhere.
SHA256 := $(if $(shell command -v sha256sum 2>/dev/null),sha256sum,shasum -a 256)
ALL_PLUGIN_NAMES := $(notdir $(ALL_PLUGINS))

# Generate delegation targets dynamically for all plugins with Makefiles.
# This replaces ~70 lines of manual per-plugin delegation with a single
# template that auto-covers any plugin that has a Makefile.
define plugin_delegation
.PHONY: $(1)
# TARGET is resolved here because the sub-make runs inside the plugin
# directory, where a root-relative path no longer points anywhere.
$(1)-%:
	@$$(MAKE) -C $$(PLUGINS_DIR)/$(1) $$* $$(if $$(TARGET),TARGET=$$(abspath $$(TARGET)))
$(1):
	@$$(MAKE) -C $$(PLUGINS_DIR)/$(1)
endef
$(foreach p,$(ALL_PLUGIN_NAMES),$(eval $(call plugin_delegation,$(p))))

.PHONY: help all test lint fix typecheck clean prune-plugin-cache status validate-all plugin-check check-examples docs-sync-check graph demo verify-deferred-capture supply-chain-scan \
	test-ecosystem test-mods validate-plugins check-json-utils check-discussions writeback-discussions validate-skills analyze-skills shellcheck

# The plugin delegation rules above are generated with $(eval), so the first
# rule Make sees here is `abstract:`, not `all:`. Without this assignment a
# bare `make` ran `make -C plugins/abstract`, which under that plugin's own
# default goal is whatever python.mk declares first. Pin the goal explicitly;
# rule order cannot then decide it. Same fix as common.mk applies per plugin.
.DEFAULT_GOAL := help

# Aggregate target. Not the default: `.DEFAULT_GOAL` above selects `help`.
all: lint test ## Run lint and test across all plugins

help: ## Show this help message
	@echo ""
	@echo "Claude Night Market - Make Targets"
	@echo "==================================="
	@echo ""
	@echo "Root targets (run on ALL code, not just changed files):"
	@# Generated from the ## comments, so a new target cannot go missing
	@# from help the way `fix` did while lint failures pointed at it.
	@awk 'BEGIN {FS = ":[^#]*## "} /^[a-zA-Z][a-zA-Z0-9_-]*:[^=]*## / {printf "  %-24s %s\n", $$1, $$2}' $(firstword $(MAKEFILE_LIST))
	@echo ""
	@echo "Plugin delegation (run with 'make <plugin>-<target>'):"
	@echo "  Detected plugins: $(ALL_PLUGIN_NAMES)"
	@echo ""
	@echo "Examples:"
	@echo "  make abstract-help      Show abstract plugin targets"
	@echo "  make pensive-test       Run pensive tests"
	@echo "  make sanctum-lint       Run sanctum linting"
	@echo "  make egregore-check     Run egregore checks"
	@echo ""
	@echo "Or use 'make -C <plugin-dir> <target>' directly"

# Aggregate targets
# NOTE: These targets run on ALL code (not just changed files)
# For changed-files-only checks, use pre-commit hooks or run scripts with --changed
test: ## Run tests in all plugins AND the root ecosystem suite
	@./scripts/run-plugin-tests.sh --all
	@$(MAKE) --no-print-directory test-ecosystem

# run-plugin-tests.sh iterates plugins/*/ and never sees tests/. The root suite
# checks what no single plugin can: that every skill across every plugin states
# a trigger and a boundary, and that plugin packages still import from the repo
# root. It sat in no gate at all, so 75 of its assertions failed for months
# without anyone hearing about it. It is part of `make test` now.
#
# --extra dev, because the suite asserts on the toolchain the lint gates run:
# tests/test_ruff_does_not_format_markdown.py shells out to `python -m ruff`,
# and ruff is an optional extra that plain `uv run` does not install. Without
# it the tool was simply absent in CI, which reads as "ruff changed nothing"
# and passed one test vacuously while failing another with the wrong cause.
test-ecosystem: ## Run the root ecosystem suite (tests/): cross-plugin metadata gates
	@echo ""
	@echo ">>> Running root ecosystem tests (tests/)..."
	@./scripts/without-git-env.sh uv run --extra dev python -m pytest tests/ --tb=short --quiet

# A mod is a TypeScript module a plugin's hooks/hooks.json names under
# "modules". pytest and ruff never read it, so `claude plugin validate` and
# `claude plugin test` are its only gates. Two outcomes skip rather than
# fail, because neither is a plugin defect: no claude CLI on PATH, and the
# remote switch that turns installed mods off (`claude plugin test` then
# exits 1 saying "hooks modules are turned off").
test-mods: ## Validate and kit-test every plugin whose hooks.json declares "modules"
	@echo "=== Testing Plugin Mods ==="
	@mods=""; for hooks in $(sort $(wildcard $(PLUGINS_DIR)/*/hooks/hooks.json)); do \
		if grep -q '"modules"' "$$hooks"; then mods="$$mods $${hooks%/hooks/hooks.json}"; fi; \
	done; \
	echo "Plugins with mods:$$mods"; \
	if ! command -v claude >/dev/null 2>&1; then \
		echo "SKIP: claude CLI not on PATH; mods were not validated or tested"; \
		exit 0; \
	fi; \
	fail=0; for plugin in $$mods; do \
		echo ""; \
		echo ">>> $$plugin"; \
		claude plugin validate "$$plugin" || fail=1; \
		if out=$$(claude plugin test "$$plugin" 2>&1); then \
			printf '%s\n' "$$out"; \
		else \
			printf '%s\n' "$$out"; \
			case "$$out" in \
				*"hooks modules are turned off"*) echo "SKIP: mods are turned off in this process; $$plugin was not tested" ;; \
				*) fail=1 ;; \
			esac; \
		fi; \
	done; \
	exit $$fail

# `claude plugin validate` is the harness's own reading of a manifest,
# hooks.json and component frontmatter. Errors fail; warnings print.
validate-plugins: ## Run claude plugin validate on the marketplace and each plugin
	@echo "=== Validating Plugins ==="
	@if ! command -v claude >/dev/null 2>&1; then \
		echo "SKIP: claude CLI not on PATH; plugins were not validated"; \
		exit 0; \
	fi; \
	fail=0; claude plugin validate . || fail=1; \
	for manifest in $(sort $(wildcard $(PLUGINS_DIR)/*/.claude-plugin/plugin.json)); do \
		plugin=$${manifest%/.claude-plugin/plugin.json}; \
		echo ""; echo ">>> $$plugin"; \
		claude plugin validate "$$plugin" || fail=1; \
	done; \
	exit $$fail

lint: ## Check linting on all plugins without rewriting anything (see `fix`)
	@echo "=== Running Lint on ALL Code ==="
	@echo ""
	@echo ">>> Checking ruff format on plugins/..."
	@uv run ruff format --check --config pyproject.toml plugins/ || (echo "Ruff format check failed; run 'make fix'" && exit 1)
	@echo "Ruff format check passed"
	@echo ""
	@echo ">>> Running ruff check on plugins/..."
	@# No --config: ruff resolves each file against its own plugin's
	@# pyproject.toml, which extends the root floor. That yields the union
	@# of repo-wide and plugin-specific rules rather than the root subset.
	@# No --fix: a check that rewrites the tree cannot report the diff it
	@# was asked to find, so the mutating pair lives under `fix`.
	@uv run ruff check plugins/ || (echo "Ruff check failed; run 'make fix'" && exit 1)
	@echo "Ruff check passed"
	@echo ""
	@echo ">>> Running bandit security checks (production, then tests)..."
	@uv run bandit --quiet -c pyproject.toml -r . || (echo "Bandit failed" && exit 1)
	@uv run bandit --quiet -c bandit-tests.toml -r tests plugins/*/tests || (echo "Bandit (tests) failed" && exit 1)
	@echo "Bandit passed"
	@echo ""
	@$(MAKE) --no-print-directory shellcheck
	@echo ""
	@echo "=== Lint Complete (All Code Checked) ==="

# The house rule says "All shell scripts must pass scripts/shellcheck.sh".
# Until this target existed the gate appeared in no Makefile, no pre-commit
# hook and no CI workflow, so the sentence described nothing that ran.
shellcheck: ## Run shellcheck over every tracked .sh file
	@echo ">>> Running shellcheck on tracked shell scripts..."
	@sh scripts/shellcheck.sh

fix: ## Rewrite plugins/ with ruff format and ruff check --fix (the mutating pair)
	@uv run ruff format --config pyproject.toml plugins/
	@uv run ruff check --fix plugins/
	@uv run ruff format --config pyproject.toml plugins/

typecheck: ## Run type checking on all plugins (ALL code, not just changed)
	@./scripts/run-plugin-typecheck.sh --all

status: ## Show status of all plugins
	@echo "=== Plugin Status ==="
	@for plugin in $(ALL_PLUGINS); do \
		echo ""; \
		echo ">>> $$plugin:"; \
		$(MAKE) -C $$plugin status 2>/dev/null || echo "  (status unavailable)"; \
	done

prune-plugin-cache: ## Delete unreferenced plugin cache versions (DRY_RUN=1 to preview)
	@python3 scripts/prune_plugin_cache.py $(if $(DRY_RUN),--dry-run,)

clean: ## Clean all plugin artifacts
	@echo "Cleaning all plugins..."
	@fail=0; for plugin in $(ALL_PLUGINS); do \
		if [ -f "$$plugin/Makefile" ]; then \
			echo "Cleaning $$plugin..."; \
			$(MAKE) -C $$plugin clean || fail=1; \
		fi; \
	done; \
	echo "Done."; \
	exit $$fail

supply-chain-scan: ## Scan lockfiles for known compromised package versions and malicious artifacts
	@echo "=== Supply Chain Scan ==="
	@echo ""
	@python3 scripts/supply_chain_scan.py
	@echo ""
	@echo "=== Supply Chain Scan Complete ==="

validate-all: ## Validate all plugin structures
	@echo "=== Validating Plugin Structures ==="
	@fail=0; for plugin in $(ALL_PLUGINS); do \
		echo ""; \
		echo ">>> Validating $$plugin:"; \
		python3 plugins/abstract/scripts/validate_plugin.py $$plugin || fail=1; \
	done; exit $$fail

plugin-check: ## Run demo/dogfood checks across all plugins
	@echo "=== Running Plugin Checks (Dogfooding) ==="
	@fail=0; for plugin in $(ALL_PLUGINS); do \
		if [ -f "$$plugin/Makefile" ] && grep -q "^plugin-check:" "$$plugin/Makefile"; then \
			echo ""; \
			echo ">>> $$plugin:"; \
			$(TIMEOUT_180) $(MAKE) -C $$plugin plugin-check || { echo "  (plugin-check failed or timed out)"; fail=1; }; \
		else \
			echo "SKIP: $$plugin has no plugin-check target"; \
		fi; \
	done; \
	echo ""; \
	echo "=== All Plugin Checks Complete ==="; \
	exit $$fail

check-examples: ## Verify all plugins have proper examples
	@echo "=== Checking Plugin Examples ==="
	@python3 tests/integration/test_all_plugin_examples.py --report
	@echo ""
	@echo "=== Example Check Complete ==="

docs-sync-check: ## Verify capabilities docs match plugin registrations
	@bash scripts/capabilities-sync-check.sh

# A full build, not incremental: an incremental update diffs against HEAD
# and re-parses nothing on a clean tree. Runs in gauntlet's environment
# because a system python3 may lack tree-sitter. Run on each release.
graph: ## Re-parse every source file into the gauntlet code graph (.gauntlet/graph.db)
	@uv run --project plugins/gauntlet python plugins/gauntlet/scripts/graph_build.py .

check-json-utils: ## Verify inlined JSON utilities match scripts/shared/json_utils.sh
	@bash scripts/shared/check-json-utils-drift.sh

# Needs network and an authenticated `gh`, so it is not in `make test`
# or the pre-commit hook. Run it before a release, or after landing work
# that carries an Addresses-Discussion trailer.
check-discussions: ## Reconcile the Discussions board against the commit log
	@uv run python scripts/reconcile_discussions.py

writeback-discussions: ## Preview (dry run) resolution comments for trailered findings
	@uv run python scripts/reconcile_discussions.py --apply --dry-run
	@echo ""
	@echo "Dry run only. Re-run without --dry-run in the script to post:"
	@echo "  uv run python scripts/reconcile_discussions.py --apply"

# ---------- Skrills binary (plugin bin/ support, v2.1.91+) ----------

SKRILLS_REPO ?= $(HOME)/skrills
SKRILLS_BIN := plugins/abstract/bin/skrills
SKRILLS_VERSION_FILE := plugins/abstract/bin/.skrills-version

.PHONY: skrills-build skrills-install skrills-verify skrills-clean

# Record the installed binary's version and hash for skrills-verify. A
# binary that cannot print its version fails here rather than being
# recorded: build and install both end with this, so verify never
# compares against a hash from an earlier binary.
define SKRILLS_RECORD
@"$(SKRILLS_BIN)" --version | head -1 > "$(SKRILLS_VERSION_FILE)"
@$(SHA256) "$(SKRILLS_BIN)" | cut -d' ' -f1 >> "$(SKRILLS_VERSION_FILE)"
@echo "Recorded: $(SKRILLS_BIN) ($$(head -1 "$(SKRILLS_VERSION_FILE)"))"
endef

skrills-build: ## Build skrills from source (requires Rust toolchain)
	@if [ ! -d "$(SKRILLS_REPO)" ]; then \
		echo "Error: skrills repo not found at $(SKRILLS_REPO)"; \
		echo "Set SKRILLS_REPO=/path/to/skrills or clone it first"; \
		exit 1; \
	fi
	@command -v cargo >/dev/null 2>&1 || \
		{ echo "Error: cargo not found. Install the Rust toolchain: https://rustup.rs"; exit 1; }
	@echo "Building skrills..."
	@cargo build --manifest-path "$(SKRILLS_REPO)/Cargo.toml" --release -p skrills
	@cp "$(SKRILLS_REPO)/target/release/skrills" "$(SKRILLS_BIN)"
	@chmod +x "$(SKRILLS_BIN)"
	$(SKRILLS_RECORD)

skrills-install: ## Copy pre-built skrills binary to plugin bin/
	@if [ -x "$(SKRILLS_REPO)/target/release/skrills" ]; then \
		cp "$(SKRILLS_REPO)/target/release/skrills" "$(SKRILLS_BIN)"; \
		chmod +x "$(SKRILLS_BIN)"; \
		echo "Installed: $(SKRILLS_BIN)"; \
	elif command -v skrills >/dev/null 2>&1; then \
		cp "$$(command -v skrills)" "$(SKRILLS_BIN)"; \
		chmod +x "$(SKRILLS_BIN)"; \
		echo "Installed from PATH: $(SKRILLS_BIN)"; \
	else \
		echo "No skrills binary found. Run 'make skrills-build' or 'cargo install skrills'"; \
		exit 1; \
	fi
	$(SKRILLS_RECORD)

skrills-verify: ## Check the skrills binary still matches the hash recorded at build or install
	@if [ ! -f "$(SKRILLS_VERSION_FILE)" ]; then \
		echo "No version file. Run 'make skrills-build' first."; exit 1; \
	fi
	@expected=$$(tail -1 "$(SKRILLS_VERSION_FILE)"); \
	actual=$$($(SHA256) "$(SKRILLS_BIN)" | cut -d' ' -f1); \
	if [ "$$expected" = "$$actual" ]; then \
		echo "OK: hash matches ($$(head -1 $(SKRILLS_VERSION_FILE)))"; \
	else \
		echo "FAIL: hash mismatch (expected $$expected, got $$actual)"; exit 1; \
	fi

skrills-clean: ## Remove skrills binary from plugin bin/
	@rm -f "$(SKRILLS_BIN)" "$(SKRILLS_VERSION_FILE)"
	@echo "Cleaned: $(SKRILLS_BIN)"

# Validation with skrills fallback to Python
# The former fallback ran check_plugin_hooks.py, which validates no skill,
# and reported success. Without skrills there is nothing equivalent, so
# the target fails instead of passing unchecked.
validate-skills: ## Validate skills with skrills (fails without it; see skrills-build)
	@if [ -x "$(SKRILLS_BIN)" ]; then \
		$(SKRILLS_BIN) validate --skill-dir plugins --target claude; \
	elif command -v skrills >/dev/null 2>&1; then \
		skrills validate --skill-dir plugins --target claude; \
	else \
		echo "skrills not available: run 'make skrills-build' or install skrills" >&2; \
		exit 1; \
	fi

analyze-skills: ## Analyze skill token usage and dependencies (skrills or Python)
	@if [ -x "$(SKRILLS_BIN)" ]; then \
		$(SKRILLS_BIN) analyze --skill-dir plugins; \
	elif command -v skrills >/dev/null 2>&1; then \
		skrills analyze --skill-dir plugins; \
	else \
		echo "skrills not available, using Python fallback"; \
		uv run python scripts/generate_dependency_map.py; \
	fi

# ---------- ClawHub / OpenClaw export ----------

CLAWHUB_DIR := clawhub

.PHONY: clawhub-export clawhub-export-top clawhub-validate clawhub-stats clawhub-clean clawhub-publish tapes-subtitles
.PHONY: bridge-build bridge-clean a2a-cards a2a-list detect-framework cross-framework

clawhub-export: ## Export all skills to ClawHub/OpenClaw format
	@echo "=== Exporting skills to ClawHub format ==="
	@uv run python scripts/clawhub_export.py --output $(CLAWHUB_DIR)
	@uv run python scripts/clawhub_export.py --validate --output $(CLAWHUB_DIR)
	@echo "=== Export complete and validated ==="

clawhub-export-top: ## Export top 20 most marketable skills to ClawHub
	@echo "=== Exporting top 20 skills to ClawHub format ==="
	@uv run python scripts/clawhub_export.py --output $(CLAWHUB_DIR) --top 20
	@uv run python scripts/clawhub_export.py --validate --output $(CLAWHUB_DIR)
	@echo "=== Export complete and validated ==="

clawhub-validate: ## Validate existing ClawHub export
	@uv run python scripts/clawhub_export.py --validate --output $(CLAWHUB_DIR)

clawhub-stats: ## Show skill export statistics
	@uv run python scripts/clawhub_export.py --stats

clawhub-clean: ## Remove ClawHub export directory
	@rm -rf $(CLAWHUB_DIR)
	@echo "Cleaned $(CLAWHUB_DIR)/"

clawhub-publish: ## Publish the next batch of exported skills to ClawHub (ARGS=--status, --retry-failed, --batch-size N)
	@./scripts/clawhub-batch-publish.sh $(ARGS)

tapes-subtitles: ## Burn the narration band onto assets/gifs/skills-showcase.gif after a VHS re-record
	@bash assets/tapes/add-subtitles.sh

bridge-build: clawhub-export ## Build OpenClaw bridge plugin from export
	@echo "=== Building OpenClaw bridge plugin ==="
	@uv run python scripts/build_bridge.py
	@echo "=== Bridge plugin ready at bridge/openclaw/ ==="

bridge-clean: ## Clean bridge plugin skills
	@rm -rf bridge/openclaw/skills bridge/a2a
	@echo "Cleaned bridge/"

a2a-cards: ## Generate A2A agent cards for cross-framework discovery
	@echo "=== Generating A2A agent cards ==="
	@uv run python scripts/a2a_cards.py --output bridge/a2a/
	@echo "=== A2A cards ready at bridge/a2a/ ==="

a2a-list: ## List agents available for A2A card generation
	@uv run python scripts/a2a_cards.py --list

detect-framework: ## Detect active agentic framework
	@uv run python scripts/framework_detect.py

cross-framework: clawhub-export bridge-build a2a-cards ## Build all cross-framework artifacts
	@echo ""
	@echo "=== Cross-Framework Build Complete ==="
	@echo "  ClawHub export: clawhub/ ($$(find clawhub -name '*.json' 2>/dev/null | wc -l | tr -d ' ') skills)"
	@echo "  OpenClaw bridge: bridge/openclaw/ (plugin ready)"
	@echo "  A2A agent cards: bridge/a2a/ ($$(find bridge/a2a -name '*.json' 2>/dev/null | wc -l | tr -d ' ') agents)"
	@echo ""
	@uv run python scripts/framework_detect.py

verify-deferred-capture:  ## Verify all deferred_capture.py wrappers conform to leyline contract
	@echo "Verifying deferred_capture.py compliance..."
	@# The wrapper's own exit status is checked before its JSON. Piped,
	@# a wrapper exiting 1 still printed a status key and passed.
	@for plugin in sanctum attune imbue pensive abstract egregore; do \
		echo "  $$plugin..."; \
		out=$$(python3 plugins/$$plugin/scripts/deferred_capture.py \
			--title "Test: compliance" \
			--source test \
			--context "Automated compliance check" \
			--dry-run) || { echo "  FAIL: $$plugin exited nonzero"; exit 1; }; \
		printf '%s' "$$out" | python3 -c "import json,sys; d=json.load(sys.stdin); assert 'status' in d, 'Missing status field'" \
		|| { echo "  FAIL: $$plugin"; exit 1; }; \
	done
	@echo "All wrappers compliant."

demo: ## Demonstrate Claude Night Market capabilities
	@echo "=== Claude Night Market Demo ==="
	@echo ""
	@echo "Installed Plugins:"
	@for plugin in $(ALL_PLUGINS); do \
		name=$$(basename $$plugin); \
		desc=$$(head -5 $$plugin/.claude-plugin/plugin.json 2>/dev/null | { grep '"description"' || true; } | cut -d'"' -f4 | head -c 50); \
		echo "  - $$name: $$desc..."; \
	done
	@echo ""
	@echo "Quick Commands:"
	@echo "  make help           - Show all available targets"
	@echo "  make status         - Show plugin status overview"
	@echo "  make plugin-check   - Run all plugin self-tests"
	@echo "  make test           - Run tests across all plugins"
	@echo "  make lint           - Run linting across all plugins"
	@echo ""
	@echo "Per-Plugin Commands:"
	@echo "  make <plugin>-help  - Show plugin-specific targets"
	@echo "  make <plugin>-test  - Run plugin tests"
	@echo ""
	@echo "Example: make abstract-help"
