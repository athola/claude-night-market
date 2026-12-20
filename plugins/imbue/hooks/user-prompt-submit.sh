#!/usr/bin/env bash
# UserPromptSubmit hook for imbue plugin - ongoing scope-guard monitoring
# Checks branch thresholds periodically and warns when approaching limits

set -euo pipefail

readonly EMPTY_OUTPUT='{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ""}}'

# Skip scope-guard for maintenance/admin commands that don't add code
# These commands manage infrastructure, not features
readonly MAINTENANCE_PATTERNS='reinstall-all-plugins|update-all-plugins|update-plugins|update-dependencies|update-version|create-tag|commit-msg|fix-workflow|fix-pr|close-issue|update-labels|verify-plugin|validate-plugin|plugin-review|bloat-scan|unbloat|ai-hygiene-audit|stewardship-health|skill-logs|status|list-skills|catchup|git-catchup|record-terminal|record-browser'

readonly CACHE_TTL="${SCOPE_GUARD_CACHE_TTL:-60}" # seconds

# Thresholds, with the names, defaults and meaning of
# scripts/pre_pr_scope_check.sh: above GREEN or YELLOW is yellow, above
# RED is red. Documented in hooks/PERFORMANCE.md.
readonly GREEN_LINES="${SCOPE_GUARD_GREEN_LINES:-1000}"
readonly YELLOW_LINES="${SCOPE_GUARD_YELLOW_LINES:-1500}"
readonly RED_LINES="${SCOPE_GUARD_RED_LINES:-2000}"
readonly GREEN_COMMITS="${SCOPE_GUARD_GREEN_COMMITS:-15}"
readonly YELLOW_COMMITS="${SCOPE_GUARD_YELLOW_COMMITS:-25}"
readonly RED_COMMITS="${SCOPE_GUARD_RED_COMMITS:-30}"
readonly GREEN_DAYS="${SCOPE_GUARD_GREEN_DAYS:-3}"
readonly YELLOW_DAYS="${SCOPE_GUARD_YELLOW_DAYS:-7}"
readonly RED_DAYS="${SCOPE_GUARD_RED_DAYS:-7}"
readonly GREEN_FILES="${SCOPE_GUARD_GREEN_FILES:-8}"
readonly YELLOW_FILES="${SCOPE_GUARD_YELLOW_FILES:-12}"
readonly RED_FILES="${SCOPE_GUARD_RED_FILES:-15}"

