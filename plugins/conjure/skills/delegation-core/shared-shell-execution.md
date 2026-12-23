---
name: shared-shell-execution
description: Shared shell execution contract for external LLM delegation services
category: delegation-infrastructure
tags: [shell-execution, delegation, cli, services]
dependencies: []
estimated_tokens: 1250
---

# Shared Shell Execution Capability

## Overview

Every provider skill in this plugin delegates through one module,
`scripts/delegation_executor.py`. It reads the provider registry from
`scripts/delegation_services.py` and composes prompts through
`scripts/delegation_prompt.py`. Neither of those spawns anything.
The CLIs it spawns disagree about almost everything: whether the prompt
is positional or flagged, what the output-format flag is called, whether
a temperature flag exists, whether `@path` references resolve.
Each disagreement is declared as data on `ServiceConfig` rather than
branched on in the dispatcher, so adding a provider is a registry entry
and not a new code path.

## The provider contract

`ServiceConfig` is the whole contract.
The defaults reproduce the Gemini dialect, so a provider declares only
where it differs.

| Field | Default | What it controls |
|-------|---------|------------------|
| `command` | required | Binary spawned; must appear in `VERIFIED_BINARIES` |
| `subcommand` | `()` | Words between the binary and the flags |
| `prompt_flag` | `"-p"` | `None` delivers the prompt positionally |
| `output_format_flag` | `"--output-format"` | Spelling; `None` emits no format flag |
| `temperature_flag` | `"--temperature"` | `None` suppresses the flag entirely |
| `inline_files` | `False` | Read file contents into the prompt |
| `stdin_prompt` | `False` | Deliver the prompt on stdin, not argv |
| `env` | `{}` | Child-only overlay; `${VAR}` names a credential |
| `version_probe` | `("--version",)` | Argv that makes the CLI state its version |
| `auth_probe` | `("auth", "status")` | Argv that reports credential state |
| `priority` | `50` | Position in the candidate order |
| `strengths` | `()` | Requirement keys this provider is preferred for |

## The provider dialects

The table below was probed against the installed binaries on
2026-08-22, not read off documentation.
Flag spellings drift between releases, so the versions are part of the
claim: re-probe before trusting a row against a newer CLI.

| Provider | Binary (version) | Subcommand | Prompt | Format flag | Temperature |
|----------|------------------|------------|--------|-------------|-------------|
| `gemini` | gemini 0.26.0 | none | `-p` | `--output-format` | none |
| `qwen` | qwen 0.4.0 | none | `-p`, deprecated | `--output-format` | none |
| `minimax` | mmx 1.0.19 | `text chat` | `--message` | `--output` | `--temperature` |
| `glm` | claude 2.1.240 | `-p` | positional | `--output-format` | none |
| `muse` | muse 0.2.1 | `exec` | positional | boolean `--json` | none |
| `codex` | codex-cli 0.77.0 | `exec` | positional | boolean `--json` | none |
| `opencode` | opencode 1.18.18 | `run` | positional | `--format` | none |
| `glimmer` | ollama 0.13.1 | `run <model>` | stdin | `--format` | none |

Four of the eight disagreed with what the registry declared, and the
mismatch was reachable from a documented invocation: passing
`--format json` reached the CLI as an unknown argument.
`TestFlagSpellingsMatchTheRealClis` pins every spelling above against
argv, so the suite stays hermetic while the binaries stay the source.

The auth and availability failures cataloged here and in
`modules/observed-failures.md` are what
`Skill(conjure:provider-setup)` exists to answer. It reports which of
these harnesses are installed and authenticated on this machine,
explains each unhealthy one with its fix, installs the missing ones on
request, and stores the answer so an operator is not rediscovering it
from a failed delegation.

### What each CLI does that changes caller code

