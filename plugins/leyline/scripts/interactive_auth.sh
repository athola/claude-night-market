# shellcheck shell=bash
#
# Interactive Authentication Module
# Provides token caching, session management, and multi-service support
# Requires: bash 4+ (associative arrays), jq (reads the JSON cache)
#
# Usage:
#   source plugins/leyline/scripts/interactive_auth.sh
#   ensure_auth github || exit 1
#

# ============================================================================
# CONFIGURATION
# ============================================================================

AUTH_CACHE_DIR="${AUTH_CACHE_DIR:-${HOME}/.cache/claude-auth}"
AUTH_CACHE_TTL="${AUTH_CACHE_TTL:-300}"       # 5 minutes
AUTH_SESSION_TTL="${AUTH_SESSION_TTL:-86400}" # 24 hours
AUTH_INTERACTIVE="${AUTH_INTERACTIVE:-auto}"
AUTH_MAX_ATTEMPTS="${AUTH_MAX_ATTEMPTS:-3}"

# Global associative arrays need bash 4.2 (`declare -gA`). On bash 3.2
# (stock macOS) `declare -A` is a parse error mid-source with no message
# naming the cause.
case "${BASH_VERSINFO[0]:-0}.${BASH_VERSINFO[1]:-0}" in
  [0-3].* | 4.[01])
    printf 'interactive_auth.sh needs bash 4.2 or newer (found %s)\n' "${BASH_VERSION:-unknown}" >&2
    return 1 2>/dev/null || exit 1
    ;;
esac

# The plugin installs without the repository's scripts/logging.sh, so this
# stands in for its log() when the caller has loaded neither it nor a log().
case "${__logging_loaded:-NULL}" in
  NULL)
    declare -F log >/dev/null ||
      log() {
        case "${1:-}" in
          5) shift && printf '[CRIT]  %s\n' "${*}" >&2 ;;
          *) printf '%s\n' "${*}" >&2 ;;
        esac
      }
    ;;
esac

REQUIRED_DEPENDENCIES="jq"

# Report each missing required utility; fail if any is missing.
depcheck() {
  local utility missing=""
  for utility in ${REQUIRED_DEPENDENCIES}; do
    command -v "${utility}" >/dev/null 2>&1 || missing="${missing:+"${missing} "}${utility}"
  done
  case "${missing}" in
    "") return 0 ;;
  esac
  for utility in ${missing}; do
    log 5 "interactive_auth.sh requires ${utility}, which is not on PATH"
  done
  return 1
}

depcheck || return 1 2>/dev/null || exit 1

# Service-specific auth commands
# -g: sourced from inside a caller's function, a plain declare made
# these local and ensure_auth reported every service unsupported.
declare -gA AUTH_CHECK_COMMANDS=(
  [github]="gh auth status"
  [gitlab]="glab auth status"
  [aws]="aws sts get-caller-identity"
  [gcloud]="gcloud auth print-access-token"
  [azure]="az account show"
)

# Service-specific login commands
declare -gA AUTH_LOGIN_COMMANDS=(
  [github]="gh auth login"
  [gitlab]="glab auth login"
  [aws]="aws configure"
  [gcloud]="gcloud auth login"
  [azure]="az login"
)

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

# Get current timestamp in seconds
get_timestamp() {
  date +%s
}

# Check if running in interactive mode
is_interactive() {
  case "${AUTH_INTERACTIVE}" in
    true | 1 | yes) return 0 ;;
    false | 0 | no) return 1 ;;
    auto)
      [[ -t 0 ]] && return 0 || return 1
      ;;
    *) return 1 ;;
  esac
}

# Check if running in CI/CD
is_ci() {
  [[ -n "${CI:-}" ]] || [[ -n "${GITHUB_ACTIONS:-}" ]] ||
    [[ -n "${GITLAB_CI:-}" ]] || [[ -n "${AWS_EXECUTION_ENV:-}" ]]
}

# Initialize cache directory
init_cache_dir() {
  local service="${1}"
  local cache_path="${AUTH_CACHE_DIR}/${service}"

  if [[ ! -d "${cache_path}" ]]; then
    mkdir -p "${cache_path}"
    chmod 0700 "${cache_path}"
  fi
}

# Read JSON value from file
read_json_value() {
  local file="${1}"
  local key="${2}"

  jq -r --arg k "${key}" '.[$k] // empty' "${file}" 2>/dev/null
}

# ============================================================================
# CACHE FUNCTIONS
# ============================================================================

# Check if cache entry is valid
check_cache() {
  local service="${1}"
  local cache_file="${AUTH_CACHE_DIR}/${service}/auth_status.json"

  if [[ ! -f "${cache_file}" ]]; then
    return 1
  fi

  local last_verified
  last_verified=$(read_json_value "${cache_file}" "last_verified")
  local current_time
  current_time=$(get_timestamp)

  # Digits only: $(( )) evaluates any other text as an expression, and an
  # array subscript in it runs a command.
  case "${last_verified}" in
    "" | *[!0-9]*) return 1 ;;
  esac

  local cache_age=$((current_time - last_verified))

  if [[ ${cache_age} -lt ${AUTH_CACHE_TTL} ]]; then
    return 0 # Cache is valid
  else
    return 1 # Cache expired
  fi
}