# Absolute directory of this script. A bare filename (no slash)
# resolves against the working directory.
script_dir() {
  local src="${BASH_SOURCE[0]:-${0}}"
  case "${src}" in
    */*) src="${src%/*}" ;;
    *) src="." ;;
  esac
  (cd "${src:-/}" && pwd)
}

# Portable hash: md5sum (Linux) or md5 (macOS)
_hash_str() {
  if command -v md5sum >/dev/null 2>&1; then
    printf '%s\n' "${1}" | md5sum | cut -d' ' -f1
  elif command -v md5 >/dev/null 2>&1; then
    printf '%s\n' "${1}" | md5 -q
  else
    # Fallback: use cksum
    printf '%s\n' "${1}" | cksum | cut -d' ' -f1
  fi
}

# Per-metric level: 0 under every threshold, 1 yellow, 2 red. Same
# comparisons as the zone logic in main.
_level() {
  local value="${1}" green="${2}" yellow="${3}" red="${4}"
  if [ "${value}" -gt "${red}" ]; then
    printf '2'
  elif [ "${value}" -gt "${green}" ] || [ "${value}" -gt "${yellow}" ]; then
    printf '1'
  else
    printf '0'
  fi
}

# Return 0 when *levels* should be announced to the session keyed *key*.
#
# The numbers rarely move between prompts, so a banner printed on every
# prompt said the same thing dozens of times a session. The last levels
# announced are kept per session: a metric whose level rose, or a zone
# that changed to a non-green zone, is announced once. The state is
# rewritten whenever the levels differ, so a drop re-arms the threshold.
# With no session id there is nothing to remember, and every non-green
# result is announced.
_should_announce() {
  local key="${1}" levels="${2}"
  local zone_now="${levels##*zone=}"
  if [ -z "${key}" ]; then
    [ "${zone_now}" != "0" ]
    return
  fi

  local state_file
  state_file="${CACHE_DIR}/scope-guard-announced-$(_hash_str "${key}").txt"
  local last=""
  if [ -f "${state_file}" ] && ! [ -L "${state_file}" ] && [ -O "${state_file}" ]; then
    last=$(head -n 1 "${state_file}" 2>/dev/null) || last=""
  fi

  local announce=1 token metric level previous
  for token in ${levels}; do
    metric="${token%%=*}"
    level="${token#*=}"
    previous=0
    case " ${last} " in
      *" ${metric}="[0-9]" "*)
        previous="${last#*"${metric}"=}"
        previous="${previous%% *}"
        ;;
    esac
    case "${metric}" in
      zone)
        if [ "${level}" != "${previous}" ] && [ "${level}" != "0" ]; then
          announce=0
        fi
        ;;
      *)
        if [ "${level}" -gt "${previous}" ]; then
          announce=0
        fi
        ;;
    esac
  done

  if [ "${levels}" != "${last}" ]; then
    if ! {
      state_tmp=$(mktemp "${CACHE_DIR}/scope-guard-announced.XXXXXX" 2>/dev/null) &&
        printf '%s\n' "${levels}" >"${state_tmp}" &&
        mv -f "${state_tmp}" "${state_file}" 2>/dev/null
    }; then
      # Unwritable state costs repetition, never a missed warning.
      [ "${zone_now}" != "0" ]
      return
    fi
  fi
  return "${announce}"
}

# Print the hook's JSON with *context* as additionalContext.
_emit() {
  local escaped
  escaped=$(escape_for_json "${1}")
  cat <<JSON
{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": "${escaped}"
  }
}
JSON
}

main() {
  case "${1:-}" in
    -x) set -x ;;
  esac

  # Performance optimization: skip if disabled
  case "${SCOPE_GUARD_DISABLE:-0}" in
    1)
      printf '%s\n' "${EMPTY_OUTPUT}"
      exit 0
      ;;
  esac

  # Read stdin (hook protocol sends JSON with prompt content)
  stdin_data=""
  if ! [ -t 0 ]; then
    stdin_data=$(cat 2>/dev/null || true)
  fi

  # Only a prompt that starts with the command counts. A bare "/status"
  # match also fired on paths like src/status_page.py.
  if printf '%s\n' "${stdin_data}" | grep -qiE "\"prompt\"[[:space:]]*:[[:space:]]*\"[[:space:]]*/([a-z0-9-]+:)?(${MAINTENANCE_PATTERNS})([^a-z0-9-]|\$)" 2>/dev/null; then
    printf '%s\n' "${EMPTY_OUTPUT}"
    exit 0
  fi

  # Only run in git repositories. One rev-parse answers both "is this a
  # repo" and "where is its root": every git call costs 0.5-0.8s on a
  # machine whose git is the Xcode shim, and this hook runs on every
  # prompt against a 30s budget.
  if ! repo_root=$(git rev-parse --show-toplevel 2>/dev/null); then
    # Not in a git repo, output empty JSON
    printf '%s\n' "${EMPTY_OUTPUT}"
    exit 0
  fi

  # Source vendored JSON utilities (D-01).
  SCRIPT_DIR="$(script_dir)"
  PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT:-$(cd "${SCRIPT_DIR}/.." && pwd)}"
  # shellcheck source=plugins/imbue/hooks/shared/json_utils.sh
  source "${PLUGIN_ROOT}/hooks/shared/json_utils.sh"

  session_id=$(get_json_field "${stdin_data}" "session_id")
  announce_key=""
  if [ -n "${session_id}" ]; then
    announce_key="${session_id}|${repo_root}"
  fi

  # The trap covers every path that does not reach a rename. This hook
  # runs on every prompt submission, so a stranded temp file per failure
  # accumulates at the rate the failure path is taken. `rm -f` on an empty
  # variable is a no-op, so the trap is safe before the assignments land.
  cache_tmp=""
  state_tmp=""
  diff_tmp=""
  trap 'rm -f "${cache_tmp}" "${state_tmp}" "${diff_tmp}"' EXIT

  # Performance optimization: cache the measurement for 60 seconds.
  # A cache in shared /tmp at a predictable name is readable and writable by
  # every user on the host, and its contents land in additionalContext. Keep
  # it under the caller's own cache directory and refuse a file we do not own.
  # The cache holds the measurement only (line 1 the levels, line 2 the
  # message), never the per-session decision, so one session's silence is
  # not replayed to another.
  CACHE_DIR="${XDG_CACHE_HOME:-${HOME}/.cache}/imbue"
  mkdir -p "${CACHE_DIR}" 2>/dev/null || true
  CACHE_FILE="${CACHE_DIR}/scope-guard-cache-$(_hash_str "${repo_root}").txt"

  if [ -f "${CACHE_FILE}" ] && [ -O "${CACHE_FILE}" ]; then
    cache_age=$(($(date +%s) - $(stat -c %Y "${CACHE_FILE}" 2>/dev/null || stat -f %m "${CACHE_FILE}" 2>/dev/null || printf '%s\n' 0)))
    if [ "${cache_age}" -lt "${CACHE_TTL}" ]; then
      levels=$(sed -n 1p "${CACHE_FILE}")
      context=$(sed -n 2p "${CACHE_FILE}")
      case "${levels}" in
        lines=*zone=[012])
          if _should_announce "${announce_key}" "${levels}"; then
            _emit "${context}"
          else
            printf '%s\n' "${EMPTY_OUTPUT}"
          fi
          exit 0
          ;;
      esac
      # A cache in another layout: measure again and overwrite it.
    fi
  fi

  # Get base branch (configurable via environment)
  base_branch="${SCOPE_GUARD_BASE_BRANCH:-main}"

  # Resolve the base branch with the merge-base call the metrics need
  # anyway; a ref that does not exist fails it, so no separate --verify
  # round trip is spent on the question.
  if ! merge_base=$(git merge-base "${base_branch}" HEAD 2>/dev/null); then
    if merge_base=$(git merge-base "master" HEAD 2>/dev/null); then
      base_branch="master"
    else
      # No valid base branch, skip check
      printf '%s\n' "${EMPTY_OUTPUT}"
      exit 0
    fi
  fi

  # Get metrics. One diff answers both questions: --numstat lines carry
  # added and deleted counts per file (a dash for binary files), and
  # --raw lines carry the status letter that says which files are new.
  # Two diffs cost two git start-ups, which is the whole budget here.
  lines_changed=0
  # From the merge-base, not the base tip: commits that landed on the base
  # after the fork are not this branch's work.
  #
  # With no uncommitted change, that diff is the merge-base-to-HEAD diff,
  # which the two commits fix exactly, so it is kept and reused until
  # either moves. `git diff HEAD --quiet` costs nothing next to the full
  # diff (0.7 s on a 600-file branch). A dirty tree is always diffed.
  diff_cache="${CACHE_DIR}/scope-guard-diff-$(_hash_str "${repo_root}").txt"
  diff_key="${merge_base} $(git rev-parse HEAD 2>/dev/null)"
  tree_clean=0
  git diff HEAD --quiet 2>/dev/null && tree_clean=1
  if [ "${tree_clean}" = 1 ] && [ -f "${diff_cache}" ] && [ -O "${diff_cache}" ] &&
    [ "$(sed -n 1p "${diff_cache}")" = "${diff_key}" ]; then
    diff_out=$(sed 1d "${diff_cache}")
  else
    diff_out=$(git diff "${merge_base}" --raw --numstat 2>/dev/null) || diff_out=""
    # Renamed into place, so a concurrent prompt never reads half a diff
    # under a key that already matches.
    if [ "${tree_clean}" = 1 ] &&
      diff_tmp=$(mktemp "${CACHE_DIR}/scope-guard-diff.XXXXXX" 2>/dev/null); then
      { printf '%s\n%s\n' "${diff_key}" "${diff_out}" >"${diff_tmp}" &&
        mv -f "${diff_tmp}" "${diff_cache}"; } 2>/dev/null || true
    fi
  fi
  if [ -n "${diff_out}" ]; then
    insertions=$(printf '%s\n' "${diff_out}" | awk -F'\t' '$0 !~ /^:/ && $1 ~ /^[0-9]+$/ { a += $1 } END { print a + 0 }')
    deletions=$(printf '%s\n' "${diff_out}" | awk -F'\t' '$0 !~ /^:/ && $2 ~ /^[0-9]+$/ { d += $2 } END { print d + 0 }')
    lines_changed=$((insertions + deletions))
  fi

  commits=$(git rev-list --count "${base_branch}"..HEAD 2>/dev/null || printf '%s\n' "0")

  # Optimize: combine merge-base and log into single operation
  if [ -n "${merge_base}" ]; then
    # Age of the branch's own first commit, not of the base it forked from:
    # a branch cut from a quiet base read RED on its first commit. tail, not
    # head, so pipefail never sees SIGPIPE.
    merge_base_date=$(git log --format=%at "${merge_base}..HEAD" 2>/dev/null | tail -1)
    merge_base_date=${merge_base_date:-$(date +%s)}
  else
    merge_base_date=$(date +%s)
  fi
  current_date=$(date +%s)
  days_on_branch=$(((current_date - merge_base_date) / 86400))

  new_files=$(printf '%s\n' "${diff_out}" | grep -c '^:[0-7]* [0-7]* [0-9a-f]* [0-9a-f]* A') || new_files=0

  # Determine zone and build message
  zone="green"
  warnings=""

  if [ "${lines_changed}" -gt "${RED_LINES}" ]; then
    zone="red"
    warnings="${warnings}Lines: ${lines_changed} (RED > ${RED_LINES}). "
  elif [ "${lines_changed}" -gt "${GREEN_LINES}" ] ||
    [ "${lines_changed}" -gt "${YELLOW_LINES}" ]; then
    zone="yellow"
    warnings="${warnings}Lines: ${lines_changed} (YELLOW). "
  fi

  if [ "${commits}" -gt "${RED_COMMITS}" ]; then
    zone="red"
    warnings="${warnings}Commits: ${commits} (RED > ${RED_COMMITS}). "
  elif [ "${commits}" -gt "${GREEN_COMMITS}" ] ||
    [ "${commits}" -gt "${YELLOW_COMMITS}" ]; then
    case "${zone}" in red) ;; *) zone="yellow" ;; esac
    warnings="${warnings}Commits: ${commits} (YELLOW). "
  fi

  if [ "${days_on_branch}" -gt "${RED_DAYS}" ]; then
    zone="red"
    warnings="${warnings}Days: ${days_on_branch} (RED > ${RED_DAYS}). "
  elif [ "${days_on_branch}" -gt "${GREEN_DAYS}" ] ||
    [ "${days_on_branch}" -gt "${YELLOW_DAYS}" ]; then
    case "${zone}" in red) ;; *) zone="yellow" ;; esac
    warnings="${warnings}Days: ${days_on_branch} (YELLOW). "
  fi

  if [ "${new_files}" -gt "${RED_FILES}" ]; then
    zone="red"
    warnings="${warnings}New files: ${new_files} (RED > ${RED_FILES}). "
  elif [ "${new_files}" -gt "${GREEN_FILES}" ] ||
    [ "${new_files}" -gt "${YELLOW_FILES}" ]; then
    case "${zone}" in red) ;; *) zone="yellow" ;; esac
    warnings="${warnings}New files: ${new_files} (YELLOW). "
  fi

  # Build context message based on zone
  context=""
  case "${zone}" in
    red)
      context="scope-guard: RED ZONE - ${warnings}Before adding features, evaluate with Skill(imbue:scope-guard). Consider splitting branch or deferring work to backlog."
      ;;
    yellow)
      context="scope-guard: YELLOW - ${warnings}Monitor scope carefully."
      ;;
  esac

  zone_level=0
  case "${zone}" in
    red) zone_level=2 ;;
    yellow) zone_level=1 ;;
  esac
  levels="lines=$(_level "${lines_changed}" "${GREEN_LINES}" "${YELLOW_LINES}" "${RED_LINES}")"
  levels="${levels} commits=$(_level "${commits}" "${GREEN_COMMITS}" "${YELLOW_COMMITS}" "${RED_COMMITS}")"
  levels="${levels} days=$(_level "${days_on_branch}" "${GREEN_DAYS}" "${YELLOW_DAYS}" "${RED_DAYS}")"
  levels="${levels} files=$(_level "${new_files}" "${GREEN_FILES}" "${YELLOW_FILES}" "${RED_FILES}")"
  levels="${levels} zone=${zone_level}"

  # Cache the measurement for future invocations (reduces git overhead).
  # A failed write or rename removes the temp file, which otherwise
  # stays behind once per prompt.
  if cache_tmp=$(mktemp "${CACHE_DIR}/scope-guard-cache.XXXXXX" 2>/dev/null); then
    if ! { printf '%s\n%s\n' "${levels}" "${context}" >"${cache_tmp}" &&
      mv -f "${cache_tmp}" "${CACHE_FILE}"; } 2>/dev/null; then
      rm -f "${cache_tmp}"
    fi
  fi

  if _should_announce "${announce_key}" "${levels}"; then
    _emit "${context}"
  else
    printf '%s\n' "${EMPTY_OUTPUT}"
  fi

  exit 0
}

main "$@"
