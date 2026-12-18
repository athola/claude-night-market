# shellcheck shell=bash
# Helpers shared by run-plugin-lint.sh, run-plugin-typecheck.sh and
# run-plugin-tests.sh. Sourced after logging.sh. The caller sets the
# PASSED_PLUGINS, SKIPPED_PLUGINS and FAILED_PLUGINS arrays and runs
# these from PROJECT_ROOT.
#
# Each runner argument is the name of a function that takes one plugin
# directory. It is called with `|| true` so one failing plugin does not
# stop the loop. The runner records the outcome in the arrays.

# depcheck "UTILITY...": return 1, logging the missing ones, unless every
# space-separated utility is on PATH.
depcheck() {
  local missing="" utility
  for utility in ${1}; do
    command -v "${utility}" >/dev/null 2>&1 ||
      missing="${missing:+"${missing} "}${utility}"
  done
  case "${missing}" in
    "") return 0 ;;
  esac
  log 5 "Required utilities not found: ${missing}"
  return 1
}

# A plugin is what carries a manifest, not whatever happens to sit in plugins/.
# The bare plugins/*/ glob also matched the gitignored plugins/__pycache__ left
# behind by a root-level pytest run, and the loop dutifully announced
# "Testing __pycache__...".
is_plugin_dir() {
  local dir="${1}"
  [ -f "${dir}/.claude-plugin/plugin.json" ] || [ -f "${dir}/openpackage.yml" ]
}

# run_each_plugin RUNNER: run RUNNER on every plugin under plugins/.
run_each_plugin() {
  local runner="${1}" plugin_dir
  for plugin_dir in plugins/*/; do
    if is_plugin_dir "${plugin_dir}"; then
      "${runner}" "${plugin_dir}" || true
    fi
  done
}

# run_changed_plugins RUNNER PATHS: run RUNNER on each plugin directory
# named in the newline-separated PATHS. Exits 0 when PATHS touch no plugin.
run_changed_plugins() {
  local runner="${1}" changed_plugins plugin_dir
  # grep exits 1 on no match; under pipefail that would end the script.
  changed_plugins=$(printf '%s\n' "${2}" | { grep "^plugins/" || :; } | cut -d/ -f1-2 | sort -u)

  case "${changed_plugins}" in
    "")
      log "No plugin changes detected"
      exit 0
      ;;
  esac

  while IFS= read -r plugin_dir; do
    if [ -d "${plugin_dir}" ]; then
      "${runner}" "${plugin_dir}" || true
    fi
  done <<<"${changed_plugins}"
}

# run_named_plugins RUNNER NAME...: run RUNNER on plugins/NAME for each
# NAME. A name with no directory is logged and counted as failed.
run_named_plugins() {
  local runner="${1}" plugin_name plugin_dir
  shift
  for plugin_name in "$@"; do
    plugin_dir="plugins/${plugin_name}"
    if [ -d "${plugin_dir}" ]; then
      "${runner}" "${plugin_dir}" || true
    else
      log "✗ Plugin not found: ${plugin_name}"
      FAILED_PLUGINS+=("${plugin_name}")
    fi
  done
}

# report_summary TITLE FAILURE_LINE SUCCESS_LINE: print the outcome
# arrays under a TITLE banner, then exit 1 if any plugin failed, else 0.
report_summary() {
  banner "${1}"

  if [ ${#PASSED_PLUGINS[@]} -gt 0 ]; then
    log "✓ Passed (${#PASSED_PLUGINS[@]}): ${PASSED_PLUGINS[*]}"
  fi

  if [ ${#SKIPPED_PLUGINS[@]} -gt 0 ]; then
    log "⊘ Skipped (${#SKIPPED_PLUGINS[@]}): ${SKIPPED_PLUGINS[*]}"
  fi

  if [ ${#FAILED_PLUGINS[@]} -gt 0 ]; then
    log "✗ Failed (${#FAILED_PLUGINS[@]}): ${FAILED_PLUGINS[*]}"
    log "${2}"
    exit 1
  fi

  log "${3}"
  exit 0
}