# Write cache entry
write_cache() {
  local service="${1}"
  local authenticated="${2}"
  local cache_file="${AUTH_CACHE_DIR}/${service}/auth_status.json"

  init_cache_dir "${service}"

  local current_time
  current_time=$(get_timestamp)

  cat >"${cache_file}" <<EOF
{
  "authenticated": ${authenticated},
  "last_verified": ${current_time},
  "cache_ttl": ${AUTH_CACHE_TTL},
  "service": "${service}"
}
EOF
}

# Invalidate cache for a service
invalidate_auth_cache() {
  local service="${1}"
  local cache_file="${AUTH_CACHE_DIR}/${service}/auth_status.json"

  if [[ -f "${cache_file}" ]]; then
    rm -f "${cache_file}"
    printf '%s\n' "✓ Cache invalidated for ${service}"
  fi
}

# Clear all auth caches
clear_all_auth_cache() {
  if [[ -d "${AUTH_CACHE_DIR}" ]]; then
    rm -rf "${AUTH_CACHE_DIR}"
    printf '%s\n' "✓ All authentication caches cleared"
  fi
}

# ============================================================================
# SESSION FUNCTIONS
# ============================================================================

# Load session for a service
load_session() {
  local service="${1}"
  local session_file="${AUTH_CACHE_DIR}/${service}/session.json"

  if [[ ! -f "${session_file}" ]]; then
    return 1
  fi

  local session_created
  session_created=$(read_json_value "${session_file}" "created_at")
  local current_time
  current_time=$(get_timestamp)

  case "${session_created}" in
    "" | *[!0-9]*) return 1 ;;
  esac

  local session_age=$((current_time - session_created))

  if [[ ${session_age} -lt ${AUTH_SESSION_TTL} ]]; then
    return 0 # Session is valid
  else
    return 1 # Session expired
  fi
}

# Create session for a service
create_session() {
  local service="${1}"
  local session_file="${AUTH_CACHE_DIR}/${service}/session.json"

  init_cache_dir "${service}"

  local current_time
  current_time=$(get_timestamp)

  cat >"${session_file}" <<EOF
{
  "service": "${service}",
  "created_at": ${current_time},
  "session_ttl": ${AUTH_SESSION_TTL},
  "hostname": "$(hostname)",
  "user": "$(whoami)"
}
EOF

  chmod 0600 "${session_file}"
}

# ============================================================================
# AUTHENTICATION CHECKS
# ============================================================================

# Check if service is authenticated (non-interactive)
check_auth_status() {
  local service="${1}"
  local check_cmd="${AUTH_CHECK_COMMANDS[${service}]:-}"

  if [[ -z "${check_cmd}" ]]; then
    printf '%s\n' "❌ Unknown service: ${service}" >&2
    return 1
  fi

  # Check command availability
  local cmd_name="${check_cmd%% *}"
  if ! command -v "${cmd_name}" &>/dev/null; then
    printf '%s\n' "❌ ${cmd_name} not found" >&2
    return 1
  fi

  # Run check command using word splitting (safe: commands are from internal array)
  # shellcheck disable=SC2086
  ${check_cmd} &>/dev/null
  return ${?}
}

# ============================================================================
# AUTHENTICATION PROMPTS
# ============================================================================

# Prompt for GitHub authentication
prompt_github_auth() {
  # Local, so the token does not outlive the prompt or clobber a caller's.
  local choice token
  cat <<'EOF'

🔐 GitHub Authentication Required

This workflow needs GitHub API access to continue.

How would you like to authenticate?
  1. Browser (OAuth) - Recommended
  2. Personal Access Token
  3. Cancel workflow

Choose [1-3]:
EOF

  read -r choice

  case "${choice}" in
    1)
      printf '%s\n' "Opening browser for OAuth authentication..."
      printf '%s\n' "Follow the prompts in your browser."

      if gh auth login; then
        printf '%s\n' "✓ OAuth authentication successful"
        return 0
      else
        printf '%s\n' "❌ OAuth authentication failed"
        return 1
      fi
      ;;
    2)
      printf '\n'
      printf '%s\n' "Enter your GitHub personal access token:"
      printf '%s\n' "(Token will not be echoed)"
      read -rs token
      printf '\n'

      # Keep the token out of xtrace. The subshell is what bounds the
      # change: `{ set +x; }` at this level disabled tracing for the rest
      # of the process, so a caller running with -x silently lost tracing
      # from here on rather than only across the credential.
      if (
        { set +x; } 2>/dev/null
        printf '%s' "${token}" | gh auth login --with-token
      ); then
        printf '%s\n' "✓ Token authentication successful"
        return 0
      else
        printf '%s\n' "❌ Token authentication failed"
        return 1
      fi
      ;;
    3)
      # Distinct from a failed login, so ensure_auth stops asking.
      printf '%s\n' "Workflow cancelled."
      return 2
      ;;
    *)
      printf '%s\n' "❌ Invalid choice"
      return 1
      ;;
  esac
}

