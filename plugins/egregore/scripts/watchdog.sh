#!/usr/bin/env bash
# egregore-watchdog.sh
#
# Checks if egregore needs relaunching. Run via launchd or
# systemd timer every 5 minutes. Pure shell, no network calls,
# fully auditable.
# Usage: watchdog.sh [-h] [-x|-t]
set -euo pipefail

# The agent CLI the relaunch starts. Claude Code unless
# EGREGORE_AGENT_CMD or agent.relaunch_command in config.json names
# another; resolve_agent fills these in.
AGENT_BIN="claude"
AGENT_CMD=()

XTRACE=0

# The plugin is installed on its own, so the repository's
# scripts/logging.sh is not on disk beside it. This is the same
# interface at level 1: informational output on stdout, errors on
# stderr, and no bare echo anywhere.
log() {
  _log_level=1
  case "${1:-}" in
    [0-9])
      _log_level="${1}"
      shift
      ;;
  esac
  case "${_log_level}" in
    4 | 5) printf '[ERROR] %s\n' "${*}" >&2 ;;
    2 | 3) printf '[WARN]  %s\n' "${*}" >&2 ;;
    *) printf '[INFO]  %s\n' "${*}" ;;
  esac
}

# The watchdog's record of each tick. A timer runs it unattended, so
# this file is what an operator reads; its timestamped format is kept.
wlog() { printf '%s: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${*}" >>"${LOG}"; }

usage() {
  log "Usage: watchdog.sh [-h] [-x|-t]"
  printf '  -h          Show this help and exit (exit 0)\n'
  printf '  -x, -t      Enable xtrace (set -x) for debugging\n'
  printf '\nEnvironment overrides:\n'
  printf '  EGREGORE_DIR        (default: .egregore)\n'
  printf '  EGREGORE_AGENT_CMD  agent command line, quotes honored; the\n'
  printf '                      prompt is appended last\n'
  printf '                      (default: Claude Code, print mode, JSON output)\n'
}

# Resolved once, absolute: the relaunch below cds into the manifest's
# project_dir, and a relative pid file would then be written under the
# timer's working directory and checked under another.
resolve_paths() {
  EGREGORE_DIR="$(cd "${EGREGORE_DIR:-.egregore}" 2>/dev/null && pwd || printf '%s' "${EGREGORE_DIR:-.egregore}")"
  MANIFEST="${EGREGORE_DIR}/manifest.json"
  BUDGET="${EGREGORE_DIR}/budget.json"
  PIDFILE="${EGREGORE_DIR}/pid"
  LOG="${EGREGORE_DIR}/watchdog.log"
  RELAUNCH_STATE="${EGREGORE_DIR}/relaunch-state"
  CONFIG="${EGREGORE_DIR}/config.json"
  readonly EGREGORE_DIR MANIFEST BUDGET PIDFILE LOG RELAUNCH_STATE CONFIG
}

# Fills AGENT_CMD from EGREGORE_AGENT_CMD (split like a shell line,
# nothing expanded) or from the agent.relaunch_command list in
# config.json. A timer's unit sets only PATH, so the config file is how an
# unattended relaunch learns the agent. When neither is set the relaunch
# starts Claude Code; one that is set and unusable stops the tick, because
# the operator chose another agent.
resolve_agent() {
  _ra_line="${EGREGORE_AGENT_CMD:-}"
  if [ -n "${_ra_line//[[:space:]]/}" ]; then
    # xargs applies the quoting rules and expands nothing. The x keeps an
    # empty word from being lost with the trailing newlines.
    if ! _ra_words="$(printf '%s\n' "${_ra_line}" | xargs printf 'x%s\n' 2>/dev/null)"; then
      wlog "ERROR: EGREGORE_AGENT_CMD cannot be split into words (unclosed quote?); not relaunching"
      exit 1
    fi
    while IFS= read -r _ra_word; do
      AGENT_CMD+=("${_ra_word#x}")
    done <<WORDS
${_ra_words}
WORDS
  elif [ -e "${CONFIG}" ] && command -v jq >/dev/null 2>&1; then
    # Same rule as AgentConfig in scripts/config.py. -s because jq reads
    # an empty file as no input at all and exits 0.
    if ! _ra_words="$(jq -rs '
      if length == 1 then .[0].agent.relaunch_command else error("not one JSON value") end
      | if . == null then []
        elif type == "array" and all(type == "string") and .[0] != "" then .
        else error("wrong type") end
      | @sh' "${CONFIG}" 2>&1)"; then
      wlog "ERROR: agent.relaunch_command in ${CONFIG} is not a list of strings (${_ra_words}); not relaunching"
      exit 1
    fi
    # @sh single-quotes every word, so eval only rebuilds the list.
    eval "AGENT_CMD=(${_ra_words})"
  fi
  if [ "${#AGENT_CMD[@]}" -gt 0 ]; then
    AGENT_BIN="${AGENT_CMD[0]}"
  fi
}

# Reports to the watchdog log, not stderr: nobody reads a timer's
# stderr, and the log is where every other refusal is recorded.
depcheck() {
  _dc_missing=""
  for _dc_util in jq "${AGENT_BIN}"; do
    command -v "${_dc_util}" >/dev/null 2>&1 || _dc_missing="${_dc_missing} ${_dc_util}"
  done
  case "${_dc_missing}" in
    "") return 0 ;;
  esac
  wlog "ERROR: not on PATH, not relaunching:${_dc_missing}"
  return 1
}

