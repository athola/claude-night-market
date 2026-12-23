# shellcheck shell=bash
# Helpers shared by run-plugin-lint.sh, run-plugin-typecheck.sh and
# run-plugin-tests.sh. Sourced after logging.sh. The caller sets the
# PASSED_PLUGINS, SKIPPED_PLUGINS and FAILED_PLUGINS arrays and runs
# these from PROJECT_ROOT.
#
# Each runner argument is the name of a function that takes one plugin
# directory. It is called with `|| true` so one failing plugin does not
# stop the loop. The runner records the outcome in the arrays.
#
# PLUGIN_JOBS=N runs N plugins at once (default 1, in series). Each job's
# output is held and replayed in plugin order, so the log reads the same.
# PLUGIN_TIMEOUT_S bounds each command a runner wraps in plugin_timeout
# (default 1800 s, 0 for none).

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

# plugin_timeout CMD...: run CMD, stopped after PLUGIN_TIMEOUT_S seconds
# with exit 124. Without timeout(1), as on stock macOS, CMD runs unbounded.
plugin_timeout() {
  local limit="${PLUGIN_TIMEOUT_S:-1800}"
  case "${limit}" in
    0)
      "$@"
      return
      ;;
  esac
  if ! command -v timeout >/dev/null 2>&1; then
    "$@"
    return
  fi
  # timeout(1) puts CMD in a process group of its own so it can kill the
  # whole tree when the limit passes. That group is not the terminal's
  # foreground group, so Ctrl-C reached only this shell, which saw CMD
  # finish and went on. Run it in the background, pass either signal on
  # as TERM (timeout relays it to its group), then die of the signal that
  # arrived so every caller stops too. INT is not passed on as INT,
  # because bash starts a background job with SIGINT ignored and not
  # every timeout resets that. --foreground would keep Ctrl-C working but
  # stop timeout killing CMD's children, which is the case it is for.
  local tpid rc caught="" prev_int prev_term
  prev_int=$(trap -p INT)
  prev_term=$(trap -p TERM)
  timeout --kill-after=30 "${limit}" "$@" &
  tpid=$!
  trap 'caught=INT; kill -TERM "${tpid}" 2>/dev/null || true' INT
  trap 'caught=TERM; kill -TERM "${tpid}" 2>/dev/null || true' TERM
  while :; do
    rc=0
    wait "${tpid}" || rc=$?
    kill -0 "${tpid}" 2>/dev/null || break
  done
  eval "${prev_int:-trap - INT}"
  eval "${prev_term:-trap - TERM}"
  if [ -n "${caught}" ]; then
    trap - "${caught}"
    # $$ names the top-level shell inside a subshell, and BASHPID needs
    # bash 4. The parent of a child sh is this shell at any depth.
    kill -s "${caught}" "$(exec sh -c 'echo "${PPID}"')"
  fi
  return "${rc}"
}

# timed_out STATUS: true when plugin_timeout stopped the command, which
# exits 124 on TERM and 137 when it had to send KILL.
timed_out() {
  [ "${1}" -eq 124 ] || [ "${1}" -eq 137 ]
}

# _kill_tree PID: TERM PID and every descendant, children first, so none
# is reparented out of reach before it is signalled.
_kill_tree() {
  local child
  if command -v pgrep >/dev/null 2>&1; then
    for child in $(pgrep -P "${1}" 2>/dev/null); do
      _kill_tree "${child}"
    done
  fi
  kill -TERM "${1}" 2>/dev/null || true
}

# _save_outcomes FILE_PREFIX P S F: write the entries each outcome array
# gained past the base lengths P, S and F, one entry per line.
_save_outcomes() {
  printf '%s\n' ${PASSED_PLUGINS[@]+"${PASSED_PLUGINS[@]:${2}}"} >"${1}.passed"
  printf '%s\n' ${SKIPPED_PLUGINS[@]+"${SKIPPED_PLUGINS[@]:${3}}"} >"${1}.skipped"
  printf '%s\n' ${FAILED_PLUGINS[@]+"${FAILED_PLUGINS[@]:${4}}"} >"${1}.failed"
}

