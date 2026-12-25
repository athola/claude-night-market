# ADR-0034: A Renamed Marketplace Moves Its Own Installs

**Date**: 2026-12-23
**Status**: Accepted
**Deciders**: Night Market Flow maintainers
**Related**: ADR-0001 (self-contained plugins)

This is for a maintainer who changes
`plugins/leyline/scripts/migrate_marketplace.py` or renames a marketplace
again.

## Context

The marketplace `claude-night-market` became `night-market-flow`. An
install is recorded under `<plugin>@<marketplace>`, and Claude Code has no
command that changes the second half. The `renames` field in
`marketplace.json` maps plugin names inside one marketplace. It does not
map the marketplace.

An install under the old name keeps loading and keeps updating. Nothing
forces a move. The cost of staying is confusion: the docs, the
install commands and the `enabledPlugins` examples all use a name the
user does not have. The maintainer asked for a script, and for a way to
move installs automatically.

## What the CLI does

There is no documentation for most of this. It was measured on Claude
Code 2.1.347 in throwaway profiles, and the order of the steps follows
from it.

| Observation | What it forces |
|-------------|----------------|
| `plugin uninstall` and `marketplace remove` delete the plugin's data directory, options and secrets | Move the data first, and uninstall with `--keep-data` |
| After `marketplace update`, the old entry's checkout is in the new name's directory, and adding the repository is refused as a collision | Add a local copy under the new name, and switch its source last |
| A marketplace declared in the user's settings refuses a different source | Declare the local copy at local scope, in a directory of our own |
| `disable` is refused while an enabled plugin depends on the target | Disable dependents first, in repeated passes |
| A dependency installed only as a dependency can be removed by `plugin prune` | Install every plugin by name |
| A plain uninstall deletes a link in the data directory, not what it points to | Leave the old data name as a link |
| A `systemMessage` from an async hook is written to the debug log and never shown | Register the hook as synchronous |

## Decision

**The new install is proven before the old one is retired.** The script
adds a local copy of the marketplace, renames each data directory and
leaves a link, installs each plugin with its options and state, checks
it, removes the old one, and then points the new marketplace at the real
source.

**Each step reads the current state instead of a journal.** A run that
was killed is finished by running it again. This was tested by killing
the process group at 21 points, for a GitHub source and for a directory
source, on 2.1.347 and again on 2.1.357. Every install worked at the
moment of the kill, and every one finished on the next run with its
options.

**One run at a time, for each configuration directory.** An operating
system lock is taken before the state is read, and a killed run frees it.
A work profile and a personal profile are two installs, with two notices.

**Only the upstream repository is renamed.** A fork that syncs from
upstream gets the new marketplace name and keeps its own address. The
script updates the old marketplace before the first change, which also
proves that the address it carries over can be reached.

**A SessionStart hook runs it, one day after saying so.** The first
session under the old name says what will happen, how to do it now and
how to refuse. A session at least a day later starts the script in a
process of its own, because a plugin that is being uninstalled should not
be the one doing it. The next session reports the result. After three
tries that did not finish, it says so and stops.

**leyline carries the hook.** Installing any of 15 of the 23 plugins
brings leyline with it. An install without leyline is not moved, and its
user can run the script by hand.

**The hook is quiet when nobody is there to read it.** That covers CI,
print mode and SDK sessions. `NIGHT_MARKET_FLOW_NO_MIGRATE=1` turns it
off.

**The script stops before the first change when it cannot finish:**
a pin from before the rename, a source setting it does not know, a new
name that was already added from a different source, a plugin installed
for one project, or a plugin the marketplace no longer has.

## Alternatives rejected

**Keep the old marketplace name.** It costs users nothing. The
maintainer chose one name everywhere over that.

**Tell users and let them move.** npm's `deprecate` works this way. It
leaves most installs where they are, and the obvious manual route,
uninstall and reinstall, deletes saved data.

**Move everyone in the first session, without notice.** Homebrew does
this for a renamed formula. A formula rename does not touch a person's
options or notes, and this does. The day between notice and move is what
the UK's bank account switching service does with a redirected account:
announce, act, and keep the old name working.

**Edit Claude Code's own JSON files.** It would be shorter. Those files
have no documented schema, and a wrong edit can lose every plugin rather
than ours alone.

**Ship an empty marketplace under the old name that lists nothing.** It
would push users off the old name by breaking it.

## Consequences

- Auto-update does not carry over. The script and the hook say so.
- The script keeps a copy of the plugin keys from the user's settings.
  Other keys, such as `env`, can hold credentials and are left out.
- Where links are not allowed, data is copied without its virtual
  environments, and oracle needs `/oracle:setup` again. With links,
  nothing is copied.
- The old data names stay as links. Deleting them later is safe.
- The order depends on undocumented behavior. A later Claude Code can
  change it, and the unit tests would not notice: they run against a
  stand-in that encodes the table above. Measure again before editing the
  script.
- **Delete the hook in the first release after June 2027.** Keep the
  script and `/leyline:migrate-marketplace` for as long as the old name
  still updates.