# Prompt for generic service authentication
prompt_service_auth() {
  local service="${1}"
  local login_cmd="${AUTH_LOGIN_COMMANDS[${service}]:-}"

  cat <<EOF

🔐 ${service} Authentication Required

This workflow needs ${service} API access to continue.

Running: ${login_cmd}

EOF

  # Run login command using word splitting (safe: commands are from internal array)
  # shellcheck disable=SC2086
  if ${login_cmd}; then
    printf '%s\n' "✓ ${service} authentication successful"
    return 0
  else
    printf '%s\n' "❌ ${service} authentication failed"
    return 1
  fi
}

# ============================================================================
# MAIN ENSURE AUTH FUNCTION
# ============================================================================

# Ensure authentication for a service
ensure_auth() {
  local service="${1:-}"
  local attempt=0

  if [[ -z "${service}" ]]; then
    printf '%s\n' "❌ Usage: ensure_auth <service>" >&2
    return 1
  fi

  # Check if service is supported
  if [[ -z "${AUTH_CHECK_COMMANDS[${service}]:-}" ]]; then
    printf '%s\n' "❌ Unsupported service: ${service}" >&2
    printf '%s\n' "Supported services: ${!AUTH_CHECK_COMMANDS[*]}" >&2
    return 1
  fi

  # Each pass re-checks first, so the check after the last login attempt
  # still runs. Prompts and status go to stderr: callers capture stdout,
  # as in out=$(gh_api_with_auth user).
  while true; do
    # Check cache first (fast path)
    if check_cache "${service}"; then
      return 0
    fi

    # Check session (medium path)
    if load_session "${service}"; then
      # Session valid, verify auth status
      if check_auth_status "${service}"; then
        write_cache "${service}" "true"
        return 0
      fi
    fi

    # Full authentication check (slow path)
    if check_auth_status "${service}"; then
      create_session "${service}"
      write_cache "${service}" "true"
      return 0
    fi

    if [[ ${attempt} -ge ${AUTH_MAX_ATTEMPTS} ]]; then
      printf '%s\n' "❌ Maximum authentication attempts (${AUTH_MAX_ATTEMPTS}) reached for ${service}" >&2
      return 1
    fi
    attempt=$((attempt + 1))

    # Check if we should prompt
    if is_ci; then
      # CI/CD: Use environment variables
      if [[ "${service}" == "github" ]] && [[ -n "${GITHUB_TOKEN:-}" ]]; then
        printf '%s\n' "🔐 Using GITHUB_TOKEN from environment" >&2
        # Subshell-scoped, so tracing is restored for the caller after the
        # credential has passed through.
        (
          { set +x; } 2>/dev/null
          printf '%s' "${GITHUB_TOKEN}" | gh auth login --with-token &>/dev/null
        )
        continue
      elif [[ "${service}" == "gitlab" ]] && [[ -n "${GITLAB_TOKEN:-}" ]]; then
        printf '%s\n' "🔐 Using GITLAB_TOKEN from environment" >&2
        (
          { set +x; } 2>/dev/null
          printf '%s' "${GITLAB_TOKEN}" | glab auth login --stdin &>/dev/null
        )
        continue
      else
        printf '%s\n' "❌ ${service} authentication required in CI/CD" >&2
        printf '%s\n' "Set the appropriate environment variable (e.g., GITHUB_TOKEN)" >&2
        return 1
      fi
    fi

    if ! is_interactive; then
      printf '%s\n' "❌ ${service} authentication required but non-interactive mode" >&2
      return 1
    fi

    # Prompt user for authentication
    printf '%s\n' "🔐 ${service} authentication required (attempt ${attempt}/${AUTH_MAX_ATTEMPTS})" >&2

    if [[ "${service}" == "github" ]]; then
      local prompt_status=0
      prompt_github_auth >&2 || prompt_status=$?
      if [[ "${prompt_status}" -eq 2 ]]; then
        return 1
      fi
      if [[ "${prompt_status}" -ne 0 ]]; then
        continue
      fi
    else
      prompt_service_auth "${service}" >&2 || continue
    fi

    # If we get here, auth succeeded, loop will verify and return
  done

  return 1
}

# ============================================================================
# WRAPPER FUNCTIONS
# ============================================================================

# Wrapper for gh commands with automatic auth
gh_with_auth() {
  ensure_auth github || return 1
  gh "$@"
}

# Wrapper for gh api calls
gh_api_with_auth() {
  ensure_auth github || return 1
  gh api "$@"
}

# Wrapper for gitlab commands
glab_with_auth() {
  ensure_auth gitlab || return 1
  glab "$@"
}

# Wrapper for aws commands
aws_with_auth() {
  ensure_auth aws || return 1
  aws "$@"
}
