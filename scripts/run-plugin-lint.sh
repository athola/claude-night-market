#!/usr/bin/env bash
# Run linting for specified plugins or all plugins
#
# Usage:
#   ./scripts/run-plugin-lint.sh [plugin1] [plugin2] ...
#   ./scripts/run-plugin-lint.sh --all
#   ./scripts/run-plugin-lint.sh --changed (runs linting for plugins with changes)

set -euo pipefail

# A bare name (`bash run-plugin-lint.sh` from inside scripts/) has no
# slash for `${0%/*}` to strip, so it would come back unchanged.
case "${0}" in
  */*) MYDIR="${0%/*}" ;;
  *) MYDIR="." ;;
esac
readonly MYDIR

# shellcheck source=scripts/logging.sh
. "${MYDIR%/}/logging.sh"
# shellcheck source=scripts/plugin_runner.sh
. "${MYDIR%/}/plugin_runner.sh"

PROJECT_ROOT="$(cd "${MYDIR%/}/.." && pwd)"
readonly PROJECT_ROOT

readonly REQUIRED_DEPENDENCIES="uv make"
XTRACE=0

# A check that rewrites the tree hides the diff it exists to report, so
# --fix is opt-in. check-all-quality.sh forwards it when asked.
# An array rather than a string, so the optional flag is passed as one
# argument without relying on word-splitting an unquoted expansion.
#
# Expanded as ${LINT_FIX[@]+"${LINT_FIX[@]}"} rather than "${LINT_FIX[@]}":
# under `set -u`, bash 3.2 (stock macOS /bin/bash) reports
# "LINT_FIX[@]: unbound variable" for an empty array, which is the common
# case here since --fix is off by default.
LINT_FIX=()

FAILED_PLUGINS=()
PASSED_PLUGINS=()
SKIPPED_PLUGINS=()

usage() {
  log "Usage: scripts/run-plugin-lint.sh [-h] [-x|-t] [--fix] [--all | --changed | PLUGIN...]"
  printf '  -h          Show this help and exit (exit 0)\n'
  printf '  -x, -t      Enable xtrace (set -x) for debugging\n'
  printf '  --fix       Let ruff rewrite the tree (off by default)\n'
  printf '  --all       Lint every plugin (default when no argument is given)\n'
  printf '  --changed   Lint only plugins with staged changes\n'
  printf '  PLUGIN...   Lint the named plugins under plugins/\n'
}

run_plugin_lint() {
  local plugin_dir="${1}"
  local plugin_name
  plugin_name="${plugin_dir%/}"
  plugin_name="${plugin_name##*/}"

  log "Linting ${plugin_name}..."

  # Check if plugin has source code: src/, scripts/, or hook modules only
  # (cartograph's code is all in hooks/).
  if [ ! -d "${plugin_dir}/src" ] && [ ! -d "${plugin_dir}/scripts" ] &&
    ! compgen -G "${plugin_dir}/hooks/*.py" >/dev/null; then
    log "  ⊘ No Python source code"
    SKIPPED_PLUGINS+=("${plugin_name}")
    return 0
  fi

  # Check if plugin has Makefile with lint target. `make lint` takes no
  # fix flag, so --fix goes to the ruff path below instead.
  if [ -f "${plugin_dir}/Makefile" ] && [ ${#LINT_FIX[@]} -eq 0 ]; then
    if grep -q "^lint:" "${plugin_dir}/Makefile" 2>/dev/null; then
      # Run using Makefile - capture exit code separately to avoid pipeline masking
      local lint_output lint_exit=0
      lint_output=$(cd "${plugin_dir}" && make lint 2>&1) || lint_exit=${?}
      # Filter make noise when displaying
      printf '%s\n' "${lint_output}" | grep -v "^make\[" || true
      case "${lint_exit}" in
        0)
          log "  ✓ Linting passed"
          PASSED_PLUGINS+=("${plugin_name}")
          return 0
          ;;
        *)
          log "  ✗ Linting failed"
          FAILED_PLUGINS+=("${plugin_name}")
          return 1
          ;;
      esac
    fi
  fi

  # Fallback: Run ruff directly
  if [ -f "${plugin_dir}/pyproject.toml" ] && grep -q "ruff" "${plugin_dir}/pyproject.toml" 2>/dev/null; then
    if (cd "${plugin_dir}" && uv run ruff check . ${LINT_FIX[@]+"${LINT_FIX[@]}"} 2>&1); then
      log "  ✓ Linting passed"
      PASSED_PLUGINS+=("${plugin_name}")
      return 0
    else
      log "  ✗ Linting failed"
      FAILED_PLUGINS+=("${plugin_name}")
      return 1
    fi
  fi

  # No lint configuration found - use global ruff
  if command -v ruff &>/dev/null; then
    if ruff check "${plugin_dir}" ${LINT_FIX[@]+"${LINT_FIX[@]}"} --config pyproject.toml 2>&1; then
      log "  ✓ Linting passed"
      PASSED_PLUGINS+=("${plugin_name}")
      return 0
    else
      log "  ✗ Linting failed"
      FAILED_PLUGINS+=("${plugin_name}")
      return 1
    fi
  fi

  log "  ⊘ No lint configuration"
  SKIPPED_PLUGINS+=("${plugin_name}")
  return 0
}

# Runs from PROJECT_ROOT (main enters it in a subshell), so every plugin
# path below is relative to the repository root.
run_selected() {
  local changed_files
  case "${1:-}" in
    "" | --all)
      # Run all plugin linting
      banner "Running Linting Across All Plugins"

      run_each_plugin run_plugin_lint
      ;;
    --changed)
      # Run linting for plugins with staged changes
      banner "Running Linting for Changed Plugins"

      # Get list of changed files
      changed_files=$(git diff --cached --name-only --diff-filter=ACMR 2>/dev/null || :)

      case "${changed_files}" in
        "")
          log "No staged changes found"
          exit 0
          ;;
      esac

      run_changed_plugins run_plugin_lint "${changed_files}"
      ;;
    *)
      # Run linting for specified plugins
      banner "Running Linting for Specified Plugins"

      run_named_plugins run_plugin_lint "$@"
      ;;
  esac

  report_summary "Linting Summary" "ERROR: Linting failed!" "All linting checks passed!"
}

main() {
  local arg
  local positional=()
  for arg in "$@"; do
    case "${arg}" in
      -h | *[uU][sS][aA][gG][eE] | *[hH][eE][lL][pP])
        usage
        exit 0
        ;;
      -x | -t) XTRACE=1 ;;
      --fix) LINT_FIX=(--fix) ;;
      *) positional+=("${arg}") ;;
    esac
  done
  set -- "${positional[@]+"${positional[@]}"}"

  case "${XTRACE}" in
    1) set -x ;;
  esac

  depcheck "${REQUIRED_DEPENDENCIES}" || exit 1
  # The subshell scopes the cd; its exit status is the script's.
  (cd "${PROJECT_ROOT}" && run_selected "$@")
}

main "$@"
