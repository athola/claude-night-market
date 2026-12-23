#!/usr/bin/env bash
# UserPromptSubmit hook for imbue plugin - ongoing scope-guard monitoring
# Checks branch thresholds periodically and warns when approaching limits
#
# Every program launched here costs about 0.25s on a Mac whose security
# software checks each launch, on every prompt. Use shell builtins where
# they do the job. tests/unit/hooks/test_scope_guard_launch_budget.py
# counts the launches.

set -euo pipefail

readonly EMPTY_OUTPUT='{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ""}}'

# Skip scope-guard for maintenance/admin commands that don't add code
# These commands manage infrastructure, not features
readonly MAINTENANCE_PATTERNS='reinstall-all-plugins|update-all-plugins|update-plugins|update-dependencies|update-version|create-tag|commit-msg|fix-workflow|fix-pr|close-issue|update-labels|verify-plugin|validate-plugin|plugin-review|bloat-scan|unbloat|ai-hygiene-audit|stewardship-health|status|list-skills|catchup|git-catchup|record-terminal|record-browser'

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

# FNV-1a hash of a string, for cache file names. Not for security.
_hash_str() {
  local LC_ALL=C text="${1}" hash=-3750763034362895579 i code
  for ((i = 0; i < ${#text}; i++)); do
    printf -v code '%d' "'${text:i:1}"
    hash=$(((hash ^ (code & 255)) * 1099511628211))
  done
  printf '%016x' "${hash}"
}

# Write *text* to *dest* through *tmp* and a rename, so a concurrent
# prompt never reads half a file. The trap in main removes *tmp* when the
# rename fails.
_write_file() {
  local tmp="${1}" dest="${2}" text="${3}"
  { printf '%s\n' "${text}" >"${tmp}" && mv -f "${tmp}" "${dest}"; } 2>/dev/null
}

# Remove temp files a failed rename left behind. Launches rm only then.
# shellcheck disable=SC2317,SC2329  # invoked by the EXIT trap in main
_remove_temp_files() {
  local tmp
  for tmp in "${cache_tmp}" "${state_tmp}" "${diff_tmp}"; do
    if [ -n "${tmp}" ] && [ -e "${tmp}" ]; then
      rm -f "${tmp}"
    fi
  done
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
    IFS= read -r last 2>/dev/null <"${state_file}" || last=""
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
    state_tmp="${CACHE_DIR}/scope-guard-announced.$$"
    if ! _write_file "${state_tmp}" "${state_file}" "${levels}"; then
      # Unwritable state costs repetition, never a missed warning.
      [ "${zone_now}" != "0" ]
      return
    fi
  fi
  return "${announce}"
}

# Print the hook's JSON with *context*, one line of text, as additionalContext.
_emit() {
  local escaped="${1//\\/\\\\}"
  escaped="${escaped//\"/\\\"}"
  printf '{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": "%s"}}\n' "${escaped}"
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
    # read returns nonzero at end of input, after filling the variable.
    IFS= read -r -d '' stdin_data || true
  fi

  # Only a prompt that starts with the command counts. A bare "/status"
  # match also fired on paths like src/status_page.py.
  maintenance_prompt="\"prompt\"[[:space:]]*:[[:space:]]*\"[[:space:]]*/([a-z0-9-]+:)?(${MAINTENANCE_PATTERNS})([^a-z0-9-]|\$)"
  shopt -s nocasematch
  is_maintenance=0
  [[ "${stdin_data}" =~ ${maintenance_prompt} ]] && is_maintenance=1
  shopt -u nocasematch
  if [ "${is_maintenance}" = 1 ]; then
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

  # A quote inside the prompt text arrives escaped, so prompt text that
  # mentions "session_id" cannot match.
  session_id=""
  session_pattern='"session_id"[[:space:]]*:[[:space:]]*"([^"]*)"'
  if [[ "${stdin_data}" =~ ${session_pattern} ]]; then
    session_id="${BASH_REMATCH[1]}"
  fi
  announce_key=""
  if [ -n "${session_id}" ]; then
    announce_key="${session_id}|${repo_root}"
  fi

  # The trap covers every path that does not reach a rename. This hook
  # runs on every prompt submission, so a stranded temp file per failure
  # accumulates at the rate the failure path is taken.
  cache_tmp=""
  state_tmp=""
  diff_tmp=""
  trap _remove_temp_files EXIT

  # Performance optimization: cache the measurement for 60 seconds.
  # A cache in shared /tmp at a predictable name is readable and writable by
  # every user on the host, and its contents land in additionalContext. Keep
  # it under the caller's own cache directory and refuse a file we do not own.
  # The cache holds the measurement only (line 1 when it was taken, line
  # 2 the levels, line 3 the message), never the per-session decision, so
  # one session's silence is not replayed to another.
  CACHE_DIR="${XDG_CACHE_HOME:-${HOME}/.cache}/imbue"
  [ -d "${CACHE_DIR}" ] || mkdir -p "${CACHE_DIR}" 2>/dev/null || true
  CACHE_FILE="${CACHE_DIR}/scope-guard-cache-$(_hash_str "${repo_root}").txt"

  # bash 5 knows the time. macOS ships bash 3.2, which has to ask.
  now="${EPOCHSECONDS:-$(date +%s)}"

  if [ -f "${CACHE_FILE}" ] && [ -O "${CACHE_FILE}" ]; then
    measured_at="" levels="" context=""
    { IFS= read -r measured_at && IFS= read -r levels && IFS= read -r context; } <"${CACHE_FILE}" || true
    case "${measured_at}" in
      "" | *[!0-9]*) measured_at=0 ;;
    esac
    # A negative age means the clock was set back, which WSL does often.
    cache_age=$((now - measured_at))
    if [ "${cache_age}" -ge 0 ] && [ "${cache_age}" -lt "${CACHE_TTL}" ]; then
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

  # One log answers three questions: the commit count, HEAD (the first
  # line) and the author date of the branch's own first commit (the last
  # line). Not the date of the base it forked from: a branch cut from a
  # quiet base read RED on its first commit. No commits means HEAD is the
  # merge base.
  commits=0
  head_commit="${merge_base}"
  first_commit_date="${now}"
  while read -r commit author_date; do
    [ "${commits}" -gt 0 ] || head_commit="${commit}"
    first_commit_date="${author_date}"
    commits=$((commits + 1))
  done < <(git log --no-show-signature --format='%H %at' "${base_branch}..HEAD" 2>/dev/null)
  days_on_branch=$(((now - first_commit_date) / 86400))

  # One diff answers both questions: --numstat lines carry added and
  # deleted counts per file (a dash for binary files), and --raw lines
  # carry the status letter that says which files are new.
  # From the merge-base, not the base tip: commits that landed on the base
  # after the fork are not this branch's work.
  #
  # With no uncommitted change, that diff is the merge-base-to-HEAD diff,
  # which the two commits fix exactly, so it is kept and reused until
  # either moves. `git diff HEAD --quiet` costs nothing next to the full
  # diff (0.7 s on a 600-file branch). A dirty tree is always diffed.
  diff_cache="${CACHE_DIR}/scope-guard-diff-$(_hash_str "${repo_root}").txt"
  diff_key="${merge_base} ${head_commit}"
  tree_clean=0
  git diff HEAD --quiet 2>/dev/null && tree_clean=1
  cached_key="" diff_totals=""
  if [ "${tree_clean}" = 1 ] && [ -f "${diff_cache}" ] && [ -O "${diff_cache}" ]; then
    { IFS= read -r cached_key && IFS= read -r diff_totals; } <"${diff_cache}" || true
  fi
  if [ "${cached_key}" != "${diff_key}" ] || [ -z "${diff_totals}" ]; then
    if diff_totals=$(git diff "${merge_base}" --raw --numstat 2>/dev/null | awk -F'\t' '
      /^:/ { split($1, raw, " "); if (raw[5] ~ /^A/) added++; next }
      { if ($1 ~ /^[0-9]+$/) lines += $1; if ($2 ~ /^[0-9]+$/) lines += $2 }
      END { print lines + 0, added + 0 }'); then
      if [ "${tree_clean}" = 1 ]; then
        diff_tmp="${CACHE_DIR}/scope-guard-diff.$$"
        _write_file "${diff_tmp}" "${diff_cache}" "${diff_key}"$'\n'"${diff_totals}" || true
      fi
    else
      diff_totals="0 0"
    fi
  fi
  lines_changed="${diff_totals% *}"
  new_files="${diff_totals#* }"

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
  cache_tmp="${CACHE_DIR}/scope-guard-cache.$$"
  _write_file "${cache_tmp}" "${CACHE_FILE}" "${now}"$'\n'"${levels}"$'\n'"${context}" || true

  if _should_announce "${announce_key}" "${levels}"; then
    _emit "${context}"
  else
    printf '%s\n' "${EMPTY_OUTPUT}"
  fi

  exit 0
}

main "$@"