**gemini** documents no temperature flag and exits 1 on one.
Its `auth status` subcommand is not a status report: it attempts
authentication and can exit with a stack trace.
That probe never runs, because gemini authenticates by API key and the
registry checks `GEMINI_API_KEY` instead.
The check errs the safe way: a host holding cached OAuth credentials
reports `FAILED` for the unset variable rather than claiming a health it
has not confirmed.
Those two reasons are not the same reason, and the probe cannot say so.
The cached credentials do load, and the delegation fails anyway,
because the account requires `GOOGLE_CLOUD_PROJECT`.
`FAILED` was the right answer for a cause it never named.

**qwen** deprecated `-p` in favor of a positional prompt, which still
works but is documented for removal.
More importantly, it exits 0 on a rejected credential: `qwen auth
status` prints `[API Error: 401 Incorrect API key provided]` and exits
0, and a real delegation returns an envelope carrying
`"subtype":"success","is_error":false` while the result text holds the
same error.
Exit code is not a success signal for this CLI, and `--verify` reports
`qwen: OK` today because of it.
That envelope is reachable only with `--output-format json`, which the
executor sends when the caller asks for a format and not otherwise.
Without it the CLI writes nothing but a newline on a rejected
credential, so the documented invocation answers `Success:` and a blank
line.
That byte matters: an empty stdout would have printed `No output`, and
a newline is truthy, so the absence arrives unnamed.
Tracked in issue #685.

**minimax** is the one provider in the fleet that accepts a
temperature, and it branches its output on whether stdout is a
terminal.
With stdout captured it answers `{"error": {"code": 3, ...}}` and exits
3.
With stdout attached to a terminal it opens an interactive picker
asking how to authenticate, and waits.
`verify_service` passes `capture_output=True`, which is what keeps the
probe on the first path, so that argument is load-bearing rather than
incidental: streaming the probe's output for friendlier progress
reporting would hang it until the timeout.

**glm** has no CLI of its own.
The stock `claude` binary reaches Z.ai through the environment overlay,
so its failures read as Anthropic errors and the credential to check is
`ZAI_API_KEY`.

**muse** writes diagnostics to stderr and the result to stdout, so the
captured stdout is clean even though a run prints workspace and skill
warnings.
`muse exec --provider echo "say hi"` runs without credentials and
returns `echo: say hi`, but no caller reaches that path through this
module: `--provider` is not a `ServiceConfig` field, so the free run
exists for a hand-typed command and not for a delegation.
Through the executor, muse stops at `META_API_KEY`.

**codex** answers `Logged in using ChatGPT` and exits 0 from `codex
login status`, which records that a login happened rather than that the
credential still works.
On this host the probe kept reporting success while the delegation
failed with `your refresh token was already used`.
Its diagnostics go to stderr and reached 123 KB for a four-word prompt,
594 of those lines unrelated skill-loading errors, with the sentence
naming the failure on the last one.

**muse and codex** both control JSON with a valueless `--json`.
The contract emits a flag and a value together, and neither CLI can
take that shape: both take the prompt positionally, so a stray `json`
would displace it.
Both therefore declare no format flag, and a caller's `output_format`
request is dropped without a signal.
Tracked in issue #684.

**opencode** exits 0 from `auth list` whether or not any credential is
stored, reporting the count in its output instead.
It reports zero and exits 0 anyway, then falls back at run time to
whatever provider variables the environment holds.
`OPENAI_API_KEY` selected `gpt-5.3-chat-latest` here, and the
delegation ended at `Could not find the appropriate key in your
authentication token`, so the probe's exit code described the file it
read and not the credential it would use.
It spells the format flag `--format` and offers `--variant` where other
CLIs offer a temperature.

**glimmer** takes the prompt on stdin, which is what keeps a large
inlined context off argv and under the 128 KiB `execve` ceiling.
Its probe checks the `ollama` binary rather than the model named in its
subcommand, so `--verify` answers `glimmer: OK` on a host where
`ollama list` is empty.
The delegation does not fail at spawn: `ollama run` accepts the model
name and tries to pull it, so the failure arrives from the registry as
a 412 asking for a newer ollama.
That attempt writes spinner escapes to a captured stdout, so the
result the caller receives carries terminal control bytes wrapped
around the error text.
Tracked in issue #685.