# Exits 0 when the cooldown in budget.json has not yet passed.
check_cooldown() {
  [ -f "${BUDGET}" ] || return 0
  if ! cooldown=$(jq -r '.cooldown_until // empty' "${BUDGET}" 2>/dev/null); then
    wlog "ERROR: ${BUDGET} does not parse; cooldown unknown, not relaunching"
    exit 1
  fi
  case "${cooldown}" in
    "") return 0 ;;
  esac
  now=$(date +%s)
  # A cooldown that does not parse is unknown, not over: relaunching into
  # an unexpired limit is what the cooldown exists to prevent.
  case "$(uname)" in
    Darwin)
      # cooldown_until is always written in UTC. BSD date -j reads the
      # wall-clock fields in the local zone and cannot parse the
      # "+00:00" offset, so parse the first 19 characters as UTC.
      until_ts=$(TZ=UTC date -jf "%Y-%m-%dT%H:%M:%S" "${cooldown:0:19}" +%s 2>/dev/null) || until_ts=""
      ;;
    *)
      until_ts=$(date -d "${cooldown}" +%s 2>/dev/null) || until_ts=""
      ;;
  esac
  case "${until_ts}" in
    "" | *[!0-9]*)
      wlog "ERROR: cooldown_until '${cooldown}' does not parse; not relaunching"
      exit 1
      ;;
  esac
  if [ "${now}" -lt "${until_ts}" ]; then
    wlog "In cooldown until ${cooldown}, waiting"
    exit 0
  fi
}

# Prints a mark for a pid's start, which a later process given the same pid
# does not share. Linux counts clock ticks since boot, because the start
# time ps prints there moves whenever the wall clock is stepped. Elsewhere
# ps prints the start time. start_mark in session_identity.py computes the
# same value.
start_mark() {
  case "$(uname)" in
    Linux)
      # The command name in field 2 may hold spaces, so count from its ")".
      _sm_stat="$(cat "/proc/${1}/stat" 2>/dev/null)" || return 0
      read -r -a _sm_fields <<<"${_sm_stat##*) }"
      printf '%s %s\n' "$(cat /proc/sys/kernel/random/boot_id)" "${_sm_fields[19]}"
      ;;
    *) TZ=UTC LC_ALL=C ps -p "${1}" -o lstart= 2>/dev/null || return 0 ;;
  esac
}