# _load_outcomes FILE_PREFIX: append what _save_outcomes wrote.
_load_outcomes() {
  local entry
  while IFS= read -r entry; do
    if [ -n "${entry}" ]; then PASSED_PLUGINS+=("${entry}"); fi
  done <"${1}.passed"
  while IFS= read -r entry; do
    if [ -n "${entry}" ]; then SKIPPED_PLUGINS+=("${entry}"); fi
  done <"${1}.skipped"
  while IFS= read -r entry; do
    if [ -n "${entry}" ]; then FAILED_PLUGINS+=("${entry}"); fi
  done <"${1}.failed"
}

# run_dirs RUNNER DIR...: run RUNNER on each DIR, PLUGIN_JOBS at a time.
# Jobs run in batches of PLUGIN_JOBS, because `wait -n` needs bash 4.3.
run_dirs() {
  local runner="${1}" jobs="${PLUGIN_JOBS:-1}" dir work count=0 index=0
  local pids=()
  shift
  case "${jobs}" in
    "" | *[!0-9]* | 0) jobs=1 ;;
  esac
  if [ "${jobs}" -le 1 ] || [ "${#}" -le 1 ]; then
    for dir in "$@"; do
      "${runner}" "${dir}" || true
    done
    return 0
  fi

  # A job starts with the parent's arrays and saves only what it adds.
  local base_p="${#PASSED_PLUGINS[@]}" base_s="${#SKIPPED_PLUGINS[@]}"
  local base_f="${#FAILED_PLUGINS[@]}"
  work=$(mktemp -d)
  # Background jobs start with SIGINT ignored, so on Ctrl-C they ran on
  # after this shell exited and left the work directory behind.
  trap '_stop_jobs INT' INT
  trap '_stop_jobs TERM' TERM
  for dir in "$@"; do
    count=$((count + 1))
    (
      # A job's command dies of the terminal's SIGINT, and the runner
      # would go on to its next step; stop at that step instead.
      trap 'exit 130' INT
      trap 'exit 143' TERM
      "${runner}" "${dir}" >"${work}/${count}.log" 2>&1 || true
      _save_outcomes "${work}/${count}" "${base_p}" "${base_s}" "${base_f}"
      if declare -F _cleanup_temp >/dev/null; then
        _cleanup_temp
      fi
    ) &
    pids+=("$!")
    if [ "${#pids[@]}" -ge "${jobs}" ]; then
      wait "${pids[@]}" || true
      pids=()
    fi
  done
  wait || true

  while [ "${index}" -lt "${count}" ]; do
    index=$((index + 1))
    cat "${work}/${index}.log"
    _load_outcomes "${work}/${index}"
  done
  trap - INT TERM
  rm -r "${work}"
}

# _stop_jobs SIGNAL: end run_dirs' jobs and their trees, remove the work
# directory, then die of SIGNAL. Reads run_dirs' pids and work locals.
_stop_jobs() {
  local pid
  trap '' INT TERM
  for pid in ${pids[@]+"${pids[@]}"}; do
    _kill_tree "${pid}"
  done
  wait 2>/dev/null || true
  rm -rf "${work}"
  trap - INT TERM
  kill -s "${1}" "$(exec sh -c 'echo "${PPID}"')"
}

# run_each_plugin RUNNER: run RUNNER on every plugin under plugins/.
run_each_plugin() {
  local runner="${1}" plugin_dir dirs=()
  for plugin_dir in plugins/*/; do
    if is_plugin_dir "${plugin_dir}"; then
      dirs+=("${plugin_dir}")
    fi
  done
  run_dirs "${runner}" ${dirs[@]+"${dirs[@]}"}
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

  local dirs=()
  while IFS= read -r plugin_dir; do
    if [ -d "${plugin_dir}" ]; then
      dirs+=("${plugin_dir}")
    fi
  done <<<"${changed_plugins}"
  run_dirs "${runner}" ${dirs[@]+"${dirs[@]}"}
}

# run_named_plugins RUNNER NAME...: run RUNNER on plugins/NAME for each
# NAME. A name with no directory is logged and counted as failed.
run_named_plugins() {
  local runner="${1}" plugin_name plugin_dir dirs=()
  shift
  for plugin_name in "$@"; do
    plugin_dir="plugins/${plugin_name}"
    if [ -d "${plugin_dir}" ]; then
      dirs+=("${plugin_dir}")
    else
      log "✗ Plugin not found: ${plugin_name}"
      FAILED_PLUGINS+=("${plugin_name}")
    fi
  done
  run_dirs "${runner}" ${dirs[@]+"${dirs[@]}"}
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
