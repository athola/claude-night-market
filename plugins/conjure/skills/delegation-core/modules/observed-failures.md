---
name: observed-failures
description: What each delegation provider returned when probed, the failure shapes a negative sweep produced, and the commands that reproduce them
parent_skill: conjure:delegation-core
category: delegation-framework
estimated_tokens: 1100
---

# Observed Delegation Results and Failure Shapes

Measured against the real binaries rather than a mock. The provider
contract and the per-CLI dialect notes these rows refer to are in
`../shared-shell-execution.md`.

## What a delegation actually returns

`--verify` answers a narrower question than the one a caller asks, and
the gap is measurable rather than theoretical.
Every row below ran the documented invocation from `plugins/conjure` on
2026-08-22 against the credentials this host happened to hold.

| Provider | `--verify` | Delegation | Elapsed | What the caller receives |
|----------|-----------|------------|---------|--------------------------|
| `glm` | OK | exit 0 | 11.8s | `pong`, the one path that completes |
| `qwen` | OK | exit 0 | 2.8s | `Success:` and a blank line |
| `codex` | OK | exit 1 | 10.4s | 123 KB of stderr, cause on the last line |
| `opencode` | OK | exit 1 | 3.6s | The provider rejects the token |
| `glimmer` | OK | exit 1 | 0.9s | A model pull fails with 412 |
| `gemini` | FAILED | exit 1 | 8.4s | A failure the probe did not name |
| `minimax` | FAILED | exit 1 | 0.2s | The JSON error the probe predicted |
| `muse` | FAILED | exit 1 | 0.3s | The credential the probe named |

Five probes answered `OK` and one delegation returned an answer.
Read the other way, the three probes that answered `FAILED` were right
every time, so the failure is one-directional: `FAILED` is a finding
and `OK` is an absence of one.
Callers that gate on `--verify` should treat it as a way to skip a
provider rather than as a promise about the one it keeps.

Two truncations decide how much of that reaches the caller.
`_print_result` cuts a successful stdout at 200 characters and prints a
failed stderr whole, so a long answer is lost on the quiet path while
all 123 KB of codex's noise arrives on the loud one.
Every CLI here puts its diagnosis at the tail, which is the half a
head-truncation would remove.

## What the failure shapes look like

A negative sweep on 2026-08-22 ran each shape below against the real
binaries and a real filesystem rather than a mock.
Argument parsing, file reading and `execve` all happen before any
network call, so most of these cost nothing to reproduce.

| Shape | Result |
|-------|--------|
| Prompt `""`, or absent | exit 2 from `parser.error` |
| Bare `--verify` | exit 2 |
| Unknown service name | `KeyError` traceback, exit 1 |
| Prompt `--usage` | exit 0, prints the usage report, delegates nothing |
| Context file absent | dropped, no signal at any log level |
| Context file oversized | cut, and the marker names the ceiling |
| Prompt past 128 KiB | `OSError` E2BIG, reported as a named failure |
| Shell metacharacters | one literal argv entry, no expansion |
| `--timeout 1` | exit 1, `Command timed out after 1 seconds` |
| `--format yaml` | exit 1, the CLI lists the values it accepts |

Four of those change caller code.

**A prompt beginning with a dash was read as a flag by seven of the
eight providers, and is now escaped.**
The first account of this named the three positional-prompt providers
and implied a flag protected the rest.
Probing the other four disproved that: `gemini -p "--help"`, `qwen -p
"--help"` and `mmx text chat --message "--help"` each printed a help
page and exited 0, exactly as `muse exec "--help"` did.
Only glimmer was immune, because its prompt goes on stdin and never
reaches a parser that reads flags.

The two escapes are not interchangeable, which is why one field could
not cover both.
An end-of-options `--` protects the next positional argument, so it
closes the positional providers and does nothing for a flag's operand:
`gemini -p -- "--help"` still printed the help page.
Attaching the value does close it, and needs the long spelling, so
`prompt_long_flag` names `--prompt` for gemini and qwen and `--message`
for minimax.
Both escapes apply only to a prompt that begins with a dash, so every
ordinary invocation builds the argv it always built.

`glm` moved groups in the process.
`claude --help` documents `claude [options] [prompt]` and `-p,
--print`, so `-p` selects non-interactive mode and the prompt is
positional.
Declaring it as a `prompt_flag` produced working argv by coincidence
and put glm in the group the separator cannot help; it is now a
subcommand, and takes `--` like the other positional providers.

The entry points still differ, and the executor's own layer is
unchanged.
`delegation_executor.py gemini "--usage"` prints the usage report and
exits 0 without delegating, because argparse reads it before any of
this applies.
Passing `--` first is the escape there: `gemini -- "--usage"` delivers
the string as a prompt.

**Absent context is the one loss that goes unnamed.**
An oversized file is cut, marked in the prompt as `[context truncated
at 98304 bytes; N file(s) included]`, and logged at warning level.
A file that cannot be resolved contributes nothing and says nothing,
even at debug.
Passing a good path and a bad one together returns a prompt built from
the good one alone, which reads as complete: nothing in it separates
one file requested from two requested and one lost.

