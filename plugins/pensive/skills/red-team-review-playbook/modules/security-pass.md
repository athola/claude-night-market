# Security Pass

Threat-model checks for step 4 of the red-team review. Reader: a session
working through every input the change handles.

Start from the inputs. For each one, write where it comes from: the user,
the model, a file, the environment, a peer, or the network. Then run the
checks below against it. Skip a check only when the change has no input
of that kind, and list the skipped checks in the report.

## Checks

1. **Command and shell execution.** Look for model, user, file, or
   environment data in a shell string or a child process. Prefer exec
   APIs with argument lists. Flag commands built from strings and
   unquoted interpolation.
2. **Path safety.** Look for file paths built from input. Check that
   `../`, absolute paths, and symlinks cannot leave the workspace.
3. **Injection.** Look for tool results or fetched content that reach a
   prompt. Look for untrusted strings rendered in a UI. Look for SQL
   built from strings.
4. **Secrets.** Look for tokens or keys written to logs, reports, PR
   bodies, or saved state. Look for new logging of request payloads or
   config contents.
5. **Supply chain.** List new dependencies, new network hosts, and new
   MCP or tool integrations. Each one widens the attack surface.
6. **Permission model.** Look for edits to permission checks, allow or
   deny logic, or default modes. Flag a broader allowlist, a removed
   check, a looser match, or a new bypass path.
7. **Deserialization and eval.** Look for untrusted input that reaches a
   deserializer, a dynamic import, or `eval`.
8. **Loops and growth.** Look for unbounded retries, loops, or memory
   growth, busy waits, and new work on a hot path that runs every turn.
   Apply the exclusion rule in `the-bar.md` to this check.

## Coverage Against STRIDE

STRIDE names six threat classes. Use the table to see which classes the
checks covered for this change.

| Class | Checks |
|-------|--------|
| Spoofing | 6 |
| Tampering | 2, 3, 7 |
| Repudiation | none: check audit logs when the change edits logging |
| Information disclosure | 4 |
| Denial of service | 8 |
| Elevation of privilege | 1, 6 |

The table is a coverage aid, not a published standard.

## Evidence for a Security Finding

Name the source of the input, the path it takes, and the sink it
reaches. Give `file:line` for the source and for the sink. A finding
with a sink and no reachable source is `suspicious`. Name the runtime
check that would confirm it.
