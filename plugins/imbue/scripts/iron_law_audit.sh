#!/usr/bin/env bash
# iron_law_audit.sh
# Audits a branch's commit order against the Iron Law in one command.
#
# Usage: iron_law_audit.sh [--base REF]
# Default base: the merge-base with master, else main.
#
# validators/iron_law.py --git-log parses git log output and starts no
# process. This script runs git with the arguments the validator parses
# (GIT_LOG_ARGS there) and pipes the result in.
#
# Exit codes:
#   0 - pass
#   1 - violation: an implementation file committed before its test
#   2 - inconclusive, including a base that cannot be resolved, because
#       git then lists no commits and an empty audit proves nothing

set -euo pipefail

main() {
  local here validator base ref log
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  validator="${here}/../validators/iron_law.py"

  local -a refs=(master main)
  if [[ "${1:-}" == "--base" ]]; then
    if [[ -z "${2:-}" ]]; then
      echo "[iron-law] --base needs a ref" >&2
      exit 2
    fi
    refs=("$2")
  elif [[ $# -gt 0 ]]; then
    echo "usage: iron_law_audit.sh [--base REF]" >&2
    exit 2
  fi

  base=""
  for ref in "${refs[@]}"; do
    if base="$(git merge-base "${ref}" HEAD 2>/dev/null)"; then
      break
    fi
    base=""
  done
  if [[ -z "${base}" ]]; then
    echo "[iron-law] cannot resolve a base from ${refs[*]}" >&2
    exit 2
  fi

  if ! log="$(git log --reverse --no-renames --format='%x1e%H %ct' --name-only "${base}..HEAD")"; then
    echo "[iron-law] git log failed" >&2
    exit 2
  fi

  printf '%s\n' "${log}" | python3 "${validator}" --git-log
}

main "$@"