**The inline ceiling bounds file context, not the prompt.**
`MAX_INLINE_CONTEXT_BYTES` is 96 KiB, which leaves headroom under the
128 KiB `execve` limit for the prompt that carries it.
A prompt is never capped, so a large enough one reaches that limit on
its own: 127 KiB spawned and 128 KiB, which is `MAX_ARG_STRLEN`
exactly, failed with `[Errno 7] Argument list too long`.
The executor turns that into `success=False` and a stderr naming the
cause rather than truncating behind the caller's back, which is the
behavior to keep.

**Asking for JSON can hide the error it was meant to reveal.**
`--format json` is how qwen's rejected credential becomes visible at
all, and through the command line it becomes less visible instead.
The envelope front-loads its `system` and `init` entries, so the 401
sat 1041 bytes into a 2075-byte answer while `_print_result` kept the
first 200 and exited 0.
The error is in the result the Python caller receives, and not in the
line the shell caller reads.

Two smaller asymmetries are worth knowing before debugging one.
`verify_service` answers an unknown service with a named issue while
`execute` raises `KeyError`, so the same typo is a diagnosis on one
path and a traceback on the other.
And in `config.json` a misspelled field raises `TypeError` naming the
field, while a missing brace is swallowed at debug level and leaves the
defaults in place, so the louder mistake is the smaller one.

`VERIFIED_BINARIES` does not gate any of this.
A service added through `config.json` registers under whatever binary
it names, verifies as `not found`, and executes to exit 127.
The map gates install advice in `delegation_setup.py`, where
`install_command_for` raises `UnverifiedBinaryError` rather than
guessing a command, which is the check #655 exists to keep.

## Reproducing the probes

Each row here and in the dialect table of `shared-shell-execution.md`
came from asking the binary rather than the docs.
Redirect stderr into the pipe: `mmx` prints its help there, so a probe
that drops stderr reports every `mmx` flag as absent.

```bash
gemini --help 2>&1 | grep -i 'output-format\|temperature'
mmx text chat --help 2>&1 | grep -i temperature
codex exec --output-format json >/dev/null 2>&1; echo "exit=$?"
```

A rejected format flag exits 2 on `codex` and `muse`, and 1 on
`opencode`, `qwen` and `ollama`.

What a delegation returns needs the executor rather than the binary,
because the question there is what reaches a caller.
Run the pair per provider and compare, from `plugins/conjure`:

```bash
uv run python scripts/delegation_executor.py codex --verify
uv run python scripts/delegation_executor.py codex "Reply with: pong"
```

Redirect each to a file before reading it: codex answers a four-word
prompt with 123 KB of stderr, and the line that explains the failure is
the last one.

The failure shapes need no credentials, and the two that matter most
are one command each:

```bash
uv run python scripts/delegation_executor.py gemini "--usage"
uv run python -c "import sys; sys.path.insert(0, '.'); \
from scripts.delegation_executor import _delivered_prompt, Delegator; \
print(repr(_delivered_prompt(Delegator().services['minimax'], 'ASK', ['/nope'])))"
```

The first prints a usage report and exits 0.
The second prints `'ASK'`, which is the whole signal a caller gets when
the context it asked for did not resolve.

Reproducing any of this writes to the same log `--usage` reads.
Nothing marks a probe as a probe, so a sweep of the eight providers
skews the report it will later be read from: this round left 27 rows in
a log that held 6.
The effect stops there. Quota is kept in its own store under
`~/.claude/hooks/gemini`, and `_ordered_candidates` orders candidates by
priority and strengths without consulting usage at all, so probe
traffic changes what `--usage` says and not what runs.

A CLI that branches on a terminal needs one to show the other branch.
`tmux` is what separates "the probe is broken" from "the CLI asked a
question":

```bash
tmux new-session -d -s probe -x 200 -y 50 'mmx auth status; sleep 20'
sleep 5
tmux capture-pane -t probe -p
tmux kill-session -t probe
```

Run that against every live `auth_probe` and only `mmx` blocks.
`qwen auth status`, `codex login status` and `opencode auth list` print
the same bytes to a terminal as to a pipe, and `gemini auth status`
exits 1 with a stack trace either way.
One TTY branch in four is the reason `capture_output=True` is
load-bearing rather than the reason to distrust every probe.

No delegation reaches a browser.
The login flows behind four of these CLIs are OAuth and do, so the two
are worth keeping apart: `mmx auth login` offers two OAuth
destinations before it offers an API key.
Driving one under Playwright was tried and dropped.
Completing an OAuth flow authenticates a real account, which is not a
probe, and this host has no browser to drive: `DISPLAY` is unset and
neither Chrome nor Chromium is installed, so the handoff would go
through `wslview` to the Windows host and out of Playwright's reach.