# Exits 0 when the word names claude: its basename starts with claude, or
# it sits under a claude/versions/ directory, where the native installer
# keeps binaries named after their version.
names_claude() {
  case "${1##*/}" in
    claude*) return 0 ;;
  esac
  case "${1}" in
    */claude/versions/*) return 0 ;;
  esac
  return 1
}

# Exits 0 when the recorded session is still alive. A pidfile survives a
# reboot, and by then its pid may name any process.
#
# The watchdog writes the start mark as the pidfile's second line, and that
# settles it whatever the process is called: a launcher such as env or npx
# gives ps another name than the configured one.
#
# A pidfile with no mark was written by the SessionStart hook, so its pid
# counts only when it is claude. Only the program and its first operand are
# consulted: an npm install runs `node /path/to/claude`, and the native
# installer runs a version-named binary ps reports as e.g. 2.1.346. A
# claude path later in the arguments says nothing about the process.
check_running() {
  [ -f "${PIDFILE}" ] || return 0
  pid="$(sed -n 1p "${PIDFILE}")"
  mark="$(sed -n 2p "${PIDFILE}")"
  if ! kill -0 "${pid}" 2>/dev/null; then
    wlog "Stale pid ${pid} detected (crash). Cleaning up."
  elif [ -n "${mark}" ]; then
    if [ "$(start_mark "${pid}")" = "${mark}" ]; then
      exit 0 # session alive
    fi
    wlog "pid ${pid} is alive but is not the agent launched here: the pid was reused. Cleaning up."
  else
    # The pid can exit between kill -0 and ps; under set -e a failed ps
    # would abort the tick with no log line.
    comm="$(ps -p "${pid}" -o comm= 2>/dev/null)" || comm=""
    args="$(ps -ww -p "${pid}" -o args= 2>/dev/null)" || args=""
    read -r argv0 argv1 _ <<ARGS || true
${args}
ARGS
    for word in "${comm}" "${argv0:-}" "${argv1:-}"; do
      if [ -n "${word}" ] && names_claude "${word}"; then
        exit 0 # session alive
      fi
    done
    wlog "pid ${pid} is alive but is '${comm}', not claude: the pid was reused. Cleaning up."
  fi
  rm -f "${PIDFILE}"
}

# Exits 0 once EGREGORE_MAX_STALLED_RELAUNCHES sessions in a row left the
# manifest unchanged. The Stop hook bounds stalls per session, and each
# relaunch is a new session, so nothing else stops a stuck item from
# relaunching every tick. Editing the manifest resets the count.
check_progress() {
  max_stalled="${EGREGORE_MAX_STALLED_RELAUNCHES:-3}"
  # A session that ends on a usage limit records a new cooldown in
  # budget.json and leaves the manifest alone; that is not a stall.
  cooldown_mark=""
  [ -f "${BUDGET}" ] && cooldown_mark="$(jq -r '.cooldown_until // empty' "${BUDGET}" 2>/dev/null)"
  # Work items only: every session bumps session_count first thing, so a
  # checksum of the whole file changed on each relaunch and never stalled.
  items="$(jq -c '(.work_items // .items // [])' "${MANIFEST}" 2>/dev/null)"
  fingerprint="$(printf '%s' "${items}" | cksum) ${cooldown_mark}"
  stalled=0
  if [ -f "${RELAUNCH_STATE}" ]; then
    prior_fingerprint="$(sed -n 1p "${RELAUNCH_STATE}")"
    case "${prior_fingerprint}" in
      "${fingerprint}") stalled="$(sed -n 2p "${RELAUNCH_STATE}")" ;;
    esac
  fi
  case "${stalled}" in
    "" | *[!0-9]*) stalled=0 ;;
  esac
  if [ "${stalled}" -ge "${max_stalled}" ]; then
    wlog "Not relaunching: ${stalled} sessions ended without manifest progress. Change the manifest or delete ${RELAUNCH_STATE} to resume."
    exit 0
  fi
  printf '%s\n%s\n' "${fingerprint}" "$((stalled + 1))" >"${RELAUNCH_STATE}"
}

relaunch() {
  # Read project dir from manifest
  project_dir=$(jq -r '.project_dir' "${MANIFEST}" 2>/dev/null)
  case "${project_dir}" in
    "" | null)
      project_dir="$(pwd)"
      ;;
    *)
      if [ ! -d "${project_dir}" ]; then
        wlog "ERROR: project_dir '${project_dir}' from manifest does not exist; aborting relaunch"
        exit 1
      fi
      ;;
  esac

  wlog "Relaunching egregore session (${remaining} active items)"
  # Not a subshell: the session started below must run in project_dir.
  cd "${project_dir}" || {
    wlog "ERROR: cd to '${project_dir}' failed; aborting"
    exit 1
  }

  relaunch_prompt="${EGREGORE_DIR}/relaunch-prompt.md"
  if [ -f "${relaunch_prompt}" ]; then
    prompt_content="$(cat "${relaunch_prompt}")"
  elif [ "${#AGENT_CMD[@]}" -gt 0 ]; then
    # Another agent has no Skill() loader, so point it at the file.
    prompt_content="Egregore resuming. Read .egregore/manifest.json and follow ${PLUGIN_ROOT}/skills/summon-playbook/SKILL.md to continue the pipeline."
  else
    prompt_content="Egregore resuming. Read .egregore/manifest.json and invoke Skill(egregore:summon-playbook) to continue the pipeline."
  fi

  # </dev/null because hooks read stdin, and nohup leaves it attached to
  # nothing: each hook then stalls 3s and prints a warning onto the same
  # stream as the result, which corrupts it.
  if [ "${#AGENT_CMD[@]}" -gt 0 ]; then
    nohup "${AGENT_CMD[@]}" "${prompt_content}" </dev/null >>"${LOG}" 2>&1 &
  else
    # --output-format json because the default text format is swallowed
    # when the Stop hook blocks the stop, leaving no record of the run.
    nohup claude -p "${prompt_content}" --output-format json </dev/null >>"${LOG}" 2>&1 &
  fi
  printf '%s\n%s\n' "${!}" "$(start_mark "${!}")" >"${PIDFILE}"
  wlog "Launched with PID ${!}"
}

main() {
  # A timer passes no argv; unrecognized arguments are ignored.
  while [ "${#}" -gt 0 ]; do
    case "${1}" in
      *[uU][sS][aA][gG][eE] | *[hH][eE][lL][pP] | -h)
        usage
        exit 0
        ;;
      -x | -t) XTRACE=1 ;;
    esac
    shift
  done

  case "${XTRACE}" in
    1) set -x ;;
  esac

  resolve_paths
  PLUGIN_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

  # No manifest = nothing to do
  [ -f "${MANIFEST}" ] || exit 0

  # Check if work remains
  resolve_agent
  depcheck || exit 1

  # A manifest that does not parse is an error. Reading it as zero items
  # logged a truncated write as "No active work items".
  # Same rule as hooks/_manifest_utils.py ACTIVE_STATUSES and get_items;
  # tests/test_active_status_parity.py holds the two to one answer.
  if ! remaining=$(jq '[(.work_items // .items // [])[] | select(.status == "active" or .status == "paused" or .status == "pending")] | length' "${MANIFEST}" 2>/dev/null); then
    wlog "ERROR: ${MANIFEST} does not parse; not relaunching"
    exit 1
  fi
  case "${remaining}" in
    0)
      wlog "No active work items, exiting"
      exit 0
      ;;
  esac

  check_cooldown
  check_running
  check_progress
  relaunch
}

main "$@"
