# Dependency Detection

How to resolve affected and related plugins for scoped
review.

## Base Branch

Do not assume `main`. This repository's default branch is
`master`, and a repository using this skill may use either.
Resolve it once:

```bash
base=$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null) \
  || base=$(git rev-parse --verify --quiet main >/dev/null && echo main) \
  || base=$(git rev-parse --verify --quiet master >/dev/null && echo master)
```

Diff against `git merge-base HEAD "$base"`, not `$base` itself.
Comparing with the base tip counts every commit that landed there
after this branch forked as a change made here.

## Affected Plugins

```bash
git diff --name-only "$(git merge-base HEAD "$base")" | \
  grep '^plugins/' | \
  sed 's|^plugins/\([^/]*\)/.*|\1|' | \
  sort -u
```

This includes uncommitted changes. If `$base` is empty or the
merge-base cannot be found (detached HEAD, shallow clone), fall back
to all plugins and say so in the report.

## Related Plugins

Load `docs/plugin-dependencies.json` and for each affected
plugin, look up who depends on it:

1. Read the `dependencies` section to find the affected
   plugin
2. If `dependents` is `["*"]`, ALL other plugins are related
3. Otherwise, `dependents` lists the specific related plugins

Example: if `abstract` is affected and has
`dependents: ["*"]`, then every other plugin is related.

If `herald` is affected and has `dependents: ["egregore"]`,
then only egregore is related.

## Deduplication

A plugin that is both affected (has direct changes) AND
related (depends on another changed plugin) is treated as
affected. The "affected" role always wins.

## Special Cases

- **Root-level changes** (pyproject.toml, Makefile, scripts/):
  These affect the workspace, not individual plugins.
  At branch tier, skip. At pr/release tier, flag for
  manual review.

- **No plugins changed**: If the diff has no plugin changes,
  report "No plugin changes detected" and exit with PASS.

- **New plugin**: If a plugin directory exists on disk but
  is not in `plugin-dependencies.json`, flag it and suggest
  running `scripts/generate_dependency_map.py` to update.