### Observed delegation results and failure shapes

What a delegation returns when `--verify` says `OK`, the failure shapes
a negative sweep produced, and the commands that reproduce them, are in
`modules/observed-failures.md`. Read it when a delegation fails in a way
the dialect notes above do not explain.

## Supply chain

`VERIFIED_BINARIES` records the package, publisher, install command, and
source URL for every binary this module spawns.
Resolving an install command for a binary absent from that map raises
`UnverifiedBinaryError` rather than guessing one.
That is not hypothetical: #655 shipped a service naming a binary that an
unaffiliated npm package publishes.

## Delegation flow

1. `Delegator._ordered_candidates` reads the requirements and the registry
   to rank the providers, over the priority order `Delegator.candidate_order`
   returns.
2. `verify_service` probes the binary and its credentials, resolving the
   environment overlay first so an unset `${VAR}` is a named issue.
3. `_delivered_prompt` attaches file context by the provider's own
   convention: `@path` references, or inlined contents under a byte
   ceiling.
4. `build_command` assembles the argv from the contract fields.
5. `execute` spawns the child with the overlay applied and the prompt on
   argv or stdin.
6. `Delegator.log_usage` appends the call to `usage.jsonl`.

No step checks quota.
Each service carries `quota_limits`, and `quota_tracker.py --status`
reports usage when run, but nothing in this flow asks the quota tracker
whether a task fits.

## Configuration

`config.json` overrides only the fields it names.
An unrecognized field name raises rather than being ignored, and an
unlisted field keeps the value it already had, so overriding one
provider's quota cannot silently reset the flags that make its CLI work.

```json
{
  "services": {
    "gemini": {
      "quota_limits": {
        "requests_per_minute": 60,
        "requests_per_day": 1000,
        "tokens_per_day": 1000000
      }
    }
  }
}
```

## Usage

### From the command line

```bash
uv run python scripts/delegation_executor.py gemini "Analyze this module" \
  --files src/
uv run python scripts/delegation_executor.py gemini --verify
```

Run these from `plugins/conjure`.
The module imports its siblings as `scripts.quota_tracker`, so the same
command from the repository root exits 1 on `ModuleNotFoundError`
before it reads its arguments.

`--verify` names one service.
Bare, it exits 2: `main` routes the flag only when a service is given,
and the Makefile, the README and the provider skills all pass one.
`make -C plugins/conjure delegate-verify` is the loop over every
registered service.

### Through the Makefile

```bash
make -C plugins/conjure delegate-gemini PROMPT='Analyze this module'
make -C plugins/conjure delegate-setup
make -C plugins/conjure delegate-doctor
```

### From Python

```python
from scripts.delegation_executor import Delegator

delegator = Delegator()
result = delegator.execute(
    "gemini",
    "Analyze these files for security issues",
    files=["src/main.py", "src/auth.py"],
    options={"model": "gemini-3.8-flash"},
)

result = delegator.smart_delegate(
    "Summarize this codebase",
    files=["src"],
    requirements={"large_context": True},
)
if result.fallback_reason:
    for attempt in result.attempts:
        print(attempt.service, attempt.reason)
    # No provider answered. Do the work here.
```

`smart_delegate` returns one `ExecutionResult`, with the answering
provider in `result.service`.
It used to return that name in a tuple alongside the result, which was
redundant once the chain became the thing that chose the provider.

It walks the registry order and returns the first real answer, treating
a missing binary, a failed exit and an exit-0 empty stdout alike as
reasons to try the next provider.
A `--model` flag goes out only where the provider declares model ids.
A provider that declares none keeps its CLI's own default.

When the chain is exhausted, or when delegation is turned off,
`result.fallback_reason` is set (`providers_exhausted` or
`delegation_disabled`) and `result.attempts` names what each provider
did.
It does not raise: with delegation on by default, an operator who has
installed no CLI is the ordinary case rather than an error condition.
