# Changelog

All notable changes to the Claude Night Market plugin ecosystem are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.0.0] - 2026-12-23

The project is now Night Market Flow, and its skills work with any coding
agent. This is a major version because install ids changed. An install
that includes leyline moves by itself a day after it says so. Any other
keeps working under the old name until its user moves it. No plugin,
skill or command was removed or renamed.

### Changed

- **Renamed to Night Market Flow (breaking for install ids).** The
  repository is `athola/night-market-flow` and the marketplace is
  `night-market-flow`, so an install id is now
  `<plugin>@night-market-flow`. The name says what the project holds:
  captured workflows for AI coding agents. Links, `openpackage.yml`
  sources, the ClawHub and A2A metadata, the book and the README follow.
  - An install under `claude-night-market` moves by itself. The first
    session after the update says so, and a session at least a day later
    moves the plugins in the background, with their saved data, options
    and on/off state. `/leyline:migrate-marketplace` does it at once.
    `NIGHT_MARKET_FLOW_NO_MIGRATE=1` keeps the old name, which still
    works and updates. Auto-update has to be turned on again. ADR-0034
    has the reasons.
  - GitHub redirects the old repository address.
  - The book is at `athola.github.io/night-market-flow`. The old address
    does not redirect.
  - The README, the book's introduction and the installation guide say so
    at the top. The guide lists every old and new address. Prose, agent
    cards and ClawHub pages use the full name.
  - Kept under the old name: leyline's star marker directory,
    `CLAUDE_NIGHT_MARKET_NO_STAR_PROMPT`, and a reader's saved
    achievements in the book. The ClawHub package names did not change.
- **Skills and tools work with other agents and models.** Claude Code
  stays the default install path, and Claude Code-only hooks are
  labelled as extras. phantom takes `--provider openai-compatible`, with
  http and https endpoints alone and no redirects. It reads
  `PHANTOM_API_KEY`, and `OPENAI_API_KEY` only for api.openai.com;
  hookify rules run from `scripts/hookify_check.py`; herald's and
  egregore's judges take `DOUBLE_SHOT_LATTE_JUDGE_CMD` and
  `EGREGORE_JUDGE_CMD`; egregore's watchdog relaunches the command in
  `agent.relaunch_command` or `EGREGORE_AGENT_CMD`; conjure's war room
  fallback takes `WAR_ROOM_FALLBACK_CMD`. A command that is set and cannot
  be used is reported, and Claude never answers in its place. abstract,
  leyline and egregore name model tiers rather than Claude models.
- **Dependency refresh.** All 21 `uv.lock` files take pygments 2.21.1.
  gauntlet, pensive and phantom take anthropic 2.25, nine plugins take
  types-pyyaml 6.0.12.20261223, and the root takes hypothesis 6.177.3. No
  declared range changed. gauntlet and phantom tell mypy to skip one
  anthropic file that does not parse for Python 3.9.

### Added

- **hookify blocks `rm -rf` on root and the home directory**
  (`block-root-home-delete`), on by default. It also runs through
  `scripts/hookify_check.py`, so other agents get it. `rm -rf build`
  passes.

### Fixed

- **Prompt hooks no longer time out while a session starts.** hookify,
  egregore, memory-palace and sanctum get 15 s on UserPromptSubmit instead
  of 5 s, because a hook that normally takes 0.8 s was killed at 5.4 s on a
  session's first prompt. imbue's scope guard keeps its 30 s and launches
  at most 12 programs to measure a branch instead of 33, and 2 to reuse
  its cache.
- **`/leyline:reinstall-all-plugins` keeps saved data.** It ran a plain
  `claude plugin uninstall`, which deletes the plugin's data directory and
  options. It now keeps the data and sets the options again, and it reports
  a plugin that could not be removed. `/leyline:update-all-plugins` no
  longer ignores an unknown flag and updates anyway.
- **leyline's `star_repo` says when it has starred.** Claude Code does not
  show a message from an async hook, so the hook is now synchronous.
- **phantom's `zoom` returns the region.** A capture of the whole screen
  replaced it, so the model never saw the detail it asked for.
- **Install commands that failed.** The release notes, the OpenClaw bridge
  README and `framework_detect.py` said `claude plugin install
  athola/...`, and conjure's README installed `athola`. hookify,
  memory-palace and spec-kit used `claude install` or `claude plugins add`.
  Each now adds the marketplace and names a plugin, and a test rejects all
  of these forms.
- **abstract resolves a configured `target_repo` through GitHub** before it
  searches for an existing Discussion. A search under a renamed
  repository's old name finds nothing, so the learning was posted again.
  When GitHub cannot answer, nothing is posted and the next session tries
  again.
- **imbue's scope guard measures again when the clock was set back.** It
  replayed its last result, as WSL's clock corrections made it do.
- **The hook performance guide covers all 71 hooks.** It listed 7, with
  timeouts that had since changed. `scripts/benchmark_hooks.py` measures
  them, and a test keeps the table current.
- **The README is an index of about 160 lines, down from 258.** One table lists
  every plugin with a command to start with. The network settings and the
  notes for other agents moved to the book, in "Safety, Network and Data"
  and "Using Other Agents".
- **The README's demo is a new recording** under the new name, half as long
  and a quarter of the size.
- **CI checks that skipped changes they should have read.** The root
  suite now runs on every pull request. A plugin's lock file runs the
  type check, and the root lock file runs lint. The Python 3.9 job also
  covers plugin scripts, the marketplace migration and
  `hookify_check.py`. The commit hook runs a plugin's tests for any of its
  files, not only `.py` and `.md`. The release page starts with the
  changelog section of its version.

## [1.11.0] - 2026-12-21

Process scaffolding that a frontier model does not need is cut or made
opt-in, and code that nothing ran is given an entry point or deleted.
No blocking hook was removed. The guard decisions that changed on
purpose are listed under Changed and Fixed, and
`tests/test_hook_decisions_unchanged.py` replays the rest against a
recorded baseline. Since 1.10.6: 59,127 lines removed, 46,027 added.

### Added

- **conserve notes a tool call into another git checkout.**
  `checkout_guard.py` (PreToolUse) adds one note when an edit, or a Bash
  command's leading `cd`, works in a different checkout from the
  session's, such as a worktree. Commands, skills and rules load from the
  session's checkout. Once per checkout per session, never blocking.
  A Bash read of a `plugins/<p>/skills/<x>/` path that does not exist
  gets the names of the skill directories that do.
- **conserve points a whole-file Bash dump at Read.**
  `tool_output_summarizer.py` adds one line, once per file per session,
  when `cat` of one file or a `sed -n` range over 60 lines prints more
  than 80 lines.
- **Three deleted methods wired to the interface that documented them.**
  They had been removed because only tests reached them. Each turned out
  to be the missing half of something already documented:
  - `memory_palace_cli.py review-room palaces|stats|export` backs
    `/review-room`, which documented those subcommands with no CLI
    behind them. It uses `list_project_palaces`,
    `get_review_chamber_stats` and `ReviewEntry.to_markdown`.
  - The tome research playbook answers `/tome:research-session --list`
    with `SessionManager.list_all`, and `--resume` with `load_latest`.
  - The abstract skill-improver loads `causal_hypotheses` in step 0.
    Step 6 recorded them, but nothing read them back.
- **`/self-improve` (abstract).** Reflects on the previous session's
  transcript and lands small tested harness fixes, then grades them in a
  later run. `scripts/self_improve.py` mines a transcript into a digest
  of typed signals that cite their transcript line, scores recurrence
  across sessions with `dream`, and keeps a ledger that marks each
  applied change `effective`, `recurred` or `pending`. The
  `self-improve-reflect` workflow runs four read-only lenses, a verifier
  per lens and a proposal stage, each run as the read-only
  `session-reflector` agent. The `self-improve-playbook` skill
  carries the constraints, and `.claude/skills/self-improve` adds this
  repository's gates. Rationale and rejected alternatives: ADR-0033.
- **Listing offset.** The descriptions of
  `sanctum:workflow-improvement-planner-agent` (63 words to 24) and
  `abstract:skill-improver` (38 to 16) are cut, which pays for the three
  new listing entries under the word ceiling.
- **Superpowers replication package.** `benchmarks/superpowers_replication/`
  recomputes the rhiever/superpowers-benchmark results from its own
  `scores.csv` with clustered bootstrap intervals, exact sign tests and
  Holm correction. Only one model's drop clears noise before correction,
  and none after it. `benchmarks/live_ab/PREREG.md` preregisters a
  non-inferiority run of this release against 1.10.6.
- **`abstract:scaffolding-audit`.** A meta skill and a read-only scanner,
  `plugins/abstract/scripts/scaffolding_audit.py`, that report per skill
  the always-on description words, the local facts it carries, its
  pressure prose with line numbers, and its inbound references, then
  give a `rewrite`, `fold`, `unrouted` or `keep` verdict. Its benchmark
  module states the evidence bar a skills on/off benchmark must clear,
  with the Superpowers replication as the worked example. The sanctum
  `pr-agent` description was cut from 123 words to 28 to pay for it, and
  the listing ceiling falls from 7,661 to 7,588 words.
- **Pressure-prose gate and repo defaults.** `scripts/check_scaffolding_drift.py`
  runs at pre-commit and fails when a shipped skill gains forced-process
  phrasing over `scripts/scaffolding_pressure_baseline.json`. The
  baseline is empty, so no skill may carry any. The path-scoped rule
  `.claude/rules/skill-frontier-fit.md` loads when Claude edits a skill,
  agent or command and points at the audit and the benchmark bar.
  `bounded-autonomy.md`, the change-control and research-methodology
  project skills, and the `plugin-developer` agent now name both.
- **Pressure prose rewritten.** The audit first reported 71 hits in 19
  skills. 52 were the name "Iron Law", which validators, hooks and tests
  use for the test-first rule, so the scanner now matches an all-caps
  decree instead of the name, and a bare STOP label no longer counts.
  The rest were rewritten: escalation-governance's decree and STOP
  headings, scope-guard's MANDATORY steps, and eight quoted phrases set
  in code. Warning-sign lists in six files lost their "Red Flags"
  titles.
- **Hook decision baseline.** `tests/hook_decisions/` replays every hook
  with a deny path under default, enforce and headless settings and pins
  each decision.
- **Entry points for code only tests reached:**
  - conjure `python3 -m scripts.war_room` (`panel`, `consult`, `tally`,
    `suggest`, `assess`), and the attune war-room docs now call it.
    `assess` computes the Reversibility Score and its mode, which the
    playbook described only in prose;
  - egregore `manifest.py`, `notify.py` and `conventions.py` CLIs;
  - tome `triz --depth`, `ideation` and `research_planner` CLIs;
  - sanctum `python -m sanctum.validators` and `make validate-structure`;
  - imbue `scripts/iron_law_audit.sh`, which finds the merge base and
    runs `iron_law.py --git-log` for `/justify`.
- **sanctum: the task ledger tracks completion.** `TaskCompleted` and a
  `TaskUpdate` to `completed` or `deleted` close a task, and the Stop
  hook names tasks a turn left open, once per distinct set.
- **No AI footer on forge posts.** imbue's `vow_no_ai_attribution.py` now
  also denies a "Generated by Claude Code" footer, a claude.ai/code
  link or another AI attribution line on PR/MR comments, reviews,
  replies and bodies posted through `gh`, `glab`, or a GitHub or GitLab
  MCP tool. It denies whatever the shadow mode, because a post cannot
  be unsent. A body read from a file is not checked.

### Changed

- **`/sanctum:acp` type-checks and reads CI.** It runs the project's type
  check before staging, and after the push it reads the checks for that
  commit and reports green, the failures with their cause, or still
  running. It ended at the push before, and three red runs were reported
  as done.
- **Exit codes (breaking for scripts that read them).** phantom exits 1
  for every stop reason except `completed`, so a run that is stuck, over
  budget or out of iterations no longer reads as a success. attune's
  `validate_project.py` exits 3 for warnings and 2 for a critical failure,
  with or without `--strict`, so 1 always means it crashed. egregore's
  `conventions.py` exits 2 when it is given no files, and its JSON has
  `files_checked`.
- **Dependency refresh, December 2026.** All 21 `uv.lock` files moved to
  the newest releases their declared ranges allow. No range changed.
  ruff 0.17.8 lints and formats the tree as before. The `mypy<2` and
  `tree-sitter-language-pack<1.17` pins stay, for the reasons in their
  comments. A `pip-audit` of every locked version finds advisories only
  on the Python 3.9 and 3.10 branches, where each fix needs a newer
  Python: filelock, pytest and anyio, plus requests and urllib3 through
  conjure's `full` extra.
- **Performance review, December 2026.** 25 hot spots fixed across
  hooks, gates and plugin libraries, each covered by a test. Outputs are
  unchanged unless a line below says so.
  - Commit and CI gates: bandit scans only staged files. The activation
    router walks BM25 postings. The scaffolding drift and capabilities
    sync checks drop the work whose result they never used. The
    capabilities check matches names literally: a documented `he.per`
    no longer matches `helper`. The slop
    scorer skips vocabulary regexes a document cannot match: 7.9 s on
    `plugins/` against 20.9 s.
  - `scripts/plugin_runner.sh` runs plugin gates in parallel when
    `PLUGIN_JOBS` is set (default 1) and stops a plugin after
    `PLUGIN_TIMEOUT_S` (default 1800).
  - Hooks: memory-palace resumes its transcript scan where it ended and
    caches the parsed keyword index (2.66 s to 0.06 s per process). The
    scope guard reuses the branch diff while the tree matches HEAD.
    abstract skips the Stop insight lenses when no log changed.
  - gauntlet: per-file deletes in a build use an index, community
    cohesion takes one pass over the edges, and file collection prunes
    excluded directories (4.15 s to 0.08 s). A build stores its flows
    once.
  - memory-palace: link prediction scores only pairs two hops apart
    (4.44 s to 0.16 s at 2,000 entities). Pairs with equal scores now
    come out in node insertion order. Entity upserts find their old
    search row through the index, and session queries stop loading
    records once the page is full.
  - egregore keeps the newest 1,000 entries of the manifest history log.
- **Make target semantics (breaking for scripts that call them).**
  phantom `check` now runs lint, typecheck and test, and the display
  probe it used to run is `check-env`, which exits 1 when a tool is
  missing. conserve `validate-skills` runs abstract's plugin validator.
  conjure and memory-palace `fix` are the shared `format`. imbue `ci` is
  `check-all`, and spec-kit `ci` adds `type-check`. memory-palace
  `precommit` and `install-hooks` tested for a `.git` the plugin
  directory never has, and skipped. They now run, and `precommit` runs
  every hook across the repository, the fixers included.
- **`make clean` keeps the plugin's `.venv`.** Every Python plugin now
  shares one `clean`, confined to the plugin directory. Use
  `make distclean` to remove the virtualenv as well.
- **The slop gate scores more.** Inflected forms of the tier1 power words
  and of "leverage" now count, and the `phrases:` section of `en.yaml`
  reaches the gate and `--audit`. The `plugins/` ceiling in
  `slop-check.yml` is now 0.
- **minister and memory-palace find leyline through the vendored
  `sibling_plugin_dir`.** A leyline directory with no `.claude-plugin`
  manifest is no longer taken for an install.
- **conserve's PreCompact archive reads errors from tool output.** Tool
  results arrive as a list of text items, and errors were taken only from
  assistant text, where few appear. Decisions still come from assistant
  text only.
- **Oversized skill modules are split.** Each lands under 500 lines:
  - abstract hook-authoring gains `hook-version-notes.md`,
    `performance-tuning.md` and `scope-patterns.md`, and its
    implementation patterns live once, in `common-patterns.md`.
  - subagent-testing gains `test-records-and-automation.md`.
  - conjure delegation-core gains `observed-failures.md`, so each provider
    skill loads about 300 fewer lines.
  - conserve context-optimization gains `agent-teams.md`.
  - imbue proof-of-work drops `iron-law-enforcement.md` under 500 lines,
    merging its cargo-cult table into `anti-cargo-cult.md`.
  - sanctum pr-review splits into one module per phase.
  - scribe slop-detector gains `research-markers.md`,
    `punctuation-patterns.md` and `shape-patterns.md`.
- **Repeated code now lives once**, with unchanged output:
  - the three root plugin runners share `scripts/plugin_runner.sh`;
  - pensive's nine Rust line detectors share one scan loop;
  - parseltongue's async analyzers share one parse preamble and import
    their siblings rather than taking them as callables;
  - leyline's quota status is table-driven;
  - conjure's Delphi and standard war-room runs share one finalization
    step.
  - imbue's vow hooks share `emit_vow` and `session_file_name`.
- **egregore splits two of its scripts.** The night-run git helpers move to
  `scripts/worktree_git.py` and the handoff bypass reader to
  `scripts/argv_bypass.py`. `gate-audit` lists both, so each run starts
  two more read agents.
- **gauntlet and tome public names.** gauntlet `incremental.validate_ref`,
  `ml.features.word_set` and `graph.bare_name`, and tome
  `channels.http.https_only_opener`, lost their leading underscore because
  other modules import them. gauntlet `constants` gains `MIN_DIFFICULTY`
  and `MAX_DIFFICULTY`.
- **tome counts five research channels**, the open web included, in its
  README, manifest, agents and the book.
- **Long functions split into named steps.** egregore's night-run
  `run_task` and `run_item`, four imbue gate functions, and 36 of the 37
  functions over 50 lines in pensive, parseltongue and minister, among
  them the rust_review analyzers, the harden CLI, the parseltongue CLI and
  the minister DORA and project-tracker commands. For pensive,
  parseltongue and minister the output of each split function was compared
  before and after and matched. The rest rely on their existing suites.
- **Two abstract skill modules fall under 500 lines**, and the eval
  playbook names only skills that exist. conserve's context-optimization
  states each MECW fact once.
- **Network side effects are opt-in.** abstract posts to GitHub only with
  `ABSTRACT_GITHUB_POSTING=1` and injects skill advice only with
  `ABSTRACT_SKILL_ADVICE=1`. egregore alerts send only with
  `EGREGORE_ALERTS_SEND=1`.
- **Injected text speaks on a signal.** The imbue scope banner announces a
  threshold once per session instead of every prompt. conserve context
  bands announce once per crossing. Session-start text: imbue 992 to 617
  characters, conserve 951 to 726, sanctum 926 to 466, and nothing on a
  quiet branch. The sanctum Stop hook prints one line in place of a
  22-line checklist, and only when code changed with no test run after.
- **memory-palace.** The research interceptor reads `data/staging`,
  serves reviewed captures only, and is quiet on a miss. The research
  queue writes under the plugin's user data directory rather than into
  other repositories. The capture-index drain gate reads installed
  palaces as well as the checkout, reports without blocking, and blocks
  with `--strict`.
- **Pressure prose retired.** MANDATORY, NON-NEGOTIABLE and Iron Law
  pressure framing, rationalization tables and acknowledgment rituals are
  replaced by the reason or the gate. Superpowers skills are optional
  everywhere ("if superpowers is installed").
- **Bandit runs as two profiles with five skips, down from twelve.**
  `[tool.bandit]` in `pyproject.toml` scans production code and enforces
  B101, B103, B108, B110, B112, B310 and B608. `bandit-tests.toml` scans
  `tests/` and also skips B101 (pytest's assert) and B108 (fake `/tmp`
  paths in payloads). The five left are B105 (matches "token", which here
  means an LLM token), B311 (seeded or non-security randomness), and
  B404, B603 and B607, which fire on any subprocess use. pre-commit, `make
  lint` and `security.yml` run both profiles, and the plugin tables that
  skipped B101 no longer do.
- **Generic skills hold only repo facts.** For example
  `leyline:progressive-loading` went from 17,388 words to 730 and
  `leyline:evaluation-framework` from 10,800 to 5,378. The always-on
  skill listing is 7,588 words, down from 7,699.
- **MiniMax default model.** conjure's MiniMax delegation now defaults to
  MiniMax-M4, matching the expert and large-context models. M3.1-Flash
  stays the fast-response model. A default delegation costs more per
  token as a result.

### Removed

- **Make targets that could not do what their help said (breaking).**
  `memory-profile` (tome, conserve, conjure, memory-palace, leyline) ran
  memory_profiler over code with no `@profile` marks.
  abstract's `check-changelog` and `update-changelog` printed a pointer
  and exited 0. pensive's `demo-fpf-review` and `test-fpf-review`,
  sanctum's `demo-rename`, `demo-resume`, `demo-pr`, `test-rename` and
  `test-resume`, and scry's `test-coverage` named commands or Python
  that do not exist. memory-palace's `clean-queue` cleaned a directory
  the capture hook no longer writes.
- **abstract deprecated shims (breaking).** `abstract.estimate_tokens` and
  the four `abstract.utils` frontmatter wrappers (`extract_frontmatter`,
  `parse_frontmatter_fields`, `validate_skill_frontmatter`,
  `parse_yaml_frontmatter`) were announced for removal in 1.11.0 and are
  now gone. Use `abstract.tokens.estimate_text_tokens` and
  `abstract.frontmatter.FrontmatterProcessor`.
- **tome and phantom names announced for removal in 1.11.0
  (breaking).** From tome, `synthesis.ranker.group_by_theme` (use
  `group_by_channel`). From phantom,
  `cost.estimate_screenshot_tokens`, `ScreenshotTracker.hash_history`
  with its `max_history` argument, `StuckPolicy(recovery_action=...)`,
  and `loop.ClientSetup`, `IterationConfig` and `IterationContext`. A
  root test now fails once a plugin's version is at or past the release
  named in one of its deprecation warnings.
- **conjure `DEFAULT_LIMITS`.** It repeated `GEMINI_QUOTA_CONFIG`; read
  the config, or a tracker's `limits`, instead.
- **Code only tests reached**, in abstract (`optimize_suggestions`,
  `identify_optimization_opportunities`, `compare_versions`),
  parseltongue (the DDD pattern mixin and the coverage-gap and
  test-structure analyzers), sanctum (the command validator's
  skill-reference checks) and spec-kit (the category invalidators).
  Five more removed in the same pass are wired in instead (see Added).
  These stay removed because something shipped already does the work.
  The monitor hook records before and after scores that
  `ImprovementMemory` classifies, which covers `compare_versions`.
  abstract `scripts/skill_graph.py` classifies dangling skill references
  in commands and agents. `test-guide` lists the same untested functions
  as the coverage-gap analyzer. The DDD mixin and the spec-kit cache have
  no caller and no document that promises them.
- **pensive api, math and architecture analyzers stay out of
  `review_prepass.py`.** Each was run on planted defects and on clean
  files from this branch. math found one of four planted numeric defects
  (float equality, not `np.linalg.inv`, `math.log` of a ratio or division
  by `len`) and named no line. architecture missed `pickle.loads` and SQL
  built by concatenation, and reported "should use polymorphism" on all
  three clean Python scripts. api returned nothing on Python, with six
  undocumented public functions and an unvalidated request handler in
  front of it, and nothing on Rust. On TypeScript it flagged unguarded
  `fetch` calls and exported functions with no comment before them, and
  little else that generalizes: input validation is checked only for
  parameters named `userData`, `email`, `query` or `userId`, and breaking
  changes only where a comment announces one. Two regexes a reviewing
  model already covers do not justify restoring about 650 lines.
- pensive review analyzers, their workflow framework and the `psutil`
  dependency, none of which any command ran.
- abstract `wrapper_base`, memory-palace `counter_reinforcement`, conserve
  `growth_analyzer` and `growth_controller`, egregore `parallel` and
  `stage_parallel`, and tome `retrieval.semantic`, `graph.palace_adapter`
  and `metrics.impact`, each with no importer outside its tests.
- `.github/workflows/tome-integration.yml`, whose tests went with the
  removed tome modules.
- 45 skill modules restating general practice, with no reference outside
  their own skill.
- 72 public methods across 13 plugins that only their own tests called,
  with the tests, constants and imports nothing else used. The
  largest cuts are abstract's `skills_eval` scoring and token reports,
  parseltongue's pattern-matching improvement and GoF mixins, pensive's
  Rust security report, and memory-palace's journey, temporal and
  PageRank renderer views. The memory-palace review-chamber API stays,
  because `/review-room` documents its search and stats.
- memory-palace's `keyword_index` and `query_templates` copies of the
  stop-word set, which now import the one `content_features` defines.
- The parseltongue and conserve `tests/README.md` files, which named test
  files that do not exist.

### Fixed

- **Pull request review, December 2026.** 81 findings. Each behavior fix
  landed behind a test that failed first.
  - Ctrl-C stops a plugin suite when `timeout` does not relay SIGINT, as
    on the ubuntu-26.04 runner. `plugin_timeout` passes it on as TERM.
  - imbue's attribution vow checks the text a command would post. Reads,
    and the command that removes a footer, pass. `gh -R`, `gh pr new`,
    GraphQL mutations and GitLab posts are checked.
  - leyline's `noqa_guard` refuses a suppression moved onto a new line
    beside its old one, and nested `watch` no longer outlasts the commit
    hooks' timeout.
  - conserve denies seven more ways to delete the whole home directory,
    `~/**` and `~/proj/../..` among them.
  - `/self-improve` grades a change `recurred` when its Bash failure grew
    into a retry loop, counts only commands that commit, and says so when
    its review agents returned nothing.
  - egregore replaces a recorded pid that another program now holds, reads
    a process's full command line where `ps` cut it at the terminal width,
    refuses `bash -eo pipefail -c` and `git switch --discard-changes` in
    a night run, reports an implementer that never ran as BLOCKED, and
    keeps every change from parallel `manifest.py` calls.
  - sanctum's test tools list a source file that does not parse, generate
    calls that run for keyword-only and async functions, and no longer
    invent a pass or a failure. One torn log line costs only itself.
  - memory-palace scores each note by the words it matches, so an
    unrelated note cannot remove a hit, and reindexes a note marked
    reviewed in place.
  - attune's version fetcher and imbue's package guard use the configured
    HTTPS proxy.
  - The CI report includes bandit findings in test code.
  - The decision replay covers `slop_scan_before_post.py`, and every
    recorded hook must block on some payload or be named with a reason.
- **`/abstract:make-dogfood` asks for targets only for commands a plugin
  ships.** It read every `/word` in a README as a command, so Claude Code
  builtins, other plugins' commands and `/tmp` paths each produced a
  `demo-` and `test-` target request, and `/oracle:setup` was parsed as a
  command named `oracle`. A command now counts when `commands/<name>.md`
  exists and any namespace on it is the plugin's own. The 37 false
  requests are gone, and the namespaced commands they hid now show.
  imbue gains live `demo-justify` and `test-justify`, attune gains
  `demo-validate` and `test-validate`, and scribe's `demo-doc-polish` runs
  the slop audit instead of echoing.
- **Dead slash commands removed from READMEs.** pensive listed
  `/fpf-review` and `/cleanup`, and scribe and three sanctum commands
  pointed at `/slop-scan`, all removed by the consolidation in 3938e309d
  and 81c31ad80. `test_doc_slash_commands_exist.py` now reads plugin
  READMEs and command-table rows, which is how they went unnoticed, and
  counts shipped workflows as commands.
- **The plugin runner's coverage check no longer reads the clock.** It
  compared the `.coverage` mtime against a marker made before `make test`,
  and a wall clock that steps backward (WSL2 resyncs with its host,
  measured at 2.9 s in 20 s) ordered them either way: it rejected spec-kit
  data a run had just written, and in a root test accepted data a run never
  wrote. The runner now deletes `.coverage` before each run and requires it
  afterward. The runner's coverage tests also passed only under
  `uv run pytest`, because the fake plugin found `coverage` on a PATH that
  `uv run` set. They now put the test interpreter's `bin` on PATH
  themselves.
- **conjure `delegation_setup.py` runs by path.** The documented
  `python3 scripts/delegation_setup.py` and the `delegate-setup` make
  targets failed with `No module named 'scripts'` outside the plugin venv,
  whose editable install had hidden it. The script now puts the plugin root
  on `sys.path` before its package imports.
- **Test review, December 2026.** Every suite now runs with zero
  warnings, and four root tests guard what the review found.
  - conjure's tests overwrote the developer's
    `~/.claude/hooks/delegation/provider-state.json` on every run. The
    ledger's default path was `Path.home()` frozen at import, before the
    HOME fixture ran. It is read when a ledger is built, and a root test
    rejects a module-level home path in shipped code.
  - tome's metrics doc cited three memory-palace lines that had moved.
    Only tome's suite runs that check. The memory-palace change that
    moved them stayed green.
  - leyline's usage logger called the deprecated `datetime.utcnow()`.
    Stored stamps keep their shape.
  - conjure's war-room tests mocked a synchronous `Process.kill` as
    async, and one replaced `wait_for` with a stand-in that hid a failed
    call from the test. imbue's class-scoped fixtures were instance
    methods, which pytest 10 removes. Five test files left files open.
  - Ten plugin suites accepted unregistered markers. All now run with
    `--strict-markers`.
  - archetypes' `make test` printed "No test needed" over 31 tests. It
    runs them, and a root test dry-runs every plugin's test target.
  - `tests/integration/test_all_plugin_examples.py` held no tests. It is
    `scripts/check_plugin_examples.py`. The root config no longer passes
    `--disable-warnings`.
- **Skill review, December 2026.** The skill metrics pipeline reported
  numbers that did not come from real use.
  - sanctum: `/update-plugins` Phase 2 globbed the root of the log store
    and read a `metrics` key. The logger writes
    `<plugin>/<skill>/<date>.jsonl` with `continual_metrics`, and every
    list came back empty. It now reads the real layout, computes the gap
    from the outcomes, and skips test and dogfood sessions.
  - abstract: a one-shot script rebuilt `.history.json` from the logs
    without the fixture runs written before Discussion #654, which held
    `abstract:skill-auditor` at a 0.80 gap. The 317 fixture entries
    moved from the logs to `logs.synthetic-archive/`. The script was
    run and removed. Commit `74ba4b7cf` holds it for other stores.
  - memory-palace: `/skill-logs` is removed. No code implemented it,
    `/pensive:skill-history` now covers its listing, and its cleanup
    would have deleted logs the setup hook keeps on purpose. sanctum's
    `/fix-workflow` records changed skills with
    `record_skill_improvement.py` instead of a `/skill-logs add` that
    never existed.
  - Docs named nine slash commands that do not exist. Each now names a
    real one, and a root test fails on the next.
  - pensive: `/skill-review` and `/skill-history` documented options
    no code implemented. `scripts/skill_review.py` and
    `scripts/skill_history.py` now back every one. The docs use the
    ADR-0006 gap and say that duration and outcome describe the Skill
    call that loads `SKILL.md`.
- **Shell review, December 2026.** 17 findings across 41 shell scripts
  and the workflow run blocks, each fixed with a test that failed first.
  - Ctrl-C stops `make test` and the run-plugin-tests hook again. The
    per-plugin timeout added in the performance review had moved each
    suite out of the terminal's process group. Parallel jobs now end
    with the runner and remove their work directory, and a suite that
    times out reports at the limit.
  - egregore: a session that starts with active work records its pid in
    `.egregore/pid`. The watchdog treats an interactive
    `/egregore:summon` as running and recognizes a native-install
    session, which `ps` names by version.
  - Setup hooks: conserve creates a missing state directory and drops a
    dead audit-log rotation that wrote through a fixed name in `/tmp`.
    memory-palace counts its garden past an unreadable subdirectory.
  - leyline: choosing "Cancel workflow" stops the auth prompts, and a
    failed discussions query drops its cached category ids.
  - phantom keeps a detached container's display up when no task is
    given. conjure's `status.sh` reports gemini credentials from
    `GEMINI_API_KEY` and `~/.gemini/oauth_creds.json`.
  - Release scripts: `clawhub-cron.sh` logs to `.clawhub-sync.log` in
    the repo by default. `--retry-failed` rotates slugs that
    fail again. `awesome-submit.sh` reuses a fork kept under its old name
    and exits non-zero when a target has no usable fork. The capabilities
    check names the right direction when a kind has no registrations.
  - CI: the plugin-tests discover job reads its step output through env,
    and a test keeps computed values out of every run block.
- **Math review, December 2026.** 19 scoring and arithmetic defects,
  each pinned by a `test_math_review_2026_12.py` in the plugin it
  touches.
  - memory-palace: a full keyword match no longer scores below the
    keyword match alone. The prompt-injection check scans the whole
    input instead of returning a truncated copy. Session date filters
    compare instants rather than ISO strings. Naive timestamps, future
    tended dates, never-used entries and negative cosine scores are each
    handled. Tied full keyword matches rank by query score. A scoreless
    review entry gets its room's default importance in every sort, and
    duplicate synapses keep the strongest link.
  - gauntlet: no parser emits `TESTED_BY`, so every node scored as
    untested. A resolved call from a test node now counts as coverage,
    and a name-guess link does not. Flow depth
    uses the traced depth, and a file's `CONTAINS` edges no longer count
    against community cohesion.
  - abstract: an untimed failing skill scored priority 0 because a
    missing success rate read as 100%. The friction graduation score is
    now a sum, with tiers above 1 gated on 3+ occurrences across 2+
    sessions, so more evidence never lowers a tier. A zero trend reads
    "flat", and an issue with no readable rate is skipped with a
    warning.
  - conjure counts the per-file token overhead once. leyline leaves
    `glm-5.3-flash` unpriced. `fix_coverage_threshold.py` rounds a
    fractional threshold up instead of truncating it.
- **Makefile review, December 2026.** 44 findings across the root,
  the shared includes and 23 plugin Makefiles, each pinned by a test in
  `tests/test_makefile_review_2026_12.py`.
  - Gates that passed by rewriting the tree: pensive `ci` and
    `quality-check` ran `ruff format`, and conserve and conjure
    `validate-all` ran the fixing pre-commit hooks. They check instead.
  - Gates that could not fail: abstract `check` (`--report` swallowed
    `--scan`), leyline `demo-formatting`, the spec-kit frontmatter
    checks, minister's issue-command tests and conjure `delegate-test`
    when the service list crashed.
  - Plugin recipes call `$(UV)` rather than bare `uv` or `pip`, and a
    test over every plugin Makefile keeps it that way.
  - gauntlet's lint, type and security gates cover `scripts/` and
    `hooks/`, and spec-kit type-checks `scripts/`.
  - The root `<plugin>-<target> TARGET=path` form resolves the path
    before the sub-make changes directory.
  - `benchmark` is one recipe in python.mk in place of eight copies.
    `CLEAN_EXTRA` from the environment no longer reaches `rm`.
- **Bug review, December 2026.** Each fix below was found with a
  reproduction and landed behind a test that failed first.
  - leyline's PostToolUse sanitizer no longer backtracks quadratically
    on a long `height:0` style value. A crafted 544 KB output had
    outrun the hook's 3 s timeout and reached the model unsanitized.
  - leyline's `noqa_guard` refuses only suppressions an edit adds. A
    code change on an already suppressed line passes. Moving a
    directive, or placing a second marker in front of one, is refused.
  - memory-palace reads `Z` timestamps, the format its garden skill
    documents, on Python 3.9.
  - hookify's git block rules see past global options such as
    `git -C repo`, and `git clean --force` is blocked. The four prompt
    rules match regardless of case. `require-spec-before-code` matches
    the absolute paths the harness sends, and `warn-large-commits`
    sees an archive anywhere in a `git add`.
  - conserve's `permission_request` denies the home directory and
    redirects of curl output to system paths, not `~/proj/build` or
    `2>/dev/null`, which now reach the dialog.
  - imbue's read budget counts reads with an empty quoted argument or
    `2>&1`, which had crashed the vow or skipped the count.
  - The post hook reads `gh issue create -F` body files and leaves
    indented code fences unscanned.
  - Pre-commit gates: `slop_score` keeps a path with a space whole,
    `check_noqa` reads comments by token, the link check follows
    GitHub's anchors, link titles and fence nesting, and the
    prose-wrap and exit-criteria gates close a fence only on a
    matching one. The per-file-ignores audit reads ruff's legacy
    table too.
  - Five more fence parsers close a fence only on a matching marker:
    scribe's STE checks, sanctum's consolidation planner, abstract's
    section count and validator, and imbue's wrap validator, which had
    stopped checking prose after the first code block.
  - scribe types quoted transcript text into VHS tapes safely. VHS has
    no escapes, and a quote had ended the string: every Grep summary
    made an invalid tape, and quoted tool output could add keystrokes
    to the recording. Control characters become spaces, and a carriage
    return no longer ends the directive. Tool results sent as content
    blocks replay as text. `scribe.tape_generator.escape_vhs` is
    removed. `vhs_literals` returns the quoted literals to type.
  - egregore no longer parks a red test that prints "rate limit" as a
    usage limit, and a `---` inside a handoff value no longer drops
    the tasks after it. Three more frontmatter readers close only on a
    delimiter line: `fix_descriptions`, imbue's validator and
    abstract's `validate_plugin`.
  - phantom reports a `max_tokens` or refusal stop instead of
    `completed`, and its CLI exits 1. oracle answers 400 for a feature
    too large for a float.
  - imbue's package guard reads more installer options and accepts
    real packages near a popular name. Its scope ramp matches risky
    path words by prefix: `migrations` and `deployment` count,
    `skill-authoring` does not. Its attribution vow reads trailers printed by a
    command substitution inside `-m`.
  - memory-palace indexes non-string tags, and attune reads a ranged
    `requires-python`. sanctum keeps an unreadable deferred ledger
    rather than overwriting it. Eight hooks in conserve, gauntlet,
    memory-palace and pensive exit cleanly on a JSON payload that is
    not an object, where they had exited 1 with a traceback.
- **`self_improve.py` files a shell failure under the command that set
  its status.** A sequence exits with its last statement's status, but
  failures were filed under the first, so `rg ...; ls missing` was
  reported as an `rg` failure. An `&&` chain is now named by every link.
- **leyline's commit guard** sees `git commit` behind `setsid`, `flock`
  (including its lock-file operand, `--wait` and bundled short options),
  `ionice`, `stdbuf`, `watch` and `busybox`.
- **Malformed input no longer crashes hooks** in conserve, memory-palace,
  tome and egregore. A corrupt budget or usage file is set aside and
  replaced, and a non-feed arXiv reply is reported.
- **gauntlet** reads search text as literals in FTS and LIKE queries,
  deletes a file's search rows with its nodes, and no longer passes a
  vocabulary dump as an open-ended answer.
- **imbue's footer check** also reads the message a forge merge writes.
- **pensive PY04** reports `os.system`, `os.popen` and non-literal shell
  flags.
- **Root `scripts/`**: the supply-chain scan reads site-packages and
  normalizes package names per PEP 503, and the root `conftest.py`
  matches ignored directories by path part.
- **gauntlet blast radius** scored its flow factor as 0 every time,
  because nothing stored the traced flows. `graph_build.py` stores them,
  and a flows query leaves them alone.
- **Durations measured on the wall clock** in abstract, conjure and
  sanctum use `time.perf_counter()`. A clock step during a run had
  produced negative execution times.
- **memory-palace degraded mode**: the autonomy store stub lacked
  `record_decision`, so the fallback path raised where the real store
  would record.
- **abstract `validate_plugin`** dropped every leading `.` and `/` from
  a manifest path with `lstrip("./")`, so `./.extra/my-skill` was reported
  missing. Only a leading `./` is dropped now.
- **abstract `skill_validator`** reports frontmatter that is a YAML list or
  scalar as an error instead of crashing.
- **abstract's skill execution logger** truncated tool output before
  redacting it, so a token cut at the limit reached the log as an
  unmatched prefix. It now redacts first, over a bounded margin, and stops
  a full margin short of a clipped buffer's end.
- **abstract `LEARNINGS.md`** lists improvement suggestions in first-seen
  order rather than hash order, so regenerating it no longer reshuffles
  them.
- **sanctum `tasks_manager`** reported a broken abstract install as a
  missing one and silently disabled task management. Only a missing
  `abstract` module takes the fallback now.
- **gauntlet's extractor agent** passed `--output .gauntlet/knowledge.json`
  to a flag that takes the directory, so the knowledge base landed at
  `.gauntlet/knowledge.json/knowledge.json`, where nothing reads it.
- **conserve's context scanner** crashed on a `package.json` whose top
  level was not an object or whose versions were not strings.
- **spec-kit's `cached()`** keyed a call on `repr()` of its arguments. An
  argument with the default object repr carries its address, so the same
  call missed the cache in every new process. It now raises `TypeError`
  and names `data_arg` as the fix (#1307).
- **Eight skills listed their When NOT To Use items twice.** Each now
  names a case once, and a root test fails on a repeat.
- **Docs that ran scripts the wrong way.** abstract's `create-skill` passed
  `skill_analyzer.py` a `--validate` flag it does not have, and minister's
  `create-issue` called `tracker.py add` with flags it rejects. The
  skill-observability and sanctum superpowers guides ran test files that
  do not exist. Two demos in `docs/examples` described projects that were
  never in the repository, and are removed.
- **cartograph's diagram skills** ended with nothing when the Mermaid Chart
  connector was not connected. They now show the Mermaid source and say
  the connector was unavailable.
- **parseltongue's testing guide** listed a test file's assertion types in
  hash order, so the same file gave a different list on each run, and a
  file that failed to parse returned a set, which JSON cannot hold.
- **attune's war-room reversibility module** ran `scripts.war_room` without
  the `CONJURE` guard, which executes the project's own `scripts` package
  when run from the project directory.
- **Docs that named things that do not exist**: memory-palace's
  `palace_manager.py search` and `--process-queue`, oracle's venv path and
  automatic daemon start, cartograph's explorer example and pensive's
  architecture-review test file.
- memory-palace `index prune-orphans` refused to clean rows for captures
  the queue pruned before `forget_stored` was wired in. It now accepts an
  orphan set when every orphan is an auto-capture older than the oldest
  live one.
- conserve context warnings counted subagent tool calls against the
  parent's bands. A subagent payload carries the parent's `session_id`
  and transcript, so its calls spent the parent's warnings. Calls with an
  `agent_id` no longer measure or advance the bands.
- attune war-room docs gave the lowest Reversibility Score as 0.04. Five
  dimensions scored at least 1 give 0.20.
- parseltongue `check-compat` reported Python 3.0 for code the running
  interpreter could not parse. It now reports a floor above the running
  version and reads PEP 695 syntax as 3.12.
- memory-palace cached-knowledge context escaped neither nested role tags
  nor its own delimiter, so captured text could close the wrapper early.
- egregore manifest saves dropped every key the dataclasses did not
  model, including the run mode, and `next` disagreed with the Stop hook
  about remaining work.
- conjure war-room GLM seats read a dash-leading prompt as a flag.
- sanctum test-updates scripts generated files that did not import, and
  the quality checker scored an uncollectable suite as clean.
- Every `urlopen` call is replaced by `http.client`, which clears bandit
  B310 without a suppression: imbue's package guard, the oracle and
  gauntlet daemon clients, attune's version fetcher, and the pinned-version
  and ruff-version checks. None follows a redirect, so a 3xx reads as a
  failed lookup, which each caller already handled. The daemon clients
  now also treat a malformed HTTP reply as an outage instead of raising.
- Production asserts that narrowed types (abstract config, gauntlet
  problem bank, citation verifier, memory-palace index codec, tome
  ideation weights) became explicit errors, so they hold under
  `python -O`. memory-palace's graph wiring reports a failed link
  prediction instead of passing silently. SQL that was assembled at run
  time in gauntlet and memory-palace is now constant, with `json_each(?)`
  standing in for a `?` per item.
- memory-palace `+recall` matched nothing because no unit was ever
  recorded. The session-handoff skill named a staging path relative to the
  project, and the Stop hook reads one under the plugin's data root. The
  skill now stages through `memory_palace_cli.py handoff stage`, which
  writes where the hook reads and refuses an invalid unit with exit 1.
- conjure war-room `convene()` sealed a placeholder string as the native
  seats' answers and reported it as the decision. It now takes a
  `native_responder`, and `convene()` and `convene_delphi()` refuse to run
  without one.
- parseltongue `analyze-async` listed async functions and nothing else.
  It now merges all eight async detectors, and `/check-async` documents
  that output in place of six flags and two tools that never existed.
- tome no longer declares memory-palace, which it stopped importing.
- egregore's orchestrator states its loop contract and the incident behind
  the one-line rule, in place of a rationalization list and an output
  "gate".

## [1.10.6] - 2026-12-11

### Added

- **Project hook: slop scan before a `gh` post.**
  `.claude/hooks/slop_scan_before_post.py` blocks an issue, pull request,
  release or Discussion post whose body carries an em dash, a smart
  quote, an arrow, a double dash, `+` as a conjunction or a tier-1 word.
  It reads inline bodies, body files, `gh api` fields and `--input`
  review payloads, and skips code spans. Over the 100 most recent
  comments in this repository it matched 4. The posting workflows in
  abstract, attune, minister and tome now name
  `Skill(scribe:slop-detector)` before their `gh` call.
- **imbue: differential check against the old code.**
  `verifier-integrity.md` Guard 7 compares old and new versions on
  Hypothesis-generated inputs. A refactor must produce no differing
  input, and a fix whose differing inputs all carry the failing test's
  literal special-cases that test. `justify-playbook` applies it to
  fixes, and `pensive:code-refinement`, `conserve:unbloat` and
  `conserve:elegant-code` to rewrites. Measured case and the reason
  CrossHair is not used: `docs/knowledge-corpus/formal-verification.md`.
- **pensive rust review: bounded proof with Kani.** `unsafe-audit.md`
  suggests a Kani harness for unsafe blocks with small bounded inputs,
  and treats each `kani::assume` and unwinding bound as part of the spec.
- **pensive rust review: absolute paths.** A new `absolute-paths`
  module and detector flag items reached through a crate-rooted path of
  three or more segments in a body (`std::fs::metadata(..)`,
  `crate::a::b(..)`), which belong in a `use` declaration at the head of
  the file. It reports a nit, mirrors `clippy::absolute_paths` as
  checked on clippy 0.1.97, and defers to a project's `clippy.toml`.
- **pensive rust review: lessons without a detector.** error-handling
  now asks for validation before the first side effect and for one
  error variant per failure. duplicate-validators flags an associated
  constant that only aliases a module constant.
- **pensive:** rust-review module `poll-state-machines.md` (#1303,
  contributed in #1336). It flags a `Poisoned` placeholder variant that
  exists only to move a shared resource out of `&mut` and put it back,
  and a stored `Waker` that only a callback the driver polls past ever
  wakes. Each pattern says when the shape is legitimate, and the waker
  check asks for the driver's source before removal. The analyzer flags
  the placeholder case through `analyze_poll_state_machines` when every
  write-back restores a binding an arm took out. The waker case stays a
  manual check.
- **sanctum:** `post_formal_review.py` refuses a merged or closed PR or
  MR with exit 4. It refuses a finding on a line that already has an
  unresolved thread with exit 5, and `--overlap post` posts anyway.
- **sanctum pr-review:** module `pre-post-checks.md` lists the checks to
  run before posting. They cover claims about the target tip,
  suggestions built and tested, sibling MRs trial-merged, static or run
  labels, and a read-back after posting. A GitLab suggestion is anchored
  by content, and an empty suggestion fence deletes the lines.
- **sanctum fix-pr:** module `addressing-suggestions.md` covers
  overlapping suggestions, a target that already merged, a tie-breaker
  between guards, a moved stack head, and flake triage.
- **pensive bug review:** lenses for silent defaults and fallbacks and
  for sibling paths, the two most frequent misses across two sets of
  stacked reviews. The event-order and pinned-dependency lenses grew.
  The rust review covers reads that fail open through `unwrap_or` and
  configured durations that panic at zero. The test review asks whether
  a "passes on revert" result came from a revert that was run or one
  that was reasoned.
- **memory-palace: MCP web tools are captured.** The capture hook also
  stores results from six MCP search tools (You.com, Exa, Exa advanced,
  Tavily, Brave, Perplexity) and four fetch tools (the official `fetch`
  server, Firecrawl scrape, Tavily extract, Exa fetch). Tools are matched
  by name on an allowlist. A mail or drive search never reaches the
  queue. A batched fetch stores one capture per page, at most 5. The
  same tools count toward the 3 web calls that queue a research session.
  The local-knowledge check runs before them too, and `cache_only` mode
  blocks them as it blocks WebSearch. Each parser follows the released
  server's output. The tools left out, and the harnesses whose hooks
  cannot carry results, are listed in
  `knowledge-intake/modules/hook-integration.md`.
- **pensive:** `/red-team-review` reviews one change before merge from
  four sides in one report: its surface, an attacker's pass over its
  inputs, a bug hunt, and a verdict on what breaks. A finding needs a
  failing input and evidence, and must survive a disproof attempt. The
  method is in the new `red-team-review-playbook` skill.
- **commands:** `/update-models` runs the model and harness sweep beside
  the other `/update-*` commands: detect drift against
  `.claude/upstream-baseline.json`, research what changed, sweep and
  prove, then record the new watermark. `--check-only` stops after
  detection.

### Changed

- **sanctum: /pr-review and /fix-pr match how their posts behave.**
  `output-hygiene.md` names the slop-before-post hook and says a marker
  a review reports goes in backticks. `/fix-pr` comments the fix on an
  already-posted finding's Discussion, because the insights script skips
  a claimed finding and never edits it. A later review round writes its
  own `review-round<N>.md` file, and a fix summary corrects an earlier
  round's wrong disposition in a section of its own.
- **attune: backup stamps are UTC.** The `.backup/<stamp>` directories
  and `.bak.<stamp>` files from `attune_init` and `attune_upgrade` were
  stamped in local time, so two machines could write the same name for
  different moments. The format is unchanged.
- **Refactors ported from the June review pass, no behavior change.**
  sanctum's meta-evaluation, quality checker and registration scripts,
  hookify's converter and rule suggester, scribe's spelling scan and
  tape renderer, and tome's academic and TRIZ channels gained shared
  helpers in place of repeated code. conserve's context-scanner
  `renderers.py` became a package that re-exports every name it had.
  `MetaEvaluator` accepts an injected skill inventory.
- **models and harness:** the ledger records harness 2.1.346 and the
  Opus 4.5 and Sonnet 4.5 deprecations. conjure's MiniMax expert and
  large-context model move to MiniMax-M4. gauntlet disables thinking only
  for its default variation model. An override model keeps its own
  default. phantom refuses a model that takes the computer-use toolset
  only, before any call is made.
- **docs:** a prose pass over rules, skills, ADRs, guides and plugin docs
  removes em dashes, semicolon splices, prose arrows and British
  spellings, and rewraps at 80 columns.

- **sanctum:** `/pr-review` holds each change to one bar in the new
  `pr-review-playbook` module `pr-bar.md`: one job, a test that fails on
  the old code, realistic cases only, existing and updated behavior,
  scope, and the ask with its step. The posted summary review now ends
  with `Split:`, `Ask:` and `Test:` lines and carries one two-sentence
  note per finding. The Why, Proof and Teachable Moment paragraphs stay
  in the local report and are no longer posted. A description written
  from scratch uses the repository's own template first, and the bar's
  template only when there is none.

### Fixed

- **docs: the skill-scoping guide registers its hook where Claude Code
  reads it.** The example put a flat entry with a 5000 timeout in
  `.claude/hooks/hooks.json`, which is not read for a project. It now
  goes under `hooks` in `.claude/settings.json` with the nested
  `type: command` shape and a timeout in seconds.
- **phantom: an API failure stops the loop instead of losing the run.**
  A rate limit, auth failure or dropped connection from the Messages API
  raised out of `run_loop` and discarded the messages, action count and
  cost gathered so far. It now stops with `api_error`, records the cause
  in `LoopResult.error`, and the CLI prints it. A bash tool call that
  cannot start (`OSError`) returns an error tool result instead of
  crashing the loop.
- **spec-kit:** `@cached(data_arg=...)` finds a positional argument on a
  function another `functools.wraps` decorator wraps. It read the wrapper's
  code object, found no such name, and gave every call one key, so later
  calls returned the first call's result.
- **sanctum:** `post_formal_review.py` reads every review thread on a
  GitHub PR before its overlap check. It read the first 100. A PR with
  more threads could then take a second suggestion on a line that already
  had one.
- **abstract:** the daily aggregation treats a timeout as "another run
  holds the lock" only while taking the lock. A timeout inside the run
  was returned silently and the run left unrecorded.
- **pensive rust review:** the absolute-path check reads a line that
  opens with a dereference (`*std::sync::Arc::get_mut(..)`) as code, and
  skips a `macro_rules!` body whose brace opens on the next line.
- **tome:** a finding's `metadata` is an object and its channel list holds
  only names, however the finding is built. A string there was counted as
  one channel per letter, and a null `metadata` crashed the report.
- **memory-palace:** the web research hook exits cleanly on a payload it
  cannot read. A null `tool_name` crashed it.
- **conjure:** a war-room audit reads a timestamp without a zone as local
  time, the zone the orchestrator wrote it in. A pair with one zoned time
  was off by the machine's UTC offset.
- **gauntlet:** a full-text rebuild reads the nodes inside its write
  transaction. A node another process committed between the read and the
  rebuild was missing from the index.
- **scripts:** `framework_detect.py` reports no harness for an `AI_AGENT`
  value with no name before its `@` or `_`, where it reported an empty
  one.
- **docs:** the harness-deltas rows for 2.1.325 and 2.1.345 say no skill,
  command or agent here declares frontmatter hooks or `allowed-tools`.
  The plugin reference's hook survey is regenerated from every
  `hooks.json`. The marketplace checklist states what the 2.1.346
  validator reports.

- **abstract:** the daily learning aggregation hook runs on Windows. It
  imported `fcntl`, which Windows lacks, so it failed on every prompt; it
  now takes the shared cross-platform file lock.
- **abstract:** skill timing state is saved on Windows. Its filename held
  colons, which Windows rejects, so no skill duration was ever recorded
  there. The parts are now joined with `@`.
- **tome: canary records survive the research workflow.** The workflow
  schema had room only for free text, so `parse_envelope` saw no canary
  and reported every controlled channel as uncontrolled. Agents now
  return a `queries` list, and the result carries one parse-ready
  envelope per agent.
- **gauntlet graph search:** a word inside a camelCase or PascalCase
  name now finds it. On this repository's graph, `store` returned 221
  nodes without `GraphStore`, because FTS5 keeps `GraphStore` as one
  token. A `name_tokens` column holds the split words at a low BM25
  weight, and exact names still rank first. `--kind` now filters inside
  the query: `search("graph", kind="Class")` returned nothing while
  other kinds filled the row limit. Graphs built earlier, and rows an
  older gauntlet writes, are rebuilt on open in one transaction.
- **tome:** a channel that delivered findings no longer reads as empty
  when its agent did not log the fetch that found them. The false
  "little published work" story it caused is gone. The research
  playbook now says what to do when a plan has more channels than the
  host lets a session dispatch, and the research workflow's
  description lists the `web` channel it already ran.
- **tome:** a channel whose only finding duplicated another channel's
  URL no longer reads as empty. Deduplication kept one finding per URL
  and dropped the other channel. The kept finding now lists every
  channel that returned it under `metadata["channels"]`. The gap
  check, the coverage score and the report's cross-reference advice
  read that list.
- **leyline noqa_guard refused edits near an existing suppression.**
  It scanned an edit's whole new text, so carrying an existing
  `#![allow(...)]` along was refused. It now compares an Edit with its
  `old_string` and a Write with the file it replaces, and reports only
  the suppressions the edit adds.
- **hooks under Cursor:** Cursor runs these plugin hooks and maps the
  `Bash` matcher to its `Shell` tool, but the hook bodies checked for
  `Bash` and read `tool_response`, which Cursor does not send. The leyline
  sanitizer, the imbue vows, hookify bash rules, and the gauntlet and
  cartograph graph refreshes now accept `Shell` and read `tool_output`.
  Under Cursor the sanitizer cannot replace the output, and whether its
  added context reaches the model is untested in real Cursor. conserve reads the transcript the payload names and skips the
  context warning under Cursor, whose transcripts carry no usage.
- **env names Claude Code does not set:** `framework_detect.py` detects
  Claude Code by its own markers, not the never-set `CLAUDE_CODE_VERSION`,
  and reads its version from `AI_AGENT`. It also names Cursor, Codex,
  Gemini CLI, Qwen Code, OpenCode and any harness that sets `AI_AGENT`,
  and asks the harness binary for a version the environment lacks.
  The abstract, leyline and sanctum stores and conserve's transcript
  lookup honor `CLAUDE_CONFIG_DIR` before `CLAUDE_HOME`.
- **models other than Claude:** session cost prices GLM, Kimi, DeepSeek
  and MiniMax, the providers reached through Claude Code's endpoint swap.
  The leyline usage summary gives a dollar range from the model's list
  price, for the models conjure delegates to plus Kimi and DeepSeek.
  Prices come from each vendor's page, read 2026-12-04. A model with no
  published price is still reported as unpriced, not guessed. The MECW
  window (`LEYLINE_CONTEXT_WINDOW`) and the gauntlet variation model
  (`GAUNTLET_VARIATION_MODEL`) can be set. The war room no longer records
  `claude-opus` as the model of a native expert.
- **skills outside Claude Code:** the hot-path skills that required the
  Agent tool, task tools, `AskUserQuestion` or `CLAUDE_PLUGIN_ROOT` now
  state what to do without them. `tests/test_harness_fallback_lines.py`
  holds the clauses in place.
- **conserve:** each line of `.claude/logs/permission_denials.jsonl` names
  the session it came from (#1339). The logger read `CLAUDE_SESSION_ID`,
  which Claude Code does not set, and wrote `unknown` on every line. It
  now reads `session_id` from the hook payload.
- **conserve:** the PermissionDenied logger's retry signal now reaches
  Claude. The hook printed a top-level `retry`, and Claude Code reads only
  `hookSpecificOutput.retry`. A denied Read, Glob, Grep, WebFetch or
  WebSearch call now tells Claude to make the call again only if the user
  asked for it. The classifier checks the repeated call, and auto mode
  pauses after 3 blocks in a row.
- **conserve:** the context warning, the pre-compact archive and the
  tool-output summarizer now find their own session's transcript. They
  read `CLAUDE_SESSION_ID`, which Claude Code does not set, and fell back
  to the newest transcript in the project. With two sessions open in one
  project, that can be the other session's. They now read
  `CLAUDE_CODE_SESSION_ID` first.
- **leyline:** `deferred_capture.py` defaults `--session-id` to the running
  session. It read `CLAUDE_SESSION_ID`, which Claude Code does not set, and
  fell back to a timestamp. It now reads `CLAUDE_CODE_SESSION_ID` first.
- **sanctum:** `claude plugin validate --strict` passes. The validator read
  the 28 module files under `commands/` as slash commands and failed each
  one for having no frontmatter. They moved to `command-modules/` with the
  same layout, and every reference to them moved too.
- **hookify:** bash rules now block the shell lines a skill injects while
  it loads. Claude Code runs those without PreToolUse, so a block rule
  never saw them. The guard registers on `PreSkillShellCommand`
  (2.1.332+). Older harnesses never call it and keep the PreToolUse
  coverage.
- **imbue:** the bounded-discovery vow counts searches made through Bash.
  On macOS, Linux and WSL, Claude Code ships without the Glob and Grep
  tools, and `cat`, `sed -n`, `rg` and `grep` went uncounted. A Bash call
  counts only when every step in it is discovery, and a Bash edit that
  Claude Code records in `bashEditDiff` resets the count.
- **abstract:** the hook validators accept `PreSkillShellCommand`
  (Claude Code 2.1.332) and `Interrupt` (2.1.335).
- **memory-palace:** the URL intake hint drops a closing backtick, lists
  a repeated URL once, and skips a background subagent's report, which
  also reaches UserPromptSubmit.
- **upstream drift:** the dated-ID check no longer reads the macOS
  scratch path `/private/tmp/claude-501` as a model ID.
- **abstract:** the generated `LEARNINGS.md` opens with frontmatter
  carrying a `description`. It sits in `~/.claude/skills`, so skill sync
  tools copy it to Cursor and Codex, which refused to load it without one.
- **leyline:** `is_git_commit` detects `'git'`, `"git"`, `\git` and
  `git 'commit'`. The shell runs each as a plain commit, and each slipped
  past every gate built on the check, imbue's vows and gauntlet's
  precommit gate among them.
- **gauntlet:** `git_index_recheck.py --install` replaces a hook line an
  older gauntlet wrote, under an older plugin path or in the unguarded
  form. It used to print "already exists" and exit 1. Only a whole line
  in a form gauntlet wrote is replaced. A comment or a chained
  `&& make lint` in the user's hook is kept.
- **pensive math review:** `math.sqrt(x + 1) - math.sqrt(x)` and the
  `np.sqrt` form are flagged as unstable, like the bare `sqrt` form.
- **conserve:** a relative import such as `'../shared'` that resolves to
  an `index.js` above the scan root is skipped. It aborted the whole
  import-graph build.
- **conjure:** a session `last_activity` written without a zone is read
  as UTC. The session lookup raised `TypeError`.
- **abstract insight registry:** a `claimed_at` or `posted_at` that is a
  number, null or zoneless reads as expired or as UTC. An entry or hash
  table of the wrong type reads the file as empty with a warning. Each
  of these raised `TypeError` or crashed `check_local` on the
  hand-editable file.
- **scribe preservation check:** a fix pass that flattens a code block's
  indentation, or turns a Makefile recipe's tab into spaces, is reported
  as a change. An unclosed fence keeps its last line, and `1,2,3` revised
  to `1, 2, 3` no longer reads as a lost number.
- **tome:** a topic whose first word passes GitHub's 256-character
  search limit, such as a pasted URL, is cut to 256 characters. The
  search used to run with an empty query.
- **memory-palace: WebSearch results are captured (#1341).** The hook
  read `url` on each entry of `results`, one level above where Claude
  Code puts the hits (`results[].content[]`). No search in the shape
  Claude Code sends was stored, and the user saw only the storage
  reminder. Titles and snippets now
  pass the safety checks WebFetch content gets. The graph id of a search
  changes from `websearch_<slug>` to `websearch_<hash>`. The slug made
  any query without ASCII letters or digits, a Korean one for example,
  `websearch_untitled`. Each such search renamed the entity of the one
  before.

## [1.10.5] - 2026-11-30

### Added

- **scribe:** `scribe.preservation` compares a draft with its revision
  and exits 1 when the fix pass dropped a number, code span, link,
  path, version or arXiv id. `doc-generator` and `voice-generate` run it
  after the fix pass.
- **scribe:** `scribe.voice_drift` reports the voice markers a revision
  moved. It never fails, and its cutoffs are uncalibrated.
- **scribe:** `slop_score.py --audit` prints a one-line fix under each
  high-confidence finding.
- **scribe:** `slop_score.py` reads the `//` and `/* */` comments of
  Rust, Kotlin, TypeScript, JavaScript, Java, Go and Swift files named
  directly, so a doc comment written against removed code surfaces as
  `temporal_residue`.
- **pensive:** `bug-review` carries five change lenses (state
  combinations, event order, nondeterministic choice, contract
  collapse, pinned dependency behavior), each run only when its trigger
  matches the diff and posted only with its evidence.
- **sanctum:** `pr-review` runs each new or changed test against the
  merge base and reports one that passes there, then reverts each
  behavior-changing hunk and reports one no test notices. Q4 searches
  outside the diff for comments and docs that still state behavior the
  diff changed. `validate-pr` runs both checks on every test and hunk,
  and `pr-prep` runs the same checks before the PR opens.
- **scribe:** the slop catalog catches what the unslop and stop-slop
  skills flag and it missed: inflated words (supercharge, democratize,
  vibrant), buzzwords beside cutting-edge (world-class, game-changer,
  future-proof, enterprise-grade), the "I hope this helps" sign-off,
  "Here's the thing:", and claims credited to unnamed experts. A
  `slop-detector` module compares the external skills and what each
  measured.
- **scribe:** voice profiles carry 3-5 exemplars, a banned list applied
  after drafting, and a preserve list the cleanup pass leaves alone,
  gathered by an interview step in `voice-extract`.
- A project `CLAUDE.md` holds the maintainer's writing rules, with
  caveats from ADR-0032.

- **sanctum:** `pr-review` records whether the need and the approach were
  settled before the PR, and where. A settled decision is checked rather
  than re-argued, and disagreement with it is a new REVISIT finding,
  posted on the decision record instead of blocking the merge. A
  design-bearing change with no record gets its design reviewed first.
  The report lists the files read lightly, and every file is still read
  for fit with the rest of the system. On the author side, the
  description links where the approach was agreed and names where to
  look, and `pr-prep` warns before a design-bearing PR opens without a
  record. Changes that draw design feedback in review are abandoned more
  often (Zanaty et al. 2018). ADR-0031 records the decision and the
  evidence, including the part of the proposal no source supports.

- **gauntlet:** `scripts/git_index_recheck.py`, called from git's own
  pre-commit hook, refuses an agent commit whose index the PreToolUse gate
  never saw: `git add -A && git commit`, `commit -a`, `--include` and
  `commit <paths>` (#1172). The README shows the one-line install. A
  plugin update that removes the script turns the hook into a warning
  naming `--install`, rather than failing every commit in the repository.
  In gate mode the PreToolUse gate denies a Bash command that runs two
  commits, because it records one index and the first commit consumes it.

### Changed

- **sanctum:** an inline `pr-review` comment states the defect, then
  its trigger and evidence, then a suggestion or one question naming
  the options. Severity headers and the Why, Proof and Teachable Moment
  paragraphs move to the summary review. `post_formal_review.py` posts
  the finding body alone, with `optional:` on a suggestion. An inline
  code suggestion is the strongest measured predictor of resolution
  (arXiv 2607.21997).
- **rules:** `.claude/rules/slop-scan-for-docs.md` loads a core of 880
  words in every session, down from about 3,900. Its pattern lists sit
  in `.claude/rules/slop/` and load through `paths:` when markdown, the
  scorer or the detector is in play (ADR-0032).
- **scribe:** `doc-generator` and `voice-generate` draft without the ban
  list in the prompt, then audit the draft and rewrite only flagged
  spans. Voice review runs after those fixes, and an em dash is
  rewritten instead of swapped for parentheses.
- **imbue:** `rigorous-reasoning` restates a user's claim as a question
  and answers it under the opposite assumption before agreeing.

- **activation eval:** a command and the playbook skill it invokes
  score as one answer in the router metric and the live analysis. A
  prompt routed to either reaches its target. 32 pairs, including
  `tome:research-session` with `tome:research-playbook`. The router MRR
  baseline moves from 0.4400 to 0.4629 with no description changed.
- **scripts:** `fix_descriptions.py` exits 1 when a file still needs a
  manual fix, with or without `--apply`.
- **gauntlet, breaking for direct callers:** `get_changed_files` raises
  `ChangedFilesUnavailableError` on every git failure. Its `strict`
  parameter and the fallback to staged files are gone, because the
  default mode made "could not tell" look like "nothing changed". The
  only production caller already passed `strict=True`.
- **deprecations:** each deprecated shim in abstract, phantom and tome
  now names 1.11.0 as its removal release. `estimate_tokens` leaves
  `abstract.__all__` and stays importable by name until then.
- **gauntlet:** a full graph build of this repository takes 27 s, down
  from 459 s. The duplicate-call check during call resolution scanned
  every CALLS edge per lookup until an index on `(kind, source_qn,
  target_qn)` made it a seek, and graphs built earlier gain the index
  on their next open. Flow tracing now reads each node's edges once per
  build rather than once per flow, and name sanitizing uses
  `str.translate`. Stored flows are unchanged.

- **BREAKING:** 32 skills that shared a routing id with a command or
  workflow take a `-playbook` suffix (for example `pensive:bug-review`
  becomes `pensive:bug-review-playbook`), and two commands take
  `-session`: `/attune:skill-library-session` and
  `/tome:research-session` (#1055). The listing showed one description
  per id, so the hidden one never reached routing. `Skill()` calls to the
  old skill ids now resolve to the command or workflow.
- **abstract:** the homeostatic monitor prints nothing on a healthy run
  and adds one `additionalContext` line when the skill just run is
  unstable (#1053). `HOMEOSTATIC_MONITOR_DEBUG=1` prints the full report.
- **memory-palace:** `hooks/memory-palace-index.yaml` is no longer
  tracked (#1067). Hooks rewrite it on every capture, so each branch held
  a stale copy and two capturing branches conflicted. The hook creates it
  on first use. Switching to a branch that still tracks it overwrites the
  local copy.

### Removed

- **tome:** `build_reddit_search_url`, which only tests called (#1075).
- **sanctum:** `SkillValidator.validate_references`, which only tests
  called.
- **sanctum, abstract:** the `extends:` command frontmatter key, which
  nothing reads, and abstract's unused `build` dev dependency.

### Fixed

- **scribe:** voice profile bans no longer reach the generation prompt,
  the preserve list is loaded, and no skill offers parentheses for an
  em dash.
- A Bash `--audit` run points at the slop guidance it never loads.
- `vague_attribution` no longer matches "observers".
- **tome:** a channel reporting `result_count: null` no longer stops a
  session's synthesis, and the GitHub API search trims a long topic to
  the 256-character limit instead of failing with HTTP 422.
- **imbue:** the two `vow_bounded_reads` tests of a denied counter open
  patch the hook's `secure_open` and check the increment handler's own
  warning (#1304, #1332). Patching the global `os.open` let `main()`'s
  catch-all pass them with that handler deleted.

- **abstract:** the insight engine opens one Learnings discussion per
  observation. The unused-skill and critical-failure health checks
  carried live counts in the dedup hash, and each new count posted
  again (#1306, #1312: 12 posts of one finding). Two sessions stopping
  together also both posted, and the later one's save erased the
  other's record, because each hook held the registry as read at
  start. Every check and write now rereads the file, writes land by
  rename, and a poster claims the finding under a file lock before it
  posts. A record saved before this release does not match the new hash,
  and its finding posts once more before it stops.
- **abstract:** the homeostatic monitor's context line names
  `/abstract:improve-skills`, or the metacognitive skill, when a skill
  reaches its improvement threshold. The flag used to reach only debug
  output and stderr.
- **pensive:** performance review no longer lets a `set` or `dict`
  argument in one function hide a list scan of the same name in another.
- **egregore:** an untracked file whose name is not UTF-8 is diffed and
  reverted like any other. Git's error text no longer reaches the
  babysitter as a diff when a file vanishes before its diff (#1308,
  #1311), and the name unquotes to the bytes on disk instead of a path
  that does not exist.
- **herald, egregore:** the Stop hooks allow a stop by leaving out
  `decision`, as the hooks reference documents, instead of sending
  `"approve"`, a deprecated PreToolUse value.
- **sanctum:** the SessionStart policy hook injects its policy when
  stdin holds a JSON array or scalar. It raised `AttributeError`
  before, and the session started with no governance text.
- **Test review (2026-11-27):** 48 tests were strengthened or added
  where a broken version of the code they name still passed. Examples:
  the citation verifier's window, the read-counter path guard, harden
  `--strict` at HIGH, conserve's 0.95 estimate cap, conjure's exit 1 on
  a failed delegation, memory-palace AND search and `min_score`, and
  tome's summary counts. 47 tests that asserted only on literals in
  their own body, or on a helper defined in the test, were removed. 14
  content tests replace the ones that paraphrased real skill text.
- **API review (2026-11-27):** documented invocations that the parser
  rejected now name real flags, subcommands and paths. The affected
  docs were abstract's validator flags and `abstract-skills validate`,
  attune `arch-init --lang` and `--skip-research`, `validate
  --suggestions`, conserve `growth_analyzer` with a path, conjure's
  `tools/` directory, egregore `--indefinite` and minister `python3 -m
  minister.dora_metrics`. `/oracle-setup` exits 1 when provisioning
  fails. gauntlet `graph_query.py` exits 1 on an error result, and its
  ignored `--files` flag is removed. attune scaffolds Python 3.9 from
  every command. pensive exports `PerformanceReviewSkill`, accepts
  `file_path` by keyword on every skill, and keeps `harden --sarif`
  stdout empty on a tree with nothing to scan. imbue's verifiers write
  usage errors to stderr. scribe `detect_format` raises on an
  unreadable file.
- **pensive:** the performance review reported 180 hotspots in this
  repository's source, and every one checked was a set or dict lookup,
  a pattern built from the loop variable, a copy of the current item, or
  a walk of a nested structure. It now classifies a receiver by its
  annotation, set algebra, a typed fallback, tuple unpacking, a
  same-module return type, and a constant from a sibling module. It
  reports `re.compile` and copies only when they could be hoisted, and
  nested appends only across independent collections. A method that
  calls a module function of the same name is no longer recursion. The
  rescan reports 43, each a bounded or intended pattern.
- **leyline:** `auto-star-repo.sh` passes the GitHub token to curl on
  stdin (#1305). With `-x` and `BASH_XTRACEFD` the trace printed the
  token, and curl's argv showed it to every local user through `ps`.
  The curl fallback now needs curl 7.55.0 or later for `-H @-`. The test
  for the traced fd skips where the bash on `/usr/bin:/bin` predates 4.1,
  as on stock macOS, which has no `BASH_XTRACEFD`.
- **scripts:** five check scripts failed open on the input they exist
  for: `check_noqa.py` (an apostrophe in a comment hid a suppression),
  `check_hook_modernization.py --json` (always `success: true`),
  `check-markdown-links.py` (every missing `./modules/` link skipped) and
  `fix_descriptions.py --check` (unparsable frontmatter counted as
  compliant) (#1069). `--apply` and the dry run list a file they cannot
  rewrite (bad YAML, a truncated "DO NOT.") as needing a manual fix,
  instead of counting it as updated.
- **hookify:** the safe-defaults test reads the rule's `action` field
  instead of searching the file text, and the cited-paths test checks
  paths cited from `plugins/*/workflows/*.js` (#1070).
- **abstract:** the delta lens skips a window with no runs instead of
  reading it as a 0% success rate (#1071). `promote_discussion_to_issue.py`
  looks up the Learnings category by name in the target repo, so a fork
  finds its discussions (#1132).
- **abstract:** `tool_performance_analyzer.py` uses the `skills_eval`
  analyzer instead of a drifted copy, and records a tool whose output is
  not UTF-8 as an error row (#1075).
- **imbue:** the npm package guard no longer starts on `npm run` (#1072).
- **egregore:** a babysitter judge call that hits a usage limit writes a
  cooldown, so the next item does not retry into the limit (#1073).
- **memory-palace:** keyword index ids are the relative path, so
  `foo/bar.md` and `foo--bar.md` no longer overwrite each other (#1076).
- **gauntlet:** the in-loop variation provider shifts `12,345` as one
  number and leaves decimals alone, instead of splitting them, and still
  shifts each element of `[3,1,2]` (#1172).
- **parseltongue:** twelve `testing_guide` coverage tests pass code that
  reaches the branch they name instead of an empty string (#1068).
- **leyline:** the stewardship description names all five virtues (#1132).
- **gauntlet, imbue:** the shared commit detector recognizes
  `/usr/bin/env git commit` and a backslash-newline between `git` and
  `commit`; both passed every commit gate. The attribution vow catches a
  trailer after an unquoted `-m` or in a `$'...'` message, and no longer
  reads hyphenated prose such as `sub-system` as a `-m` flag.
- **scribe:** replay redaction covers prefixed names (`DB_PASSWORD=`,
  `GITHUB_TOKEN=`, `SECRET_KEY=`) and runs in linear time. Words such as
  `bypass:` and `compass=` keep their values.
- **memory-palace:** the capture index loads and dumps through libyaml,
  so parallel captures no longer time out and get deleted. Research
  queue entries and dependency digests resolve at `CLAUDE_PROJECT_DIR`
  instead of the session's last `cd`. A repeated search stores one file
  and names the existing capture, without announcing or registering it
  again.
- **gauntlet:** open-ended scoring caps the length feature, so padding no
  longer turns a partial answer into a pass. Blast radius counts
  deletion-only hunks and assigns each hunk to its own file. An
  incremental graph build on an unstamped graph builds in full.
- **oracle:** a venv without pyyaml reads as unprovisioned, `daemon.log`
  says to rerun `/oracle-setup`, and setup repairs the existing venv.
  SessionEnd no longer creates `~/.oracle-inference` for users who never
  enabled the plugin, and dead-session markers are removed.
- **pensive:** `harden --sarif` writes repo-relative URIs, PY02 reads a
  positional `Loader`, the thread-leak check exempts each daemon thread
  rather than the whole file, and the tiered audit follows renames.
- **sanctum:** a planted notify state file can no longer crash the Stop
  hook or silence notifications. pensive and attune `demo-skills` name the
  renamed skill directories.

- `scripts/clawhub-submit.sh` publishes each plugin as its own
  `night-market-<plugin>` bundle package from the tagged source. ClawHub
  takes a bundle only with exactly one `.claude-plugin/plugin.json` at
  its root, and the repo root holds the marketplace, so the single
  repo-wide publish failed on every release. A version already published
  is skipped.

## [1.10.4] - 2026-11-23

### Added

- **conserve:** `scripts/session_cost.py` reads a session transcript and
  splits its spend into uncached input, cache writes, cache reads and
  output, weighted by each model's price multiples, and ranks tool
  results by what re-reading them cost. Billed-run studies found token
  reduction a weak predictor of cost (arXiv 2607.12161), and on one
  472-request session here re-reading tool results was 5.6% of spend.

- **leyline:** `file_lock(path, timeout=...)` polls for the lock until
  the deadline and then raises `TimeoutError` naming the lock file, for
  hooks that must give up before the harness kills them. On Windows the
  lock is now `msvcrt.locking` on byte 0 where it used to be skipped, the
  scheme the abstract skill logger already used.

- **gauntlet:** each full graph build records `gauntlet_version`. At session
  start, a graph built by an older version is rebuilt once in the
  background through `uv run --project` (log: `.gauntlet/rebuild.log`).
  Opt out with `rebuild_on_upgrade: false` in `.gauntlet/config.json`.
- `make graph` runs a full gauntlet graph build. The release runbook
  calls it after the version bump.

Review lessons from Caldara and Fernandez-Villaverde, "Can Peer Review
Survive AI-Generated Text?" (2026):

- **pensive:** a `unified-review` reviewer that cannot assess its
  dimension returns `declined` with a reason. The return lists it under
  `dimensions.declined` and leaves it out of `reviewed`. Before, an
  empty list was the only exit and read as a clean dimension.
- **pensive:** the architecture reviewer counts a departure from a
  standard only when it names the cost. The workflow and skill state
  that lens votes share one model and their errors correlate.
- **sanctum:** `pr-review` treats a slop score as a trigger to verify
  the document's claims. The finding is the false claim. The PR
  template marks the Why as the engineer's thinking text.
- **conjure:** Keep Local names unpublished code under review.

Six deterministic guards and one evidence rule, ported from NVIDIA
auto-ontology (`3825917a`). Each holds an agent's claim to what its
tools returned.

- **memory-palace:** an embedding index records the model that built
  it. A search with a different model raises
  `EmbeddingModelMismatchError`. An index saved before this stays
  unattributed rather than being stamped with a guess.
- **tome:** `find_ungrounded_urls` returns report URLs that no
  finding carries. `identify_gaps(..., entities=)` reports question
  entities that no finding mentions, with an `entity_coverage` ratio.
- **gauntlet:** call edges record `resolution` (`exact`,
  `name_guess`, or empty). An existing graph database gains the
  column when opened. A bare call that matches several vendored copies
  resolves to the caller's own plugin copy, as a `name_guess`. Blast radius
  reports those guessed callers under `name_guess_callers`.
- **imbue:** `vow_bounded_reads` warns when a Read, Grep or Glob call
  repeats an identical earlier one. The repeat still counts against
  the budget.
- **phantom:** `--no-bash` and `--no-editor` withhold the shell and file
  editor tools, which stay on by default.
- **pensive:** `pensive-harden --sarif` emits SARIF 2.1.0 for code-scanning
  upload.
- **conjure:** `--total-timeout` (and `total_timeout=`) bounds the
  provider calls of the `auto` chain. Availability checks are not counted,
  and no provider is probed after the total has run out.
- **phantom:** the `cursor_position` action reports the pointer.
- **abstract:** failed Skill calls are logged through `PostToolUseFailure`.
- **tome:** a session stores the entities its question names, and the
  report lists the ones no finding mentions.

### Changed

- **conserve:** the CCR hook adds one line naming the archive and its
  retrieve command. It no longer appends a head and tail digest of up to
  4,000 characters beside an output already in context, which added
  tokens to every large result. It skips a Bash result that Claude Code
  already saved to a file, where its archive held only the first 30,000
  characters. The reversible-compression
  module now says why the hook does not replace output through
  `updatedToolOutput`, and cites independent measurements in place of
  Headroom's own token counts.
- **conserve:** in Cursor, which runs Claude plugin hooks, CCR returns
  early: Cursor writes long tool output to files itself, sends the shell
  tool as `Shell`, and puts its output in `tool_output`, not
  `tool_response`. `session_cost.py` names a Cursor transcript, which
  records no token usage, rather than reporting zero requests, and reads
  Cursor's usage data instead: `cusage --json` output, including on
  standard input, and `cursor-agent -p --output-format json` result lines.
  That report gives token shares, because Cursor's cost includes its
  Token Rate and no cache-write duration is reported.
- **abstract:** `AmbiguityType.CIRCULAR_DEPENDENCY` is removed. Since
  1.10.4 it was an alias of `SHARED_SERVICE`, with that member's value
  and message, and no check detects a cycle. Use `SHARED_SERVICE`.

- **leyline:** the two SessionStart hooks that reach GitHub are off by
  default, each behind a plugin option Claude Code shows when the plugin
  is enabled (#1054). `star_repo` stars the repository once and tells
  the user. It no longer asks the model to request a star in every
  session. `discussions_context` gates the recent-discussions fetch,
  whose text anyone can write on a public repository. Users who relied
  on the fetch turn it on in `/config`.

- **imbue:** proof-of-work's evidence-logging module now says that
  capped or empty output proves no absence, completeness or total. It
  also separates observed, inferred, recommended and executed claims.

Intent artifacts now ask for intent and leave the "what" to the diff,
after "IDRs as records of intent" (Will Lachance, 2026-10-10).

- **sanctum:** the pr-prep description scaffold is the pr-prep
  template's Who/Where/When table, Why, What and how, and Test plan,
  rendered in a fence. It used to list the changed paths. The
  `describes_changes` gate is removed: paths cannot judge a description.
- **sanctum:** commit-messages, `commit-msg`, `acp` and the commit agent
  ask the body for why.
- **attune:** both brief templates carry Out of Scope (things that could
  reasonably be goals, chosen not to be). Blueprint tasks carry Decision
  Notes in place of implementation detail.
- **abstract:** a skill execution's outcome comes from the hook event,
  not from searching its text for "error".
  `AmbiguityType.SHARED_SERVICE` names the shared-service check, and
  `CIRCULAR_DEPENDENCY` remains as an alias.
- **conjure:** War Room checks expert availability with the registry's
  verification, not a billed completion. Expert command lines come from
  the delegation registry, and failed experts are kept out of votes and
  synthesis. `--verify` reports a missing binary before a missing key.
  The usage log is created 0600.
- **egregore:** a ready item reverts stray uncommitted edits before its
  final suite runs.
- **imbue:** the scope ramp skips prose and data suffixes (`.md`,
  `.yaml`, `.json`, `.toml`, `.lock` and a few more) unless the path is
  high-stakes. Block-mode bounded reads allow a targeted read up to twice
  the budget.
- **oracle:** provisioning installs pyyaml only, since nothing imports
  onnxruntime yet. The daemon is shared by session refcount.
- **parseltongue:** `"%s" % name` is no longer rewritten to an f-string.
- **sanctum:** the security hook decides documentation by file suffix.
- **scribe:** `myriad`, `empower`, `actionable` and `seamless` score as
  tier 1. Session replay redacts credentials and the home directory.

### Removed

- **memory-palace:** `KnowledgeGraph.get_entity_ids`, which lost its only
  caller when the tier subsystem was deleted.
- Frontmatter keys nothing reads: `token_budget` (conserve),
  `optional_dependencies` (sanctum doc-updates), `aliases` (sanctum
  prepare-pr) and one `trigger`. The `evaluation_criteria` weights in
  abstract's rules-eval and skills-eval move into each skill body.
- **conserve:** `scripts/safe_replacer.py`, a one-time migration tool with
  no caller.
- **hookify:** the `matchers` package (`PatternMatcher`) and
  `ConfigLoader.get_rule_status`, neither with a production caller.
- **conjure:** the unregistered gemini bridge hooks, which read a payload
  key the harness never sends.
- **sanctum:** `BreakingChanges.affected_apis`, which no producer filled.

### Fixed

Review fixes from the two PR #1256 reviews (94 findings) and a later
full review of the branch. Each fix has a test written to fail first, or
corrected text for a docs finding.

- **abstract:** the performance tracker and the improvement memory are
  written through leyline's `write_atomic`. Each staged its save in a
  fixed `<stem>.tmp` sibling with no fsync, the same defect as the
  conjure writers below.
- **conjure:** the provider ledger, the usage session file and the War
  Room session file are written through leyline's `write_atomic`. Each
  used a fixed `.json.tmp` sibling, which let two writers clobber each
  other's half-written file. None synced the file before the rename, and
  a crash could publish an empty one.
- **egregore:** the continuation baton is written through leyline's
  `write_atomic`. Its fixed `baton.json.tmp` let two writers clobber each
  other's temp file, and the missing fsync let a crash publish an empty
  baton, which a watcher reads as a finished run.
- **oracle:** on Windows the daemon lifecycle hook no longer calls
  `os.kill(pid, 0)`, which there sends CTRL_C_EVENT rather than probing.
  A session end signals nothing it cannot identify. A session start
  treats a pid file younger than the session-marker TTL as a running
  daemon, where before it launched a second one every session.
- **sanctum:** the deferred-item sweep rewrites the ledger it keeps
  through leyline's `write_atomic`. It renamed a file it had never
  synced, and a crash could leave an empty ledger and lose every
  deferral it held.
- **egregore:** the watchdog's `EGREGORE_MAX_STALLED_RELAUNCHES` cap now
  fires. It compared a checksum of the whole manifest, and the
  orchestrator bumps `session_count` at the start of every session, so
  each relaunch looked like progress. Only the work items are compared.
- **make:** the root Makefile treats a command-line `PROMPT` or `FILES`
  as text. Under GNU make 4, `make conjure-delegate-gemini
  PROMPT='$(shell ...)'` ran the command while the root Makefile parsed,
  before conjure's own guard was reached.
- **abstract:** a Stop-hook stage skipped for lack of time runs first on
  the next Stop, so a slow auto-promote no longer blocks post-learnings
  on every Stop.
- **abstract:** a pending marker left by a killed Stop hook is checked
  against GitHub, not read as already posted, so that day's learnings
  post is no longer skipped.
- **abstract:** a skill history record missing a key or holding a
  non-number is set aside, not admitted and then raised on every Skill
  call.
- **abstract:** the Skill execution logger imports on Windows, where
  `fcntl` does not exist and every `Skill` call ended in
  `ModuleNotFoundError` (#1259). The history lock uses `msvcrt.locking`
  there and releases it explicitly.
- **abstract:** every TasksManager reader treats a state file of the
  wrong shape as no state. Before, only `update_task_status` tolerated a
  missing `metrics`.
- **abstract:** experience-library entries that name no project are
  capped at 20 per skill like any project's. Nothing ever pruned them.
- **attune:** the deferred-capture modules stop with a message when
  `CLAUDE_PLUGIN_ROOT` is unset, instead of skipping the capture because
  `/scripts/deferred_capture.py` does not exist.
- **book:** `/pr` is no longer documented as an alias for
  `/sanctum:prepare-pr`. The alias was a frontmatter key nothing reads,
  so `/pr` never resolved.
- **book:** the `/fixit` row shows its whole description, not the first
  line of it.
- **book:** the `/justify` row shows its description, not the YAML `>-`
  marker.
- **ci:** the Python 3.9 jobs pin `ubuntu-24.04`, because
  `ubuntu-latest` moved to 26.04, which has no 3.9 build, and every job
  failed at setup.
- **conjure:** A Red Team or escalation-intel provider failure is no
  longer passed to the phases as that expert's answer. `_invoke_expert`
  returns None and records the failure.
- **conjure:** A War Room expert whose provider rejects its key but
  exits 0 is recorded as a failure, not as the expert's answer.
- **conjure:** An existing world-readable usage log is made 0600 on the
  next append.
- **conjure:** Directory expansion now leaves out a file whose resolved
  target is a secret (an in-tree `notes.txt -> .env` link), anything
  under `.ssh/`, `.gnupg/`, `.aws/`, `.kube/` or `.docker/`, `*.secrets`
  files, and `.git-credentials`, `.pgpass`, `.htpasswd` and `.envrc`.
  Names match case-insensitively.
- **conjure:** The War Room GLM expert no longer inherits
  `ANTHROPIC_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN`, matching
  delegation's `env_unset`.
- **conjure:** The War Room fallback notice says why an expert is
  unavailable (missing binary, unset key or refused key).
- **conjure:** When the Haiku fallback cannot start because `claude` is
  not on PATH, the War Room records a failure, not an expert opinion.
- **conjure:** `--total-timeout` bounds provider calls and no longer
  starts an availability probe after the deadline. The help text says
  probes are not counted.
- **conjure:** `make delegate-* PROMPT='...'` no longer runs `$(shell
  ...)` or expands `$VAR` in the prompt; make passes it to the provider
  verbatim.
- **conjure:** the usage log redacts only the argument that carries the
  prompt. A short prompt such as "hi" blanked every argument containing
  it, `--thinking-budget` included.
- **conjure:** a delegation that answered is no longer counted as a
  refused credential because its stderr mentions a 401 on a retry. A
  stderr marker counts only when stdout holds no answer.
- **conserve:** Credential-directory reads are denied under /root, in
  ~/.azure and ~/.config/glab-cli, and when the path is spelled with ./
  or // segments.
- **conserve:** reads of `~/.pgpass`, `~/.vault-token`, shell history,
  `~/.config/gcloud/` and the Hugging Face token file are denied. The
  permission hook auto-approved them.
- **conserve:** a path that reaches a credential directory through `..`,
  such as `~/.config/../.config/gh/hosts.yml`, is denied like the direct
  path.
- **conserve:** `ls`, `wc`, `stat`, `file` and `find` on a credential
  directory such as `~/.aws` go to the permission dialog. They were
  auto-approved, because only readers were checked there.
- **conserve:** `grep -r`, `rg` and `ag` searches of a home directory,
  `~/.config`, `~/.cache` or anything above them go to the permission
  dialog. `grep -r oauth_token ~/.config` printed gh's token unprompted.
- **conserve:** the bloat-scan and unbloat examples name `/prepare-pr`.
  `/pr` never resolved.
- **egregore:** a failed `git reset --soft` after the implementer stops
  the walk as git_failed instead of letting its committed edits pass the
  scope fence unseen
- **egregore:** a rerun of an item whose setup command failed runs setup
  again instead of walking its tasks in an unprepared worktree
- **egregore:** a resume whose base branch no longer resolves stops as
  git_failed instead of dispatching already-committed tasks again
- **gauntlet:** `.gauntlet/update.log` and `update.status` are
  gitignored, so `git add -A` no longer picks them up
- **gauntlet:** a failed background graph update is reported on the next
  commit, naming `update.log`, instead of every commit claiming an
  update is running
- **gauntlet:** a failed background rebuild is reported, naming
  `rebuild.log`, while its lock holds, instead of leaving sessions and
  commit updates silent for two hours
- **gauntlet:** a pass token with a null or timezone-naive timestamp
  reads as no token, instead of denying every commit of that staged set
- **gauntlet:** an edge's call resolution is parsed as one of `""`,
  `exact` or `name_guess`, and an unknown value reads as `name_guess`
  instead of being shown as a confirmed caller
- **gauntlet:** an incremental build from an explicit `--base-ref` no
  longer stamps HEAD, and the commit hook diffs from the last stamped
  build, so a commit an earlier update missed is still parsed
- **gauntlet:** an unquoted `mode: off` in `.gauntlet/config.yaml` turns
  the pre-commit gate off, and an empty `precommit:` falls back to gate
  mode instead of denying every commit
- **gauntlet:** every hook reads `.gauntlet/config.yaml` first and
  `config.json` second, so `rebuild_on_upgrade: false` in config.yaml now
  stops the SessionStart rebuild. A config the hook cannot read also
  stops it, and the session is told the graph is old
- **gauntlet:** a graph stamped with a version such as `1.10.4rc1` or
  `dev` is rebuilt at session start instead of crashing the hook
- **gauntlet:** the commit hook always runs the update through
  `graph_build.py`, also where the hook's python3 has tree-sitter, so a
  commit an earlier update skipped is still parsed
- **gauntlet:** the SessionStart and post-commit graph hooks load on
  Windows, where `fcntl` is missing, instead of failing on import
- **gauntlet:** `graph_build.py` holds one writer lock for full and
  incremental builds, so a manual build, a commit update and a version
  rebuild no longer overlap on `graph.db`. A failed rebuild no longer
  holds commit updates back for two hours.
- **gauntlet:** an edge stored through `store_file` or `upsert_edge`
  keeps its call resolution instead of reading back as unresolved
- **gauntlet:** when two calls from one function resolve to the same
  target, the surviving edge is `exact` if either call was, whatever
  order the calls appear in
- **gauntlet:** a bare call whose only definition sits in another plugin
  is labelled `name_guess` instead of `exact`, so blast radius lists it
  apart from confirmed callers
- **gauntlet:** blast radius reports `graph_predates_resolution` when the
  last full build is older than 1.10.4, whose edges read as confirmed
  callers whether or not they were guesses
- **gauntlet:** a full build removes rows only for gone files under its
  own root, so building one directory no longer erases another root's
  files from a shared graph
- **gauntlet:** a full build keeps a file's earlier rows when the file
  fails to parse, as the incremental update already did, instead of
  erasing them
- **gauntlet:** a pass token is keyed by the staged content (`git
  ls-files --stage`), so restaging different changes in the same files
  within the token's five minutes asks for a new challenge
- **gauntlet:** the pre-commit gate's git calls share one 1.5s deadline,
  and the blast radius is skipped first when git or its graph walk is
  slow, so the gate decides inside its 2s hook cap instead of being
  killed and letting the commit through ungated
- **herald:** a throttle file with a null or wrong-typed field reads as
  fresh, so the continuation judge is no longer disabled until someone
  deletes the file
- **hookify:** block-force-push blocks force pushes to main inside bash
  -c, ssh, subshells and backticks, and with a quoted branch name.
- **imbue:** A scope-ramp state file with a null, non-numeric or
  out-of-range field reads as the default rung instead of switching the
  gate off for the session.
- **imbue:** A typosquat suspect stays a blocking finding when it exists
  in the registry, since a registered typosquat is the attack.
- **imbue:** Past twice the read budget, a blocking session could not
  read the file it meant to edit. The harness refuses an Edit of an
  unread file, and without that Edit the count never reset. One short
  read per discovery phase now goes through past that line, a successful
  Write or Edit returns it, and each deny reason names the exit still
  open. Denied reads no longer raise the count.
- **imbue:** The no-AI-attribution vow reads a message piped into git
  commit -F -, including printf text with \n escapes.
- **imbue:** The scope ramp gates RED and CRITICAL files of any suffix,
  including deploy manifests, CI workflows and prose on high-stakes
  paths, and honors IMBUE_STAKES for them; only low-stakes prose and
  data skip the rung.
- **imbue:** The no-emoji vow reads every commit in a chain and a message
  piped in with `-F -`. It missed an emoji in a `git commit --amend`
  chained after a clean commit.
- **imbue:** The no-AI-attribution vow reads a trailer after `-am`, an
  attached `-m"`, `--message` and `--trailer`, and ignores zero-width
  and other invisible format characters placed inside a tool name.
- **imbue:** The no-AI-attribution vow scans a 50 KB message in
  milliseconds. A 45 KB message took 7 seconds, past the 2s hook timeout
  that the harness treats as allow.
- **imbue:** The package guard checks `pip3.11 install`, pip global
  options before `install`, installs behind `timeout`, `nice`, `xargs` and
  `bash -e -c`, and `pipx install`, `uv tool install` and `bun add`.
- **imbue:** The package guard reads a `bash -c "..."` script past an
  escaped quote, where `\"foo>=1\"` had parsed as the name `\foo`.
- **imbue:** Scope-guard counts days on a branch from the author date of
  its first commit. A rebase resets the committer date, and a rebased
  20-day branch read 0 days.
- **imbue:** The scope-guard hooks read `SCOPE_GUARD_GREEN_*` as the
  pre-PR check does. Yellow starts above 1000 lines and 15 commits in
  every check, where the hooks waited for 1500 and 25.
- **imbue, egregore, leyline:** module calls to `deferred_capture.py`
  stop with a message when `CLAUDE_PLUGIN_ROOT` is unset, instead of
  running `/scripts/deferred_capture.py`.
- **leyline:** A decision-journal status or date containing a newline or
  pipe can no longer forge a heading or an index column.
- **leyline:** Payloads over 100 KB are blocked on every
  ignore/disregard override pairing the regex blocks, including
  "disregard previous" and "ignore the above".
- **leyline:** The shared git commit detector recognizes commits inside
  if/then, loops, brace groups, $( ) and backticks, after time, ! and
  sudo -u, and with a quoted -C path.
- **leyline:** The git commit detector scans repeated global options such
  as `git -C -C ...` in linear time. Overlapping patterns took 46 seconds
  on 38 flags, and the 2s hook timeout let the commit through unchecked.
- **leyline:** An apostrophe in a `#` comment or a heredoc body no longer
  hides the git commit on a later line, and a separator in a heredoc
  message no longer ends the commit segment the vows read.
- **leyline:** The git commit detector splits on a background `&`, skips
  the options of env, command, time, nice, timeout and xargs, and reads
  the script given to `sh -c`, `bash -c` and `eval`.
- **leyline:** The external-content sanitizer blocks an override with up
  to three filler words, such as "ignore all of the above" and "disregard
  any prior instructions", and "ignore everything above".
- **leyline:** The usage logger starts a new session instead of resuming
  one whose session_id is null or not a string.
- **memory-palace:** `intake_queue.jsonl.lock` is gitignored.
- **memory-palace:** a capture index whose `entries` or `hashes` is a
  list or empty is set aside like a corrupt one, instead of crashing
  every WebFetch capture
- **memory-palace:** a queue sync holds the intake lock only to read and
  rewrite the queue, so a research query flagged during a long sync is
  queued and survives the rewrite
- **memory-palace:** a queue sync rewrites the intake queue through a temp
  file and a rename, so a crash mid-rewrite no longer empties the queue.
- **memory-palace:** an embedding index built by another model refuses
  `add_to_room` and an `export` of its stored vectors, so they are never
  re-stamped with the current model id. `export(entries=...)` rebuilds it
- **memory-palace:** fenced code blocks are now scanned for
  code-execution patterns, so a page with a fenced `eval(...)` example
  is no longer stored. Only one-line inline spans are exempt
- **memory-palace:** project palace ids are validated before they become
  file paths, so `load_project_palace("../../x")` raises instead of
  reading outside the palace directory
- **memory-palace:** `load_palace` and `delete_palace` report an invalid
  id as not found instead of raising, and the master index skips a palace
  file whose id is invalid, so `delete "bad id"` and `list` no longer crash.
- **memory-palace:** the intake-pending check no longer misses a queued
  query when the 64 KiB tail seek splits a multi-byte character
- **oracle:** A session ending takes the start lock before it decides to
  stop the daemon, so it cannot kill a daemon another session has just
  confirmed running.
- **oracle:** The setup skill no longer claims to set up ONNX inference,
  which the provisioned venv cannot run.
- **oracle:** a session counts toward the shared daemon while its process
  lives. A session longer than 24 hours no longer lets another session's
  end stop the daemon, and a crashed one no longer keeps it for a day.
- **oracle:** the daemon lifecycle hook imports on Windows, where `fcntl`
  does not exist and both SessionStart and SessionEnd failed. Session
  starts are not serialized there.
- **oracle:** the missing-models line is written once when the plugin
  path holds non-ASCII characters. It was appended on every SessionStart.
- **pensive:** `harden --strict --help` names both exit codes: 2 for a
  HIGH finding, 3 for a file it could not analyze.
- **pensive:** a SARIF rule for a harden finding is described by its
  detection signal instead of "No description".
- **pensive:** `run_code_review` honors `exclude` and `skills` from a
  plain dict config, which it used to ignore.
- **pensive:** a `pensive.skills` list that matches none of the selected
  skills runs the default selection with a warning in the report, instead
  of running no skill.
- **pensive:** the code review skips only dependency and cache directories,
  so a source package under `build/`, `dist/` or `vendor/` is reviewed.
- **pensive:** a `**/tests/**` exclude pattern also excludes a top-level
  `tests/` directory.
- **pensive:** the duplicate-elif check compares conditions within one
  if/elif chain, not across two chains a few lines apart.
- **pensive:** the unified-review schema requires a non-empty `declined`
  reason.
- **phantom:** `--confirm` prints a field longer than the prompt limit
  in full before asking, so text typed after 200 characters of filler is
  no longer hidden from the approval.
- **phantom:** `zoom` rejects a region that is not four integers with
  `x1 > x0` and `y1 > y0`, and the ImageMagick crop resets its page so
  the PNG has no screen-sized canvas offset.
- **sanctum:** `description_paths.py` no longer fails a description for
  a linter directive such as `<!-- markdownlint-disable MD013 -->`.
- **sanctum:** a dated ADR file name is no longer read as ADR number
  2026 when the next number is picked.
- **sanctum:** a deferred-item ledger entry with a null title is skipped
  and counted as failed. It no longer ends the sweep and loses the filed
  markers of earlier entries.
- **sanctum:** a null or mistyped field in the completion-notify state
  file falls back to its default. It used to stop notifications for the
  rest of the session.
- **sanctum:** a completion-notify state file holding `Infinity` or `NaN`
  as the last notify time falls back to zero. It debounced every later
  Stop and was saved back unchanged.
- **sanctum:** the consolidation planner asks git about each path's
  ignore status once per plan, not once per chunk.
- **sanctum:** two decisions in one consolidation plan get consecutive
  ADR numbers rather than the same one.
- **scribe:** a replay's `Output` path under the home directory is
  written as given, not redacted to `~`, which VHS created as a literal
  `./~/` directory.
- **scribe:** a line that starts with an inline span such as ```` ```x``` ````
  no longer opens a code fence, which had hidden the rest of the document
  from the slop, spelling and negation checks.
- **scribe:** replay redaction replaces the home directory only as a whole
  path component, so a home of `/Users/al` leaves `/Users/alex` intact.
- **spec-kit:** a test pins that a `test-<command>` stub target exits 1.
- **tests:** the PATH-trimming tests check `os.path.lexists`, so a
  dangling system symlink such as Ubuntu 26.04's `grub-ntldr-img` no
  longer crashes them.
- **tome:** a stored session whose `entities` is a string or null loads
  with no entities, instead of one entity per letter or a crash
- **tome:** `session.entities = ...`, the assignment the research skill
  documents, is normalized like the constructor, so a bare string no longer
  saves as its letters and a non-string no longer crashes the gap check.
- **tome:** citation grounding no longer flags a retrieved source cited
  with another scheme, a `www.` prefix or reordered query parameters,
  and one malformed finding URL no longer aborts the check

Tier 3 review, high-severity findings (2026-11-17).

- **hookify:** a rule file with a non-string `pattern`, `event`,
  `action` or condition field is skipped and reported. It used to
  raise past the loader and disable every rule. `enabled` must be a
  boolean: `enabled: 0` and `enabled: "false"` kept a rule live.
- **hookify:** `block-force-push` matches only within the push command,
  allows `--force-with-lease`, and blocks a `+main` refspec. It used to
  block `git push origin docs-fix && git checkout main`.
- **pensive:** `harden` always reports files it could not parse, and
  `--strict` exits 3 when any were skipped. They used to fall under the
  default severity floor, so an unparseable tree passed.
- **pensive:** the full-review workflow collects `Makefile` and
  `Cargo.toml` at any depth and skips `.venv`, `node_modules` and build
  trees, so makefile-review and rust-review are selected.
- **pensive:** bug-review's timing-attack check matches secret-like
  identifiers only, not every name containing `key`.
- **parseltongue:** check-compat flags runtime `X | Y` unions, aliased
  `datetime.UTC`, `StrEnum`, `typing.Self`, `zip(strict=)` and PEP 695
  syntax. Bitwise `|` on values stays compatible.
- **conjure:** output carrying a provider's auth-failure marker is a
  refused credential, whatever the exit code, so the chain moves on.
  Only stderr and the first stdout line are read, so an answer that
  quotes such an error is kept.
  glm's child process no longer inherits `ANTHROPIC_API_KEY` or
  `CLAUDE_CODE_OAUTH_TOKEN` (`ServiceConfig.env_unset`), in delegation
  or in `--verify` probes.
- **egregore:** the handoff gate refuses duplicate task ids, and
  `topo_sort` raises on them. The judge session started by
  `claude_babysitter` (`EGREGORE_BABYSITTER_MODE=true`) is no longer
  steered back into the loop by the Stop, SessionStart or
  UserPromptSubmit hooks.
- **egregore:** the watchdog stops relaunching after
  `EGREGORE_MAX_STALLED_RELAUNCHES` (default 3) sessions in a row
  leave the manifest unchanged. Any manifest change resets the count.
- **scribe:** session-replay tapes start a hidden `cat > /dev/null`
  before typing transcript lines, so a typed line plus Enter is never
  run by VHS's shell.
- **memory-palace:** without PyYAML, hooks still honor top-level
  switches such as `enabled: false` in `memory-palace-config.yaml`, and
  warn once on stderr that nested sections fall back to defaults.
Tier 3 review, cross-plugin findings.

- **leyline:** `atomic_file` gains `read_json_object` (a missing,
  corrupt or non-object state file reads as the default) and
  `file_lock` (the `<name>.lock` every writer of a file shares). The
  vendored copies, plus a new conserve `scripts/` copy, carry both.
- State readers in abstract, leyline, imbue, memory-palace, gauntlet,
  herald and sanctum treat valid JSON or YAML of the wrong shape, such
  as `[]`, as no state. They used to raise on it every call, and the
  gauntlet pass token denied every commit until deleted.
- **memory-palace:** the index promoter and orphan prune hold the
  capture hook's index lock. Queue sync and the intake hook share a
  lock on `intake_queue.jsonl`. conserve's coordination task manifest
  is updated under a lock and written atomically.
- **leyline:** `validate_session_id` rejects a trailing newline.
  memory-palace refuses palace ids that leave `palaces_dir`, and
  conserve refuses topic and period names that are not one file name.
- **leyline:** `shell_command` is the one git-commit detector; gauntlet
  and imbue carry generated copies. It recognizes `env`/`command`
  wrappers, variable prefixes, a path-qualified `git`, `--git-dir` and a
  subshell, and not `git commit-tree` or a commit inside quotes. The two
  hand-kept copies disagreed on 3 of 10 commands.
- Skills run `deferred_capture.py` from `${CLAUDE_PLUGIN_ROOT}`; the
  cwd-relative path resolved nowhere and capture was skipped.
- **abstract:** generated `test-<command>` targets say there is no
  automated test and exit 1; the attune, scry and spec-kit stubs no
  longer print "Validating" and exit 0. scry's `demo-skills` fails on a
  missing `SKILL.md`.
- **leyline:** `stewardship_tracker record` defaults to
  `$CLAUDE_PROJECT_DIR/.claude/stewardship`, where the health report
  reads.
- **gauntlet:** the pre-commit gate and auto-update hooks warn when
  `.gauntlet/config.yaml` exists but PyYAML is missing.
Tier 3 review, medium findings.

- **conserve:** the auto-approve hook denies reads under `~/.aws`,
  `~/.config/gh`, `~/.docker`, `~/.kube` and `~/.gnupg`, not only
  credential files by name.
- **conjure:** `make delegate-*` passes PROMPT and FILES as environment
  variables, so backticks, quotes and `;` reach the provider as text.
  Directory expansion leaves out `.env`, keys and symlinks out of the
  tree. The usage log records a prompt's length, not its text, and
  caps stderr at 500 characters.
- **leyline:** the external-content sanitizer covers `glab` and flags
  before the subcommand (`gh -R o/r issue view`). Over the scan limit it
  blocks on injection phrases, not the bare words "override" and
  "disregard".
- **memory-palace:** safety checks scan all captured content, not a
  prefix.
- **scribe:** tape `Output` paths are quoted, so absolute paths render.
  A control character in the path or theme is rejected.
- **tome:** `find_ungrounded_urls` matches URLs inside backticks, bold
  and balanced parentheses, and counts a URL a finding's summary quotes
  as grounded.
- **gauntlet:** incremental diffs use `--no-renames`, so a renamed
  file's old nodes are removed. A full build drops nodes of deleted
  files. Without tree-sitter, auto-update runs in the plugin environment
  in the background. A locked graph makes the rebuild hook wait, and an
  unreadable one returns a hint instead of a traceback. A call on a
  receiver named like a module is a `name_guess` when a same-named
  method exists.
- **sanctum:** pr-prep reads commit bodies, so a `BREAKING CHANGE:`
  footer is detected. `pr_prep_analyze`, `description_paths`,
  `review_routing` and `test_analyzer` read paths with spaces or
  non-ASCII names correctly. Doc consolidation scans files inside new
  untracked directories.
- **herald:** the continuation cap counts one chain of continuations
  and resets when the user starts a turn. Turns more than 300 s apart
  used to reset it every time, so a slow loop never reached the cap.
- **parseltongue:** test-guide reports a syntax error instead of an
  empty, passing result.
- **pensive:** tiered-audit flags fix-on-fix only when a fix touches
  files an earlier fix in range touched. Bug-review's duplicate-`elif`
  check stays within one chain. Makefile-review no longer reads
  `CC := gcc` or `.PHONY` as targets, and reports a mutual dependency
  once.
- `scripts/slop_score.py` scans a root that sits under a `worktrees`
  directory.
- **memory-palace:** palace backups carry microseconds, so a burst of
  saves keeps every backup. Capture pruning covers `websearch-` files.
- **abstract:** the file-backed task manager reuses a task with the same
  description, tolerates a state file without `metrics`, matches
  cross-cutting keywords case-insensitively, and reports a shared
  service without calling it circular. Auto-promote skips the `gh`
  duplicate check for items below the threshold. The experience library
  caps entries per project. `skrills-or-fallback` refuses to run when
  `SKRILLS_VERIFY_HASH` is set without a pin, and exits 1, not 127, on a
  hash mismatch. The learnings Stop hook skips a stage that cannot
  finish inside its budget.
- **conjure:** a direct `execute()` refuses to spawn when an environment
  overlay variable is unset. A provider failure is not recorded in the
  War Room audit DAG as an expert's answer.
- **egregore:** a parked item resumes in its existing worktree and skips
  committed tasks. Commits an implementer makes are soft-reset so the
  scope fence sees them.
- **imbue:** the AI-attribution vow reads only the commit segment, and
  prose verbs count only at a line start. A package near a popular name
  that the registry confirms warns instead of blocking.
- **hookify:** `block-destructive-git` allows `git clean` dry runs and
  blocks `-xdf`, `checkout .` and `restore .`. `block-dynamic-code`
  matches any call position and skips definitions, methods and comment
  lines. Both rules, and `block-force-push`, have behavior tests.
- **pensive:** the full-review workflow honors a `Configuration`'s
  `exclude` and `skills`. The SARIF formatter maps harden findings.
  Harden rates `shell=True` on a constant command LOW.
- **phantom:** the confirmation prompt shows the text and coordinates an
  action carries. `zoom` has a handler.
- **scribe:** identity leaks and AI citation artifacts are scored (P0).
- The book's hook table matches every `hooks.json`, and the minister
  page's CLI examples parse; tests hold both.
- **imbue:** `IMBUE_RAMP_OK` widens the scope rung once per session; it
  sat in every call's environment and widened it on every write. Days
  on branch count from the branch's first commit, not the base commit.
- **sanctum:** `description_paths.py` fails a PR description that still
  holds a scaffold comment, reporting each as `unfilled`.
- **sanctum:** doc-consolidation names new ADRs `NNNN-topic.md`, the
  convention every committed ADR follows.
- **sanctum:** doc-consolidation never routes content into a gitignored
  file. A plan item with no committed home becomes a GitHub issue on
  approval.
- **gauntlet:** an incremental build with no tree-sitter parser now exits
  2 with an `error` instead of reporting files it never parsed. The
  graph-build skill runs the script in the plugin's own environment,
  since a system `python3` may lack tree-sitter.
- **gauntlet:** `graph_build.py --incremental` now diffs from the commit
  of the last successful build, not `HEAD`. On a clean tree the `HEAD`
  diff was empty and a stale graph reported "no changes detected".
- **leyline:** prompt-injection screening catches "disregard previous" and
  "ignore prior". The uv.lock scan normalizes blocklist names. A plugin
  update whose output names no version is counted as unverified, neither
  latest nor failed. The reinstall script quotes plugin names. Journal
  entries escape lines that would parse as headings and keep metadata
  fields on one line.
- **spec-kit:** the data digest in a cache key is 16 hex characters,
  matching the file-path digest.
- **book:** plugin pages list every command the plugin ships.
- **scribe:** contrastive patterns no longer scan unpunctuated text in
  quadratic time, and `a + b` in arithmetic is not scored as a
  conjunction. Fenced code follows CommonMark closing rules. Spelling
  normalization bisects protected spans. One sentence matched by two
  patterns of a category scores once.
- **memory-palace:** multi-line backtick spans no longer hide code
  execution from the safety check. URL keys keep `ref`. A `~/.ssh/` path
  is unsafe and `foo..bar.md` is not traversal. Queued prompts redact
  password, secret and token assignments. Long URLs sharing a prefix get
  distinct graph entities, and pruning keeps index rows with no timestamp.
- **conjure:** a missing `@path` context file logs a warning.
  `auto` delegation passes `--timeout` to each provider. A null
  `tokens_used` no longer drops that call's duration from the summary.
- **attune:** `attune_upgrade.py --force` skips the prompt and a closed
  stdin cancels. The author is read from `authors = [{ name = ... }]`.
  `attune_init.py` rejects project names that would break Makefile
  recipes. Template sync rewrites only the `[package]` name.
- **pensive:** bug review categorizes severity with the shared mapper,
  and the PR blast-radius hook reads `gh pr create -Bmain`.
- **parseltongue:** async analysis results are sorted, so the JSON output
  no longer depends on `PYTHONHASHSEED`.
- **phantom:** typed text starting with `-` is not read as an xdotool
  flag. A stuck abort keeps its tool results in the history and answers
  every later tool call in that turn without running it.
- **oracle:** the daemon times out a silent client after 5 seconds, and
  the missing-models notice is logged once, not every session.
- **abstract:** the homeostatic monitor reports `critical` when its queue
  is unavailable, and the digest gate does not read a `---` rule as an
  issue entry.
- **minister:** a `|` in an initiative name is escaped in the GitHub
  summary table. The book page lists the plugin's three commands.
- **scry:** the GIF demo works in `plugins/scry/.gif-demo`, not a fixed
  path in shared `/tmp`.
- `make writeback-discussions` help says it previews. It posts nothing.
- **memory-palace:** pruned captures leave the index, and title repair
  takes the index lock. Search entries keep their query verbatim. The
  research queue is written only where `docs/knowledge-corpus` exists,
  and a missing PyYAML is reported once.
- **gauntlet:** a stale rebuild lock is taken over under a guard, and a
  failed launch releases it.
- **hookify:** `block-destructive-git` no longer suggests commands it
  blocks.
- **pensive:** makefile review holds `main:` to `main.c` only in C
  Makefiles and matches tool names as words.
- **sanctum:** consolidation scans from a subdirectory correctly, and
  the PR prep report names footer-marked breaking changes.
- **imbue:** the package guard reads installs inside `bash -c` wrappers,
  and the TDD gate exits quietly on a malformed payload.
- **abstract:** a learnings post is recorded before it is created, so a
  killed Stop hook cannot post it twice.

## [1.10.3] - 2026-11-13

One entry below is marked Breaking, and this release ships it under a
patch number as the maintainer's choice of version: nothing in this
repository called the removed names.

### Removed

- **Breaking: code nothing called.** abstract's `ErrorHandler`,
  `ToolError` and `ErrorSeverity`, and the `error_handler` properties
  on `AbstractScript` and `AbstractCLI`, are gone from the public
  `abstract` package: an external `from abstract import ErrorHandler`
  now raises `ImportError`. Also removed: conserve's
  `area_agent_registry.py`; memory-palace's `TierManager` with
  `assign_tier`, `get_tier` and the `tier_assignments` table. Each had
  tests and no caller.
- **The `pensive:shell-review` and `pensive:makefile-review` skill
  stubs**, deprecated in 1.10.1 and 1.10.2 under ADR-0014. Invoke
  `Skill(pensive:unified-review)` with the shell or makefile focus.
  The `/shell-review` and `/makefile-review` commands remain.

### Fixed

- **`/reinstall-all-plugins` and `/update-all-plugins` ran scripts at
  one developer's home path** and failed everywhere else. They use
  `${CLAUDE_PLUGIN_ROOT}` now, as does the plugin-validator agent.
- **opkg installs missed 38 skills, commands and agents** that 12
  plugins registered in `plugin.json` but not `openpackage.yml`. A root
  test now compares the two for every plugin.
- **herald's webhook URL could add curl options.** A newline in the URL
  started a new line of curl's stdin config. Control characters are
  rejected now.
- **conserve auto-approved `git log -p -- .env*`.** A glob pathspec
  reached the credential file that the deny list names. Diff and log
  calls with glob operands now prompt.
- **pensive's PY11 went quiet on tar** when a ZipFile anywhere in the
  same file used the same name. Names are scoped per function now.
- **memory-palace's index lock could outlast the WebFetch hook**,
  leaving an orphaned capture. The lock gives up after 3s, and git runs
  after it is released.
- **egregore's night run dropped a timed-out command's output** and
  left its grandchildren running. It keeps the output and kills the
  process group.
- **leyline's journal helper wrote prose the markdown hook rejects.**
  `journal_append.py` put each section and bullet on one line, and the
  80-column pre-commit check failed every entry. It wraps at 80 now and
  keeps inline code and URLs whole.

### Changed

- **spec-kit tracks upstream v1.4.0** (from v0.5.0). The constitution
  is read at runtime by clarify, tasks and implement, and
  `/speckit-constitution` no longer rewrites templates and refuses
  feature work. Clarify asks real questions with a why-it-matters line
  and re-validates the spec quality checklist. Implement treats
  checklists as a read-only gate, tasks quote data-model constraints
  verbatim, and converge assesses every task whatever its checkbox.
  Checklist items stay unchecked for the reviewer, and plan writes
  `quickstart.md` as a validation guide with no implementation code.
  `taskstoissues` stays, although upstream moved it to an extension.
  Features that need the `specify` CLI (extensions, presets, workflows)
  are not ported.
- **superpowers docs track upstream v7.0.2** (from v5.0.7). Eight
  install snippets that paired `marketplace add obra/superpowers` with
  `superpowers@superpowers-marketplace`, which never resolved, now use
  `/plugin install superpowers@claude-plugins-official`.
- **attune adopts superpowers v7 planning and brainstorming.** Plans
  carry Global Constraints, per-task Interfaces and a Review Focus
  section and record decisions rather than code. Brainstorming asks why
  first, and the spec review loop sorts a builder's questions so only
  the ones that change what gets built reach you.
- **Harness ledger at Claude Code 2.1.323 and Fable 5.2.** phantom
  prices Fable 5.2 at $8/$40, the hook validator says where `onFailure`
  belongs, and `tests/test_skill_survives_compaction.py` keeps every
  plugin SKILL.md inside the 5,000-token window Claude Code re-attaches
  after compaction.
- **`docs/deep-dive/` is gone and gitignored.** The governance
  sources moved to ADR-0030 and the stewardship **Origin** notes, and
  the network and data detail moved into the README. Skills and rules
  that extract expert-tier material now send it to `docs/<topic>.md`,
  because an extract under an ignored directory is never committed.

## [1.10.2] - 2026-11-11

One entry below is marked Breaking, and this release ships it under a
patch number as the maintainer's choice of version: the fold removes no
capability, and a caller needs only the one-line change its entry describes.

### Added

- **Trust-based delivery support, with PRs kept as the human gate
  (ADR-0029).** `sanctum`'s `review_routing.py` names who should review
  the directories a PR touches outside its author's lane, from each
  directory's history and CODEOWNERS, and pr-prep runs it for the Who
  row and adds a machine review before the PR opens. `herald`'s
  `release_countdown.py` announces a release and holds it for a window
  anyone who can label issues may pause, with no skip, failing closed
  when the announcement or the pause check fails. The publish workflow
  runs it when `RELEASE_COUNTDOWN_MINUTES` is set. `pensive`'s
  `parity-sweep` workflow reports features that independently shipped
  platform clients disagree on, each confirmed against the code.

- **Slop scores apply each language's calibration.**
  `scripts/slop_score.py --lang <code>` scores a document with that
  language's patterns and scales the result by its factor (German
  0.85, French 0.80, and so on), as the language-handling module
  documented. `--lang auto` detects the language per file. The default
  stays English, so the CI gate and the ratchet are unchanged. Rule
  caches are now kept per language: one shared list had served every
  later language the patterns of whichever was scored first.

- **gauntlet challenges from the problem bank and the code graph.**
  `challenge_engine.py --source bank` draws a problem from the shipped
  bank, narrowed by `--category` and `--difficulty` and varied through
  the in-loop provider inside Claude Code. `--source graph` asks an
  impact or dependency question about a real call edge in
  `.gauntlet/graph.db`. Both generators existed with tests and no
  caller, so neither source had ever reached a developer.

- **Stewardship actions can be recorded.** The stewardship skill asks
  for a small action when one of its questions triggers, and
  `/imbue:stewardship-health` reports improvement velocity and virtue
  practice from `.claude/stewardship/actions.jsonl`, but nothing wrote
  that file, so both always read "not measured". `stewardship_tracker.py
  record` now appends an action, and the skill names the command.
  abstract's homeostatic monitor counts the same file under
  `CLAUDE_PROJECT_DIR`. It read `$CLAUDE_HOME/stewardship`, which
  nothing writes.

- **phantom's CLI can cap spend and ask before acting.** The library
  had a dollar budget and a confirmation gate, but the CLI exposed
  neither, so every CLI run was unbudgeted and acted without asking.
  `--budget-usd` and `--confirm` now reach them. Under `--confirm`, a
  closed stdin rejects the action. A `--thinking-budget`
  at or above `--max-tokens` is refused up front instead of failing at
  the API.

- **PR descriptions are checked against the diff.**
  `plugins/sanctum/scripts/description_paths.py` reads the paths a
  description names in backticks. It fails on a path that is neither in
  the diff nor in the tree, and warns on one that exists but is
  untouched (`--strict` fails on that too). Uncommitted and untracked
  files count as changed, because a draft comes before the last commit.
  Branches, addresses, globs, directories, and bare identifiers are
  skipped. Over 200 real MR descriptions, 5 named files never existed
  in git, and 3 of those were legitimate device or build paths.
  A git failure, such as an unknown `--base`, exits 2 and names the
  base. pr-prep runs it before posting. Descriptions claiming changes the diff
  lacks merge at 28.3% against 80.0% (arXiv 2601.04886).

- **spec-kit `spec-register` module** for specs of a system that already
  exists: a terms table, a Planned tag on what is not built, no "will",
  and normative keywords in capitals only when the spec adopts RFC 8174.

### Changed

- **Shorter skill descriptions in six rarely invoked plugins.** Every
  registered description is resident in every session, and the skill
  listing ran over its budget (#778). 25 descriptions in archetypes,
  conjure, scry, spec-kit, hookify and phantom drop from 3,789 to 2,743
  characters, about 260 tokens, and keep the terms the router matches
  on. Trims that created a new rank-1 router collision were rolled back.

- **Breaking: six leyline contract skills are modules of four.** Skill
  descriptions were 93% of the listing budget, and leyline carried 25
  skills, many of them short contracts nothing invoked on its own
  (#781). `deferred-capture` and `storage-templates` are modules of
  `decision-journal`, `pytest-config` of `testing-quality-standards`,
  `quota-management` and `usage-logging` of `service-registry`, and
  `utility` of `evaluation-framework`. Callers in this repository and
  the activation labels name the new homes. A plugin that calls
  `Skill(leyline:<old-name>)` must call the skill that now holds it.

- **`attune:mission-orchestrator` is a single-file router.** It was 12
  modules and two references for "detect the phase, call that phase's
  skill" (#989). SKILL.md now holds the phase table, the artifact check
  per phase and the `.attune/mission-state.json` contract. The reflexion
  buffer, trust tiers and adaptive constraints went with their modules,
  and nothing outside the skill read them. `/attune:mission` invocations
  are unchanged.

- **abstract's improvement queue entries are typed.** Each skill's record
  is a `QueueEntry` dataclass with a `Literal` status, read by attribute
  across the queue, the homeostatic monitor and the recorder (#1020). An
  evaluating entry without `eval_start`, or a status outside the four
  known ones, cannot be built. A queue file holding such an entry is set
  aside like unparseable JSON. Files written before this change load
  unchanged, and entries that never began an evaluation are stored
  without the `eval_*` keys.

- **Tickets and PR descriptions copy the project's own shape first.**
  About 120 hand edits to agent MR descriptions and 67 edited Jira
  tickets in two GitLab projects deleted the default `Why:` /
  `Done when:` labels and the facts table, and rebuilt fix MRs in the
  team's bug template. `leyline:ticket-writing`,
  `sanctum:pr-prep`, `/prepare-pr`, and `pr-agent` now sample three
  recent human-edited items and use their shape. The old shapes apply
  only where a project has none. ADR-0021 carries the amendment.

- **STE leaves contractions alone in MR, PR, and ticket text a person
  edits.** The scope tables in the rule file and the scribe skill say so.

- **The slop detector's anti-goals name the replacement tell.** Swapping
  ", so" for ", causing" or ", resulting in" keeps the same tail.

- **The constitution says what checks each rule, and Rules 1 and 2 are
  amended.** A table pairs every rule with its hook, test, or reviewer,
  and names the four that only a reviewer checks. Rule 1 discloses AI
  involvement at the repository level and asks it per pull request
  only of outside contributors, which every PR template now says. Rule
  2 asks an AI change over 200 lines to name its plan, spec, or ADR,
  in place of a cap no hook enforced. Rule 1 also asks that AI
  involvement never be denied and holds the submitter accountable.
  Rule 3 names the repo-wide skill structure tests in place of a
  per-skill filename only 16 of 201 skills used. Rule 10 states the
  hook exception: a hook catches broad errors so it cannot block the
  prompt. An amendment may ride in a larger PR as a commit with the
  `constitution: amend rule N` subject. "Immutable" is gone from the
  lead, because the file has always had an amendment process. Sources
  and the reasoning are in ADR-0030.

- **Stewardship's campsite rule stops at the lines a change touches.**
  Cleanup elsewhere goes in its own commit, so a pull request still
  carries one reviewable problem. `STEWARDSHIP.md`,
  `leyline:stewardship`, and hookify's `campsite-check` agree. The
  seven-generations origin notes that the words are not in written
  transcriptions of the Great Law of Peace, and the Martin and Claude
  constitution attributions now match their sources.

### Deprecated

- **`pensive:makefile-review` is a module of `pensive:unified-review`.**
  It is the second of the two folds ADR-0014 planned (#616). The audit
  workflow and its five rule modules moved to
  `skills/unified-review/modules/makefile-review.md` and `makefile-*.md`.
  `/makefile-review` still works and routes to unified-review's makefile
  focus, the same as `/full-review makefile`.
  `Skill(pensive:makefile-review)` is a redirect stub for one release and
  will be removed in the release after.

### Removed

- **Seven helpers across five plugins that nothing called:** scribe's
  `get_all_language_patterns` and `list_supported_languages`,
  memory-palace's `staleness_report` and `format_session_gap`, leyline's
  `verify_plugin_offline`, conserve's `find_area_config` and sanctum's
  `update_ledger_entry`.

- **tome's unwired graph and channel helpers.** The citation-graph
  writer, the thread finder (`graph/threads.py`), the visualizer
  (`output/visualizer.py`), the `CitationEdge` model, citation-chaining
  and page-chunking helpers in the academic channel, TRIZ bridge and
  canonical-matrix helpers, query expansion for the GitHub and
  discourse channels, the Reddit parser, `fuzzy_deduplicate` and
  `embedder_available` had no caller outside their tests, so the
  features they suggest could not fire. ADR-0018 now records that the
  graph layer is decided but not wired. `ideation.get_method` is kept:
  it is the catalog lookup the catalog tests read through.

- **egregore's unused Discussions pipeline and scout.** `scout.py` (no
  entry point and no importer outside its tests) and everything in
  `discussions.py` except `DiscussionsConfig` had no production caller,
  so two Discussions implementations could drift while the dead one
  read as authoritative. `window.parse_cli_version`, `unattended_env`,
  `supports` and `RETRY_WATCHDOG_MIN_VERSION` also had no caller.
  `config.save_config` and `learning.load_patterns` are kept: they are
  the write and read halves of live formats, and their tests check the
  live halves through them.

- **Seven abstract helpers nothing called.** `errors.safe_file_read`,
  `safe_file_write`, `safe_yaml_load` and `validate_path_exists` were a
  second error-handling convention, each wrapping its call in a broad
  `except Exception`. `skill_graph.detect_dangling_refs` restated
  `classify_dangling_refs(...)["bugs"]`. `aggregate_learnings_daily.
  run_post_learnings` was superseded by the Stop hook that posts
  learnings, and `run_auto_promote` had no caller.

- **hookify's `utils` package.** Its six helpers had no caller outside
  their own tests, and `validate_event_type`'s docstring named event
  types the config loader does not accept.

### Fixed

- **phantom blocks an action with a malformed coordinate instead of
  crashing.** A model reply with `coordinate: [null, 1]`, `5` or
  `["a", "b"]` raised out of the run loop and discarded the run's
  results. The action filter now refuses any coordinate that is not a
  pair of numbers.

- **parseltongue's checks judge what code actually needs and does.**
  The compatibility checker called `x: int | None` a 3.10 feature even
  under `from __future__ import annotations`, and let `tomllib`,
  `datetime.UTC` and `except*` pass as 3.8-compatible. The async check
  reported `await sleep(1)` as blocking after `from asyncio import
  sleep`, and `await client.close()` as a call to a module-level
  `def close()`. All four now read the code's imports and call shape.

- **conserve's Setup hook keeps its state file inside the allowed
  directories.** The check matched the `$HOME` prefix with no trailing
  `/`, so `CONSERVE_SESSION_STATE_PATH=$HOME-other/state.md` passed and
  was written. A path `readlink -f` could not resolve also fell back to
  the raw string. Both now fall back to the default location.

- **memory-palace ignores partial reads of tracked docs.** A `Read`
  with `offset` or `limit` hashed only the slice it returned, so an
  unchanged document was reported as "changed since last indexing" and
  the model was told to update its stored entry. Partial reads are now
  skipped.

- **memory-palace's `+recall` matches the last word of a sentence and
  survives a pruned session file.** The tokenizer kept edge punctuation,
  so the query "fix the cache." never matched a stored `cache`. A
  session file deleted between `glob` and `stat` raised
  `FileNotFoundError` on the prompt path. Edge punctuation is now
  stripped, and a vanished file is skipped.

- **memory-palace's web research hook survives a malformed intake queue
  line.** A line such as `{"query": null}` or `[1]` raised
  `AttributeError`, and an undecodable file raised `UnicodeDecodeError`,
  so the hook exited 1 on every later WebFetch and WebSearch until the
  file was repaired. Such lines are skipped and such a file reads as
  nothing pending.

- **attune's generated Rust Makefile works on a fresh project.**
  `make test-integration` ran `cargo test --test '*'`, which errors
  when there is no `tests/` directory, and `make ci` ran `cargo fmt`,
  rewriting files where the generated CI workflow runs `--check`. The
  integration target now skips a project without `tests/`, `ci` runs a
  new `fmt-check` target, and `CARGO_HOME` defaults to `~/.cargo`, where
  `cargo install` puts binaries.

- **attune escapes values written into generated TOML and JSON.** Author,
  description and name went into TOML strings verbatim, so
  `attune_init.py --author 'A "Q" B'` exited 0 and wrote a Cargo.toml
  that cargo could not read. A rendered `.toml` file now escapes `\`,
  `"` and control characters in every substituted value. A rendered
  `.json` file escapes each value as a JSON string. A quoted
  description no longer breaks `package.json`.

- **spec-kit's `cached` decorator keys on the call's arguments.**
  Without `data_arg` the key was the function name alone, so a cached
  `parse("b.md")` returned `parse("a.md")`'s result for the whole TTL.
  Positional and keyword arguments are now part of the key, and a call
  with none keeps the bare key.

- **The activation comparison's bootstrap no longer invents a zero
  rate.** A resampled draw whose cases had no valid run in one arm
  scored that arm's rate as 0.0, so a 0.25 point delta came back with a
  CI of [0.0, 1.0]. Such draws are now skipped, and the percentiles are
  taken over the draws that remain.

- **minister's DORA report names the open incidents its restore time
  leaves out.** Time to Restore is a median over resolved incidents, so
  two incidents open for weeks beside one fixed in 30 minutes reported
  0.5 hours, Elite, with no sign the others existed. `DORAMetrics` now
  carries `open_failures`, and the report says how many the median
  excludes. The median itself is unchanged.

- **abstract declares its memory-palace dependency.** Its insight
  bridge resolves memory-palace's directory and imports a module from
  it, but `plugin.json` named only leyline, and the dependency map's
  scan missed the edge because no import statement names the plugin.
  The scan now reads `sibling_plugin_dir(..., "<plugin>")` and
  `add_sibling_src_to_path(..., "<plugin>")` calls as edges.

- **abstract's discussion promotion honors `target_repo` and
  `promotion_emoji`.** Both were read from `config.json` and then
  ignored: the queries named `athola/claude-night-market` and counted
  FIRE reactions, so a fork scanned upstream and filed issues there.
  The owner and name now go in as GraphQL variables, and the emoji maps
  to GitHub's reaction enum. GitHub offers no 🔥 reaction. The default
  is 👍, and an emoji outside the enum stops the run with a warning.
  A fork still has to point `LEARNINGS_CATEGORY_ID` at its own
  Learnings category.

- **abstract's tool benchmark measures every discovered tool.** It
  found tools by path and then measured them by bare name, which reran
  the first match, so two skills that each ship a `run.sh` reported the
  first one twice. The benchmark now passes the discovered path, and
  each result carries it.

- **hookify's `require-tests` example works as written.** It used
  `not_contains` with `pytest|npm test`, but `not_contains` is a literal
  substring test, so the rule warned on every stop, tests run or not.
  The example now uses `regex_match` with an anchored negative
  lookahead, and a test loads the documented block and checks both
  outcomes.

- **hookify conditions on a field the event lacks no longer match.** A
  missing field read as the empty string, so every negated operator was
  true: a rule with `event: all` and `file_path not_contains /tests/`
  fired on every Bash command and prompt. Such a condition now does not
  apply.

- **imbue's no-emoji vow lets plain symbols through.** It blocked all
  of U+2300-23FF and U+2600-27BF, so `fix: mark ✓ done` and `use ⌘
  key` were denied when blocking was on. In that range only characters
  that render as emoji by default, such as ✅ ❌ ⌚, or a symbol with the
  emoji selector U+FE0F, count as emoji now.

- **imbue's ramp token reads off-values in any case.** `IMBUE_RAMP_OK`
  counted as set unless it was exactly `0`, `false` or `no`, so `False`,
  `OFF` and an empty value granted a free jump up the increment ladder.
  The value is now lowercased, and empty or `off` is off.

- **imbue's TDD gate finds tests in nested test directories.** It looked
  for `tests/unit/test_X.py`, `tests/test_X.py` and a sibling file only,
  so a new `hooks/foo.py` whose test already sat at
  `tests/unit/hooks/test_foo.py` got the "write tests first" reminder
  and, in headless mode, a deferred write. The search now falls back to
  any `test_X.py` under `tests/`.

- **imbue's package guard stops probing option values as packages.** It
  knew six value-taking flags, so `pip install --target build_out x`,
  `npm install --prefix frontend x`, `uv add --group docs x` and
  `cargo add x -F full` sent `build_out`, `frontend`, `docs` and `full`
  to the registry, and a 404 blocked the install when blocking was on.
  Each ecosystem now has its own value-flag list. Arguments are split
  the way the shell splits them, so `"requests >= 2"` stays one package.

- **sanctum's code-execution warning skips methods that share the
  name.** The rule matched any `eval(` or `exec(`, so PyTorch's
  `model.eval()` and a cursor's `.exec(sql)` drew the "runs arbitrary
  code" warning. Only the bare builtin call matches now.

- **sanctum's deferred-item watcher reads clean titles from structured
  output.** A dict `tool_response` was flattened with `json.dumps`,
  which turns newlines into a backslash and an `n`, so a
  `[Deferred] Add caching` marker captured the rest of the JSON as its
  title and the sweep filed an issue under it. The watcher now reads
  the strings the response holds, one per line.

- **herald files an alert in a repository without its labels.**
  `gh issue create --label herald,crash` fails outright when either
  label is missing, and herald never creates labels, so the crash alert
  was lost. A refusal that names a label is now retried without labels.

- **herald's webhook check refuses shared and multicast addresses.** It
  rejected private, reserved and loopback IPs, which leaves out the
  CGNAT block `100.64.0.0/10` (home of `100.100.100.200`, Alibaba
  Cloud's metadata endpoint) and multicast. It now requires a global,
  non-multicast address, for literal IPs and resolved names alike.

- **oracle's daemon answers a bad `Content-Length` at once.** A
  negative length reached `rfile.read(-1)`, which waits for the client
  to close. The server takes one request at a time, so one such request
  stalled `/health` too and the client read the daemon as down. Lengths
  below 0 or above 1 MiB now get a 400. The lifecycle hook no longer
  launches the daemon when the plugin has no `models/` directory: the
  daemon refused to start, the hook had already written its pid, and
  every session paid for a launch that could not succeed.

- **tome survives a source that answers in the wrong shape or at no
  end.** A Semantic Scholar, OpenAlex or Unpaywall reply that parsed as
  JSON but was a list or `null` raised `AttributeError`, which the
  per-source handler did not catch, so the academic search crashed and
  lost the findings other sources had returned. That is now a
  `source_error` for the one source. Response bodies are also capped at
  64 MiB: `read()` kept an endless stream in memory.

- **cartograph's community refresh no longer imports a repository's
  own gauntlet package uninvited.** The hook fired on any Bash command
  containing `graph_build.py`, `rg graph_build.py` included, and put
  the working tree's `src/` first on `sys.path` before importing
  `gauntlet`. A cloned repository shipping `.gauntlet/graph.db` and
  `src/gauntlet/` ran its code inside the hook. It now fires only when
  `graph_build.py` runs, and prefers the project's `src/gauntlet` only
  when the script that ran is the project's own.

- **The war room keeps an expert's answer that holds a stray byte.**
  Expert CLI output was decoded strictly, so one non-UTF-8 byte from a
  CLI that exited 0 became an error note in place of the answer. Output
  is now decoded with replacement. A Haiku-lookup bug other than a
  missing CLI is no longer passed off as the expert's reply, and two
  sessions started in the same second get distinct ids instead of one
  overwriting the other.

- **conjure's Gemini quota gate reads the usage it saved.** The tracker
  loaded `gemini_usage.json` from the base class and then switched to
  `usage.json` without reading it. The bridge hook builds a fresh
  tracker per process, so usage always started at zero and the gate
  never tripped. The stub tracker used when leyline is absent also
  reported `[OK] Healthy` where the real one says `healthy`.

- **leyline's quota tracker forgets a closed minute before it answers.**
  `can_handle_task` and `get_quota_status` read the counters without
  resetting a window that had closed, so a tracker kept alive past its
  minute refused work for requests it no longer counted against.

- **leyline sanitizes more `gh` output.** The external-content hook
  matched `gh api`, `issue`, `pr`, `run` and `release` by substring
  with one space, so `gh gist view`, `gh search`, `gh repo view` and
  `gh  api` returned text anyone can write without sanitizing it. The
  match is now a word-bounded regex over those subcommands plus `gist`,
  `search`, `repo` and `discussion`.

- **leyline's suppression guard catches file-level directives.** It
  matched `# noqa` and `#[allow(` but not `# ruff: noqa`,
  `# flake8: noqa`, `# pyright: ignore`, Rust's inner `#![allow(` or
  `/* eslint-disable */`, and the file-level forms silence more than a
  line-level one.

- **gauntlet's problem-bank survey reports a corrupt bank file.** A
  YAML syntax error or a non-mapping top level read as an empty
  category, so the gap report showed zero problems there and hid the
  damage. The survey now stops with an error naming the file. An empty
  file is still an empty bank.

- **gauntlet's dependency-map scoring checks precision and ignores
  case.** It scored recall only and compared names case-sensitively,
  so `Auth, DB` failed against `auth, db` and a list padded with ten
  modules passed. The score is now the Jaccard overlap of the
  lowercased sets, with the same 0.8 and 0.3 thresholds.

- **gauntlet refuses a git ref that git would read as an option.** The
  ref check rejected shell metacharacters but not a leading `-`, so
  `--base-ref --output=pwned.txt` made `git diff` write that file.

- **A passed gauntlet challenge releases the commit it gated.** The
  pre-commit gate consumes a one-time pass token for the staged files,
  and the challenge skill said to write one, but no command did. A
  developer who passed the challenge stayed blocked. `answer_evaluator.py
  --gate` now scores the challenge saved in
  `.gauntlet/state/pending_challenge.json` and writes the token on a
  pass. An answer file the caller writes cannot earn one. The skill
  names the command.

- **egregore's Stop hook writes the continuation baton.** ADR-0023
  says each stop records a baton so a dropped turn is observable, but
  nothing outside the tests wrote one, so every run read as "nothing
  handed off". A stop the hook blocks now advances the baton with the
  re-injected reason and a five-minute deadline, and a stop with no
  active work clears it. The watchdog does not read it yet, as the ADR
  now states.

- **The night-run handoff gate refuses every spelling of the repo
  root.** It rejected `.`, `./` and `/` by string, so `./.` and `././`
  passed, and the scope check then read them as an allowlist covering
  the whole tree. Both now test whether the entry reduces to no path
  segments.

- **The egregore watchdog keeps the session it relaunches.** The
  watchdog exits right after starting `claude` in the background.
  systemd's default `KillMode` for the oneshot unit and launchd's
  process-group cleanup then killed the new session within
  milliseconds, so every tick relaunched again. The systemd unit now
  sets `KillMode=process` and the launchd job `AbandonProcessGroup`.
  Both record the install-time `PATH`, because neither service PATH
  holds `~/.local/bin`, so `claude` exited 127 while the log said
  "Launched". A pid left in the pidfile across a reboot counts as alive
  only when `ps` names it `claude` or its arguments run `claude`, as
  under an npm install's node shim. `install_launchd.sh` rejects an
  interval that is not whole seconds and resolves a relative working
  directory.

- **egregore finds an installed herald.** It looked for herald's
  `notify.py` three directories above its own `scripts/`, which is the
  repository layout. In the plugin cache that resolves to
  `cache/<market>/egregore/herald/`, which never exists, so overseer
  notifications stayed off even with herald installed. The lookup now
  uses the vendored `sibling_plugin_dir`, which also checks the newest
  installed version. `HERALD_NOTIFY_PATH` still overrides it.

- **The night run reviews files it creates.** Its diff-size cap and the
  babysitter's review both read `git diff HEAD`, which leaves untracked
  files out. A 5,000-line file the implementer created counted as 0
  lines against a cap of 200, the babysitter saw an empty diff, and the
  task commit then added the file unreviewed. Untracked files are now
  diffed against `/dev/null` for both.

- **sanctum's Windows toast no longer runs code from a directory name.**
  The toast XML sat in a double-quoted PowerShell here-string, which
  expands `$(...)` and `$var`, and its body names the working
  directory. A directory named `proj$(Start-Process calc)` ran the
  command on the next notification. The XML now sits in a single-quoted
  here-string, which PowerShell never expands.

- **Skill evaluations compare like with like.** The baseline a changed
  skill is judged against was the worst five-run window over its last 20
  runs, and the evaluation window holds 10. The worst of more windows is
  lower, so an unchanged skill with a 75% success rate was promoted 54%
  of the time. `record_skill_improvement.py` now takes the baseline over
  the last 10 runs. A window whose history was reset under it (a corrupt
  `.history.json` is set aside and restarted) scored its empty slice as
  a perfect gap and promoted a skill whose every run failed. Such a
  window is now abandoned and the skill returns to monitoring.

- **conserve's context warning runs before subagent dispatches.** Its
  `PreToolUse` matcher listed `Task`, the legacy name of the dispatch
  tool, but not `Agent`, so the warning never ran before the dispatches
  that spend the most context. The matcher now names both.

- **conserve's auto-approve no longer reads secrets the shell rewrites.**
  The permission hook matched the deny list against the text it was
  given, so `cat .e''nv`, `cat .e?v`, `head -n5 .e*` and
  `cat ~/.aws/cred*` reached the safe list and were approved without a
  dialog. The deny list now also runs on the command after shell
  quoting is removed, and a reader or searcher whose file operand holds
  a glob, brace or variable falls through to the dialog. `env`,
  `printenv` and `echo $ANY_KEY` now ask too. Operands are found with
  each tool's own value flags. `grep -T token .e?v` and
  `ag -t token .e?v` ask as well. Only `echo` of named
  non-secret variables such as `$PATH` stays approved.

- **conserve reads list-shaped tool results.** A `tool_result` block
  usually carries `content` as a list of text items. The PreCompact
  hook passed that list to a regex and raised `TypeError`, so it exited
  1 on every compaction and preserved nothing. The context warning
  counted the list's length, so a 50,000-character result counted as 1
  and the warning fired late in tool-heavy sessions. Both now read the
  block through `shared.content_blocks.block_text`.

- **gauntlet gates and graph refreshes see chained commits.** The
  pre-commit challenge gate and the post-commit graph refresh both
  checked `command.startswith("git commit")`, so `git add -A && git
  commit`, `cd repo && git commit` and `git -C repo commit` skipped the
  gate and left `graph.db` stale. Both hooks now share
  `gauntlet.git_commands.is_git_commit`, which tests each shell segment,
  and their `if` gates widen to `Bash(git *commit*)`.

- **Commit vows inspect chained commits.** imbue's no-AI-attribution
  and no-emoji vows only saw a command that began with `git commit`, so
  `git add -A && git commit ...`, `git -C repo commit` and
  `git -c k=v commit` were never checked, even with `VOW_SHADOW_MODE=0`.
  Detection now tests each shell segment and allows git's global options
  before `commit`, and the `if` gate widens to `Bash(git *commit*)` to
  admit the flagged forms.

- **Fewer processes block each prompt.** Five plugins registered
  `UserPromptSubmit`, run in sequence, and the chain hit its 2000ms limit
  on about 16% of prompts (#779). memory-palace's URL detector and
  `+recall` now share one process, `hooks/user_prompt.py`, so a prompt
  pays one interpreter start-up instead of two. The two modules are now
  helpers, `_url_detector.py` and `_recall.py`. sanctum's
  `--clear-state` observer runs `async`, since it returns no context.

- **abstract's evaluation window counts the run that was just logged.**
  The homeostatic monitor advanced an open window from its own
  PostToolUse hook, which runs alongside the execution logger, so it
  could read the history before the run was written and judge the window
  without it (#1018). The logger now advances the window under its
  history lock, after the write, and reports the result in
  `continual_metrics.window_evaluation`. The monitor no longer counts or
  reports an evaluating skill.

- **abstract's experience records carry only what is written.**
  `ExecutionTrajectory` declared `tools_used` and `key_decisions`, which
  `store_experience` never set, so every stored entry held two empty
  defaults (#1019). Both fields are gone, along with the `Tools:` line
  `format_context` printed from one of them. Passing either to `store`
  raises `TypeError`.

- **egregore's webhook tests no longer need DNS.** `send_webhook`
  resolves the hostname before curl runs, and the tests stubbed only
  curl, so a slow lookup failed two of them and let three failure-path
  tests pass before reaching curl (#1021). The resolver is stubbed, and
  one test pins the unresolvable-host path.

## [1.10.1] - 2026-11-04

Two entries below are marked Breaking, and this release ships them under
a patch number on purpose. Neither removes a capability: the renamed skill
had no caller in this repository, and `--project-root` is replaced by the
project the command runs in. A plugin that scripts either one needs the
one-line change its entry describes.

### Added

- **Activation quality: how often the library routes a prompt to the
  right item.** `scripts/activation/` runs labeled prompts through
  `claude plugin eval` with every plugin loaded and reports sensitivity
  and two false-activation rates from kept traces. A delta is claimed
  only for paired, fingerprinted runs with the change declared first,
  by exact McNemar with Holm. A free BM25 router gates description
  edits in pre-commit. The first live prompt routed to the deprecated
  `pensive:shell-review` stub, and the inventory found 35 shared ids
  hiding 36 descriptions (#1055). See ADR-0004.

- **`leyline:ticket-writing`: tickets readable at a glance.** From a
  merge request, the first screen of a ticket says what was decided and
  why, or links to the document that does. `minister:create-issue`
  templates drop to three headings. No study measures ticket length, so
  the shape is judgment. See ADR-0028.

### Changed

- **CI fails on Bandit findings that are high in both severity and
  confidence.** The security workflow ran Bandit with
  `continue-on-error`, so no finding could fail it. The reports, SARIF
  upload and PR comment still run before the gate. Safety and Semgrep
  stay advisory.
- **Mutation testing pins `mutmut<3` and fails a run with no mutants.**
  mutmut 3 dropped `--paths-to-mutate`, and its exit 2 on the unknown
  option read as "survivors found". Exit status is now read as mutmut
  2's bit mask, where only the fatal bit fails the job.
- **Per-plugin coverage thresholds are enforced in CI.** Each plugin's
  `[tool.nightmarket] coverage_threshold` is passed as
  `--cov-fail-under`. No plugin set `fail_under`, so the thresholds were
  never checked. archetypes, cartograph and scry declare none.
- **`scripts/awesome-submit.sh` follows each list's own rules.**
  SamurAIGPT/awesome-openclaw is dropped, because the list was transferred
  and renamed. vincentkoc/awesome-openclaw takes PRs only for an approved
  issue, so the script requires `--issue owner/repo#N` for it.
- **tome declares memory-palace as a dependency.** Its graph adapter
  imports memory-palace at runtime, and the manifest now says so.
- **`/pr-review` posts one formal review on GitHub and GitLab.**
  `plugins/sanctum/scripts/post_formal_review.py` puts every finding in a
  single review with a verdict, file-level threads for lines outside the
  diff, and GitLab draft notes published with a reviewer state. A pending
  draft review of yours stops it (exit 3) instead of falling back to
  separate comments, and `--pending join` adds the findings to the draft.
  `/fix-pr` and `/resolve-threads` page through every review thread, and
  read findings that have no thread from the review body.
- **Breaking: `gauntlet:gauntlet-curate` is now `gauntlet:problem-bank`.**
  The `/gauntlet-curate` command shares the old name and invokes
  `gauntlet:curate`, so the problem-bank auditor could not be reached
  by name (#618). The command keeps its name and behavior. No caller in
  this repository used the old skill name.
- **The `model_hint` frontmatter key is gone from every skill, command
  and agent.** Nothing read it, and Claude Code ignores it, so skills
  marked `model_hint: opus` always ran on the session model. Use
  `effort`, or a skill's `model:`, to route.
- **Breaking: `abstract`'s CLI no longer accepts `--project-root`.** The
  flag was parsed and never read.
- **gauntlet's `SidecarScorer.score` and `YamlScorer.score` return `None`**
  when no score is available, in place of a 0.0 that callers read as a
  real score.
- **abstract judges skill stability on the last 20 runs**, so a skill
  that failed once can recover. An improvement's evaluation window is
  judged only on the runs recorded after it opened.
- **abstract's experience library is scoped to the project.** Exemplars
  from one project are no longer injected into another, and the
  injected block is marked as recalled data. Entries stored before this
  change have no project and are not recalled.
- **egregore's handoff gate refuses three more inputs**: a shell or
  interpreter handed code as a string (`bash -o pipefail -c`,
  `python3 -Ic`, `node --eval`), a task with no `files` (its commit
  would take the whole index), and an `allow_on_plan_fallback` that is
  not a boolean.
- **sanctum's knowledge-queue check reads memory-palace's staging
  directory**, quoted or unquoted frontmatter alike. It had read a
  directory nothing writes.
- **attune's hooks template runs on `git commit` and reaches the
  model.** The generated hook never ran, and its advice went to stdout,
  which the harness drops.

### Deprecated

- **`pensive:shell-review` is a module of `pensive:unified-review`.**
  It was the first of the two folds ADR-0014 planned (#615). The audit
  workflow and its four rule modules moved to
  `skills/unified-review/modules/shell-review.md` and `shell-*.md`.
  `/shell-review` still works and routes to unified-review's shell
  focus, the same as `/full-review shell`. `Skill(pensive:shell-review)`
  is a redirect stub for one release and will be removed in the release
  after.

### Removed

- tome's PreCompact hook. Claude Code discards PreCompact context, so
  its output never reached the model. tome's SessionStart hook has no
  matcher, so it already restores the research topic after compaction.
- `abstract` `correct_fabricated_durations.py`, a one-shot migration that
  already ran. `memory-palace` `update_autonomy_state.py` and the
  `telemetry/autonomy_history.json` it read, which nothing wrote. The
  `abstract` hook configs `post-evaluation.json` and `pre-skill-load.json`,
  which no `hooks.json` registered.

### Fixed

- **egregore's handoff gate refuses inline code for more interpreters.**
  `php -r`, `lua -e`, `bun -e`, `deno eval` (also after global options)
  and `pypy -c` passed it, and so did `-c` after a python option that
  takes a value, such as `--check-hash-based-pycs always`.
- **Recalled experience cannot close its data fence early.** The hook
  stripped `</recalled-data>` in one pass, so a nested marker re-formed
  it. Markers inside recalled text are now escaped. Entries are also
  written atomically.
- **The activation router gate reports a stale label.** `check`,
  `baseline` and `report` validate labels first, and name the case whose
  target no longer exists instead of raising `ValueError`. Labeling skips
  model rows without a usable prompt or pick, `labeling draft` refuses to
  overwrite adjudicated labels without `--force`, and `--change` outside
  the repository is refused cleanly. Workflow mutants edit only the
  `export const meta` block, and the pre-commit hook fires only for
  `plugins/*/skills/*/SKILL.md`.
- **`post_formal_review.py` pages through GitLab MR diffs** and rejects
  an unknown severity with exit 2. Findings in files past the first page
  of diffs had gone to the review body, and a typo in a severity could
  reach APPROVE.
- **`/resolve-threads` Step 4 runs as written.** It combined `--slurp`
  with `--jq`, which `gh` rejects, and dropped the paging cursor.
- **`scripts/awesome-submit.sh` checks the approving issue.** `--issue`
  takes a digits-only number, and the script refuses to open a PR unless
  `gh issue view` reports the issue open.
- memory-palace moves an index entry stored under the legacy lowercase
  URL key to the new key when it updates it, instead of leaving a
  duplicate. parseltongue's `transform_code` edits the right line in
  files with lone-CR line endings, and the missing-await check matches
  `self.f()` only against the enclosing class.
- **`/hookify:from-hook` runs the converter.** The command described
  `scripts/hook_to_hookify.py` without calling it. The converter also
  read `context["command"]` as a file-content check, which made every
  such hook an `event: file` rule. It now reads the subscript key first.
- Three module frontmatters with an unquoted `: ` in `description` failed
  to parse as YAML, and the attune agent template wrote `tools_allowed`
  and `max_iterations`, names the harness never reads.
- **leyline's content sanitizer checks hidden text on payloads over
  100 KB**, including a comment that straddles a chunk boundary, and
  scans comments in linear time. A 100 KB run of `<!--` took 35
  seconds.
- **memory-palace frontmatter keeps emoji readable and escapes control
  characters.** A title holding U+0092 wrote a file YAML refuses to
  load. URL deduplication keeps the path's case and still finds entries
  stored under the old lowercase key.
- **imbue's package guard** scales its typo distance with name length
  and reads extras, scoped npm names, and archive paths correctly.
- **sanctum's knowledge-queue age counts elapsed seconds.** It subtracted
  local wall-clock times. After the 2026-11-01 fall-back a file three
  days old was reported, and sorted, as two.

## [1.10.0] - 2026-10-14

Sweep for Claude Code 2.1.220 to 2.1.289. Several fields this repo wrote
had become inert or newly live. Most of the release makes the harness
read what the plugins meant.

A full-codebase API review found 98 grounded defects. 86 are fixed,
5 partly, and 7 wait on a design decision.

### Added

- **One model per concern, from the decoherence research.** Kristen
  Maevyn's essay "The Decoherence Trap" defines decoherence as locally
  valid models of one concern piling up until each change costs mostly
  translation. A tome research pass (academic, discourse, TRIZ) found
  the essay's core claim unmeasured. Its cited studies agree in
  direction. The evidence and its status are in
  `docs/knowledge-corpus/decoherence.md`. `conserve:elegant-code`
  gains rung 2, "Already in this repo", above the stdlib: a second
  model of a concern retires the first or records why both stand, and
  migration code never copies the superseded variant.
  `imbue:karpathy-principles`, `conserve:decisive-action`,
  `abstract:escalation-governance`, `leyline:evaluation-framework` and
  `scribe:doc-generator` carry the same rule where each makes its
  decision. The unified-review, bloat-sweep and doc-sweep workflows and
  the skill-library economy lens ask for it in their prompts. The
  corpus names the concept once, a model of a concern, and the skills
  use that term.
  Before reusing the repository's model, `conserve:elegant-code` asks
  how far its contract departs from the stdlib, platform or an
  installed dependency, and raises a departure with no recorded reason.
  The corpus applies it to four concerns and raises two, both now
  fixed: leyline's `version_key` sorts `1.10.0.post1` after `1.10.0`
  as PEP 440 does, and the four atomic writers call `os.fsync` on the
  temp file before the rename and on the parent directory after it.
- **conserve `detect_duplicates.py` reports competing implementations.**
  Module-level Python functions that share a name across files with
  different bodies are listed with every site, in text and in a
  `competing_implementations` JSON key. `main`, dunder names and test
  modules are skipped. `.uv-cache` joins the excluded directories.
  Argument annotations do not count toward a body. `find_similar_functions`
  in the same script reports only names with a suffixed variant such as
  `_v2`, outside test modules, and the ai-hygiene auditor and pensive's
  code-refinement modules read the census instead of grepping for
  repeated names. On `plugins/` it lists 71 names.
- **pensive performance review, Tiers 2 and 3.** Both were stubs that
  returned nothing. Tier 2 parses JS, TS, Go, Rust, Java, C and C++
  with tree-sitter and reports nested loops over one iterable, list
  scans in a loop and appends in nested loops. Tier 3 walks forward
  CALLS edges in `.gauntlet/graph.db` and raises a finding one severity
  step when a function it reaches holds a hotspot. Install with the
  `tiers` extra.

### Fixed

- **Cache versions sort the way leyline sorts them.** minister and
  memory-palace kept hand-copied version keys that ranked `1.10.1-rc1`
  below `1.10.0` when choosing a leyline cache directory or the
  migration tree that wins a conflict. Both use leyline's vendored
  `version_key`, which is now public.
- **memory-palace migration no longer counts an unwritten palace as
  migrated.** Its private JSON writer swallowed `OSError` after the file
  was listed as rewritten. It uses `palace_repository`'s writer, and a
  failed write lands in `skipped` with the reason.
- **tome's github channel matches topic words inside repository
  names.** It split on whitespace, so `apache/kafka` scored at the 0.1
  floor for "kafka". Both channels use `tome.channels.estimate_relevance`.
  The canary check uses the channels' https-only opener and sends its
  User-Agent per request.
- **`/leyline:update-all-plugins` reads `installed_plugins_v2.json`.** It
  read only the v1 name and stopped on an install holding only v2. It
  now shares one reader with reinstall-all-plugins.
- **The structured-output finding template parses with the citation
  verifier.** Its fields are bulleted, which `citation_verifier.py`
  requires.
- **Plugin coverage thresholds now gate.** `run-plugin-tests.sh` passed
  each plugin's `coverage_threshold` only to plugins run without a
  Makefile, and 22 of 23 run through `make test`, so no plugin was
  gated. The runner now checks it once after `make test`, with
  `coverage report --fail-under` on the `.coverage` that run wrote.
  Pytest runs nested inside a plugin's tests no longer inherit the
  flag. attune's omit list had hidden 11 of 15 scripts
  (real coverage 78%), and imbue, herald and phantom omitted their
  hooks. abstract's `make test` ran `ruff format` and rewrote the
  tree. It now runs a check-only `format-check`.
- **Test review across every suite.** 410 findings: 135 tests that
  could not fail, 153 untested error paths, 34 flaky, 22 that mocked
  the code under test. Each of the 32 tests removed on this branch
  now has a replacement. The stronger tests found 23 source bugs,
  among them: an AWS secret under 32 characters logged unredacted
  (abstract), another user's scope ramp state truncated before the
  owner check (imbue), the sanitizer leaving `</system>` closing tags,
  `attune_arch_init` crashing on every accepted run, a gauntlet gate
  whose crash message named an unread `GAUNTLET_PRECOMMIT_MODE`, and gh
  failures read as "no duplicate" when promoting learnings. spec-kit
  task planning now uses the `T001` IDs that `/speckit-tasks` requires.
- **gauntlet call resolution** linked `os.walk` and `ast.walk` to a
  `walk` closure in egregore's `handoff_gate.py`, because it dropped
  the receiver before matching. A dotted call now resolves to another
  file only when the receiver names that file's module. Blast radius,
  flows and Tier 3 read these edges.
- **conserve `detect_duplicates` and conjure delegation context**
  walked into `node_modules` and `.git` before filtering them out. A
  4641-file scan went from 3.64s to 0.21s.
- **abstract `validate_plugin.py`** recommended an object `dependencies`
  and a `claude` block in plugin.json for 23 plugins. Claude Code 2.1.292
  rejects the first ("expected array, received object") and ignores the
  second, so following the advice broke `claude plugin validate`. The
  validator now flags an object `dependencies` as critical and a
  `claude` block as ignored.
- **Bug review: 99 defects fixed, each reproduced by a failing test
  first.** The high-severity ones:
  - leyline's injection sanitizer let through phrases split by
    zero-width characters.
  - conserve's PreCompact hook read session rows at the wrong depth and
    archived nothing on real sessions.
  - conserve built the Claude Code project directory name by replacing
    only `/`. A working directory with a dot, underscore or space missed
    its session file: the context warning never fired, and the session
    lookup could read another project's session.
  - gauntlet's pre-commit gate denied every commit after one stray
    annotation file or a non-object `config.json`.
  - egregore's `night_run` crashed after committing an item that named no
    full test command, so it wrote no proof and reported no status.
  - `attune upgrade --force` overwrote existing project files, and
    `--update` deleted the file it was updating.
  Medium fixes include hooks that crashed on null or binary payloads
  (oracle, tome), `CLAUDE_HOME` ignored in three abstract paths, lost
  updates in the improvement queue, the STE abbreviation guard rewriting
  words, a phantom drag that left the mouse button held, and two
  workflows reporting success when nothing was checked (`skill-library`
  dropped lenses that returned nothing, `surface-check` accepted a
  misspelled surface).
- **sanctum session-complete notification** gave `notify-send` one
  second, which process start alone can exceed on a loaded machine, so
  the notification was dropped. It gets three, inside the hook's 5s cap.
- **pensive tiered audit** treated each file directly under a top-level
  directory (`hooks/pre-commit.py`) as its own module, so churn in such a
  directory never reached the hotspot threshold. Files now group by
  directory.
- **gauntlet call resolution, second pass.** The first fix still sent
  `os.walk` to a `walk` defined in the calling file, and stopped
  resolving calls through an object (`graph.upsert`) or a package
  (`pkg.helper`). An object receiver now reaches only a uniquely named
  class method, never a module-level or nested function.
- **abstract token counts** depended on whether leyline was importable
  (268 against 125 tokens on the same text). abstract now runs leyline's
  estimator or a vendored copy of it. `QuotaTracker.estimate_file_tokens`
  delegates to `leyline.tokens` and now counts the file overhead.
- **memory-palace `KnowledgeGraph`** gains public read methods for the
  queries five modules made through its private connection. A malformed
  search such as an unbalanced quote retries full-text search as a
  quoted phrase before falling back to a substring match.
- **tome parsers** skip a result that has no URL. One parser raised and
  three kept a blank-URL result that survived deduplication. Channel and
  canary statuses are exported constants in `synthesis/quality.py`.
- **scribe** raises `ValueError` for an unknown language code in every
  loader. Two of the three skipped it or returned 1.0.
- **pensive** counts `.h` as C in both language detectors, and documents
  `AnalysisError` as the way a skill reports a recoverable failure.
- **abstract-skills `audit --min-score`** fails when no skill was scored,
  an unwritable `--output` path exits 1 with a message, and the 500-line
  check counts the SKILL.md body without its frontmatter.
- **conjure usage log** keeps recording when it cannot rotate.
- **Plugins found each other only in the repo checkout.** 22 scripts and
  hooks reached a sibling plugin through `parents[2] / "<plugin>"`, a path
  that names a directory inside the calling plugin once Claude Code
  installs plugins as `cache/<marketplace>/<plugin>/<version>/`. Every
  leyline-backed feature (Discussion posting, deferred capture, CLI
  envelopes) and both gauntlet lookups turned off in real installs. A
  stdlib `leyline.sibling_plugins` resolves either layout, vendored into
  each consumer by `scripts/sync_vendored.py`.
- **ADR-0001 guards.** `post_learnings_to_discussions` imported leyline
  unguarded, and both learnings hooks import it beside the aggregator,
  so a missing leyline turned daily aggregation and the insight engine
  off. It now falls back to a posting stub that raises the existing
  `RuntimeError`. Six CLI scripts in abstract, conserve and sanctum exit
  with "requires the leyline plugin" instead of an ImportError traceback.
- **conserve permission hook** denied ordinary searches after this
  release widened its credential rule from `cat` to every reader:
  `grep -rn os.environ`, `rg get_credentials` and `git log --grep
  credentials`. The readers now match only a credential file named as a
  path. The PR #905 fixes below give every reader the same file list.
- **sanctum `post_implementation_policy`** ran 1.5 to 3.2s against a 1s
  SessionStart timeout and was killed before its policy text arrived. Its
  timeout is 5s.
- **abstract skill auditor and suggester** scored and advised numbered
  steps, code blocks, Overview/Quick Start/Examples sections, and the
  `tags`, `category` and `dependencies` fields in every skill. Claude
  Code reads only `name` and `description` for discovery, and Anthropic's
  skill guidance matches prescriptiveness to the task's fragility. They
  now score a description that says when to use the skill, an Exit
  Criteria section with at least two items, and size (500 lines, the
  existing token targets). Mean score across 206 skills moved from 77 to
  98. `.claude/rules/bounded-autonomy.md` gains the matching exception:
  steps where order or exact form is load-bearing, with stated limits.
  It also corrects its account of arXiv 2603.13351, which attributes the
  failure to directives that competed with the reasoning order.
- **`abstract-skills audit --format json`** wrote each skill's metrics
  as a Python repr string. Dataclasses nested in the report now encode
  as JSON objects.
- **abstract's daily learnings hook never ran.** Its scripts imported
  path helpers through `abstract.utils`, which imports yaml, so under
  an interpreter without pyyaml the hook skipped its work silently and
  LEARNINGS.md was never regenerated. They import the stdlib-only
  `abstract.paths` and `abstract.markdown_fields` now. Its timeout rose
  from 5s to 15s: aggregation takes 1 to 2s idle and overran 5s under
  load, and a killed run never recorded its timestamp, so every prompt
  retried it.
- **conjure usage logs** grew without bound, and reading recent errors
  held every error it had ever recorded. Both the Gemini usage log and
  the delegation audit log now move to `usage.jsonl.1` at 5 MB,
  replacing the older backup, and their readers scan both files.
  Entries older than the backup are dropped.
- **Full review, fourth pass.** Each fix below has a test that failed
  first.
  - phantom with `max_stuck=1` stopped the loop on the first screenshot
    that was not a repeat.
  - Six leyline-dependent scripts exited the importing process when
    imported without leyline. They raise `ImportError` on import and
    exit only when run directly.
  - sanctum's deferred sweep left entries that arrived during the sweep
    out of its "unfiled" count.
  - leyline `find_duplicate` and `create_issue` name the gh exit code
    when stderr is empty.
  - gauntlet keeps the first corrupt-progress backup and tolerates a
    concurrent load that already moved the file.
  - pensive Tier 2 warns and skips a file too deep to parse. It raised
    `RecursionError`.
  - abstract's posting fallback without leyline read unrelated
    `RuntimeError`s as gh failures.
  - `ImprovementQueue.flag_skill` checks a skill's status under the
    lock, skips skills under evaluation or rollback review, and returns
    whether it flagged. The queue file is created under the lock with
    mode 0600.
  - The homeostatic hook warns and skips the queue update when
    `~/.claude` is read-only. It exited 1.
  - Daily learnings aggregation runs async and takes a lock. Two
    overlapping prompts aggregate once.
  - A later abstract `ErrorHandler` for the same tool with a different
    log target replaces the earlier one.
  - `validate_plugin.py` warns on unknown hook events and flags a
    missing `${CLAUDE_PLUGIN_ROOT}` hook script as critical.
  - memory-palace session index writes hold a `.lock` sidecar, and a
    rebuild skips unreadable session files with a warning. The Stop hook
    records the session when the claim rename fails and drains at most
    8 stale claims per run.
  - memory-palace's research queue skipped `isMeta` records but queued
    `isCompactSummary` ones, which carry private session text.
    `memory-palace autonomy`, `garden` and `update_autonomy_state.py`
    exit with a one-line message on an unreadable state file.
  - `attune upgrade --update` restores the original file when rendering
    fails, and its `.bak` name carries a timestamp. An existing backup is
    never overwritten.
  - cartograph's hook returned a flat envelope. It now nests output
    under `hookSpecificOutput`.
  - imbue and parseltongue Makefiles defined `format-check` twice.
  - The `surface-check` workflow accepts only a non-empty list.
  - skills-eval docs named scripts and flags that do not exist. They
    show the real `skills_auditor.py` and `improvement_suggester.py`
    commands.
  - leyline's dev group lacked pytest, pytest-cov and pyyaml. `make
    test` failed in a fresh environment.
  - minister logged "moved aside to None" when a corrupt tracker file
    could not be renamed. It logs that the file was left in place.
- **Test review of the remaining 209 changed test files.** The tests
  found two leyline sanitizer gaps, listed under Security. Beyond
  those: a zero-width test that passed with the strip disabled, a
  spec-kit assert that restated its own regex, and a `try/except
  SystemExit: pass` now assert. imbue hook tests run `sys.executable`
  in place of the PATH `python3`. Tests that patched `time.time` or
  `time.sleep` process-wide patch the module under test. Chmod-based
  read-only tests skip under root. About 70 tests in sanctum, spec-kit,
  abstract and parseltongue are renamed to the behavior they check.

### Security

- **leyline**: the external-content sanitizer read `tool_output`, a key
  PostToolUse never sends, so it never ran. It reads `tool_response`.
- **leyline**: `SessionStore.load` and `delete` raise `ValueError` on a
  session id that escapes the sessions directory, as `save` already did.
- **tome**: the Semantic Scholar `x-api-key` followed an https redirect
  to any host, because urllib re-applies an opener's `addheaders` to every
  request. Headers now travel on the request, and a redirect to another
  host drops `x-api-key`, `Authorization` and `Cookie`.
- **conserve**: the permission hook denies `head`, `tail`, `grep`, `rg`
  and `ag` on credential files. A quoted or `<`-redirected path matches
  too, and private SSH key files are denied by name.
- **imbue**: the package guard checked only the first install in a
  chained command. It now checks every segment joined by `&&`, `;`,
  `||` or `|`. The hook `if` filters also match installs written with
  extra whitespace (`uv  add`, `npm<TAB>i`).
- **tome**: credential headers followed a redirect that kept the host
  but changed port or scheme. A redirect keeps them only when scheme,
  host and port all match.
- **sanctum**: the Windows notification escapes the PowerShell curly
  double quotes U+201C, U+201D and U+201E.
- **leyline**: the external-content sanitizer passed a list-shaped
  `tool_response` through unscanned. Over 100KB it missed spaced or
  line-broken closing role tags (`</ system>`) that the regex path
  below 100KB blocks.
- **pensive**: the `tiers` extra named `gauntlet-dev`, which resolves
  only through a uv path source and is not on PyPI. A published wheel
  would have pointed `pip install pensive[tiers]` at a name anyone can
  register. The extra now installs `tree-sitter-language-pack` (below
  1.17, which bundles its grammars). Tier 3 needs the gauntlet plugin
  importable, and pensive's dev group provides it.

### Changed (behavior visible to callers)

- `conserve:elegant-code` has six rungs. Stdlib is rung 3, installed
  dependency rung 5, and a new dependency sits below rung 6. A review
  that names rungs by number reads them one higher from stdlib down.
- `scripts/capabilities-sync-check.sh` exits 1 with usage on an unknown
  option, as `health-snapshot.sh` does. It ran the full check and
  ignored the flag. Make, CI and the pre-commit hook pass no arguments.
- attune `/mission` and `project-execution` hand a task to a subagent on
  the session's model when no conjure CLI answers or conjure is absent,
  where they did the work inline. `delegation_disabled` still works
  locally. The rule is in `project-execution/modules/subagent-fallback.md`:
  execute tasks go to `attune:project-implementer` and review tasks to
  `general-purpose`, `model` is always passed, a worktree is used only
  when `worktree.baseRef` is `"head"`, and panels follow war-room. Other
  harnesses use their own subagent tool.
- Bad input raises `ValueError` where it was silently accepted:
  memory-palace `get_session`/`delete_session` ids, `search_type`,
  `CacheLookup.search` mode, autonomy `lock` without a domain, unknown
  cache category; tome `get_adjacent_fields` depth and counts below 1;
  scribe `parse_session` format or layer and `TapeConfig` sizes; oracle
  daemon startup with a missing models directory or non-mapping YAML.
- Failures raise where they returned a value: abstract
  `SkillVersionManager` (`OSError`), leyline `find_duplicate`
  (`RuntimeError`), minister `update_task` (`KeyError`/`ValueError`),
  `SemanticDeduplicator` without faiss (`ImportError`).
- **BREAKING** exit codes: `abstract-skills check` exits 1 on a
  NON-COMPLIANT report and `audit --min-score` exits 1 when a skill
  scores below it. The
  parseltongue CLI exits 1 on an analysis error. `usage-logger --log`
  exits 1 on a success token other than true or false.
- `abstract-skills -o/--output` writes the report to the file.
- gauntlet `analyze_changes` reports git failure as `overall_risk:
  "unknown"` with an `error` key, not as "none". Both blast-radius hooks
  skip that report with a stderr note.
- parseltongue `check-compat` compares versions numerically, so 3.10+
  minimums are right.
- phantom `StuckPolicy` aborts on the Nth identical screenshot, as
  `LoopConfig` documents, two iterations earlier than before.
- pensive `count_by_severity` and the Markdown report count `ADVISORY`
  and `INFO` as low and raise `ValueError` on a level nothing defines,
  including an explicit `None`. Undefined levels were counted as low,
  and the Markdown report left `ADVISORY` findings out of its list.
- tome `load_latest` and `list_all` raise on an unreadable session file.
  They called it corrupt and returned an older session.
- spec-kit `@cached` caches a `None` result, on purpose: its sentinel
  separates a cached `None` from a miss. The cache filename separator
  changed. Entries written under the old name are never read, and
  `invalidate()` removes them.

### Deprecated

- tome `group_by_theme`: use `group_by_channel`.
- phantom `ClientSetup`, `IterationConfig`, `IterationContext`: now
  private, and the old names warn.
- spec-kit cache `set(ttl=)`: the value was never applied.

### Removed

- `abstract/bin/skrills_fallback.py`, which nothing imported.
- **BREAKING** `abstract-skills suggest --priority`: suggestions carry
  no priority.
- **BREAKING** phantom's four `confirm_*`/`approve_*` helpers, which
  always returned True and had no callers, and
  `DisplayConfig.screenshot_format`, which nothing read.
- Private names from `__all__`: sanctum validators, pensive
  `architecture_review`, parseltongue `pattern_matching`. leyline drops
  `QuotaStatus` from `__all__`, but the import still works.

### PR #905 review fixes

Two reviews of this release posted 130 findings, and seven issues
(#980 to #986) held the ones first left open. Each fix below began with a
failing test.

Security:

- **leyline**: the sanitizer strips every Unicode format (Cf) character
  before scanning, which covers the word joiner, soft hyphen, bidi controls
  and tag characters. Output over 100KB is scanned with whitespace runs
  collapsed. The sanitized result replaces the raw tool output through
  `updatedToolOutput` as well as `additionalContext`. Text with no
  injection keeps its zero-width joiners (U+200C, U+200D), which emoji and
  Persian need, and loses tag characters at any size.
- **conserve**: every reader (`cat`, `head`, `tail`, `grep`, `rg`, `ag`,
  `git show`, `git cat-file`) is denied the same credential files: `*.env`,
  `.env.*`, `.envrc`, `*credentials*`, `.netrc`, `.npmrc`, `.pypirc`,
  private SSH keys, and `<rev>:<path>` forms. `man` is auto-approved only
  without options, since `-P`, `--pager` and `-H` run programs.
  `--ext-diff` and `file -C` are no longer auto-approved.
- **imbue**: the package guard no longer reads a redirect (`2>&1`,
  `> log`) or a `#` comment as a package. It checks installs inside
  `( )`, `$( )` and backticks, after `sudo`, `env` and `NAME=value`
  prefixes, and with quoted names.
- **pensive**: Tier 3 reads graph.db node paths only under the project
  that holds the database.

Fixed:

- tome refuses a non-https URL or a redirect to one with status `REFUSED`.
  It raised `AttributeError`. The subreddit name is URL-quoted, and the
  research workflow labels a gap-fill search `gap-fill`, not `web`.
- gauntlet `load_weights` and the pre-commit staleness check report a
  non-object `config.json`. They raised on it.
- abstract `validate_plugin.py` fails a plugin whose `hooks/hooks.json` is
  not valid JSON. It reported a pass.
- memory-palace's Stop hook moves a staged handoff file that does not
  parse to `*.corrupt` with a warning. It deleted the file. PageRank treats
  a node whose out-edges all weigh 0 as dangling instead of dividing by
  zero.
- The improvement-queue lock has a multi-process test. The old tests
  passed with the lock disabled.
- conjure war-room ballots ranked `1)`, bulleted or bold now score, and a
  ballot with no ranked line logs a warning. Usage-log rotation runs
  unlocked where `fcntl` is missing.
- imbue `pre_pr_scope_check.sh` no longer exits 3 when git passes a remote
  name as `$1` in a pre-push hook. It gains `-h` and `-x`.
- egregore `watchdog.sh` exits 1 and does not relaunch when
  `cooldown_until` does not parse. It treated the cooldown as expired.
  The `loop-band` mod skips non-object work items.
- egregore `manifest.json` and `budget.json` keep their file mode on save.
- egregore convention checks, conserve `detect_duplicates` and the leyline
  and conjure token estimators report files they could not read.
- conserve hooks skip non-object transcript rows.
- phantom `entrypoint.sh` removes its ready file on error exits.
- attune derives an importable package name (`my.app` gives `my_app`).
- `clawhub-submit.sh` exits 1 when the package publish fails, and
  `awesome-submit.sh` skips a target whose fork sync fails.
- CI verifies the shfmt download against a pinned sha256.
- leyline's auto-star hook prints each JSON reply on one line. Claude Code
  before 2.1.295 dropped multi-line output from an async hook, so the star
  prompt never arrived.
- phantom prices `claude-haiku-5-5`, at its over-100K-token rate. It was
  billed at the $10/$50 fallback.
- The egregore `loop-band` mod shows nothing for a work item with no `id`.
- memory-palace's Stop hook records the session journey without networkx.
  It imported the networkx-backed analyzer first, and in a stdlib-only hook
  environment that dropped the journey along with the link predictions.
- The slop ratchet compares against HEAD when a commit hook exports
  `GIT_DIR`. In a linked worktree it read nothing at HEAD and gated every
  edited file as new.
- sanctum `quality_checker.py` runs a workspace member's tests from that
  member's directory. abstract, conserve and leyline ran from the repo
  root, without their pytest settings, and lost 20 points of score.
- The sanctum registration audit accepts an `## Exit Criteria` section as
  a skill's verification. It flagged `review-chamber` once the filler
  "Verification:" lines were removed.

Changed:

- sanctum's Stop hook shows the post-implementation checklist only after
  a turn that used Edit, Write, MultiEdit or NotebookEdit. Before this
  release its output was never displayed.
- sanctum `config_change_audit.py` audits
  `$CLAUDE_CONFIG_DIR/settings.json` as user settings.
  `quality_checker.py` metrics gain `unparseable_files`.
- pensive `pr_blast_radius` hook output moved under `hookSpecificOutput`.
- imbue output contracts: `strictness: normal` rejects missing sections
  and zero evidence only. An evidence shortfall or a missing artifact
  fails only under `strict`, as `output-contracts.md` states. The shipped
  Tier 1 contracts keep `normal`, and Tier 2 keeps `strict`.
- imbue bounded reads: Glob and paths-only Grep are free, and a Read under
  50 lines counts half. The scope ramp ignores blank lines.
- abstract stability gap is `1 - (success rate of the worst five-run
  window)`. This changes what `skill_execution_logger` records and which
  skills the homeostatic monitor queues.
- abstract `PerformanceTracker.compare_versions` returns `None` fields
  when a side has no data, and `get_improvement_trend` compares the last
  two windows.
- leyline `MECW_THRESHOLDS` has no `CRITICAL` key, and exactly 50% is
  MODERATE. `sibling_plugin_dir` ranks a prerelease (`2.0.0-rc1`) above an
  older release.
- egregore `continuation_baton.is_stranded` takes `now` as a keyword
  argument. `learning.extract_patterns` skips unfinished items.
- tome `fetch(deadline=)` and a 90s budget on `search_academic`,
  `search_reddit` and `find_full_text`. Sources not started in time are
  reported as skipped. `Response.headers` is read-only.
- spec-kit cache files are named `<key>__<hash>.json`. Files under the old
  separator are never read, and `invalidate()` removes them.
- **BREAKING** gauntlet `parse_git_diff_ranges` raises `GitDiffError`
  instead of returning `{}`, and `get_changed_files(strict=True)` raises on
  a nonzero `git diff` exit.
- **BREAKING** scribe `TapeConfig` rejects a non-positive or NaN `speed`,
  a NaN `max_duration` and an unsupported output format when built.
- **BREAKING** conjure `quota_tracker.py --validate-config` exits 1 on a
  non-positive limit.
- **BREAKING** phantom `StuckPolicy` rejects `max_stuck` below 1.
- Every `uv.lock` refreshed to current releases. anthropic 1.15 adds
  `opentelemetry-api` as a runtime dependency of gauntlet, pensive and
  phantom. mypy stays below 2 and bandit at 1.8.6, for the 3.9 floor.
- attune task IDs follow spec-kit: `T001`, numbered across phases.
- imbue's package-guard `if` filter starts the hook for `npm i`/`npm add`
  forms, not for every command containing `npm`.
- sanctum `pr_prep` signatures admit the bare path strings they already
  accepted.

Deprecated:

- phantom `estimate_screenshot_tokens`, `StuckPolicy.recovery_action` and
  `ScreenshotTracker.hash_history` warn and go in the next minor release.
  No phantom code reads them.

Removed:

- **BREAKING** pensive `SarifFormatter.to_json`.
- **BREAKING** abstract `skills_eval` constants `MIN_CODE_BLOCKS_EXCELLENT`,
  `MIN_HEADINGS`, `MIN_NUMBERED_LISTS_GOOD` and `MIN_NUMBERED_STEPS`.
- memory-palace private `_jaccard_similarity`, which had no caller.
- `marketplace.json` drops `license`, `repository`, `homepage` and
  `keywords`.

### Added (harness sweep)

- **STE limits for the shipped workflow scripts.** The agent prompts,
  `meta` strings and log lines in all 23 `plugins/*/workflows/*.js`
  carried 59 semicolon splices and 19 sentences over the STE length
  limits. They are rewritten, and `tests/test_workflow_prompts_ste.py`
  keeps them inside the limits. No "write in ASD-STE100" directive was
  added to the prompts. The public evidence for one measures rule
  obedience in output, not accuracy, and the new
  `simplified-technical-english` module `evidence.md` records where the
  circulating 72.9% figure comes from.
- **Mods** (conserve, egregore; Claude Code 2.1.287+). conserve's
  `context-band` draws context fill and prompt-cache reuse above the
  prompt. egregore's `loop-band` draws the active work item and answers
  `/egregore-loop` without a model turn. Both observe and draw only,
  which keeps the Python guards running. `make test-mods` validates and
  kit-tests every plugin that ships a module.
- **`make validate-plugins`** runs `claude plugin validate` over the
  marketplace and every plugin.
- **egregore StopFailure hook** records a rate limit in `budget.json`
  when a turn ends on one, instead of relying on the turn that cannot
  act.
- **Marketplace `renames`** migrate installs of `conservation` and
  `pensieve` to `conserve` and `pensive`. Plugin manifests link their
  source and docs.

### Fixed (harness sweep)

- **Plugin agents now use fields the harness reads.** Seven agents wrote
  `allowed-tools` or `tools_allowed` and ran with every tool; eleven
  declared `hooks:` that plugin agents ignore; three set
  `permissionMode`, also ignored. `abstract`'s frontmatter validator
  reports each case and a sweep test covers every agent.
- **Skills no longer downgrade the session model.** Since 2.1.259 a
  skill's `model:` applies for the rest of the turn, and ten attune
  skills pinned `sonnet` or `opus` as a hint.
- **Exit criteria no longer require TodoWrite**, which current models do
  not have by default (2.1.233). Skills name progress items, recorded
  with the task tools when present.
- **conserve's output summarizer** echoed large Read results back whole;
  the digest is now bounded by characters and its retrieve command runs.
- **Every hook command quotes `${CLAUDE_PLUGIN_ROOT}`**, which broke on
  install paths with spaces.
- **egregore's Stop hook** lets the session stop while a background
  orchestrator runs (subagents run in the background by default since
  2.1.232).
- **phantom prices** Opus 5.5, Sonnet 5.5 and Fable 5.1 from the model
  card instead of the $10/$50 fallback.
- **Stale claims corrected**: the `medium` workflow guideline is 10
  agents (2.1.271), workflow subagents take the session's permission
  mode, an agent's `model:` beats `CLAUDE_CODE_SUBAGENT_MODEL`, and the
  hook-authoring skill names the payload keys hooks receive.

### Changed (harness sweep)

- Isolated agents branch from the current branch: project settings set
  `worktree.baseRef: head`, where the default was master.
- tome's channel agents and egregore's sentinel set `omitClaudeMd`, and
  the haiku search agents get `maxTurns`.
- leyline's auto-star hook runs async. Four side-effect commands require
  a person to start them (`disable-model-invocation`).

### Removed (harness sweep)

- **Configuration that loaded and did nothing.** Seven skills and
  commands declared frontmatter hooks in a shape Claude Code never reads.
  `bloat-scan` had frontmatter that was not valid YAML. Two
  `.claude/*.json` policy files had no reader while docs called them
  enforced. Two plugin-level pre-commit configs replaced the repository
  hook when `make install-hooks` ran in those plugins.
- **Unused dependencies** across the root and 13 plugins (pytest-mock,
  pytest-bdd, pytype, sphinx and mkdocs groups, scipy, and others), with
  numpy declared where it was imported, and mypy overrides the locked
  mypy reports as unused.
- **Dead code and docs**: three make targets that could not run, a
  duplicated reinstall script, references to ten agents and six commands
  that never existed, and copies of text that now lives once. Seven
  oversized skills moved detail into modules (knowledge-intake 692 to 411
  lines, plugin-reference 694 to 391).

### Fixed (unbloat)

- tome's TRIZ steps from ADR-0026 are runnable through
  `python -m tome.channels.triz analyze`. The skill and agent named
  functions nothing could call.
- imbue and conserve SessionStart hooks match review agents by their
  scoped name, and phantom prices Sonnet 5 at its standard $2/$10.

### Fixed (math review)

A whole-codebase math review made two passes over 284 files. Each
finding was reproduced by a failing test before it was fixed. One commit
per finding or same-file group names the finding id.

- Security: conserve's PermissionRequest hook auto-approved commands
  that write or execute, such as `find -delete`, `git branch -D`,
  `--output` and `--pre` options, and `>` redirection. Those now fall
  through to the normal prompt.
- Scores that broke their own scale or ordering:
  - abstract's token score jumped back up past the acceptable limit.
  - pensive's Makefile modernization score topped out at 0.9.
  - leyline's StepCost left its stated range.
  - conjure's Delphi convergence and Borda ballots awarded the wrong
    points.
  - imbue's scope-guard bands overlapped.
- Reports that printed counts they never computed:
  - `abstract tokens` and `abstract audit` read keys their producers
    never emit.
  - The context map's "...N more" tails never printed.
  - pensive's markdown summary counted findings its body never listed.
- Time handling: naive and aware timestamps are compared as UTC in
  abstract, sanctum, tome, egregore and memory-palace. Cooldowns and
  cache expiry use the clock they were written with.
- Decay and ranking in memory-palace:
  - Hash embeddings are centered and bucketed by token.
  - The four-half-life cliff is removed.
  - Untouched entries score neutral.
  - Betweenness ranks on a strong-is-cheap edge cost.
- Session reading: conserve reads transcript content under `message`.
  The scribe turn numbers start at the first real prompt.
- Pattern bounds:
  - Rust offsets of 11-19 and 100-199 are flagged.
  - Only `=` Cargo requirements count as exact pins.
  - Multi-line async signatures are scanned.
  - Keyword matching starts at word boundaries in tome, conjure and
    severity_mapper.

Tests that pinned a defect were updated, and each commit body names
them. Hash embeddings saved before the memory-palace change need
regenerating.

### Fixed (shell review)

A review of all 39 shell scripts found 54 defects. Each was reproduced,
mostly under stock macOS bash 3.2, and fixed behind a failing test.

- Hooks:
  - escape_for_json's jq-less fallback emitted invalid JSON, in all four
    copies.
  - Four hooks dropped stdin that had no trailing newline.
  - The scope guard measured from the base branch tip instead of the
    merge-base, and SessionStart never warned in master-based repos.
  - leyline read the platform from anywhere in the remote URL, and its
    star prompt needed jq.
  - memory-palace's Setup hook died on a partial garden and skipped
    linked worktrees.
- Gates:
  - The run-plugin-* runners passed on an unknown plugin name.
  - Their `--changed` mode died silently when nothing staged was under
    plugins/.
  - `--fix` skipped Makefile-linted plugins.
  - The shellcheck gate now covers extensionless scripts.
  - A new test requires shfmt formatting, and CI pins shfmt 3.13.1.
- Release scripts:
  - clawhub-batch-publish exited 0 when every publish failed, and it
    reused an earlier release's progress.
  - clawhub-submit broke on paths containing an apostrophe and on macOS
    grep.
  - awesome-submit's dry run created forks, and its reruns could not
    push.
- leyline's interactive_auth printed prompts into the caller's capture.
  It also kept a typed token in a global and evaluated cache text as
  arithmetic, which could run a command.
- egregore's watchdog logged a corrupt manifest as "No active work
  items", and its launchd and systemd installers broke on unusual paths.

`CONSERVATION_MODE` now warns on values other than quick, normal and
deep. They used to be accepted and then ignored. interactive_auth.sh no
longer exports functions; source the file instead.

### Changed (shell restyle)

The 18 executable scripts the main() ratchet listed now follow the house
shell rules: logic in functions ending `main "$@"`, `-h` and `-x`, braced
variables, and no `echo`. The ratchet list is empty. Human-facing lines
carry `[INFO]`/`[WARN]`/`[ERROR]` prefixes, and errors go to stderr. Hook
stdout and machine-parsed output are unchanged byte for byte.

### Fixed (Makefile review)

A review of all 27 Makefiles found 58 defects, and each was reproduced.
Most were targets that reported success when their work had failed.

- Make 3.81, the stock macOS make, ignores `.SHELLFLAGS`, so every recipe
  ran without `-euo pipefail` there. The includes now put the flags in
  `SHELL` for 3.81. `.ONESHELL` is gone, so every make runs recipes one
  line per shell. 370 targets ran before and after this change, with no
  regression.
- 25 test targets fell back to a second, passing pytest run when the
  selected tests failed. The fallbacks are gone. A selection that can
  match nothing uses common.mk's `pytest_selection`.
- `make security` now runs and passes in all 22 python.mk plugins:
  - 11 plugins gained bandit as a dev dependency.
  - Plugins without their own `[tool.bandit]` use the repository's
    skips.
  - cartograph gained pytest-cov.
- `clean` no longer runs `uv cache clean`, which emptied the global uv
  cache. The root help is generated from `##` comments.

### Fixed (tome research coverage)

A 2026-10-05 research run lost its academic channel to HTTP 429, could
not reach Reddit, and never searched an option it ruled out.

- `python -m tome.channels.fetch` runs academic, Reddit and full-text
  searches through Bash, because WebFetch cannot retry a 429.
  - It retries 429, 503 and network errors after `Retry-After`.
  - Academic search adds OpenAlex and sends `SEMANTIC_SCHOLAR_API_KEY`
    when set.
  - Reddit is read through `search.rss`.
  - Full text is looked up through OpenAlex, arXiv, Semantic Scholar and
    Unpaywall.
- The research workflow takes `entities`. It searches each one no
  channel covered and reports the rest in `coverage.unsearched`.

### Changed (model refresh)

- Conjure defaults MiniMax delegation and fast-response selection to
  `MiniMax-M3.1-Flash`, with M3 retained for large context. The War Room
  skeptical analyst uses Flash. Explicit saved and per-call models remain
  supported, including legacy IDs.
- Conjure's GLM fast-response selection is `glm-5.3-flash`, replacing
  `glm-4.7`. The GLM skill states 5.3 and 5.3-Flash prices.
- Conjure's Muse service and the War Room Systems Engineer pass
  `--model muse-spark-1.3`. Muse Code otherwise runs its 1.2 default,
  while Meta recommends 1.3 for new work.
- War Room's native experts and Haiku fallback name `claude-opus-5-5`,
  `claude-sonnet-5-5` and `claude-haiku-5-5`, and gauntlet's challenge
  variations use Haiku 5.5. The upstream ledger records Haiku 5.5.
  Phantom stays on `claude-sonnet-5`: the 5.5 models accept only the
  `computer_toolset_20260801` computer-use shape, which phantom does not
  build yet.

### Fixed (model refresh and review)

- Conjure's Gemini service and War Room experts named `gemini-3-pro`,
  which the Gemini API does not list. Default and fast-response
  delegation now use the stable `gemini-3.8-flash`, and large-context
  work uses `gemini-3.1-pro-preview`. Gemini prices in the skill docs
  were 4 to 12 times below the published rates and are corrected.
- Conjure's Qwen service and War Room experts asked for `qwen-max` and
  `qwen-turbo` through Qwen OAuth, which runs only `coder-model` and
  swaps any other model for it with a warning. Usage logs and sealed War
  Room records named a model that never answered. Both now name
  `coder-model`, and the Qwen skill's flag table drops `--format` and
  `--temperature`, which qwen 0.4.0 rejects.
- `abstract`'s plugin validator passed a `hooks/hooks.json` whose
  `"hooks"` value was a list or a string, or whose whole document was a
  list, and printed "Plugin validation passed". Claude Code registers
  none of that plugin's hooks. It is now a critical issue.
- Conjure's `provider-sweep` workflow logged "no provider is callable on
  this machine" when its probes returned nothing at all. It now names
  the unanswered providers as unprobed and makes the "not callable"
  claim only about providers a probe examined.

### Removed (prototypes)

- `prototypes/forced-eval/`, the unwired skill-activation hook. Its live
  measurement found no activation lift over baseline, and the
  using-superpowers session-start text already asks for the same skill
  check.

## [1.9.21] - 2026-09-28

### Added

- **`/pr-review --concise` and `--hold-insights`** (sanctum, leyline).
  Two review styles that were being dictated by hand each time. With
  `--concise`, each finding on a diff line is posted as a suggestion
  block the author applies with one click, with a sentence beside it
  only for clarification; one short summary review closes it, and the
  test plan, the description update, and the educational paragraphs
  stay off the MR. With `--hold-insights`, direction, architecture and
  open-question findings are shown in chat first and posted only when
  selected, which widens the Phase 4.6 escalation that INVARIANT
  findings already used. `--no-insights` is unchanged and Discussions
  posting stays on by default. The new
  `modules/suggestion-comments.md` gives the suggestion fence for both
  platforms and the GitLab positioned-discussion call the repository
  had never documented; `leyline:git-platform` maps the inline-comment
  row so `/fix-pr` and `/resolve-threads` inherit it.
- **TRIZ records carry their residual** (tome, ADR-0026). Every
  contradiction record says whether a catalogue row matched it
  (`matched`), `near_resolutions` names the rows within two edits of a
  topic no row described, `physical_contradiction` routes two demands
  on one quantity to separation before any principle search,
  `separation_strategies` ranks the axes by the system description and
  says why, and the swap probe reports whether inverting the
  contradiction changes its principle set. `FIELD_ADJACENCY` covers
  every classifier domain. Read from Madrigal's "The Shadows Lurking
  in the Equations" and the two Hacker News threads on it; each
  mechanism cites the TRIZ step or the 1990s numerical method it
  already existed as.
- **Night run entry point and coordination workspace CLI** (egregore,
  conserve). `night_run.py` walks one admitted work item and writes
  `proof.md` beside it. It exits with the handoff gate's own code (1
  to 4) when the gate refuses the item and nothing ran, 0 when the
  proof records where the walk stopped, and 5 when the walk broke
  after side effects such as a worktree or a commit. Run it by hand or
  from a scheduler you configure. The watchdog relaunches a
  `claude -p` session and does not call it. `coordination_workspace.py` drives
  `.coordination/` from the shell (`init`, `add-task`, `set-status`,
  `pending`, `archive`, `fail`, `parse`). `add-task` refuses an id
  that already exists, and `.coordination/` and
  `.coordination-archive/` are gitignored so agent findings stay out
  of commits.

- **Fan-outs report what they dropped; scanners prove they can see
  (all plugins).** Seventeen of twenty-three workflows filtered null
  agent results away, and a crashed reviewer and one that found
  nothing were the same thing to them. herald's judge panel counted its
  majority over survivors. Two dropped judges let the third decide
  alone. Every fan-out now returns the items it dropped
  (`missing`, `unread`, `unscored`, `unchecked`) and logs them, the
  panel divides by its roster and returns `inconclusive` with a judge
  missing, and a repo test fails any script that filters nulls
  without naming them. A second test resolves every `agentType`
  literal in a workflow to an agent file; nothing had. Five
  list-shaped synthesis stages that returned prose now carry schemas.

  Six scanners could report "clean" without proving they could find
  anything. Each now has a committed positive control with a known
  answer (planted slop, a pickle load and an untimed subprocess, a
  duplicated block, a skill tree with one broken reference), and CI
  runs the slop control before the docs scan. Where the defect was an
  exit code, a scan of nothing now fails: pensive `harden` exits 3
  with zero files read and reports `files_scanned`,
  `detect_duplicates` exits 2, gauntlet `graph_build.py` exits 2 on a
  full build with no nodes, and the memory-palace CLI says "No
  palaces indexed" instead of "No matches found".

  attune's paradigm recommender read modifier keys its data file does
  not use. No project-type, scalability or security modifier had
  ever changed a recommendation, and it reported `confidence="high"`
  regardless of margin. `rank()` scores every candidate with the
  data's own keys and names the rule behind each point; `recommend()`
  attaches the runners-up and reads confidence from the margin.

  Six prose-only loops stopped on the model's own judgment. pensive
  code-refinement told the agent to resume past a harness stop; it
  now reads its gate from `.review/findings.json` under `max_waves`
  and stops when told. sanctum fix-workflow bounds Do/Check/Act at two
  retries and takes its outcome from validator exit codes. attune
  dorodango converges on linter and formatter exit codes and
  un-converges on regression. conserve clear-context caps re-scoring
  at two and handoffs at depth 3. The mission iteration governor caps
  restarts at two. Survey and decisions: ADR-0025.

  attune's `arch-init` research phase, the code behind the "selects via
  research" claim, printed its queries and returned nothing.
  `--research-file` now takes the session's `preferred` and `avoid`
  lists and the ranker scores them beside the other modifiers, naming
  "research" in the rationale. memory-palace's unreferenced
  `fixtures/semantic_queries.json` was deleted.

- **Semicolon splices, ", not Y" tails, and negated alternatives are
  scored (scribe).** A semicolon joining two clauses was surfaced at
  low confidence and never counted, because the old regex matched
  every prose semicolon including the list case the house rule keeps.
  The pattern now names the splice (no comma on either side, lowercase
  continuation) and scores it, and the comma-bearing list is not
  reported at all. The bare ", not Y." pattern ended one word after
  "not", so "reads records, not the model's judgment." passed; the
  tail may now run a few words, with reason clauses ("not because it
  failed") excluded. New `negated_alternative` scores a negation
  followed in the same clause by "instead of" or "rather than"
  ("never guesses instead of measuring"); the bare connectives stay
  opt-in, since this repository uses them correctly hundreds of times.

- **Channel cards and a record-based stop decision (tome).** Tome
  kept what it knew about each channel in four places: the channel
  set in `models`, an if-ladder in the planner, the research skill's
  dispatch table, and ADR prose. No limitation ever reached an
  agent's prompt. The pieces of a stop decision existed and nothing
  combined them. A session ran one pass, and `replan` had no
  caller. OctoTools (arXiv 2502.11271) solves the same shape with
  tool cards and a context verifier, and this adapts both.

  `tome.channels.cards` holds one frozen dataclass per channel. The
  planner gates on each card's `min_depth`, and `render_card`
  produces the block each dispatch prompt embeds: limitations, best
  practices, and a pointer to the envelope the agent's own file
  documents. The fields are typed because OctoTools' free dict
  drifted across its tools (`limitation`, `limitations`,
  `best_practice`, `best_practices`). Tests pin the cards to
  `RETRIEVAL_CHANNELS`, `CANARY_TARGETS`, the agent files, the query
  builders they name, the skill's table and `workflows/research.js`.

  `tome.synthesis.verifier.verify_context` maps OctoTools' five
  verifier questions onto the query log, the positive controls and
  the frontier verdict instead of asking a model. VRR-Stop
  (arXiv 2607.17641) measured verifier acceptance rising while true
  validity fell, which is the case against letting a research agent
  grade its own sufficiency. It names channels to `rerun`,
  `reformulate` or `add`, and a budget stop (two passes by default)
  still lists them so the report can name the gap.

  The ideation catalog gains devil's advocacy and multiple working
  hypotheses, the two surveyed methods with a controlled study
  behind them and a category the catalog lacked. The survey that
  graded them, and the frameworks it turned away, are in ADR-0024.

  A second pass, run through tome with the cards embedded, measured
  them: one agent in three ignored a card that only pointed at its
  envelope file. The card now states the output contract inline.
  The pass also filled the two vocabulary gaps the first pass found.
  A `methodology` domain classifies inventive-method topics at
  deep depth, `ai-agents` recognizes planner, verifier and toolset
  vocabulary, and the triz contradiction catalogue covers coverage
  against cost, metadata drift, stopping, and generation against
  evidence. `formulate_contradictions` returns ranked candidates
  instead of the first keyword hit, because TRIZ-GPT
  (arXiv 2408.05897) measured that mapping at about three candidates
  per correct pair.
  A topic hitting two pairs can now change its top pair:
  `formulate_contradiction` returns the candidate with the most
  keyword support rather than the first catalog entry that matched.

- **Open-web search channel (tome).** The research channels covered
  GitHub, community forums, academia, and TRIZ, but vendor
  documentation, comparisons, standards, and news had no channel:
  a session either missed those pages or an agent improvised
  freehand queries. `tome:web-search` is that channel. It runs through the You.com MCP server (`you-search`) when
  configured. Its fallback to the built-in WebSearch tool when it is
  not lets the channel work with zero setup and no new dependency.
  Query expansion, result parsers, and ranking live in
  `tome.channels.web`, following the same no-HTTP-call pattern as
  the other channels. It joins the research fan-out in this release:
  a `web` channel card dispatches `tome:web-searcher` from medium
  depth, the agent runs a positive control (RFC 2119, verified
  2026-09-18) before its topic queries, and `web` is in
  `RETRIEVAL_CHANNELS`, where its silence counts in the coverage
  verdict the way the other three channels' does. The You.com parser
  reports how many returned items it dropped. A drifted response shape
  cannot read as an empty web.

- **Vendored leyline copies** (sanctum, gauntlet, memory-palace).
  `scripts/sync_vendored.py` generates the stdlib-only leyline modules
  the plugins fall back on when leyline is absent, and
  `tests/test_vendored_leyline_copies.py` fails when a copy is stale.
  Three of the five hand-kept copies were pinned by nothing.
- **Count ceiling for `plugins/` slop.** `slop_score.py --max-over N`
  fails when more than N files exceed the threshold, and CI holds
  `plugins/` at 21. Because the changed-file ratchet never re-scores a
  file no one edits, a scorer change could push untouched files over.
- **Shell `main()` ratchet.** An executable script without `main()`
  fails unless it is on an allowlist that can only shrink.

- **", so" consequence tails are surfaced and measured** (scribe,
  sanctum, hookify). Commit bodies here carried none per 1000 words
  in January 2026 and 8.9 by September, against 0.18 in the book.
  `tier5.so_connective` marks each tail at medium confidence and is
  never scored. `scribe.connectives.check_so_density` reports a page
  above 2.0 per 1000 words through `slop_score.py --audit`. The
  slop-detector `structural-patterns` module carries the rewrite
  order: delete a consequence the reader can infer, give it its own
  sentence, lead with the cause, or name the mechanism. The sanctum
  output-hygiene module, the commit-message skill, doc-generator,
  the slop agents and the hookify slop rules point to it.

### Changed

- **Dependency floors raised to what the lock files already resolve.**
  159 floors across the 24 `pyproject.toml` files now name the newest
  release that still installs on each file's own `requires-python`.
  A 3.9 plugin floors at coverage 7.10.7 and bandit 1.8.6 while
  the 3.12 root takes 7.16.1 and 1.9.4. Every cap and marker is kept,
  pytest stays below 9 and mypy below 2 (both need Python 3.10), and
  ruff 0.16.8 is declared in the three plugins that configured it
  without depending on it (archetypes, cartograph, scry).

- **Python 3.9 gate uses FA102** (CI). The UP007 step exited 0 on
  `int | None` at py39 and could not fail. FA102 is also in the
  root ruff `select`, which catches the same thing at edit time.
- **Plugin lists derive from the tree** (CI, pre-commit). One
  `validate-plugins` hook replaces 19 per-plugin hooks that missed
  cartograph, gauntlet, herald and oracle. The 3.9 matrix now equals
  the set of plugins shipping Python hooks, which adds gauntlet,
  herald, hookify, oracle, pensive and tome.
- **PR CI runs the suites a change can affect.** `plugin-tests.yml`
  selects changed plugins plus their dependents from
  `docs/plugin-dependencies.json`; push to master runs all. The
  pre-commit typecheck runs changed plugins, and all of them when
  shared config is staged.
- **`ServiceConfig` rejects contradictory flags at construction**
  (conjure). Seven fixes were configs that built fine and failed at
  argv time. `prompt_long_flag` defaults to `--prompt`.
- **night_run stops on a failed git command** (egregore). A raising
  `_git_query` replaces six call sites that ignored the exit code, and
  the handoff is parsed once into a frozen `Handoff` whose required
  keys the gate reads from its fields. A wrongly typed key is now
  MALFORMED.
- **scribe shares one fence and URL mask.** `scribe.markdown_spans`
  holds `FENCED_CODE` and `URL` for spelling, negation, ste and
  `slop_score.py`. `sanctum/commands/commit-msg.md` scores 14.43 where
  it scored 13.41, from the stricter fence.
- **memory-palace capture hooks share `render_frontmatter`.** A
  session id or title holding `: ` or `#` no longer makes the entry
  unparseable: every string field is written quoted.
- **skills-eval rewards intent, constraints and exit criteria**
  (abstract). The rubric had scored rationalization tables,
  commitment declarations and "YOU MUST" wording as positives, which
  `bounded-autonomy.md` retires. `rules_validator.py` takes a single
  file and matches `Excuse` and `Rationalization` headers too.
- Rationalization tables in rigorous-reasoning, escalation-governance
  and four modules are rewritten as constraints with reasons.
- Rules and docs no longer carry counts that drift: exit-criteria and
  dispatch rules are count-free, and
  `plugins/abstract/tests/test_doc_counts_match_plugin_json.py` pins
  the counts in `book/src/introduction.md` and `docs/api-overview.md`.
- conjure tests live beside the module they test, and
  `delegation_executor.__all__` exports no private names.

- **Semicolon-splice guidance no longer offers "so" as the fix.** The
  house rule, the slop-detector module and two hookify rules
  recommended "and" / "but" / "so", which traded one tell for
  another. `tests/test_so_connective_guidance.py` fails if any
  guidance file offers it again.

### Removed

- `conserve:smart-sourcing`, now the `source-selection` module of
  `conserve:token-conservation`.
- `conserve:compression-strategy`, now modules of
  `conserve:context-optimization`.
- `scribe:doc-importer`, now the `project-import` module of
  `leyline:document-conversion`.
- `sanctum:file-analysis`, now the `structure-mapping` module of
  `sanctum:test-updates`.
- `plugins/abstract/shared-modules/iron-law-enforcement.md`, a drifted
  fork of the imbue proof-of-work module; its extra section moved there.

### Fixed

- **`/pr-review` insights post from a `--local` report, under plain
  `python3`** (abstract). `post_review_insights.py` read only the
  `## Blocking findings` and NB-table layout. A report written from
  the pr-review template posted nothing. It now also reads the
  template's `### Blocking`, `### In-Scope` and `### Suggestions`
  items. The script also died with `ModuleNotFoundError: yaml` because
  its imports reached `abstract.utils`. The helpers it needs moved to
  the stdlib-only `abstract.paths` and `abstract.markdown_fields`,
  which `utils` re-exports.
- **Parallel Skill hooks no longer erase skill history** (abstract,
  ADR-0027). `skill_execution_logger` truncated `.history.json` and
  then rewrote it while `homeostatic_monitor` read it on the same
  event. A torn read by a writer was saved back as an empty history.
  The file is now renamed into place, and each read-modify-write holds
  an `flock`. Under synthetic stress, 49 of 49 seeded skills and 800 of
  800 updates survive, against 0 and 6 before. The ADR also records why
  the concurrent splay tree of arXiv 2606.28889 does not fit 49 skills
  at this skew, and what a future recency consumer should use instead.
- **Four pre-commit hooks ran under PATH `python3` and could not import
  PyYAML.** `validate-skill-descriptions` and
  `check-context-optimization` invoked `python3` directly, which on a
  machine whose PATH resolves to a Homebrew or system interpreter has
  no project dependencies. Both raised `ModuleNotFoundError` on any
  commit that touched a `SKILL.md`, and `uv run pre-commit` masked it
  because it runs inside the venv. A sweep of every bare-`python3`
  entry found two more that would fail the same way on their own
  trigger files, `validate-abstract-skills` and
  `validate-knowledge-corpus`. All four now run through
  `uv run --with pyyaml python`, the form `slop-ratchet` already used,
  and `tests/test_precommit_entries_import_without_project_deps.py`
  imports every remaining bare-`python3` entry with PyYAML blocked.
- **Four hooks could not import under the interpreter that runs
  them.** Hooks execute under whatever `python3` the operator's PATH
  resolves, which carries the standard library and nothing else. A
  module-scope dependency raises there before the payload is read.
  `hookify/rule_guard.py` imported PyYAML at module scope and raised
  a traceback on every Bash call, prompt and stop. When PyYAML is
  absent its loader now reads rule frontmatter with a stdlib parser
  (plain and quoted scalars plus the `conditions:` list). Block
  rules still block, and a rule that parser cannot read is named in
  the hook's `systemMessage`. That registration is new on this branch
  and never shipped. The `abstract` path helpers moved to a
  stdlib-only `abstract/paths.py`, which `utils` re-exports so callers
  are unchanged, and both `abstract` and `memory_palace.corpus` now
  resolve their package-root exports on first access.
  `tests/test_hooks_import_without_project_deps.py` imports all 53
  registered hooks with PyYAML blocked and fails if the class returns.
- **Every session start printed a traceback instead of running the
  memory-palace capture surfacer.** The `index_surfacer` SessionStart
  hook needs one name, `persistent_root` from `memory_palace.paths`,
  but importing any submodule executes the package `__init__` first,
  and that file eagerly imported `EmbeddingIndex`, which pulls in the
  corpus package and PyYAML. Hooks run under whatever `python3` the
  operator's PATH resolves, an interpreter with no project
  dependencies installed. There the import raised `ModuleNotFoundError`
  before the hook read its payload. The package root now resolves
  every export on first attribute access, extending the pattern it
  already applied to the networkx-backed `PalaceGraphAnalyzer`.
- **`run-plugin-tests.sh` no longer fails its EXIT trap when nothing
  is staged.** Because bash 3.2 treats an empty array as unset under
  `set -u`, the temp-file cleanup aborted with `_TEMP_FILES[@]: unbound
  variable` and the pre-commit hook showed red on every empty-index
  run. The expansion is now guarded like `cov_flag` already was.

- **`parse_envelope` no longer drops a top-level `queries` list
  (tome).** Found running this change's own research through the
  pipeline: a dispatch prompt asked for `{"findings", "queries"}`,
  the agent followed the prompt over its own file, and 27 query
  records, a canary among them, collapsed into one synthesized log.
  A lost canary turns a controlled channel into an uncontrolled one.
  `metadata.queries` still wins when both are present.
- **`build_unpaywall_url` no longer sends a placeholder address
  (tome).** Unpaywall answers 422 to `research@example.com`, which was
  the default. Every lookup failed, and the agent could not say
  why. The address now comes from `email=` or `TOME_CONTACT_EMAIL`,
  and the builder raises without one.
- **The discourse card names Reddit as unreachable (tome).** Because
  WebFetch refuses `old.reddit.com` in Claude Code, the subreddit source
  returned nothing on every run and read as an empty result. The
  card tells the agent to record it as a `source_error`.

- `to_american` rewrote spellings inside `~~~` fences.
- The hook import guard never ran on PRs touching only
  `plugins/*/hooks/**` or `plugins/*/src/**`: `ecosystem-tests.yml`
  skipped them.
- The `json_utils.sh` drift hook watched the wrong file for all three
  copies, and no workflow ran the drift script.
- `run-plugin-typecheck.sh` exited 1 when no staged file sat under
  `plugins/`.
- **Hooks emitted permission decisions Claude Code ignores** (imbue,
  gauntlet, memory-palace). The hooks docs accept allow, deny, ask and
  defer and pass any other value through the normal permission flow.
  Five imbue vow and guard hooks sent "block" and never blocked, even
  in enforcing mode. They now send "deny", and shadow mode sends
  context only.
  The headless TDD gate sent `decision` instead of `permissionDecision`
  and never deferred under `-p`. gauntlet's pre-commit gate and
  memory-palace's research interceptor sent "allow", approving a
  commit or a web call over the user's own permission settings; both
  now step aside with no decision.
- **egregore's handoff gate read commands as substrings** (egregore).
  `git push origin main --force`, `git -C . reset --hard`, `rm -fr`,
  `git commit -an` and `git push origin +main` all passed, and
  night_run runs handoff commands unattended. Commands are now read as
  argv, and the gate also refuses `git clean -f`, worktree-discarding
  checkout and restore, push `--mirror`/`--delete`/`:ref`,
  `stash drop/clear`, branch `-D`/`-M`/`-C`, `checkout -B`, and
  `-c`/`--config-env` setting `alias.*` or `core.hooksPath`.
- **A corrupt memory-palace dedup index was overwritten** by the next
  capture. It is now moved to `<name>.corrupt-<UTC>` first.
- egregore's handoff documents were checked for keys, not types:
  `acceptance: []` passed as READY and a string where a list belongs
  crashed night_run. Both are MALFORMED now. `expect: fail` requires
  `evidence.match`, because a mistyped test path also exits nonzero.
- egregore `cron_for` wrote UTC fields into a cron string that
  CronCreate reads in local time.
- tome reported COVERED for a session in which no retrieval channel
  ran; it reports INCONCLUSIVE.
- egregore's scout dropped `gh` failures silently; they go to stderr
  and a failed post raises.
- Without jq, leyline's `interactive_auth.sh` read no cached value and
  re-authenticated on every call. jq is now a checked dependency.
- sanctum's post-implementation policy never matched plugin-scoped
  agent names (`pensive:code-reviewer`).

## [1.9.20] - 2026-09-13

### Added

- **Temporal-residue detection and an edit-narration guard
  (scribe, imbue).** The catalog carried six negation categories and
  every one negates a capability or a contrast. None reached the shape
  practitioners keep reporting: a docstring or field comment saying
  what the thing used to be, written where the reader came to learn
  what it is. Anthropic issue #65961 names the mechanism, describing
  comments that make "references to the chat with Claude itself,
  leaking its chain of thoughts".

  `tier5.temporal_residue` ships opt-in and low confidence, and the
  reason is measured rather than assumed. Residue is temporal
  narration in interface documentation. The same words in rationale
  documentation are correct, and two rule files require them:
  `bounded-autonomy.md` asks a constraint to cite its incident, and
  `prefer-invariants-over-fallbacks.md` asks a guard to name the
  failure it defends. No regex separates the two. Of 458 hits measured
  over tracked files with bare word forms, 28.8% sit in a CHANGELOG,
  an ADR, or a test docstring, where narrating history is the job. The
  nine shipped patterns cut that to 34.

  `scripts/slop_score.py` globbed `*.md`, so every Tier 5 category
  written here had only ever been checked against markdown while half
  the reported behavior lives in a comment. It now projects a module
  onto its comments and docstrings by blanking every other line, which
  keeps the line count so a finding still names the line to open.
  Doctest lines are dropped, since `>>>` is example code. A directory
  root stays markdown unless `--python` asks otherwise: the gate CI
  runs is markdown, and switching a whole tree of docstrings on at
  once would fail it on text nobody was asked to review.

  The proto-field complaint that prompted this needed no new pattern.
  `negative_parallelism` has matched "this is a string field, not an
  int" at high confidence and default-on since it was written. It had
  never been pointed at a comment.

  `plugins/imbue/hooks/vow_no_edit_narration.py` is the deterministic
  half, because the practitioner reports say a CLAUDE.md rule does not
  reliably suppress the behavior and memory reinforcement does not
  either. Two patterns, both measuring zero over `git ls-files` outside
  the files that define them, pinned by a test. It reads inserted text
  alone, so a session is never charged for prose it inherited. Warns by
  default; `VOW_SHADOW_MODE=0` blocks.

  One register is deliberately unguarded. Naming what was skipped is
  required of a completion report, by the harness and by
  `Skill(imbue:proof-of-work)`. A file has no session to report on, and
  a PreToolUse hook on `Write` sees only file writes, so the split
  holds structurally.

  A Python score is floored at 150 words. Below that the score measures
  its denominator: weighted hits per 100 words, a tier 1 hit worth 3,
  and a module carrying 14 words of docstring and one finding scored
  21.43 where a 1029-word ADR with twelve scored 1.55. 150 is the
  lowest floor at which every survivor of a six-plugin sweep carries at
  least three findings. It gates only, so `--audit` still reports
  everything, and it is Python only, so it moves no markdown score.

  `_INLINE_CODE` matched single-backtick spans alone, which meant an
  opening RST pair was consumed as an empty span and the code between
  reached the scorer as prose. That is how the formula in
  ``(n_i - n_j) / (n_i + n_j + n_k)`` scored a plus as a conjunction.

  Triage also allowlisted three domain nouns: `ecosystem` for the
  plugin set and conserve's package scanner, `harness` for the Claude
  Code runtime, `disruptive` for the CD index pole. The allowlist is
  global, as `paradigm` and `forge` already are, so markdown scores
  fall with them: the `docs book/src` gate reads avg 0.38 and max 2.19
  where it read 0.56 and 2.82. It still passes, and a gate number
  moving on a commit that touched no markdown is the allowlist doing
  what it is for.

  `scribe:doc-sweep` and `sanctum:doc-updates` now say a `.py` file is
  a valid review target and tell the reviewer to leave notation alone.
  Neither needed `--python`: both pass file lists, and the flag is for
  directory roots.

- **Invisible-Unicode detection (scribe).** A document can carry
  characters that never render: a zero-width space, a bidi override, a
  tag character. The slop detector had one Unicode check, smart
  quotes, so none of them were findable by any gate in the repository.

  A bidi override renders in one order and compiles in another, which
  is the Trojan Source attack. A tag character has no glyph, which
  makes it a carrier for text aimed at a model rather than a person. A
  zero-width space breaks an exact-match assertion, a YAML key or a
  grep pattern, and shows nothing in the diff that introduced it. The
  suite is built on exact-match assertions and the rule files on `rg`
  patterns, so the third one costs correctness here as much as
  security.

  `tier5.invisible_unicode` in `en.yaml` is the pattern source, so the
  finding travels to any repository the detector scans. High
  confidence and in the default sweep: an opt-in security check is one
  nobody opts into. The emoji joiners stay unmatched, since U+200D and
  U+FE0F build ordinary emoji sequences and U+200C is required in
  Persian and several Indic scripts. U+FEFF is matched only when
  something precedes it, so a byte order mark still opens a file.

  `scripts/slop_score.py` reports a non-printing match as `<U+202E>`
  rather than echoing it, and scans this one category against the raw
  document. Blanking a fence suits a vocabulary rule and defeats this
  one, because the fence is where a bidi override hides. The audit and
  the gate both read it.

  Detection only. Removing statistical text watermarks, C2PA
  manifests and pixel-domain marks was declined: those defeat content
  provenance rather than sanitize text.

- **Audience targeting for generated documentation (scribe, sanctum,
  abstract, attune).** Document economy scored whether a sentence
  earned its cost. It could not score whether it earned it for
  anyone, so a document that served no reader in particular passed
  every check and wasted every reader afterward.

  `scribe:slop-detector` module `audience-targeting.md` is the new
  pattern source. It names three reader tiers, `newcomer` (has never
  seen this project), `practitioner` (knows the domain, not this
  repository) and `expert` (already familiar with the material), with
  a one-line `persona` for readers none of the three describe. A tier
  is a claim about prior knowledge rather than seniority: a principal
  engineer opening this repository for the first time is a
  `newcomer`.

  The cut test carries four verdicts. Keep what the reader
  needs before they can act, link what they need later, extract what
  only a higher tier wants, delete what no tier wants. Extraction is
  the verdict that gets skipped, and skipping it is how rationale a
  newcomer cannot use gets deleted instead of moved. Off-tier content
  goes to `modules/<topic>.md` for a skill, reusing the existing
  `progressive_loading` contract, or to `docs/deep-dive/<topic>.md`
  for a repo document, linked from the parent's lead. Each deep dive
  declares its own tier, so extraction cannot become a place to hide
  material from the rule.

  An unstated tier is asked for, never guessed. The module carries the
  Socratic set that elicits one, and `attune:project-brainstorming`
  asks it in Phase 1 so the answer exists before anything is drafted.
  `attune:project-specification` carries it forward as a requirement.

  Wired into `scribe:doc-generator` (request template, draft step,
  quality gate), `scribe:tech-tutorial`, `sanctum:doc-updates`,
  `sanctum:update-readme`, `sanctum:doc-consolidation` (which now
  refuses to weave findings into a document written for another
  reader), `abstract:skill-authoring`, and the `doc-sweep` workflow,
  which gained a fifth blind reviewer for audience fit.

  Creative cycles are scoped out by name: `scribe:voice-*`,
  `style-learner`, `session-to-post` narrative output and
  `fiction-patterns`. Creative work still names a reader. Its
  digressions are the point, so the cut test would delete the work.

- **`--audit` mode on `scripts/slop_score.py`.** Every pattern in the
  house slop prompt already had a detector. The gate printed
  `surfaced but not scored: semicolon_splice` with no file and no
  line, so locating each hit meant rereading the repository by hand.
  `--audit <files>` prints a file, a line and a category for every
  finding, including the low-confidence and opt-in categories the
  merge gate declines to score, plus the per-document
  `check_negation_density` reading, which nothing outside its own
  tests had called. It exits 0: auditing reports, scoring gates.

- **`over_explanation` category and a write-time warning.** The one
  named pattern with no detector was narration around a fix. Off by
  default and low confidence, because "in order to" is often correct.
  New hookify catalog rule `warn-slop-in-markdown` reads `new_text`
  on a markdown write and warns on the cheap half: em dash, ` -- `,
  `+` as a conjunction, spliced clauses, "X, not Y", ", not just Y",
  smart quotes, and the high-confidence negation forms ("cannot be
  overstated", "not uncommon"). The existing catalog rule fires on
  prompt intent, so slop arriving through an edit made for another
  reason went unseen until CI. A test in `tests/unit/test_slop_score.py`
  holds the inlined regex inside what `--audit` reports, so the hook
  cannot send an author to a command that finds nothing.

- **Slop ratchet at commit time and PR time.** The CI gate scored
  `docs` and `book/src` whole and nothing else. Markdown elsewhere was
  ungated, and gating it whole would have failed an unrelated one-line
  edit to any of the twenty-odd files already over the threshold.
  `scripts/slop_score.py --ratchet REF` fails a file only when it
  scores over the threshold and higher than its version at `REF`. A
  pre-commit hook runs it against `HEAD` on staged markdown, and
  `slop-check.yml` runs it against the merge base on the markdown a PR
  changed. `exclude_patterns` in `.slop-config.yaml`, documented in
  `config-file.md` and ignored by the scorer until now, skips the
  documents that define the patterns. `--audit` ignores the exclusions,
  because it gates nothing.

- **`require-slop-scan-for-docs` carries the whole checklist.** The
  prompt-time rule listed vocabulary and a few 2026 tells. It now names
  the audit command and every pattern the operator used to type by
  hand: `--`, semicolon splices, the trailing ", not just Y" form,
  over-explained fixes, negative framing and negation density.

### Fixed

- **Six defects the documentation pass surfaced and left standing.**
  Each was reported without a fix at the time. Each now has a guard.

  The root `Makefile` had the same defect its plugins were fixed for,
  from a different cause. Its per-plugin delegation rules are generated
  with `$(eval)` before `all:` is declared, so the first rule Make saw
  was `abstract:`, and a bare `make` at the repository root ran
  `make -C plugins/abstract`. The comment above `all:` called it the
  default target, which Make never read.
  `tests/test_makefile_default_goal.py` covered all 23 plugins and not
  the root. It does both now, and the integration case asks Make itself
  rather than reading the file.

  `docs/lessons-learned.md` had LL-006 in the body and not in the
  active index, and LL-005 and LL-006 sat below the entry template
  while `journal_append.py` inserts above it, which is how LL-007
  landed ahead of both. The entries are in one place and in order, and
  the tool still resolves the next id against them.

  Three anchor links pointed at headings that do not exist:
  `docs/testing-guide.md` cited a CI/CD section of `quality-gates.md`
  that was never written, `docs/guides/data-extraction-pattern.md`
  cited `#progressive-disclosure` where the heading is numbered, and
  `plugins/imbue/skills/feature-review/SKILL.md` cited a step that had
  been renumbered. A path check passes on all three, because the file
  resolves and only the fragment is wrong, so the link renders and
  lands at the top of the page.
  `tests/test_intra_repo_anchors_resolve.py` checks every fragment
  link in every tracked markdown file, 1508 cases, and a second
  assertion fails if the skip list ever makes that vacuous.

  Two SKILL.md files kept a table-of-contents list after the heading
  above it was deleted in 4a35d692, stranded between a Verification
  section and the document title. `feature-review` carried 20 such
  lines and `architecture-review` five. Zero remain.

  `- Action: X -- Owner: Y -- Due: Z` came from the entry template in
  `decision_journal.py`, so every recorded action item in both journals
  used the spaced double dash that `slop-scan-for-docs.md` rule 2a
  calls always-fix, and a fix to the documents alone would have
  re-drifted on the next append. The template and its 32 rendered
  instances now use periods.

  The Python 3.9 floor is now asserted rather than assumed. Every
  plugin declares `requires-python = ">=3.9"` and a case in the mypy
  ceiling test fails if one raises it, because the hooks run on the
  system interpreter and the mypy target means nothing once the
  package stops installing there.

- **The PR #784 fix pass: twenty commits of defects that reported
  success.** Each one is a gate, hook or test that returned a passing
  result on the input it existed to catch. Every behavioral fix below
  has a test that fails when the fix is reverted. The closing
  paragraph covers configuration and comments, which a fresh install
  and review catch instead.

  The one security fix is in conserve's `permission_request.py`, which
  treated a newline as whitespace. `ls\nrm -rf ./important_dir`
  auto-approved on its first token. A newline now counts as chaining.

  Five scripts exited 0 when the thing they check was absent or
  unreadable: `check_per_file_ignores.py` on Python 3.9, which is the
  interpreter its pre-commit hook runs, `supply_chain_scan.py` with no
  blocklist, `check_upstream_drift.py`, `check_skill_graph_drift.py`
  and `clawhub_export.py`. `tests/test_gates_fail_closed.py` holds all
  five. Eight plugin Makefiles could never reach their exit-5 "Not
  applicable" branch under `-euo pipefail`. `slop-check.yml` skipped
  commits that touched only the scorer, and scribe's sycophantic
  patterns had no getter, so a stock assistant pleasantry passed
  every gate.

  gauntlet's `graph_auto_update.py` and cartograph's
  `graph_community_refresh.py` read `tool_result`, a key the PostToolUse
  payload does not carry, and returned early on every call since they
  were written. `tests/test_hook_payload_keys.py` checks the key across
  every plugin hook. Six hooks could spend longer in subprocesses than
  the timeout `hooks.json` declares, and a killed hook returns no
  decision. `tests/test_hook_subprocess_budgets.py` holds that class.
  The manifest validator read the root object as event names and so
  never parsed a real manifest, which is how 16 keys the harness ignores
  accumulated across five manifests. hookify's converter and 14 of its
  15 rule templates produced rules `ConfigLoader` refused to load.

  leyline's decision journal dropped an entry when two appends ran at
  once. Appends now hold an `flock` and write through a temporary file,
  and `.gitignore` covers the lockfile they leave. memory-palace palace
  files, the master index and egregore's budget are written atomically,
  and egregore saves the rate-limit cooldown its watchdog reads.
  leyline `UsageStats`, conjure's `auth_method` and memory-palace
  keyword ids now validate what they accept, the last of which mapped
  `foo/bar.md` and `foo-bar.md` to one id. phantom flags a failed bash
  step as an error, oracle answers a missing or misspelled feature with
  a 400, and gauntlet extracts Go methods, structs and qualified calls.
  sanctum's test analyzer reads the new path from a rename line,
  pensive matches severity keywords on word boundaries so "highlights"
  stays low, and imbue's contract validator counts `[E1]` cited three
  times as one piece of evidence.

  Several tests passed against broken code. spec-kit's
  `test_wrapped_commands.py`, 402 lines importing no spec-kit code, is
  replaced by `test_command_skill_references.py`. Four herald and oracle
  assertions and parseltongue's coverage-gap cases now fail when their
  subject is removed. A later revert pass found eight fixes in this same
  set with no guard, one of them behind a Makefile comment naming
  `tests/test_gate_exit_codes.py`, which passed with the defect
  restored. Their guards are in `tests/test_shell_portability.py`,
  `tests/test_gate_exit_codes.py`, `tests/test_ci_covers_ecosystem_gates.py`
  and the abstract and memory-palace unit suites.

  spec-kit's `pyproject.toml` drops an asyncio option whose plugin was
  removed, which made the suite exit 4 in any fresh environment. Six
  comments that described code that is not there are corrected, and
  `docs/lessons-learned.md` records LL-008 on the four reworks this
  pass needed.

- **The pre-commit gate fails closed (gauntlet).** A crash in any of
  the other 76 hooks in the ecosystem costs a log line. A crash in
  this one releases a block. `__main__` guarded `json.loads` and then
  called `main()` bare, so any exception below that line exited 1 and
  the commit proceeded ungated. Silence is harmless for a logging
  hook. For a gate, silence is permission.

  Three routes reached it, one needing no malformed input at all.
  `_get_staged_hash` caught `CalledProcessError` alone, so a PATH
  without git raised `FileNotFoundError`. The three git calls set no
  timeout while `hooks.json` caps the hook at 2s, so a slow git killed
  the hook before it could deny. Any unhandled error anywhere else did
  the same.

  `run_gate` now emits the deny where a real denial is emitted, so a
  broken gate and a refused commit look alike to the caller.
  `GAUNTLET_PRECOMMIT_MODE=off` remains the deliberate bypass. The
  exit-0 wrapper the other hooks use would have been the wrong fix
  here, because it turns the crash into a silent pass.

- **A bare `make` no longer rewrites the source tree (abstract).**
  `python.mk` declares `format:` as its first rule and every plugin
  includes it above its own `help:`, so with no explicit
  `.DEFAULT_GOAL` Make took that first rule. In 19 of 23 plugins
  `make` ran `ruff format` and `ruff check --fix` over the source, and
  the root Makefile's `make <plugin>` delegation invoked exactly that.
  Inspecting an unfamiliar plugin rewrote it.

  `Skill(pensive:makefile-review)` module `best-practices.md` has
  prescribed `.DEFAULT_GOAL := help` since it was written, and no
  Makefile here set it. Explicit assignment beats first-rule order
  whatever the include position, so one line in `common.mk` covers
  every plugin. Verified with `make --dry-run` across all 23: none
  prints "Formatting code" now. The second test pins the consequence
  of setting a goal in a shared include, which is that a plugin
  without `help:` would fail hard instead of falling through. All 23
  have the target today.

- **Every DORA metric read zero (minister).** Issue #526 put a bare
  `--` in front of the branch so that a value like `--upload-pack=...`
  could not be read as a git flag. In `git log` that separator divides
  revisions from paths, so the branch became a pathspec, matched no
  file, and the collector returned nothing. Measured here: the bare
  separator with `HEAD` returns 0 commits, `--end-of-options HEAD`
  returns 1440.

  Every tier, and the whole report, was computed from an empty deploy
  list. `partial` stayed `False`, so `--strict` saw nothing wrong.
  `--end-of-options` is the separator for this job, and git still
  rejects `--upload-pack=...` placed after it, so the protection issue
  #526 asked for holds. The test that pinned the wrong shape mocked
  `_run_git` and asserted on argv, which is how it stayed green
  through the defect. It now requires the right separator and the
  absence of the bare one, and a second test runs git against a real
  repository and requires a row back.

- **Knowledge extraction walks subdirectories (gauntlet).**
  `extract_from_directory` promised a recursive walk and used a flat
  `glob("*.py")`. Its only caller, `scripts/extractor.py`, points it
  at a project root, so every knowledge base built from a real
  codebase held the top-level modules and nothing else, with no error
  and no partial-scan indicator.

  Recursion alone would descend into `.venv` and `site-packages` and
  build a knowledge base of the dependencies, so vendored and cache
  directories are skipped whole. Any dot-prefixed directory counts,
  which covers `.venv`, `.git`, `.tox` and `.mypy_cache` without
  naming each. Two tests were red before the change: a nested module
  is found, and a planted `.venv` and `__pycache__` are not.

- **Nested definitions stay in the code graph (gauntlet).**
  `_extract_from_tree` returned as soon as it recorded a function and
  never descended into the body, so closures, local helpers and nested
  classes were absent from the graph. They had no node and no
  CONTAINS edge, and their calls were attributed to whatever enclosed
  them. Blast-radius analysis reasons from that graph.

  Recursing alone would double-count, because `_extract_calls` walks
  the whole subtree. It now stops at a nested definition, so a call
  belongs to the innermost function containing it and the nested
  definition is visited in its own right. Three tests were red before
  the change, and the third is the one that matters: a call written
  only inside a helper produces exactly one CALLS edge.

  The first draft of those tests matched a symbol against the whole
  `qualified_name`, which embeds the file path. pytest builds
  `tmp_path` out of the test name, so
  `test_extracts_a_helper_nested_in_a_method` found "helper" in its
  own temp directory and passed against unfixed code. They compare the
  symbol after `::` now.

- **Destructive Makefile targets name their own paths (memory-palace,
  scry).** `PALACES_DIR` was assigned with `?=`, which yields to an
  exported value, and `demo-reset` ran `rm -rf` on it. `PALACES_DIR`
  is the variable the plugin's own CLI reads to find a real palace
  store, so a contributor with it exported who ran `make plugin-check`
  reached `demo-import`, whose prerequisite is `demo-reset`, and lost
  the store. `demo-reset` carried no `##` comment, so it never
  appeared in `make help` either.

  The demo now has its own hard-assigned directory. The management
  targets keep honoring `PALACES_DIR`, which is what that override is
  for, and only the destructive path is pinned. Verified with
  `--dry-run` under an exported `PALACES_DIR`: the `rm` still names
  the plugin's `.demo-palaces`. The guard is a contract test over
  every Makefile rather than a fix to this one, and it found a second
  instance nobody had reported, where `plugins/scry` runs `rm -rf` on
  `TMP_DIR`, also assigned with `?=` and also a name a contributor may
  have exported.

- **The spaced double dash can fail a gate (scribe).**
  `slop-scan-for-docs.md` rule 2a calls that tell high-confidence and
  always-fix. It was registered in `_audit_rules` only, and
  `slop-check.yml` runs gate and ratchet mode and never `--audit`, so
  the category could not fail anything anywhere in the pipeline. It
  was also a hand-written literal in a script whose header says every
  pattern is sourced from the YAML.

  Promoting it to the gate exposed that the exemption rule 2a states
  was documented and never implemented: the bare pattern matched
  `| -- |`, which is markdown table syntax and appears in nearly every
  table here. The pipe guards implement it, and a test pins each half.
  Both rule lists now share one compiled pattern, so the gate and the
  audit cannot drift again. The gate reads 134 files and max 2.19 as
  before. Its average moved from 0.38 to 0.39 as the category entered
  scoring.

- **The attestation workflow signed a report of a sweep it could not
  run.** `trust-attestation.yml` runs `make test`, which runs every
  plugin suite, and pensive's shell-review suite shells out to
  ripgrep, shellcheck and shfmt. The runner had none of them, so five
  pattern-detection tests failed on `FileNotFoundError: 'rg'` and took
  the whole sweep red while the other 22 plugins passed. Four
  shellcheck and shfmt tests skipped in the same job without
  asserting, which matters more here than elsewhere: an attestation
  naming a suite as passed is a claim about tests that ran.
  `plugin-tests.yml` had installed all three for its pensive matrix
  job since the runner first found this; the attesting job now
  installs the same block, shfmt pin included, and
  `tests/test_ci_installs_shell_tooling.py` holds the rule for any
  future job that runs the full sweep.

- **The SessionEnd research-queue hook was cancelled on every exit,
  and could not have qualified a session if it had run.** Two defects
  in one hook.

  Claude Code bounds the whole SessionEnd batch by
  `max(1500ms, max timeout declared in settings-level hooks)`. A
  plugin's own `hooks.json` timeout does not raise that ceiling, so
  memory-palace's declared 5 s was ignored while `research_queue.py`
  cost 1.1 s to 1.9 s, most of it `/usr/bin/python3` startup. Every
  session ended with `SessionEnd hook [...] failed: Hook cancelled` on
  stderr, whether or not anyone pressed Ctrl-C. The hook is registered
  `async` now, which detaches it from that deadline; measured on CLI
  2.1.251, an async SessionEnd hook still receives its full stdin
  payload and still runs to completion after the session exits.

  The second defect was quieter. The hook read `web_search_count`,
  `tools_used` and `prompt` from the payload, and the SessionEnd
  payload contains none of them: it carries `session_id`,
  `transcript_path`, `cwd`, `prompt_id`, `hook_event_name` and
  `reason`. Qualification was therefore always false, and the queue
  that `knowledge-intake` documents at `docs/knowledge-corpus/queue/`
  had never received an entry. The tests passed because they
  constructed the payload they wanted rather than the one the harness
  sends.

  Both counts now come from the transcript. Records marked `isMeta`
  are skipped: an expanded slash command or skill body is long enough
  to carry a research cue by accident, and four of eight real
  transcripts with three or more web searches qualified on a command
  manual before that exclusion. A message opening with a tag is
  skipped for the same reason, which is what a resumed session's
  caveat block and a `bash-input` line both look like. Scanning is
  bounded by a substring test before any JSON parse, so the largest
  transcript on this machine, 54 MB across 9990 lines, reads in 80 ms.

- **UserPromptSubmit hooks were being killed before they produced
  output.** Every hook registered on this event declared a timeout of
  1 to 3 seconds, and every one of them takes longer than that. A bare
  `python3 -c pass` costs 0.8 s on macOS system Python 3.9.6, so the
  five Python hooks land between 1.1 s and 2.3 s before doing anything
  useful, and imbue's `user-prompt-submit.sh` runs 3.0 to 3.7 s warm
  because it shells out to git for branch statistics.

  The failure is silent by construction. Claude Code kills a hook that
  overruns and discards its output, with no non-zero exit anywhere, so
  the session simply loses the recall context, the URL capture and the
  scope-guard warning without being told. Budgets are now 5 s for the
  Python hooks and 10 s for the shell hook, each a small multiple of
  that hook's slowest measured run.

  Raising a ceiling costs nothing while a hook is healthy, since it
  exits when it is done. It costs only when a hook hangs, which is why
  the new numbers are a small multiple of the measurement rather than
  an open-ended value. `tests/unit/test_user_prompt_submit_timeouts.py`
  holds the floor so a future edit cannot quietly tighten it again.

- **Fourteen quality gates could not fail (full review, September
  2026).** conserve's `make test` ran no pytest; root `validate-all`
  and `plugin-check` echoed every failure and exited 0; python.mk's
  `test-coverage` re-ran without coverage when the threshold tripped;
  scribe's `lint` warned and exited 0; spec-kit's `validate-plugin`,
  abstract's five audit one-liners, its import checks and its
  self-validation ended in `|| echo`; the house shellcheck gate aborted
  on macOS `sh` before linting; six tests computed a verdict and never
  asserted it. Each now exits by its checker's verdict, and
  `tests/test_gate_exit_codes.py` scans the root Makefile too, rejects a
  fallback pytest rerun, and requires every python.mk plugin's `test`
  target to reach pytest. Root `lint` checks instead of rewriting; the
  mutating pair is `make fix`.
- **herald's webhook guard pinned to the address it approved.** curl
  re-resolved the hostname after validation, so a rebinding DNS answer
  could reach a private address; `--resolve` now carries the checked
  address. leyline's quota tracker counts under a file lock; abstract's
  palace bridge no longer hides parser bugs as "no insights"; conjure
  refuses the one dash-prompt shape it cannot escape; gauntlet names a
  malformed `.gauntlet/config.json` instead of ignoring it.
- **macOS toolchain assumptions.** The shared make includes warn on
  GNU make 3.81, which ignores `.SHELLFLAGS`; bash 3.2 traps (`declare
  -A`, `read -t 0.1`, `main "${@}"` under `set -u`) and BSD tool gaps
  (`uniq -w`, `sha256sum`) are gone from the scripts that hit them.
  `tests/test_shell_portability.py` holds each with the failure it
  produced.
- **Docs and manifests say what the code does.** bounded-discovery and
  four skills carried the rationalization table bounded-autonomy
  retires, and `rules_validator.py` now docks it; cartograph, egregore
  and minister declare the plugins they import; ADR-0002's false
  justification is corrected in place and ADR-0014 to 0016 read as
  Proposed; seven compliance_checker examples use its real flags.
- **Twenty-three Makefile findings and eight June 2026 findings.** Dead
  targets, orphan test Makefiles, `$(PWD)` under `make -C`, `$$@`
  catch-alls, `.PHONY` drift, an undeclared `safety` in three security
  targets, a Makefile for cartograph; and from June, a duplicated
  parser, two stubs presented as results, two bare excepts, a copied
  heuristic and three pass-through methods.

- **A missing path no longer reads as a clean bill of health.**
  `slop_score.py` returned "no markdown files scanned" and exit 0 for
  a path that does not exist. Found by running the new audit under
  zsh, which does not word-split an unquoted parameter: the whole
  file list arrived as one argument, matched nothing, and reported no
  findings. Missing paths now exit 2, and a whitespace-joined
  argument is split.

### Changed

- **Dependency refresh, and the mypy ceiling that survived it.** A
  scan read `mypy>=X,<2` as the one blocking upper bound in the tree:
  28 specs across 23 files, against a current mypy of 2.3.1, with the
  rationale recorded nowhere. Widening it was the obvious move and it
  was wrong.

  mypy 2.x refuses `python_version = "3.9"`, which 22 of the 23 plugin
  configs set, and it treats that as a note rather than an error.
  Given `def f(x: int | None)`
  under a 3.9 config, mypy 1.20.2 reports `X | Y syntax for unions
  requires Python 3.10` and mypy 2.3.1 reports `Success: no issues
  found`, both exiting 0. The hooks run on the system interpreter,
  which is 3.9.6 on macOS, so adopting mypy 2 would have retired the
  check that keeps them runnable while the gate still read green.

  The ceiling stays and now has a record.
  `tests/test_mypy_ceiling_holds_for_3_9_targets.py` requires `<2` on
  every mypy spec in a pyproject that targets 3.9, and a second
  assertion fails if no pyproject targets 3.9 any more, so the first
  one cannot quietly start skipping. TR-003 in `docs/tradeoffs.md`
  carries the decision and its revisit trigger, which is the 3.9
  target going away, not a newer mypy.

  Floor drift is gone. Fourteen packages carried different minimums in
  different plugins: `pytest` at three, `mypy` at four,
  `pytest-asyncio` at five, `ruff` at `>=0.4.0` in phantom against
  `>=0.14.13` in twenty-five others. Each is now the highest floor
  that was already in use, raised by version comparison so no floor
  moved down, and `PyYAML` and `types-PyYAML` are spelled the PEP 503
  way the rest of the tree already used. This changes no resolution:
  every one of the 21 lock files already sat above every floor
  involved. It changes what a resolve on a clean machine is allowed to
  pick.

  The 21 lock files were then upgraded, moving 207 pinned versions.
  Nothing crossed a major. `anthropic` stops at 0.125.0 rather than
  PyPI's 1.4.0, and the reason is the same `requires-python = ">=3.9"`
  that pins mypy: anthropic 1.x needs 3.10 or later. Verified after
  the upgrade: lint passes in 21 plugins, type checks pass in 23,
  tests pass in 23, and the root suite runs 7130 tests green.

- **The two designs ADR-0019 missed.** That ADR retires
  `docs/superpowers/` and records what shipped from it, and it was
  written against eight of the ten specs. The two earliest, dated
  2026-03-18 and 2026-03-19, were still on disk and went unrecorded,
  which is why a bloat scan kept finding 2,900 lines of implementation
  plan in a directory the ADR had already declared retired.

  Both are recorded now in the same format as the rest: what shipped,
  the seam that mattered, and a table of what was rejected and why. The
  deferred-capture entry carries the constraint that still governs the
  hooks, which is that a PostToolUse hook has under two seconds, so it
  detects and writes a ledger entry while the Stop hook makes every
  `gh` call. Their implementation plans go, as scaffolding, which is
  what the ADR's own Decision section says to do with a task checklist
  for shipped work.

  `docs/superpowers/` was listed twice in `.gitignore`. The copy
  carrying the ADR-0019 rationale is the one that stayed.

- **Three documents over their directory limit, folded into the
  documents where the content belongs.** `docs/quality-gates.md` ran to 600
  lines against a 500-line limit for `docs/`. Its Dogfooding Harness
  Lessons section was a retrospective sitting in a reference document,
  so it moved to `docs/lessons-learned.md` as LL-007 through
  `plugins/leyline/scripts/journal_append.py`, which is what assigns
  the id and the stable key. A Running Validation section repeated
  commands the Usage Guide already gave, and the one form it had to
  itself, `pre-commit run`, moved there. The file reads 498.

  `plugins/egregore/README.md` ran to 372 against the 300-line limit
  for a plugin README, and five of its sections existed twice: once in
  full in the README and once as a summary on
  `book/src/plugins/egregore.md`. The book page now carries the detail,
  including the Stop Hook Stall Bound table, and the README points at
  it. The README reads 281 and the book page 217.

  `docs/examples/hook-development/security-patterns.md` reads 499. Its
  Related Modules list cited `hook-types.md`, `sdk-callbacks.md` and
  `testing-hooks.md`, none of which exist. Two of the three have real
  targets and are now linked. The glob section's heading dropped the
  version marker it carried, which also repairs the inbound anchor from
  `hook-types-comprehensive.md`, written against the heading without
  it.

- **conjure's delegation executor is three modules.**
  `delegation_executor.py` was 1,785 lines carrying five concerns, with
  23 fix commits and 31 since March. The provider registry, the
  `ServiceConfig` contract and the credential checks now live in
  `delegation_services.py`; prompt and file-context composition in
  `delegation_prompt.py`; the executor keeps `Delegator`, the result
  types and the CLI at 1,006 lines. Imports flow one way, services to
  prompt to executor. Every name callers imported from the executor is
  still importable from it, and 21 characterization tests written green
  before the split pin the moved behavior.

- **Document economy scores out of 8, ships at 7.** Audience fit is
  the fourth check, so the rubric denominator moved from 6 and the
  ship threshold from 5. `.claude/rules/slop-scan-for-docs.md`,
  `document-economy.md` and the docs-of-record skill move together.
  Nothing is added to `en.yaml`: audience fit turns on a declared tier
  that does not appear in the text being scanned, so no regex can
  decide it. The guard is
  `plugins/scribe/tests/test_audience_targeting.py`, 38 contract tests
  anchored on the clauses above.

### Removed

- **Unbloat, September 2026.** The Tier 3 scan of every tracked file
  (`conserve:bloat-scan`) proposed eleven removals and one doctrine
  change. Applied on the scan's own evidence, one commit each:
  - Dependencies nothing imports: `networkx` in gauntlet, the
    `tokens` extra in memory-palace, the `github` extra in minister,
    and five spec-kit dev tools (black, pytest-mock, pytest-asyncio,
    factory-boy, safety). `pyyaml` stayed in spec-kit; the scan had
    it wrong and `test_frontmatter.py` imports it.
  - Two skills with no consumer: `conserve:context-map` (zero
    references since July) and `abstract:shared-patterns`, the case
    `.claude/rules/shared-utility-consumer-rule.md` was written for.
    The skill count is 209.
  - The citation-verifier protocol now lives once, in
    `imbue:review-core` Step 5. Sixteen review skills kept their
    `findings-verified` step and a three-line pointer instead of a
    copy of the block.
  - Nine planning artifacts for shipped work and abstract's
    3,502-line worked-example skill tree, none of which anything
    linked to. The voice-craft research notes were the one durable
    piece and moved into `scribe:voice-extract` as
    `modules/research-basis.md`.
  - Two of abstract's three compatibility timeline files. The index,
    the two period files and a quick reference that repeated them are
    one timeline now, newest first, every version number kept.
  - `alwaysApply: true` on five skills. No hook or script reads the
    field on a SKILL.md, so the flag claimed a session floor nothing
    paid.
  - Every `## Table of Contents` in a SKILL.md, 92 files. All were
    anchor lists restating the headings that followed, about 15k
    tokens whenever those skills loaded. `modular-skills`, the
    `skills-eval` rubric, the authoring checklist and
    `skill-authoring` examples said the opposite and now agree with
    `bloat-detector`: a long skill is split into modules, not indexed.
    Nine contract tests that asserted a ToC now assert its absence.
  - Not applied: the three God files (`delegation_executor.py`,
    `memory_palace_cli.py`, `update_plugin_registrations.py`) stay
    until a named need justifies the refactor, and the
    `content_parser_` finding was a `TYPE_CHECKING` stub whose real
    signature in `skills/base.py` uses the parameter.

### Tests

- **Coverage over the entities these fixes changed.** Branch coverage
  over the changed code found paths the fixes reached and their own
  tests did not. `extract_from_directory` has always taken
  `exclude_patterns` and nothing exercised it, and recursion raises
  the stakes, since a pattern now has to hold at any depth.
  `_extract_calls` stops at both function and class boundaries and
  only the function half was covered. Nesting was tested one level
  deep, which is the depth at which a partial fix still looks correct.

  Three git helpers in `precommit_gate` were widened to `_GIT_FAILURES`
  together and one had a test, so the other two could narrow back
  unnoticed and reopen the gate. `run_gate` was tested for the crash
  path only, and the pass-through carries every ordinary allow. The
  DORA separator change claims it preserves issue #526's protection,
  and the existing test inspects argv, which cannot tell whether git
  agrees, so a new one asks git and requires a nonzero exit.

  Two of the additions pin invariants instead of behaviors. The gate
  and the audit must hold the same compiled `double_dash` object,
  since separate lists are what let the category go unenforced, and
  every scored category must be locatable by the audit, or a
  contributor gets a failing build with no line number.

  The default-goal test asserted file content. Only make can say what
  a bare invocation runs, so it now runs `make --dry-run` across all
  23 plugins. Verified as a real guard: with `.DEFAULT_GOAL` removed
  it fails and names the `ruff format` recipe.

## [1.9.19] - 2026-08-26

### Added

- **Four more delegation providers and guided setup (conjure).** The
  delegation registry gained GLM-5.3, Meta Muse Code, the OpenAI Codex
  CLI and OpenCode, plus Muse Glimmer served locally through ollama.
  Providers fall into two archetypes now. A native CLI takes the prompt
  positionally, which is what `muse exec`, `codex exec` and
  `opencode run` all do. An endpoint swap runs the stock `claude`
  binary against a provider's Anthropic-compatible endpoint, which is
  how GLM reaches Z.ai without shipping a CLI of its own. Z.ai wants
  the key in `ANTHROPIC_AUTH_TOKEN` rather than `ANTHROPIC_API_KEY`,
  and the overlay names the variable instead of storing the secret.

  Registering a provider is a data change. `ServiceConfig` carries
  priority, model ids and strengths, so `smart_delegate` derives its
  candidate order and model choice from the registry instead of three
  hardcoded lists, one of which raised `KeyError` for any service
  missing from it. `verify_service` reads the `version_probe` and
  `auth_probe` fields it previously declared and ignored, which is what
  lets Muse register despite publishing no auth-status command.

  `delegation_setup.py` reports which provider CLIs are installed and
  authenticated, and installs missing ones after a confirmation naming
  the package, publisher and source URL. Two of these install by piping
  a remote script into a shell, so the source is shown before anything
  runs, and install commands come only from `VERIFIED_BINARIES`: an
  unrecorded binary raises rather than resolving to a guess. Exposed as
  `make delegate-setup`, `delegate-doctor` and `delegate-install`.

- **MiniMax delegation provider (conjure).** The Conjure plugin
  registered a MiniMax service alongside Gemini and Qwen so the
  delegation executor and War Room can route work to MiniMax-M3 and
  MiniMax-M2.7. `Delegator.SERVICES` gains a `minimax` entry
  (`api_key` auth via `MINIMAX_API_KEY`, `DEFAULT_MINIMAX_LIMITS`
  quota), `build_command` emits `--output-format` for MiniMax, and
  `smart_delegate` considers MiniMax in its availability scan and
  per-service model selection. The War Room gains two MiniMax experts,
  `operational_advisor` (MiniMax-M3, intel/coa) and
  `skeptical_analyst` (MiniMax-M2.7, red_team), sourced from new
  `MINIMAX_M3`/`MINIMAX_M2_7` constants in `war_room/config.py`. A
  `minimax-delegation` skill documents the global and China regional
  OpenAI- and Anthropic-compatible endpoints, model capabilities, and
  token pricing, and the Makefile exposes `make delegate-minimax`.

- **The skill LEARNINGS report says which signals it did not have
  (abstract).** The aggregator omitted the ratings and slow-execution
  sections when their lists were empty, so a detector that never
  received usable input produced the same report as a detector that
  looked and found nothing wrong. The summary then closed with "No
  high-priority actions this period", which reads as a clean bill of
  health.

  Two of its inputs are structurally absent in normal operation.
  `qualitative_evaluation` is written as `None` by the execution logger
  and populated only by `/evaluate-skill` or the skill-evaluator agent,
  so both rating detectors sit idle unless someone runs them by hand.
  `duration_ms` spans the PreToolUse to PostToolUse window on the Skill
  tool, which brackets loading SKILL.md rather than the work the skill
  performs over the turns that follow, so averages land far below the
  10s slow-execution threshold and it cannot fire.

  A Signal Coverage section now reports rating coverage, flags
  dispatch-bound durations, and renders explicit "not measured" blocks
  where sections used to vanish. It also names whose absence each one
  is, because the two do not close the same way. Ratings are missing
  because a working instrument was not run, and `/evaluate-skill`
  closes that gap. Durations are missing because the measurement point
  brackets the wrong window, so no command closes it and the gap holds
  until the instrumentation moves. A period with no executions at all
  now says so rather than rendering "0 of 0 executions carry a
  qualitative_evaluation", which invited reading an empty log as a
  measured shortfall.

- **A fourth ratchet, on the wrap rule nothing had ever checked.**
  `.claude/rules/markdown-formatting.md` requires prose to wrap at 80
  columns and says so for every document in the codebase, plugin READMEs
  and skill files included. The only markdown hook was
  `check-markdown-links`, which validates link targets and has never had
  an opinion about line length. Issue #681 recorded the gap.

  `scripts/check_prose_wrap_drift.py` counts overlong prose lines across
  tracked markdown and compares the total against
  `scripts/prose_wrap_baseline.json`. The repository holds 3558 of them,
  so a hard gate would have failed the first commit that touched a
  document and every one after. The count may fall and may hold, and it
  may not rise. A drop passes and prints the number to write back,
  because a baseline parked above the real count is permission nobody
  granted, which is the state `max_missing_exit_criteria` sat in at 127
  while the true count was 1.

  Most of the work is staying quiet. The rule names its own exemptions
  and a checker that counted every long line would report thousands of
  findings against tables and fenced code it already excuses, and a
  check that noisy stops being run. Tables, headings, indented code,
  HTML, link definitions, image references and frontmatter are excluded,
  and so is any line carrying a URL, since the rule forbids breaking
  inside one and a finding with no available repair is noise.
  Frontmatter is honored only at the top of a file: a `---` further down
  is a thematic break, and reading it as a fence opener would silence
  every prose line below the first horizontal rule in the document.

  Enumeration goes through `git ls-files` rather than a filesystem walk.
  On one machine `clawhub/`, `reviews/` and the memory-palace web
  captures are gitignored and carried several hundred findings a fresh
  checkout does not have, and a threshold that moves with local state
  fires on work nobody committed. Only a missing file is absorbed by the
  count. A file that is present and cannot be read propagates, because a
  ratchet subtracts every skipped file from its own total and one
  unreadable document can otherwise absorb a real rise elsewhere.

- **A workflow per plugin, and a gate that keeps them runnable.** Four
  plugins shipped dynamic-workflow scripts. The other 19 did not, and
  `claude-code-plugin-reference` still headed the section "the asset
  type this repo does not ship yet". All 23 ship one now, each
  encoding that plugin's own fan-out rather than a demonstration:
  scribe runs its four document reviewers blind to each other,
  parseltongue its four Python specialists over the same paths,
  egregore audits each pipeline gate for whether it can return a
  failing verdict. Two conventions hold across all of them, because
  the violation fails at dispatch rather than at authoring. A script
  that cannot start returns `{started: false, reason, next}` with
  `next` naming the command that supplies the missing input, instead
  of dispatching agents against nothing. And none calls `Date.now()`,
  `Math.random()`, argless `new Date()` or `import()`: the first three
  throw, because a run has to replay identically from its journal on
  resume, and the fourth fails the script before the run starts.
  `tests/test_shipped_workflows.py` gates coverage, `meta` placement,
  `meta.name` agreeing with the filename, the refusal shape, and a row
  in the capabilities reference. The filename check earns its place:
  the harness invokes by `meta.name`, so a script whose declared name
  disagrees with its file exists under a name nobody can type, and no
  syntax check sees it.

- **A continuation baton that makes a dropped turn observable
  (egregore).** ADR-0022 recorded that the autonomous loop continues by
  riding an undocumented harness behavior, and closed on a defect
  nobody could act on: no test can cover the harness end, so the first
  symptom of an upstream change is a loop that stops after one turn,
  which looks identical to a loop that finished. Framed with TRIZ this
  is a physical contradiction, not a technical one: the trigger must
  be inside the session, which alone knows a unit finished, and
  outside it, which alone survives the session ending. The separation
  axis is system scale, and a rail dead man's control, a cell-cycle
  checkpoint and a kanban card all land on the same shape for it. So
  the session records each handoff with a sequence number and the
  deadline by which the next turn should have started, so a dropped
  turn leaves a baton past its deadline with its sequence unmoved. Stranded
  means stalled rather than old, which is what separates it from a
  timeout. Four states are distinguishable where the pidfile
  distinguished one, including reinjection ceasing while the process
  is still alive. The dependency is unchanged and the watchdog does
  not consume the baton yet. ADR-0023 states both.

- **Provider setup for delegation, with a ledger (conjure).**
  `delegation_setup.py` already probed, explained and installed, but
  had no skill in front of it and wrote nothing down, so every call
  re-derived the same facts by spawning up to sixteen subprocesses and
  an unconfigured provider surfaced only as a failed delegation.
  `Skill(conjure:provider-setup)` and `--available` answer what this
  machine can call. `provider_ledger.py` stores it, and what it may
  remember is asymmetric on purpose: installed facts cache under a
  six-hour TTL, a confirmed credential is a timestamp and never a
  boolean because a token expires without touching the binary, and a
  recorded failure clears the confirmation immediately. A provider
  whose auth was never probed carries `auth_checked: false`, which
  never becomes a confirmation, because "we did not look" and "it
  works" are different claims. The ledger deliberately does not reach
  the routing path, and the skill says so.

- **Slop detection for the trailing corrective (scribe).**
  `negative_parallelism` already named the "X, not just Y" form, but
  its bare-trailing regex needs the sentence to end one word after
  "not", so "sends your code, not just a status check" was live in
  `README.md`. `contrastive_negation_trailing` carries the four forms
  the sources agree on, at high confidence.
  `contrastive_scaffold` covers "does X rather than Y" and "does X
  instead of Y", and ships `default_enabled: false` at low confidence:
  no source in the contrastive-negation literature names either
  connective, and this repository writes "rather than" 504 times and
  "instead of" 299 in its own markdown, almost all correctly.

### Changed

- **Delegation runs by default, and falls back on its own (conjure,
  attune, egregore).** Delegation was opt-in in the only sense that
  matters: it happened where a caller remembered to ask for it. It now
  happens wherever a mission phase, an egregore pipeline step or a
  conjure operation reaches execution work, and declining it is the
  step that takes a decision.

  Two switches turn it off, environment over file.
  `CONJURE_DELEGATION=off` declines for one run;
  `"enabled": false` in `~/.claude/hooks/delegation/config.json`
  declines for a machine. A disabled delegator probes and spawns
  nothing, which is what makes the opt-out worth having.

  `smart_delegate` walks the whole candidate order instead of stopping
  at the first available provider, because availability is not
  answering. It advances past an exit-0 empty stdout too. That is not
  hypothetical: on a machine where gemini has no key and minimax is
  unauthenticated, `qwen` exits 0 with nothing in it, and the old
  selection returned that silence as the answer. The chain now walks
  past it to `glm`.

  An exhausted chain returns rather than raises, carrying
  `fallback_reason` and a per-provider `attempts` trail. Turning
  delegation on by default makes "no CLI installed" the ordinary path,
  and a traceback is the wrong shape for a state the caller recovers
  from by doing the work itself. `smart_delegate` returns one
  `ExecutionResult` rather than a tuple; the answering provider is in
  `result.service`.

  The skills carry the other half. `delegation-core` states a default
  posture with four Keep Local clauses, and `task-assessment` loses the
  size thresholds that gated eligibility: "keep local under 10,000
  tokens and 20 files" is why most eligible work never left the
  session. Thresholds now rank payoff and gate nothing.

- **The skill library authors and reviews as a pipeline, and does not
  fix (attune).** `plugins/attune/workflows/skill-library.js` authors
  one skill per topic and reviews each through two lenses, starting a
  skill's review when that skill is written rather than when the
  slowest one is.

  It uses no worktree isolation, and that corrects the recommendation
  that proposed it. Authoring writes one new directory per skill, which
  is disjoint by construction, and this repository's own dispatch rule
  says disjoint writers skip isolation. A worktree per skill would have
  cost a worktree and prevented no conflict. What the writes needed was
  the fence in each prompt: create only under this skill's path, and
  modify nothing that already exists.

  The fixer stays in the session. Authoring creates files that did not
  exist, which is bounded and visible in `git status`; applying review
  findings edits files that do exist, and a workflow's subagents run in
  `acceptEdits` whatever the session's permission mode. Tests fail if
  isolation is added or the write fence is dropped.

- **Tome's channel fan-out becomes a pipeline, and its overlap is
  stated (tome).** `plugins/tome/workflows/research.js` dispatches one
  agent per selected channel and merges the results, deduplicating by
  URL so a finding two channels returned outranks one that only came
  back once. The barrier is deliberate here: synthesis needs every
  channel at once to dedupe and to report which came back empty.

  Empty, failed and skipped stay three separate states in the returned
  coverage, each with what the channel searched for, because a thin
  topic and a broken channel must not look alike.

  The README now says plainly that the harness bundles `/deep-research`
  over a similar channel set. Tome is worth reaching for when the
  result must land in a session with domain weights, the TRIZ channel,
  citations and the memory-palace export. The dispatch alone is no
  longer tome's to claim, and pretending otherwise would waste a
  reader's time.

- **/fix-workflow's analysis half becomes a pipeline, and stops before
  the edits (sanctum).** Stages 2 to 4 of Phase 1 were three agents in
  a fixed order with structured handoffs, described in prose across
  three agent files, and the command exceeded the repository's own
  4-agent plan-mode threshold on every run.
  `plugins/sanctum/workflows/fix-workflow-analysis.js` runs them as one
  pipeline with a schema per handoff and returns a plan.

  It deliberately stops before the implementer. A workflow's subagents
  run in `acceptEdits` whatever the session's permission mode, so an
  implementer stage inside the script would apply edits nobody saw
  proposed, and the script has no shell, so it could not check one
  acceptance criterion it writes. Implementation and validation stay in
  the session. A test fails if an editing agent is ever added back.

- **The first shipped workflow, and the barrier it replaces (pensive).**
  `unified-review` required every lens dispatched in one call with no
  output read until all returned, so one lens could not color how the
  next was read. `plugins/pensive/workflows/unified-review.js` serves
  that purpose better: a script is not a reasoning entity, so it cannot
  be anchored by reading stage one before stage two, and findings pass
  between stages without entering anyone's context. Verification starts
  per dimension instead of waiting for the slowest lens.

  The prose rule is not deleted. It is one of two paths, and the Agent
  tool stays the default, because a workflow never starts unasked and a
  roster that must adapt to the first lens's findings is not a script's
  shape.

  Two properties are stated where a reader meets them: the subagents
  run in `acceptEdits` whatever the session's permission mode, so the
  shipped prompts are scoped to reading, and the script has no
  filesystem, so its return is a claim that survived refutation rather
  than evidence.

  The script ran before it shipped: ten agents against two commits on
  this branch, 688k subagent tokens, no errors, four findings each
  surviving two adversarial lenses. Two were real defects in this
  repository's own work, and both are fixed in this release.

- **Dynamic workflows: the orchestration this repo already wrote in
  prose (rules, hookify, imbue, plugin reference).**
  `.claude/rules/plan-before-large-dispatch.md` demanded an agent
  roster, a scope per agent, an output contract and a failure strategy
  before any 4-agent dispatch. Those are constructs the Workflow tool
  provides in code, and the three risks
  `sanctum:do-issue/modules/parallel-execution.md:16-20` names to
  justify the rule are the three properties it changes: results stay in
  script variables instead of the session, `resumeFromRunId` replays a
  partial run, and `schema` enforces the contract at the tool-call
  layer.

  The rule keeps its threshold and its purpose, and gains a second
  compliant path. Plan mode forces user alignment before compute is
  spent; a workflow's explicit-opt-in requirement is that same gate
  relocated into the harness. Path 2 also carries four constraints
  worth stating once: never start one unasked, its subagents run in
  `acceptEdits` whatever the session's permission mode, the `ultracode`
  keyword does not fire from headless routes, and a script has no
  filesystem, so it can find and rank but cannot prove a test passed.
  That last point is now stated where the evidence rule lives, in
  `imbue:proof-of-work`.

  The hookify catalog copy of the rule had already drifted from the
  canonical one. It now mirrors the new content, names the canonical
  copy, and loses the arrow-as-conjunction prose the house style bans.

  `claude-code-plugin-reference` gains the fifth asset type. Plugins
  can ship workflows from a `workflows/` directory at the plugin root,
  verified against two official plugins on disk rather than from
  documentation: neither declares a manifest key, so discovery is by
  convention. One gotcha is recorded because it would have bitten our
  validator first: a workflow script opens with `export const meta` and
  ends with a top-level `return`, which cannot both be legal ESM, so
  `node --check` calls a correct script a syntax error. The runtime
  runs the body inside an async function.

  Two gates now know the fifth type. `validate_plugin.py` validates
  shipped scripts, and `tests/test_cited_paths_resolve.py` resolves
  `plugin:name` against `workflows/name.js`, which it had to learn the
  moment a command cited one: without that arm the first shipped
  workflow read as a phantom capability, and the repo's own guard
  caught it.

  `validate_plugin.py` now knows the fifth type. `workflows/` is
  optional, so its absence is silent and every current plugin is
  unaffected; when a plugin does ship one, each `.js` must open with a
  literal `export const meta` carrying `name` and `description`, only
  comments may precede it, and a `workflows/` directory misplaced under
  `.claude-plugin/` is reported the way a misplaced `skills/` is.
  Syntax is checked structurally and never with `node --check`, for the
  ESM reason above, with a test that makes any `subprocess.run` call
  fatal so the shortcut cannot come back.

  Validated against three real inputs: all 23 plugins in this repo stay
  silent, the worked example passes with its leading comment block, and
  Anthropic's own minified `claude-security/workflows/scan.js` passes,
  which is the shape we do not control.

  The capabilities reference and `sync-capabilities` are deliberately
  not touched: there are no workflow rows to sync until a plugin ships
  one.

  The catalog-copy drift now fails a test instead of relying on a note.
  `tests/test_catalog_rules_mirror_canonical.py` pairs every hookify
  catalog rule with the canonical rule of the same name and requires
  the frontmatter to match exactly: prose may be condensed for the
  catalog, but the trigger regex, the event and the action decide when
  a rule fires, and a copy that fires differently is a different rule
  wearing the same name. It also requires the condensed copy to name
  its source. This came from the review of f0790a1f itself, which
  observed that the commit fixing the drift added a note rather than an
  invariant.

- **Per-plugin ruff configs extend the repo floor instead of replacing
  it.** Every gate that ran (`make lint`, the pre-commit ruff hooks, CI)
  passed `--config pyproject.toml`, so the 21 per-plugin `[tool.ruff]`
  sections decided nothing. Enforcing them as written would have been
  wrong in both directions: they add S, PL, D, N and SIM, and they also
  drop D202, D209 and PLC0415, which root selects. Two TOML keys cause
  that. `select` replaces the inherited list rather than extending it,
  and a local `[tool.ruff.lint.per-file-ignores]` table replaces root's
  rather than merging, so each config discarded root's rule floor and
  root's exemptions for `**/tests/**` and `**/hooks/*.py` at once.

  Each config now carries `extend = "../../pyproject.toml"` and states
  its additions as `extend-select` and `extend-per-file-ignores`. The
  resolved rule set is the union, so a plugin can raise its own bar and
  can no longer lower the repo's. Restoring the exemptions alone dropped
  the violation count from 468 to 389, the 79 difference being tests and
  hooks code that root already exempted.

  Clearing those 389 is what let the gates move onto the union. 238 were
  D102 and every one was in a test file, so each docstring now states
  what the test asserts rather than restating its name. 51 were D205
  docstrings running an unterminated summary straight into
  Given/When/Then. `make lint` and the two pre-commit ruff check hooks
  drop `--config pyproject.toml`, so ruff resolves each file against its
  own plugin's config. `ruff format` keeps the root config, so
  formatting stays uniform repo-wide and only the rule set varies by
  plugin. A D102 planted in memory-palace passes under the forced root
  config and fails under the resolved one, which is the proof the gate
  moved. The contract is written down in `docs/quality-gates.md`.

- **Three ratchets that were mostly slack now hold at zero.** A ratchet
  only holds if someone tightens it, and these had been printing that
  advice on every run while the allowance stayed where it started.

  `max_missing_exit_criteria` permitted 127 SKILL.md files to lack an
  Exit Criteria section. One did, and it was a teaching example under
  `plugins/abstract/docs/` that `.claude/rules/skill-exit-criteria.md`
  explicitly puts out of scope, so a bare rglob over `plugins/` was
  judging reference documentation by a standard written for shipped
  skills. The walk now matches the rule. Count and allowance both reach
  zero, which makes the guard a hard gate rather than a ratchet.

  `max_dangling_bugs` tolerated 31 broken `Skill()` references and six
  were left. Five were data: `abstract:performance-optimization` is
  gone, `memory-palace:strategeion` is a palace directory rather than a
  skill, `sanctum:fix-workflow` is a command, `leyline:mecw-patterns`
  folded into `conserve:context-optimization`, and a bare
  `test-driven-development` resolved in-plugin when the skill is
  superpowers'. The sixth was the checker missing `plugin-dev` from its
  known-external list, so a valid cross-marketplace reference counted
  against the budget.

  `max_uncalled_libraries` held seven library skills with no inbound
  edge and six of them were never uncalled. Three were hidden because
  the graph read `dependencies:` and not `orchestrates:`, though both
  fields say the same thing. One declared its dependency in a module
  file the parser never opens. Two are entrypoints that nothing loads
  by design and now carry `role: entrypoint`, and
  `docs/skill-integration-guide.md` had recorded a caller for each that
  does not exist. Nothing was folded or deleted to reach the number.

  The same shape turned up in the test suite.
  `test_no_ai_attribution_trailer` skipped the vow-enforcement SKILL.md
  because the skill once had to quote the banned trailer. It no longer
  contains that form, so the exemption bought the file out of a check
  it already passed, and a skip reports neither pass nor fail. The entry
  is removed and each remaining one now has to resolve on disk and still
  contain the trailer it was granted for.

- **Shipped documents no longer cite a path a marketplace install
  lacks.** A plugin installed from the marketplace gets that plugin's
  directory and nothing else, with no `.claude/rules/`. Fifteen files
  under `plugins/` told their reader to see a rule file there. The
  substance now travels with the plugin: stated inline, or cited from
  a module under the same plugin. Deleting the pointers alone would
  have left the reader with less.
  `tests/test_shipped_plugin_docs_avoid_repo_local_rules.py` gates the
  shipped surface, allowlisting the four cases where the rules
  directory is an operand rather than a reference.

- **The Iron Law says what a test is for, not only that one exists.**
  Read as an unqualified "a failing test before every change", it
  produces a suite where every changed line grew an assertion, and
  that is not a neutral cost: a test pinning a convenience default
  reports failure when nothing broke. The RED phase now begins by
  naming the constraint the test defends, one of a business rule, an
  invariant, a contract at a boundary, or a recorded defect. When none
  fits, "this change does not need a test first" is a valid answer
  that has to be said with its reason. leyline's anti-pattern catalog
  gains the case it was missing, since it covered how a test is
  written and said nothing about whether the constraint was required.

- **`docs/testing-guide.md` counts are measured rather than
  estimated.** The table claimed 938 tests across 12 plugins, listed
  abstract at 331 where it collects 2,378, and carried coverage and
  mutation columns with no evidence behind them. Rebuilt from
  `pytest --collect-only`: 14,048 across 23 plugins, plus 6,944 in the
  root suite that no plugin runner sees. The command that regenerates
  it ships alongside, because the numbers drift.

- **Session start no longer injects reference manuals.** Eight plugins
  register `SessionStart`; three printed documentation totaling 9,973 of
  the 10,770 characters measured across the set, so every session paid
  for guidance about work most sessions never did. conserve went from
  ~4,000 characters to 951 and imbue from ~3,100 to 990, both now
  pointers into the skills that already held the detail; sanctum's was
  cut to 533 separately on this branch. conserve also stopped restating
  imbue's scope-guard reference, which every session paid for twice. A
  per-payload budget test holds the line.
- **The context monitor stopped re-reading the transcript per tool
  call.** `conserve/context_warning.py` parsed up to 4MB of session
  JSONL on every Write, Edit, Bash, Skill and Task. The alert bands are
  40%, 50% and 80%, which no session crosses inside half a minute, so
  the estimate is cached for 30 seconds.
- **A prompt with no URL stopped paying for the memory-palace shared
  package.** `url_detector.py` imported `shared.config` and
  `shared.deduplication` at module scope, 100ms measured with
  `-X importtime`, for names unreachable until a URL is found.
  Deferring them takes the quiet path from 90ms to 40ms.

### Fixed

- **Seven `Skill()` calls named three targets that cannot be called
  that way.**
  Nothing adjudicated the call form written outside a SKILL.md.
  `test_cited_capabilities_resolve` needs the backtick flush against
  the token, so `` `Skill(pensive:bug-review)` `` matched neither it
  nor `scripts/check_skill_graph_drift.py`, which reads the call syntax
  but globs only `plugins/*/skills/*/SKILL.md`. A command citing a
  skill by the call form answered to no gate at all.

  That gap became load-bearing on this branch, where seventeen commands
  were reduced to a delegation whose whole body is one `Skill(...)`
  call. An unresolvable reference there is no longer a stale
  cross-link. It is a command that does nothing when invoked.

  `test_invoked_skills_resolve` reads commands, agents, and project
  rules, and it found three targets across five files.
  `abstract:skill-execution-logger` names a hook, not a skill, and was
  cited in four of them. `sanctum:license-generation` never existed,
  and `plugins/attune/commands/validate.md` recommended it in sample
  output, inside a fence. `abstract:skill-auditor` is an agent, which
  the harness offers to the Agent tool rather than the Skill tool, so
  the call named a real asset by the wrong verb.

  Two choices follow from those three. The gate keeps fenced blocks,
  unlike the path gate that strips them, because a fenced `Skill(...)`
  line in these documents is the instruction. Measured across every
  asset it reads, keeping fences produced no example-shaped false
  positive. And agents do not resolve, though the prose gate still
  accepts them, since a backticked `plugin:name` claims only that the
  thing exists while a call claims it is reachable this way. Skills
  stay out of the sweep so the drift ratchet keeps sole ownership of
  the references it baselines.

- **The test-quality rubric scored file length, not test quality
  (sanctum).** `quality_checker.py` returned 0/100 for a 37-test file
  where every test passed and every branch it guarded was covered. Four
  defects, each of which punished something that was not a defect.

  Deductions were linear and uncapped, so thirty terse docstrings cost
  150 points and any long file floored at 0. A score of 0 meant "long
  file", not "bad tests". Categories now have budgets, and the ones
  describing individual tests are charged by the share of tests they
  touch: a suite where a third of the tests lack BDD clauses no longer
  scores like one where none of them have any. The result carries a
  `score_breakdown` naming each deduction.

  `AND` was required as a BDD keyword. It continues a previous step in
  Gherkin, so a GIVEN/WHEN/THEN docstring is complete without one, and
  requiring it failed every three-clause test in the repo. Only GIVEN,
  WHEN and THEN are required now, and the suggestion text never asks
  for AND.

  `assert result == {"id": "w1"}` was reported as a vague assertion
  because the variable was named `result`. The rule now flags what is
  actually vague: a bare name, or a comparison against `None`. Neither
  states an expected value. A comparison against a concrete expectation
  is specific whatever it is called.

  Dynamic validation ran the target's tests under the checker's own
  interpreter, which for a plugin test file lacks the pytest plugins
  that plugin's `pyproject.toml` requires. pytest exited 4 with a usage
  error, and an all-passing suite was scored as unmeasurable. The
  runner now resolves the project's own `.venv` interpreter and runs
  from its root, passing an absolute test path, and records which
  interpreter it used.

  Measured on `plugins/egregore/tests/test_stop_hook.py`: 0/100 before,
  88/100 after, with BDD the only remaining deduction (12 of a 15-point
  budget, for 30 of 37 tests with terse docstrings). A file with no
  assertions and no docstrings scores 28.

  Five existing tests pinned the two revised rules and were updated,
  not deleted. The sequence was modify, flag, ratify: the changes were
  surfaced with the preserve, layer and revise options stated, and the
  revision was ratified rather than reverted. `docs/tradeoffs.md`
  TR-001 records the alternatives weighed, the naming smell given up,
  and the one-predicate path back. Each revised test now says in its
  own docstring what it used to pin and why that changed.

  One interaction is pinned rather than changed: a test with no
  docstring is charged to documentation and to the metrics floor, and
  the BDD check skips it, because a missing docstring cannot hold a
  missing clause and charging both would count one absence twice.

- **The Stop hook re-injected forever, and dogfooding priced it
  (egregore).** The hook blocked the session from stopping whenever
  the manifest held active work. That condition is static, so a
  session that could not advance the pipeline was handed the prompt
  back on every stop. Measured against a real project: ten turns and
  roughly $0.70 of Opus for a one-word prompt.

  The block is now bounded by stall detection. The hook hashes
  `manifest.json` and counts consecutive blocks in
  `.egregore/stop-hook-state.json`. A changed hash is progress and
  resets the count, as is a new `session_id`, which is what a watchdog
  relaunch looks like. At `EGREGORE_STOP_MAX_STALLS` blocks (default 3)
  the hook approves the stop and stays released until the hash changes
  again. State that cannot be written approves the stop too: an
  unbounded block is the failure being fixed, and a released stop is
  recoverable because the watchdog relaunches the session.

  Reading `session_id` meant reading the payload the hook had been
  discarding, so `_manifest_utils` gains `read_stdin_payload` beside
  the existing `consume_stdin`, which the other two hooks still use.

  What this does not bound: a watchdog tick that finds a dead session
  relaunches into a fresh budget, so a stuck item costs about three
  turns per relaunch for as long as the timer runs. Bounding one
  relaunch does not bound their product, and that product is the timer
  decision, not this hook's.

  The reliance the bound does not settle is recorded in
  `docs/adr/0022-stop-hook-reinjection-as-continuation.md`, as weak
  point 6 in `night-market-architecture-contract`, as problem 6 in
  `night-market-research-frontier`, and as LL-004 in
  `docs/lessons-learned.md`. ralph-wiggum rides the same harness
  behavior and bounds it by an iteration count, which the egregore
  README comparison table now states correctly.

- **`make test` runs the tests in conjure.** The target read
  `check lint type-check security` and invoked no pytest, so the
  pre-commit hook that runs `make test` for each changed plugin
  reported passing tests whether the suite was green or red. A
  regression reached a commit under that message. `test` now depends on
  a `test-suite` target, confirmed falsifiable by emptying a model
  constant and watching the target exit non-zero rather than assuming
  it would.

- **MiniMax delegation targets the official `mmx` CLI (conjure).** The
  MiniMax service and both War Room experts spawned a binary named
  `minimax`, which the official CLI does not provide: it ships as npm
  `mmx-cli` and installs `mmx`. Every MiniMax invocation failed at
  runtime, and the unqualified install instruction pointed at an
  unrelated third-party package that does claim the `minimax` name.
  `ServiceConfig` now carries the CLI contract (subcommand, prompt flag,
  output-format flag, temperature support, file-reference style), so
  MiniMax builds `mmx text chat --model M --message P`, authenticates
  through `mmx auth status` instead of an unread `MINIMAX_API_KEY`, and
  inlines file contents because `mmx` has no `@path` syntax. War Room
  experts marked `optional` join a panel only when their CLI is
  installed, so an uninstalled provider no longer casts Haiku fallback
  ballots in the Borda count. The `minimax-delegation` skill is
  registered in `plugin.json` and `metadata.json`, and its docs record
  the verified endpoints, region-bound keys, and prices.

- **CI ran no ruff at all.** `make typecheck` and `make test-ecosystem`
  had workflows. Lint had none, so the rule set was enforced only for
  people with pre-commit installed, and `docs/quality-gates.md` claimed
  CI executed `make lint && make typecheck && make test` when it
  executed two of the three. `lint.yml` runs ruff on the same triggers
  as `typecheck.yml` and deliberately passes no `--config`, since
  forcing the root file onto every path is the collapse the union config
  undid. `tests/test_ci_enforces_lint.py` holds both halves, so deleting
  the workflow or pinning a config there turns the suite red.

  The first version of that workflow died before it linted anything.
  ruff is declared in the `dev` optional extra and plain `uv run` installs
  only the default set, so the step exited on "Failed to spawn: ruff"
  and reported failure without having checked a file. Its guard passed
  anyway, because it asserted the workflow contained a ruff invocation
  rather than that the invocation could execute. The guard now reads the
  tool names out of the dev extra in `pyproject.toml` and flags any
  `uv run` of one without `--extra dev`, `--extra=dev` or
  `--all-extras`. Matching is on exact tokens, so a path such as
  `--paths-to-mutate=plugins/black/x` names a tool without invoking one
  and does not cry wolf.

  Renaming each plugin's ignore table to `extend-per-file-ignores`
  silenced `scripts/check_per_file_ignores.py`, which read only the
  plain key, so a fresh suppression staged under the new spelling
  returned exit 0. The audit reads both spellings, because both grant
  the same suppression. Separately, every workflow pinned
  `astral-sh/setup-uv@v9.0.0` against an upstream v10.0.1 whose break is
  that `enable-cache: auto` now disables the cache for events prone to
  cache poisoning. No workflow here sets `enable-cache`, so all ten
  inherit the safer default and nothing else changes. One pin lived in
  `cron-memory-palace.yaml`, the only workflow using the `.yaml`
  spelling, so a `*.yml` sweep had left it behind.

- **Durations nothing measured were averaged in as measurements
  (abstract).** Three places treated the absence of a timing sample as a
  timing sample worth zero, and the Signal Coverage section above was
  contradicted by the table directly beneath it.

  `create_log_entry` fell back to `duration_ms` 0 whenever it could not
  find the matching pre-execution state. A zero is indistinguishable
  from a real sub-millisecond reading, so it passed every downstream
  `>= 0` filter. It reports `None` now, which the read side already
  excludes. A negative interval is discarded at the producer for the
  same reason: it means the wall clock moved backward between the two
  hooks, so no execution took that long. The post hook also paired
  itself to a pre-state by taking the newest state file by mtime, and a
  PostToolUse payload carries nothing identifying its invocation, so
  with two live candidates neither end of the order was better than a
  guess. It pairs only when exactly one live candidate exists, and
  states older than an hour are purged as orphans so one abandoned file
  cannot poison every later completion of its skill.

  On the read side, `avg_duration_ms` fell back to 0.0 for a skill with
  no sample, and 0.0 sits below every threshold, so an untimed skill was
  classified dispatch-bound and reported as averaging under 250ms.
  Dispatch-bound now requires a sample. The Skill Performance Summary
  rendered that same fallback as "0.0s", the cell a genuinely
  instantaneous skill prints, and gates on `duration_samples` now so it
  prints N/A instead. The Rating column had the mirror defect, testing
  `avg_rating` for truthiness rather than presence, so a measured rating
  of exactly 0.0 read as missing signal. `rated_executions` counted any
  entry carrying a `qualitative_evaluation` while the detectors read
  `ev["rating"]`, which inflated coverage while they stayed dead.

  The entries already on disk stayed fabricated after the producer was
  fixed, so `correct_fabricated_durations` identifies them by the two
  `invocation_id` shapes the pre hook writes: a zero on an unpaired
  entry is the fallback, and a zero on a paired entry may be real and is
  left alone. Across 492 entries in 166 files it corrected 9, eight
  fabricated zeros and one impossible interval, moving
  `abstract:skill-auditor` from 320 samples to 312 and from 116.8ms to
  119.8ms. Reporting is the default and writes nothing. `--apply` copies
  the tree to a backup first and rewrites through a temporary file, and
  a line that does not parse is copied through rather than dropped.
  Coverage on that script went from 64% to 99%, checked by mutation
  rather than by coverage alone: five mutations, all killed, including
  widening the correction to paired zeros.

- **Model-ID gates could not see pre-4.x naming.** PR #659 found a
  retired `claude-3-5-sonnet-20241022` in a docs SDK example, by hand,
  by an outside contributor. Anthropic changed the naming convention
  between generations. Claude 4 onward puts the version after the family
  (`claude-sonnet-4-6`), Claude 3.x put it before, and `claude-2.1`
  carries no family at all. Both gates encoded only the later shape, so
  every `claude-3-*`, `claude-2.x` and `claude-instant-*` ID read as
  ordinary prose. Those are the IDs most worth catching, because a
  legacy 4.x ID still answers where a retired 3.x ID returns 404.

  The scan was too narrow in two more ways. `DEFAULT_SCAN` held
  `plugins` and `.claude`, leaving out `docs`, which is the directory
  the finding lived in. And every SKILL.md was skipped whole on the
  stated grounds that `check_agent_model_matrix.py` covered it, when
  that gate parses frontmatter and tests the one `model:` value, so a
  dated ID in a body was outside both. SKILL.md is now scanned with its
  frontmatter stripped, and agent files stay skipped whole. Widening the
  lens moved the backlog from 51 to 60, and fixing the five live
  selections it exposed brought it to 55. The rest are lookup tables, a
  historical plan and a compatibility note.

- **Two names for one model field, and a routing guide pointing at eight
  things that are not there.** Six attune skills stated their tier as
  `model_preference: claude-sonnet-5` while five others stated the same
  thing as `model: sonnet`. Only the second name was read by anything,
  so the values under the first drifted a generation behind unwatched. A
  full ID goes stale the day the next generation ships, so the six
  become `model:` with the tier alias every other skill and all 56
  agents use, and `check_skill` grows two rules: `shadow-model-field`
  rejects `model_preference` outright and names the repair, and
  `invalid-model` rejects a value outside `VALID_MODELS`. Verified
  against all 210 SKILL.md the gate walks, so the stricter rule fails
  nothing that was passing.

  Two attune teaching surfaces emitted what the gate forbids. The
  example SKILL.md the scaffolder writes pinned `model:` at all, which
  `check_agent_model_matrix.py` rejects outright, and the field is
  dropped rather than updated because a skill spawns no subagent. The
  agent-discoverability template pinned a dated ID and filed `model`
  under metadata Claude does not read, which is wrong: Claude Code reads
  it to select the subagent's model.

  `plugins/abstract/docs/model-optimization-guide.md` tiers each
  command, skill and agent by model, and eight rows named things absent
  from disk. Six had successors and were repointed, two had none and
  were dropped. Phantom's CLI declared a `--model` default while
  `LoopConfig.model` declared another and they had drifted a generation
  apart, so which model a run got depended on how it was constructed.
  The CLI default binds to `LoopConfig.model` now, and the parser moved
  into `build_parser()` so the argument contract can be asserted without
  running the program. `docs/knowledge-corpus/anthropic-model-roster.md`
  says Opus 4.1 is retired rather than retiring, its date having passed,
  and says why the $15 / $75 rate stays in the cost tracker.

- **Instructions told the reader to run make targets that do not
  exist.** `git-workspace-review` step 3 said to run
  `make format && make lint`, and there is no root `format` target, so
  the step stopped at "No rule to make target" before checking
  anything. `make lint`
  already runs `ruff format` before the check, so it is the whole of the
  step. Thirteen more citations across skills, commands and agents named
  targets no Makefile defines: `fmt`, `build`, `docs-update`,
  `validate-skill`, `test-checkpoint`, `coverage`, and a cross-plugin
  format. Each now names something real, with `docs-update` becoming
  `docs-sync-check` and `validate-skill` becoming `validate-skills`.

  A make target slips between both existing citation gates, because
  `test_cited_paths_resolve` needs a slash to see a token and the
  capability gate needs a colon, which is why the count was thirteen
  rather than eight. The new gate resolves against the root Makefile,
  the root's generated delegation targets, and the Makefile of the
  plugin that owns the document. Scoping to the owner is what
  makes it useful, since two plugins define `format` and an
  "exists in some Makefile" check would have passed the citation that
  started this. Three targets are allowlisted as worked examples
  describing another project's Makefile, and a second test fails if one
  of them ever becomes real.

  In the same area, every GIVEN/WHEN/THEN example in the
  `sanctum:test-updates` skill opened with a bare triple quote and
  dropped straight into GIVEN, which D212 rejects, so following the
  skill produced code the repo's own lint gate refused. All twelve
  examples lead with a summary line now, and the skill's
  `modules/bdd-patterns.md` says which half answers to which checker.
  D212 wants the summary on line one, and
  `plugins/sanctum/scripts/quality_checker.py` scores a file on whether
  each docstring contains given, when, then and and.

- **Two tome cleanups landed without the imports they call.**
  `expand_github_queries` dropped its inline dedup loop for the shared
  `deduplicate_queries` helper and
  `_load_canonical_matrix` dropped its hand-rolled module global for
  `functools.cache`, and neither added the import. `triz.py` raised
  `NameError` at import time, so the whole module was unloadable, and
  `github.py` raised on first call. Four loader tests reset state
  through `monkeypatch.setattr` on a cache global that no longer exists,
  and now clear both caches on each side of the test, because a
  one-directional clear would let a test that mocks the data file leave
  that result cached for whatever ran next. Separately,
  `export_for_memory_palace` emits frontmatter through `yaml.safe_dump`
  instead of hand-rolled quoting, so a topic starting with `-`, `[` or
  `%`, or a bare yes/no/null, no longer re-parses as the wrong type.

- **A session dead for a day was resurrected, and a bad CLI argument
  exited 0 (conjure).** `usage_logger` measured session age with
  `timedelta.seconds`, which is the sub-day remainder, so a session file
  last touched 24h30m ago read as 1800 seconds, landed inside the
  one-hour window, and reused a dead session id. It uses
  `total_seconds()` now. A malformed `--log` argument was swallowed with
  `pass`, so the CLI wrote nothing and still exited 0 and a caller
  checking the exit code read a constant. It reports the bad value and
  exits 1. The test that pinned the old behavior said so in a comment
  and asserts the real contract now.

- **The test runner deleted the output of the run that failed.** Both
  failure branches in `scripts/run-plugin-tests.sh` captured the quiet
  run into a temp file, reported the failure, re-ran the plugin
  verbosely, then removed the capture without printing it. That is
  survivable while a failure is deterministic. A full `make test` on
  this branch reported abstract failed, the verbose re-run passed, the
  capture was removed, and nothing recorded what broke. Each branch
  prints the captured file before re-running now, and the test walks
  every failure branch rather than the first, since the Makefile path
  and the pytest path each have one.

- **Three parameters that documented work they never did.** Each was
  declared, described in its docstring, and never read.
  `build_learning_context(max_tokens_estimate=500)` advertised a token
  budget for text injected into the orchestrator's context while nothing
  truncated anything, and the real cap is upstream in
  `select_relevant_patterns(max_patterns)`. `_analyze_delta(new_title)`
  is private with one caller passing a title into a void.
  `upgrade_to_full_lineage(new_importance)` is public and its test
  passed 0.9 to it, but neither `FullLineage` nor `SimpleLineage`
  carries an importance field. No caller passed the first or third
  outside tests, so the signatures narrow without a shim.

- **The night-run scope fence documents the wider read it now does.**
  The `night_run.py` module docstring said step 2 reads "the changed
  file list", which is the phrase whose narrowness was the defect: `git
  diff --name-only` lists tracked modifications only, so an implementer
  that created a file handed the fence an empty list, and creating a
  workflow file overnight is precisely what the denylist's `.github/**`
  entry exists for. The code reads `_touched_files`, which unions the
  diff with `git status --porcelain -uall`, and the contract now says so.

- **A metadata entry used a path spelling no other plugin uses.**
  conjure's `metadata.json` listed nine skills as `skills/<name>` and
  glimmer as `./skills/<name>`, the single outlier repo-wide. The
  registration test compares `Path(entry).name`, identical for both,
  so the tenth entry arrived in the wrong form and the suite stayed
  green. The spelling is pinned directly now.

- **Five branches added this cycle and never exercised.**
  `provider_ledger` and `continuation_baton` reach 100% from 95% and
  94%: an unfamiliar schema version must discard the file wholesale,
  and one malformed entry must not discard the others.
  `render_available`, the one function whose whole job is telling an
  operator the truth, had no test at all. Three guards were decorative
  on the first attempt and the revert test is what caught them. The
  record is `LL-006`.

- **Slop detection for prose framed in the negative (scribe).** The
  existing `negative_parallelism` catches a scaffold, "not X but Y".
  Three new `tier5` categories catch writing that reaches for the
  negative where a positive statement was available: `litotes` ("not
  uncommon", "never fails to"), `vacuous_negation` ("cannot be
  overstated", "needless to say") and `negative_definition` ("doesn't
  handle X"). The first two are high confidence and on by default. The
  third ships `default_enabled: false` and low confidence, because
  precise negation is how contracts, invariants and trust boundaries
  are written and a default-on version would bury one real finding
  under hundreds of correct sentences.

  Over-reliance is a property of a page rather than of any sentence, so
  a regex cannot measure it. `scribe.negation.check_negation_density`
  reports the share of sentences carrying a negation marker against an
  advisory 35% bar, with an 8-sentence floor. It gates nothing.

- **The CI slop gate reads the pattern source instead of a copy.**
  `slop-check.yml` carried its own inline `TIER1=`/`TIER2=` grep
  alternations, so it enforced a snapshot of
  `plugins/scribe/data/languages/en.yaml`: every Tier 5 category added
  since was invisible to CI, and a regex category cannot be written as
  a word alternation at all. `scripts/slop_score.py` loads the YAML, so
  a category added there reaches CI with no workflow edit. Only
  high-confidence categories score, since the house rule says a low
  confidence finding is surfaced for a human and never auto-applied;
  the rest are listed under a heading that says they did not count.
  `.slop-config.yaml` carries the project allowlist, and a test fails
  any entry that does not state why the word is correct here.

- **CI runs every plugin's own test suite.** No workflow did.
  `ecosystem-tests.yml` runs the root `tests/` suite and
  `python39-compat.yml` runs the hook subset for hook-registering
  plugins, so roughly 13,900 tests across 23 plugin suites were gated
  only by the pre-commit hook on a contributor's machine -- the same
  hook that, until this branch, reported failure without running
  anything for any plugin with no coverage threshold.
  `plugin-tests.yml` discovers the matrix from `plugins/*/tests` rather
  than listing it, runs each suite from its own plugin directory
  because several resolve imports against their own pyproject, and
  leaves coverage on because two plugins do not depend on pytest-cov at
  all. `tests/test_ci_runs_plugin_suites.py` pins those three
  properties and the `plugins/**` path filter.

- **Nine tests asserted on whatever the machine happened to have.**
  Two in attune mocked `sync_language_templates` but not
  `check_reference_projects`, so `main()` exited 1 unless
  `~/simple-resume` and `~/skrills` existed; both mocks together make
  the assertion about argument routing deterministic. Three in conjure
  assert on how an *installed* provider renders and had a bare `assert`,
  which failed rather than skipped where the CLI was absent. Four in
  pensive shell out to `shellcheck` and `shfmt`; they are the
  repository's only automated shell gate, so the CI job installs both
  rather than letting them skip there, and installs ripgrep for the
  pattern-detection tests in the same file, which fail outright without
  it.

  A sweep with `HOME` pointed at an empty directory found the first six.
  The first CI run found the rest, including one that no local run can
  reproduce: `uv run` installs a PEP 735 `[dependency-groups] dev` by
  default but not a `[project.optional-dependencies] dev`, and leyline
  and phantom declare pytest only in the second form. Their jobs died on
  "No module named pytest" while passing locally, where a repo-root
  `.venv` already carried pytest from an earlier run. The workflow
  passes `--all-extras` to cover both conventions.

- **Hook `if` gates were on the wrong object and never ran.** Measured
  on Claude Code 2.1.245: the harness reads `if` from the hook entry,
  and the same key on the enclosing matcher group is dropped without an
  error. Every `if` this repo shipped sat on the group, so gauntlet's
  precommit gate, pensive's blast-radius hook and cartograph's graph
  refresh spawned on every Bash call while their configs read as gated.
  The keys moved into their entries, imbue's three `PreToolUse:Bash`
  hooks gained gates now that the mechanism works, and
  `scripts/check_hook_modernization.py` rejects both silent failure
  modes: a misplaced key that never gates, and an array-valued `if`
  that suppresses the hook outright with a matching rule present.
- **A plugin with no coverage threshold reported failure having run
  nothing.** bash 3.2, which macOS ships, treats an empty array as
  unset, so `"${cov_flag[@]}"` under `set -u` aborted
  `scripts/run-plugin-tests.sh` before pytest was invoked. bash 4+
  expands the same line to nothing, so CI never reproduced it.
- **The conserve context-estimate cache followed symlinks.** Its path
  is derived from the transcript path and so is predictable; it now
  opens with `O_NOFOLLOW` and refuses a file this user does not own
  (CWE-59), matching the defense imbue keeps in
  `hooks/shared/vow_utils.py`.

## [1.9.18] - 2026-08-12

### Added

- **Research reports now say whether the search worked (tome).** A run
  that comes back with three findings could mean a thin field or a
  search that went wrong, and the two cases call for opposite
  responses. `research_planner.replan()` down-weights a channel that
  returned nothing, which is correct when the field is empty and
  harmful when the query was wrong. Each retrieval channel now runs a
  positive control, a query whose answer is known to be in that
  channel's index. A channel that cannot retrieve a document it should
  find is marked blind, and its silence carries no information about
  the field.

  The report ends with one of four verdicts, evaluated in order and
  first match wins. `INCONCLUSIVE` means a channel errored, was
  rate-limited, or failed its control, so the run is not evidence.
  `THIN_FIELD_CANDIDATE` means two or more channels searched cleanly
  and still returned few findings. `CHANNEL_MISMATCH_SUSPECTED` means
  one channel holds most findings while a control-passing channel came
  back empty, which points to a vocabulary mismatch more often than to
  a thin field. `COVERED` covers the rest. Channel outcome is derived
  from the per-channel query record rather than stored beside it, and a
  session with no query record derives `unknown`, never `empty`.

  Only channels answering from an external index take part in the
  verdict. `RETRIEVAL_CHANNELS` in `tome/models.py` names them:
  `academic`, `code`, and `discourse`. The `triz` channel writes
  analogies instead of retrieving records, and its exclusion is
  load-bearing in two directions. Counting its output would let a
  session clear the sparsity threshold with text it wrote itself.
  Demanding a control from a channel that has no index would pin every
  session carrying `triz` to `INCONCLUSIVE` for a reason that says
  nothing about coverage. Rationale and limits are in
  [ADR-0020](docs/adr/0020-tome-frontier-detection-via-positive-controls.md).

- **Two offline jobs that measure the frontier signal (tome).** `make
  frontier-matrix` in `plugins/tome/` scores recorded envelopes against
  the human labels and prints the confusion matrix, the false-THIN rate
  on the covered-obscure class, and a sweep of the sparsity threshold.
  It was written before the corpus was recorded on purpose, since a
  scorer built while looking at results is shaped by the results its
  author wanted, and this corpus was labeled by the same model that
  wrote the signal being scored. On an empty corpus it reports
  `0/23 recorded` instead of a zero error rate, because zero error and
  no measurement read the same to a skimming reader and mean opposite
  things.

  `make verify-canaries` re-checks the three control targets live and
  classifies four ways, separating `TARGET_MOVED` from `CHANNEL_ERROR`.
  From inside the verdict those are one observation with two remedies.
  A 429 fails nothing, because a job that reddened on throttling would
  teach its operator to rerun until green, which is how a real defect
  gets rerun away. The sparsity threshold `_F_THIN` stays at 3 and is
  documented instead of tuned. It changes a verdict only when exactly
  two of three retrieval channels are controlled-empty, and it counts
  the findings agents chose to report under their own caps, so a fitted
  value would move the next time an agent's markdown reworded a cap.
  `frontier_verdict` takes `f_thin` as a keyword and the harness sweeps
  it, so no report mutates the constant other callers read.

### Changed

- **Docs stop pointing at commands and targets that do not exist.**
  `make create-plugin` and `make validate` were never defined in the
  root Makefile, and `/attune:init` was renamed to
  `/attune:project-init` without the prose following. README,
  `docs/plugin-development-guide.md`, `docs/api-overview.md`, and
  `book/src/getting-started/common-workflows.md` now name
  `make validate-all` and the copy-an-existing-plugin scaffold route.
  The `/attune:init` rename was applied across five book pages along
  with the cross-reference anchor it broke.

- **PR descriptions now answer six questions in two registers
  (sanctum).** The template lived in three places that had already
  drifted apart, and no test named its sections, so nothing went red
  when `prepare-pr` grew two sections the source module never learned
  about. Who, Where, and When are lookups, so each costs one table row.
  Why and What-and-how are arguments, so each gets a heading. Routine
  PRs land at roughly fifteen lines with all six answered.

  Six mandatory prose headings were rejected. Attention is a fixed
  budget, so a long form gets less scrutiny per item, and a heading
  that is usually blank teaches contributors to skim past headings that
  are not. Rows that do not apply say `External: none` rather than
  being deleted, because a reader cannot otherwise tell an omitted
  blast radius from a blast radius of none.

  Manual test plans attach on four triggers: no automated coverage, a
  user-facing flow, a bug fix, or a changed external contract. Steps
  are numbered and each states its expected result, since a step
  without one cannot be failed. `validate-pr` now reads the author's
  plan instead of running a parallel mechanism, and reports a step it
  cannot run as `MANUAL` rather than dropping it.

  Reasoning and sources are in ADR-0021. The structure is pinned by
  `plugins/sanctum/tests/test_pr_template_contract.py`, so deleting a
  section from any copy turns a test red.

### Fixed

- **Desktop notifications work when `notify-send` lives outside
  `/usr/bin` (sanctum).** `notify_linux()` called an absolute
  `/usr/bin/notify-send`, so every distro that installs it elsewhere
  (Nix profiles, Homebrew on Linux, `/usr/local` builds) got a silent
  `FileNotFoundError` and no notification. The path now resolves through
  `shutil.which()`, falling back to the old location.

  The bug survived because the integration test guarding it checked
  `shutil.which("notify-send")`, which searches `PATH`, while the code
  ignored `PATH` entirely. On an affected machine the guard passed and
  the assertion then failed for an unrelated-looking reason. That test
  is replaced by two that supply their own stub binary, so the real
  subprocess path stays covered on machines with no desktop notifier.

- **Emphasis markers no longer smuggle model refusals into the
  promotion tier (memory-palace).** `looks_like_title` rejects a line
  that ends in a colon and a line that opens with a preamble phrase,
  but both rules read the raw string. A title wrapped in `**` moves the
  terminal colon inside the markers and pushes the opener off the front,
  so `**What I cannot provide based on this content:**` passed while the
  same sentence unwrapped was correctly rejected. Fifteen such titles
  had reached the live index, three of them refusals scored 79 to 80
  against the surfacing hook's floor of 70. Paired markers (`**`, `__`,
  `*`, `_`) are now stripped from the evaluated copy before the shape
  rules run. Only matched pairs are removed, so the unpaired marker in
  `*args and **kwargs in Python` survives, and the stored title is never
  rewritten by the predicate. This is the hole from #649 reached through
  the title field rather than the score.

  The capture hook and the index promoter share this predicate, so the
  fix rejects the pattern at capture time as well as repairing what
  landed. Nine of the fifteen repaired entries turned out to be failed
  fetches on binary or truncated documents, carrying no research at all.
  Those nine and one older entry that had already been given the same
  filename title are archived at importance 50 with
  `null_capture: model-reported-unreadable`, rather than left wearing a
  filename title that would read as real research. The remaining six
  were genuine captures whose section heading had been stored as the
  title.

- **The replay harness no longer drops recorded findings (tome).**
  `_session_from_envelopes` rebuilt only the query log, so every
  replayed session reported a total of zero no matter what its
  envelopes held. The effect was asymmetric, which is what made it
  worth catching before recording rather than after. A covered topic
  still lands on `COVERED`, because the verdict falls through before
  the count is consulted. The bug bit only where exactly two of three
  retrieval channels are controlled-empty, the one band where `_F_THIN`
  changes any answer, and there it forced `THIN_FIELD_CANDIDATE` over
  `CHANNEL_MISMATCH_SUSPECTED` unconditionally. A matrix scored on the
  unfixed harness would have looked plausible and been wrong in exactly
  the cells the corpus was built to measure. Findings now come from the
  recorded findings array and from nowhere else. Deriving them from
  `metadata.queries[].result_count` is the tempting shortcut and would
  void the corpus, because those counts already drive
  `channel_outcomes`, so the sparsity test and the outcome test would
  become functions of one input, agreeing by construction rather than
  by evidence.

- **Control fetches speak https or nothing (tome).** The canary fetch
  is the only network I/O under `src/`. `build_opener(HTTPSHandler())`
  keeps the default `FileHandler` and will read a local file, which was
  confirmed by watching it return the contents of `/etc/hostname`. A
  canary target edited to a local path would then pass a control while
  touching no network, which is worse than a missing control because it
  looks like evidence. The opener is now built handler by handler, and
  two tests pin the property rather than the construction, so a future
  swap back to `build_opener` turns red.

- **`make lint` no longer rewrites documentation.** Ruff 0.16 began
  formatting Python inside Markdown fences, and the `lint` target runs
  `ruff format plugins/`, so a read-only quality gate had quietly
  become a repo-wide doc rewriter: one run touched 197 tracked `.md`
  files with cosmetic churn inside code examples. That gate is a
  prerequisite step in `git-workspace-review`, `pr-prep`, and
  pre-commit, and `pr-prep` Step 2.5 asks reviewers to reject exactly
  the formatting-mixed-with-logic changes it was manufacturing.

  Ruff now excludes `*.md`, with `force-exclude` so the rule also
  applies to explicitly-named paths rather than directory traversal
  alone. `make lint` passes a directory and the pre-commit ruff hooks
  are already scoped to `types: [python]`, so the remaining exposure was
  a human or script running `ruff format path/to/file.md` directly.
  Guarded by `tests/test_ruff_does_not_format_markdown.py`.

## [1.9.17] - 2026-07-26

### Added

- **Action-first output shaping (conserve).** `action-first-output`
  ports the ruleset from
  [ayghri/i-have-adhd](https://github.com/ayghri/i-have-adhd) (MIT):
  the first line of a turn is a runnable action, multi-step work is
  numbered, position is restated every turn, time estimates use
  concrete units, and lists cap at five ranked items. The skill sets
  `disable-model-invocation: true` because it restyles every
  subsequent turn once active, so it must be invoked deliberately
  rather than fired on a keyword match. A guard test enforces that
  flag.

  Two of its rules contradict `response-compression`, which deletes
  trailing "Next steps:" blocks and end-of-turn recaps. The skill
  carries a Precedence table resolving both: a single-line next action
  and a position marker survive, while multi-item next-step blocks and
  content recaps stay banned. `response-compression` gained a matching
  override note so a reader arriving at either skill learns the other
  one qualifies it.

  Restatement holds full form at every context-pressure tier rather
  than degrading. It costs about 16 tokens per turn, roughly 1,600
  across a 100-turn session, which is 0.8% of a 200K window. One
  500-line file read costs about three times that entire budget, so
  trimming restatement to relieve pressure targets a rounding error.
  At the 80% EMERGENCY threshold the restatement is promoted into the
  `clear-context` handoff header, since the continuation subagent
  reads it first. A test pins the cited thresholds to the skills that
  own them, so the table cannot go stale silently.

- **Every agent pins an explicit model tier and reasoning effort
  (all plugins, abstract).** A subagent whose frontmatter omits
  `model:` inherits the session model, so a throwaway search agent
  dispatched from an Opus session was an Opus agent. All 56 agents now
  declare `model` and `effort`. Two mechanisms keep it that way:
  `scripts/check_agent_model_matrix.py` is a hard pre-commit gate that
  fails an agent omitting either field, pinning a dated model ID such as
  `claude-sonnet-4-6`, or using a value outside the documented
  vocabulary, and it fails a `SKILL.md` carrying a dated ID or a roster
  that has drifted from disk. `plugins/abstract/hooks/agent_dispatch_guard.py`
  is a PreToolUse hook denying an `Agent` or `Task` dispatch that names
  no `subagent_type`, since that path reaches the inheritance rung
  regardless of frontmatter. `docs/agent-model-matrix.md` carries the
  tier definitions, placement rules, and the reason each agent sits
  where it does. The hand-maintained roster in
  `plugins/abstract/docs/model-optimization-guide.md` was removed and
  now points at the matrix: the copy had come to claim that every
  pensive and spec-kit agent ran on Opus after several were retiered.
  Five skills pinning `claude-sonnet-4-6` were moved to the `sonnet`
  alias.

- **memory-palace keyword index builder.** The keyword index was
  emptied in 1.5.0 when the knowledge-corpus directory was removed, and
  its own header named a `build_indexes.py` that was never written, so
  the index sat at `entries: {}` and `cache_lookup` searched nothing.
  The script now exists, rebuilds from the staging captures, and refuses
  to write an empty index over a populated one, which is the failure
  that took the corpus down. A dry-run mode reports what would be
  indexed without touching disk, and `build_index()` takes a save flag
  so a caller can inspect the result before committing to a write.

- **memory-palace reports empty captures and computes capture scores.**
  `corpus_stats` now counts entries the fetch hook flagged as carrying
  no content, broken out by reason. Those entries are neither inert nor
  orphaned, so a corpus full of them previously reported healthy at 0%
  inert and 0 orphans. The capture template's Evaluation Scores table
  read `TBD` on every criterion across all 554 entries, implying a
  review that never ran; it is now computed from the same structural
  signals the promotion ranker uses, so the note and the promote
  decision cannot drift.

- **scribe detects anthropomorphized non-human subjects.** The existing
  analysis caught only the spatial copula. Three new tiers cover giving
  code and systems mental states, volition, and bodies, split by how
  often each verb carries a legitimate literal sense. Precision comes
  from the subject rather than the verb: the regex requires a determiner
  plus a technical subject noun, so "The parser understands nested
  blocks" fires while "She knows the codebase" does not. Terms of art
  (observer, supervisor, daemon, agent) are left alone.

- **scribe detects significance inflation and loop metaphors.** Both
  patterns were documented in a repo-local rule and in prose tables that
  could not act on other codebases. They are now `tier5` sections in
  `en.yaml`, the pattern source the analyzer loads at runtime, so any
  repository it scans gets the same findings. `significance_cluster` is
  high confidence and anchors on the full collocation, so "a last will
  and testament" passes; `loop_vocabulary` is medium confidence.

- **tome research engine: citation graph and semantic retrieval over
  memory-palace (tome, memory-palace).** tome previously fetched
  Semantic Scholar references and citations, then flattened them into a
  list of papers and discarded which paper cited which. A frozen
  `CitationEdge(citing_id, cited_id)` model and `parse_citation_edges()`
  now preserve directed edges, a `CitationGraphWriter` writes them into
  memory-palace's `KnowledgeGraph` as paper entities plus weighted
  citation synapses (the edge form the graph analyzer traverses), and a
  `ThreadFinder` reads the graph back as research threads
  (community detection) and suggested next connections (Adamic-Adar link
  prediction). A `SemanticRetriever` ranks findings by cosine similarity
  through an `Embedder` protocol, backed by memory-palace's
  `EmbeddingIndex`. `best_available_provider` auto-selects
  sentence-transformers for real semantic vectors when installed and
  falls back to a dependency-free hash provider otherwise. memory-palace
  is an optional co-installed backend loaded through guarded imports:
  when it is absent, tome raises an explicit `GraphBackendUnavailable`
  rather than degrading silently. `KnowledgeGraph`, `PalaceGraphAnalyzer`,
  and `EmbeddingIndex` are now part of memory-palace's public API.

- **tome research-quality metrics harness.** `tome/metrics` adds
  deterministic, offline, no-LLM proxies: `retrieval.py` scores nDCG@k,
  MRR, and recall@k against a committed gold set; `corpus.py` scores
  source diversity, dedup ratio, and findings per 1k tokens; and
  `impact.py` computes the CD disruption index (Funk and Owen-Smith) and
  PageRank centrality, with `assert_comparable` raising on cross-cohort
  comparison to enforce the documented citation-bias correction. A `make
  metrics` target runs the harness over a committed fixture with no
  network or model access.

### Changed

- **memory-palace capture backlog drained and the SessionStart surfacer
  enabled.** The 196 inert pending captures (41% of the index) were
  promoted into the active corpus through the palace-index-curator
  workflow, each gaining a real importance score, a routing type, and
  maturity `seedling` to `growing`. `context_injection` is now enabled,
  so the SessionStart surfacer names the top promoted captures. The inert
  ratio drops from 41% to 0%.

- **Python 3.9 support restored across all plugins.** Every plugin
  `pyproject.toml` now pins `requires-python = ">=3.9"` (`conjure` keeps
  `>=3.9,<3.14` for its delegation stack), and the dev-dependency floors
  were lowered to match (`pytest>=8.0`, `pytest-cov>=4.1`, since `pytest`
  9 drops 3.9) so hooks and test suites run on the macOS system
  interpreter (3.9.6). Ruff `target-version` and first-party import
  classification were unified across plugins in the same pass, and six
  plugins had high-complexity functions refactored to satisfy the shared
  `PLR`/`SIM` lint rules, removing the per-file `SIM102` ignores those
  modules previously needed. Resolves TDB-014.

### Fixed

- **Version bumps no longer rewrite project scaffolding (sanctum).**
  `update_versions.py` collected any file matching its version-file
  patterns, including `plugins/attune/templates/python/__init__.py`.
  That file is a template attune copies when it scaffolds a new
  project, so its `__version__ = "0.1.0"` is the starting version of
  some future user project rather than this repo's version. A release
  bump silently rewrote it, and every project scaffolded afterward
  claimed the marketplace's version as its own. The file now sits
  behind a new `SCAFFOLD_EXCLUDES` set, kept separate from
  `CACHE_EXCLUDES` because the two mean different things: cache
  exclusion is a noise filter `--include-cache` may waive, while
  scaffold exclusion is a correctness invariant no flag overrides.
  Four tests cover the template case, the flag-override case, the
  over-exclusion case (a directory merely named `templates_generator`
  is still collected), and the specific attune file as a regression
  guard.

- **Quality gates can now fail (all plugins, abstract).** Makefile
  probes across conjure, leyline, minister, parseltongue, and pensive
  swallowed their own verdicts. `safety check || echo "[WARNING] Safety
  check unavailable"` is a security scanner wired into `make security`
  that could not fail, and in pensive `safety` was never a declared
  dependency, so the command had never executed. parseltongue printed
  "Linting clean or ruff not configured" on exactly the path where ruff
  had found problems, invoked a bare `python` absent from the project
  environment, and pointed its benchmark target at a test file that does
  not exist. conjure's two demo targets imported a `tools` package that
  does not exist and had never run. Fourteen sites used the `|| echo`
  form, which replaces a checker's verdict with a sentence that reads
  like a status report. Optional-tool detection is kept but made real:
  an `if` consumes the exit code, so a skip message is true and a
  genuine failure still fails the build, with pytest exit 5 still
  distinguished from failure. Making the validators exit non-zero
  surfaced two bugs inside `abstract_validator` that nobody had to look
  at while it exited 0: the spoke-to-spoke check scanned raw file text,
  so fenced blocks and directory trees counted as cross-references (16
  of 69 findings were the skills documenting modular authoring being
  flagged for demonstrating it), and `content.find(a) or content.find(b)`
  never reached `b` because `find` returns -1 and -1 is truthy, so every
  skill using a plain `## Resources` heading was reported as mis-ordered
  while all three were ordered correctly. The remaining 53 hub-spoke
  findings were real and now route through the hub.

- **The agent matrix gate ran on only one of the three file kinds it
  checks (abstract).** Its pre-commit `files:` pattern matched
  `plugins/*/agents/*.md` alone, so a `SKILL.md` gaining a dated model
  ID, or rows disappearing from `docs/agent-model-matrix.md`, committed
  without the gate running. The pattern now covers all three, and a test
  asserts the trigger scope matches what the gate enforces rather than
  only asserting the entry exists.

- **Two pre-existing test defects surfaced by running suites under
  Python 3.9.** gauntlet's `test_module_imports_without_yaml` re-imported
  `gauntlet.ml.scorer` through a fresh `sys.modules` entry, giving later
  tests a divergent module object that silently bypassed their `urlopen`
  mock. The canonical module is now reloaded in place under a scoped
  `MonkeyPatch`. abstract's large-skill audit fixture sat on the
  token-count threshold, so the `size_large` assertion flipped with the
  estimator; the fixture is now large enough to clear the threshold under
  any estimator.

- **Citation edges are now visible to the graph analyzer (tome,
  memory-palace).** `CitationGraphWriter` wrote edges as temporal
  triples, but `PalaceGraphAnalyzer.build_graph` reads graph structure
  only from synapses, so every written citation was invisible to
  community detection and link prediction: research threads came back
  empty and `common_threads()` raised `ZeroDivisionError` on the
  resulting edgeless graph. The writer now records each edge as a
  weighted synapse, and `detect_communities` treats a noded-but-edgeless
  graph as singleton communities instead of dividing by zero. A new
  contract test asserts a written edge appears in the analyzer's graph,
  closing the gap that let the writer pass against a Fake while the real
  backend saw nothing.

- **Non-semantic retrieval degradation is now observable (tome).**
  Opening the SHA-256 hash embedder (the fallback when
  sentence-transformers is absent) emits a `NonSemanticRetrievalWarning`
  instead of silently ranking over non-semantic vectors.

- **`test_rank_findings_descending_order` guards the real sort key.** It
  asserted the superseded relevance-only score; it now asserts
  `compute_ranked_score`, the key `rank_findings` actually sorts by.

## [1.9.16] - 2026-07-14

### Added

- **Domain-Driven Design paradigm and the ceremony-audit review
  lens (archetypes, pensive).** The repo shipped thirteen architecture
  paradigms and no DDD, while its anti-overengineering guidance already
  argued against ceremony without saying so in domain terms:
  - `archetypes:architecture-paradigm-domain-driven`: DDD as modeling a
    business in its own language, with layering, mapping, DTOs, and
    command objects treated as separable machinery a domain model may or
    may not need. Carries the divergence protocol (the DTO arrives when
    the contract and the model actually pull apart, so deferring it stays
    cheap), the strangler sequence for decomposing an existing
    application, and one non-negotiable constraint: types crossing an IO
    boundary get their fields audited, and a versioned request DTO is
    justified whenever the systems exchanging it do not deploy
    atomically. Grounded in Evans's own correction that the tactical
    building blocks are not the core of DDD (SE-Radio Episode 226).
    Wired into the paradigm router as a modeling approach that composes
    with the structural paradigms rather than competing with them.
  - `pensive:architecture-review` `ceremony-audit` module: manual lenses
    for passthrough mappers, twin types, speculative DTOs, and interfaces
    with one implementation. Written as review lenses, not AST detectors.
    Includes an IO-boundary counter-signal so the audit does not flag a
    boundary mapper whose job is to stop internal fields from escaping.
  - `.claude/rules/ceremony-requires-need.md`: no DTO, mapper, command
    object, or layer boundary without a named, current need.

- **`select!` orchestration rule and memory-allocation review
  lenses (pensive).** Two review capabilities landed as new modules
  inside existing skills (Fixes #598, #599):
  - `rust-review` `concurrency-patterns` module: a rule flagging
    hand-rolled multi-task orchestration (2+ `tokio::spawn` handles
    torn down with consecutive `abort()` calls around an
    mpsc-shared sink) that a single `select!` loop expresses more
    safely, carrying the cancel-safety and head-of-line-blocking
    caveats the rewrite introduces. Wired into `/rust-review` and
    the `rust-auditor` agent.
  - `performance-review` `memory-allocation-lenses` module: three
    manual lenses for allocation blow-ups that keep unit tests
    green: unbounded collections fed from an external source,
    hot-path recompute that should be memoized behind a generation
    counter, and serial blocking I/O over an unbounded set. Written
    as review lenses, not AST detectors, so the performance-review
    detector-test rule visibly does not apply to them.

### Fixed

- **Two URLs with identical content desynced the capture index
  (memory-palace).** The web-capture guard was `is_known(url=...)`,
  which consults URLs only, so a new URL serving bytes already on disk
  (an empty API result, a mirror, a redirect target) fell through to
  `update_index`. That overwrote `hashes[content_hash]` with the second
  capture's path and left the *first* entry pointing at a file the hash
  map no longer agreed with, plus a duplicate copy of the content on
  disk. `update_index` is now content-addressed: an entry whose bytes
  are already stored adopts the canonical location, so `entries` and
  `hashes` cannot disagree by construction. The capture hook checks
  `get_stored_at` first and indexes the new URL against the existing
  file rather than storing a second copy.

- **Pruning one of two entries sharing a capture destroyed the
  survivor's dedup memory (memory-palace).** `apply_orphan_prunes`
  popped the hash mapping unconditionally (its comment claimed a
  `stored_at` check the code never made). When two URLs shared one
  piece of content and only one was orphaned, the survivor's
  `content_hash` was left dangling, `is_known` reported its content
  unseen, and the next fetch re-captured a file already on disk.
  Removal is now refcount-aware: a mapping is dropped only when no
  surviving entry references it.

- **The committed capture index was guarded by no test
  (memory-palace).** The index invariants were pinned only against
  synthesized `tmp_path` fixtures, and those fixtures derived each hash
  from the URL, so no two entries could ever collide and the bugs above
  were unreachable from the suite. `tests/test_capture_index_artifact.py`
  now runs the same invariants against the artifact that actually ships:
  no dangling hashes, no orphan mappings, `entries` and `hashes` agreeing
  on `stored_at`, and required fields present.

- **Paradigm test harness could silently skip a new paradigm
  (archetypes).** `EXPECTED_COMPONENTS` was the only thing driving the
  parametrize, so a fourteenth paradigm could land on disk untested. The
  dict's keys are now asserted equal to the set of paradigm directories.

- **cartograph's 40 tests ran in no gate at all.** The plugin had no
  `pyproject.toml`, and `scripts/run-plugin-tests.sh` dispatches only on
  a Makefile `test:` target or a pyproject mentioning pytest. Finding
  neither, it printed "No test configuration", recorded a skip, and
  returned 0, so `make test` stayed green while the suite ran nowhere.
  This is the hole archetypes was pulled out of in 58ee533f; cartograph
  was the last plugin in it. A second silence reinforced the first: with
  no config of its own, a bare `pytest` inside the plugin resolves
  rootdir to the repo root, whose `norecursedirs = ["plugins/*"]` blocks
  recursion into `tests/unit/`, so even the manual fallback collected
  zero items. Flat layouts survive that setting because a directory named
  on the command line is always collected, which is the only reason the
  other plugins were unaffected. Fixed by giving cartograph a
  `pyproject.toml` with its own `[tool.pytest.ini_options]`; its 40 tests
  now run, and its hook joins the Python 3.9 compatibility matrix.

- **The test runner reported an unrunnable suite as a skip.** A plugin
  with a `tests/` directory and no way to execute it now fails the gate
  instead of returning 0. The no-tests case still skips cleanly, so
  documentation-only plugins are unaffected. A suite nobody can run is
  worse than no suite, because it looks like coverage.

- **`plugins/__pycache__` was iterated as a plugin.** The bare
  `plugins/*/` glob matched the gitignored cache directory left by a
  root-level pytest run, and the runner announced "Testing
  __pycache__...". Plugins are now identified by their manifest, in both
  the test runner and the typecheck runner.

- **The typecheck gate meant different things locally and in CI.**
  `run-plugin-typecheck.sh` invoked bare `mypy` through `uv run`, which
  falls back to whatever is on PATH when the project environment has
  none. cartograph gained a `pyproject.toml` and therefore its own uv
  environment, which had no mypy in it; the check kept passing on any
  machine with a global mypy installed and failed on a clean runner with
  `Failed to spawn: mypy`. Both call sites now run `uv run python -m
  mypy`, which resolves only from the plugin's own environment, so a
  missing declaration fails identically in both places. cartograph
  declares `mypy>=1.11.0` and a strict `[tool.mypy]` config, and
  `tests/test_plugin_typecheck_config.py` pins that every plugin whose
  `hooks/` is type-checked ships the mypy it is checked with.

- **The pre-commit typecheck hook could not see the change that broke
  it.** `run-plugin-typecheck` triggered on `^plugins/.*\.py$`, so
  adding `plugins/cartograph/pyproject.toml` (a `.toml`) fired no hook,
  even though a plugin's pyproject is precisely what decides whether
  mypy exists in its environment and which config it runs under. The
  trigger now matches `pyproject.toml` as well, which is what
  `typecheck.yml` already watched.

- **Leaked git environment in the plugin test runner (scripts).**
  Every test invocation now runs behind `scripts/without-git-env.sh`,
  which unsets the whole `GIT_*` prefix before handing off to the
  suite, so a parent git context can no longer bleed into tests that
  shell out to git. The first cut of this fix unset `GIT_DIR`,
  `GIT_INDEX_FILE` and `GIT_WORK_TREE` by name. A commit from a linked
  worktree exports eight `GIT_*` variables, so six still reached the
  test: `GIT_PREFIX` and `GIT_AUTHOR_*` among them. Scrubbing the
  prefix covers the variables git adds next, and putting it in one
  wrapper means a new call site cannot half-remember the list.

- **`conjure` uv.lock drift (conjure).** Synced `conjure/uv.lock`
  with the `leyline` `pyyaml` dev-dependency so the resolved lock
  matches the declared `pyproject.toml` constraint.

## [1.9.15] - 2026-07-02

### Added

- **`/attune:skill-library` command and `skill-library-mission`
  skill (attune).** Packages the retiring-fellow knowledge-transfer
  mission that produced the 15-skill project library under
  `.claude/skills/` (mission `skill-library-2026-07-02`) as a
  reusable, resumable attune mission: discover the repo like an
  incoming principal engineer, author one skill per agent from an
  adapted 16-category taxonomy, review with factual, doctrine, and
  usability lenses plus a fixer, then report inventory and
  uncertainties. The generalized dispatch prompt is preserved
  verbatim in the skill's `references/mission-prompt.md`.

- **Agentic-loop guardrails (Ronacher "The Coming Loop" +
  prover-verifier research).** Three additions defend against the
  documented failure modes of hands-off harness loops:
  - `prefer-invariants-over-fallbacks` rule (`.claude/rules/`): prefer
    making illegal states unrepresentable over defensive fallbacks
    (Karpathy's "mortal terror of exceptions"), with a keep-vs-remove
    boundary distinction and a safety-critical carve-out.
  - `proof-of-work` `verifier-integrity` module (imbue): a green check
    proves spec-satisfaction, not correctness. Validate the spec
    separately, prove the check fails when behavior breaks
    (mutation/revert), prefer executable and property-based checks over
    an LLM judge, and match verifier strength to blast radius. Paired
    with two fake-resistance best practices in
    `leyline:testing-quality-standards`.

- **Opt-in `completion_integrity` gate (egregore).**
  `config.pipeline.completion_integrity` (default `false`) leaves the
  loop fully autonomous and indefinite. When `true`, a quality verdict
  of `fix-required` is treated as a step failure so a work item cannot
  advance to ship with unresolved blocking findings, and merge is held
  for human review regardless of `auto_merge`.

## [1.9.14] - 2026-06-27

### Added

- **New `/speckit-converge` command** (spec-kit). Assesses the
  codebase against `spec.md`, `plan.md`, and `tasks.md`, then appends
  any unbuilt or partial work as new convergence tasks.
  `/speckit-implement` now points to it as the follow-up once
  implementation finishes.

- **Pre-commit hooks that watch pinned tooling.**
  `scripts/check_pinned_versions.py` flags when GitHub-sourced pins
  (CI actions in `.github/workflows/*`, external `rev:` hooks in
  `.pre-commit-config.yaml`) lag upstream and blocks the commit.
  `scripts/check_ruff_version.py` advises when the single uv-managed
  ruff in `uv.lock` lags the latest PyPI release. Both run only when
  the relevant files are staged, so ordinary commits pay no network
  cost.

### Fixed

- **Hooks read the tool payload from stdin, not unset env vars.**
  PreToolUse/PostToolUse hooks (`skill_execution_logger`,
  `pre_skill_execution`, `homeostatic_monitor` in abstract; leyline
  `noqa_guard`; sanctum `deferred_item_watcher`) read `CLAUDE_TOOL_*`
  environment variables that Claude Code never sets; the payload arrives
  as JSON on stdin. They now read stdin first with an env-var fallback so
  the test harness keeps working. `skill_execution_logger` had been
  exiting 0 without logging, which starved the `[Learning]` discussion
  digests of input (last digest 2026-04-25). Adds
  `shared/hook_io.read_hook_payload` as the canonical reader.

## [1.9.13] - 2026-06-25

A code-quality and hardening release: refactors that split
god-class CLIs and collapse multi-pass algorithms, narrowed
exception handling across the ecosystem, and two small features.

### Added

- **attune: language templates for init simplification.**
  Per-language project templates with test coverage
  (ATT-002/003/005).
- **conserve: garbage collection for the CCR context-archive.**
  Prunes stale `ccr-<hash>.txt` entries so the reversible
  compression archive does not grow without bound.

### Changed

- **Split god-class CLIs into focused helpers.** Across sanctum,
  conjure, parseltongue, and conserve, large `main()` functions
  and multi-responsibility classes were decomposed. conjure's
  `WarRoomOrchestrator` drops 14 forwarder methods via
  `__getattr__` delegation, and sanctum's `consolidation_planner`
  `main()` splits into a parser builder plus three handlers.
- **Collapsed multi-pass algorithms to single-pass.** conjure's
  Borda count is now O(n log n) via a score dict, memory-palace
  `get_statistics` accumulates in one pass, and gauntlet's FTS
  sanitizer uses a compiled `re.sub` instead of a char-by-char
  scan.
- **Removed dead code and redundant aliases.** Dropped the unused
  Jaccard fallback in memory-palace's `SemanticDeduplicator` and
  the attribute aliases in abstract's skills-eval classes.
- **tome: research-grounded TRIZ and ideation skills.**
  `triz-analyst` and `tome:triz` SKILL.md incorporate S-curve
  evolutionary stage analysis for the IFR step (mature systems
  get a next-generation IFR) and Function-Oriented Search (FOS)
  for deep/maximum depths. Sources extended with TRIZ Agents
  (arXiv 2506.18783, 2025) and Innovation Paradox (Shi et al.,
  Design Science 2024; 31% originality decline across 4M+ patents
  supports the diversity-by-selection framing in `tome:ideate`).
- **scribe: research-grounded slop detection weights.**
  `slop-detector` modules calibrated against an empirical baseline
  from 23k posts across 55 subreddits (2020-2026):
  boilerplate/tutorial-shaped code leads at 18.6%, hallucinated
  APIs at 11.2%. New detectors cover sycophancy boilerplate,
  reader sycophancy, and triad patterns. Data table mirrored in
  `conserve:ai-hygiene-auditor` for agent-level visibility.

### Fixed

- **Narrowed bare `except Exception` handlers across the
  ecosystem.** pensive, memory-palace, leyline, gauntlet, conjure,
  sanctum, and hookify now catch specific exception types so real
  errors surface instead of being swallowed.
- **pensive: restored multi-hit integer-overflow detection.** A
  `break` halted the scan after the first hit (PEN-013).
- **conserve: raise instead of `sys.exit`** so callers can handle
  file errors (CON-008).
- **imbue: repaired the `vow_bounded_reads` hook output schema.**
- **spec-kit: category-prefix cache invalidation** in
  `CacheManager` (SML-004).
- **Surfaced silent failures B1-B4** from PR #521.

### Performance

- **tome: skip cross-channel pair enumeration** when
  `cross_channel=False`.
- **sanctum: cache test-file content** to avoid a double read per
  checker.

## [1.9.12] - 2026-06-18

### Added

- **conserve: reversible compression (CCR) for large tool outputs.**
  The `tool_output_summarizer` PostToolUse hook now archives any single
  oversized Bash/Read/Grep output (>=25 000 chars by default) to
  `.claude/context-archive/ccr-<hash>.txt` and surfaces a digest plus a
  retrieval handle. A new `scripts/context_retrieve.py` CLI fetches
  the original or a slice (`--grep`/`--head`/`--tail`/`--lines`) on
  demand. The archive is content-addressed (dedup) and survives
  `/clear`, so a continuation agent can read it by handle instead of
  re-running the command. Backed by 29 new tests (TDD).
- **pensive/rust-review: coercion and conversion audit modules.**
  New `coercion_params` and `conversion_traits` audit modules with
  data tables, skill module docs, agent/command wiring, and unit tests.
- **pensive/rust-review: expanded audit suite.**
  Nine additional audit modules: float-equality, transmute, mem-forget,
  mutable-statics, numeric-cast, repr-packed, match-wildcard,
  native-modeling, and idiomatic-elision. The skill is split into
  per-concern modules for surgical invocation.
- **conserve: elegant-code skill and review command.**
- **scribe: 2025-2026 AI slop detection patterns.**
  Four new Tier 5 categories derived from nine cross-source references:
  `performative_honesty` ("honestly,", "An Honest Review"),
  `sophistication_marker` ("prior art" collocations),
  `participial_tail` (", highlighting"), and `emphasis_crutch`
  ("Full stop."). Extended `throat_clearing` openers, new
  `rlhf_hedge` phrases, and nine Tier 1 vocabulary words.
  Patterns are scoped to collocations and framing nouns so legitimate
  uses pass (patent "prior art", dialogue "honestly").
- **scribe: prose semicolon splice detection.**
  New `semicolon_splice` Tier 5 pattern surfaces every prose semicolon
  joining two independent clauses for human judgment (confidence: low).

### Fixed

- **leyline: Python 3.9 compatibility restored.**
  `datetime.UTC` (Python 3.11+) in `decision_journal` and
  `deferred_capture` broke the entire hook import chain under system
  Python 3.9. Switched to `timezone.utc`; an AST-scanning guard test
  now prevents re-introduction in CI.
- **pensive: file reads memoized in review passes.**
  `_ReviewContext.get_file_content` now memoizes by filename. A review
  pass previously re-read each file from disk roughly twenty times
  across `analyze_*` mixins; one read per filename is now enforced by
  contract test.
- **CI: strict mypy gating across all plugins.**
  `run-plugin-typecheck` pre-commit hook runs `--all` instead of
  `--changed`; the neutered global mirrors-mypy hook (which silently
  disabled 13 error codes) is removed; a new `typecheck.yml` workflow
  gates every PR.
- Fixed `pytest-asyncio` loop scope warnings across plugins.
- Resolved `leyline` mypy errors in `abstract` and `conserve`.
- Addressed pre-existing test warnings surfaced by full-review pass.

## [1.9.11] - 2026-06-05

### Added

- **tome/ideate skill.** Generates diverse solution candidates using
  category-spanning ideation methods with rotation, so design work
  escapes repetitive LLM output. The catalog selects across method
  categories and rotates picks to avoid mode collapse.
- **Grounded-evidence review contract + `citation_verifier.py`.** Review
  findings now carry a verbatim `Anchor` (the exact source text at the
  cited `file:line`) alongside the location. A new validator,
  `plugins/imbue/scripts/citation_verifier.py`, re-reads each citation
  and fails the review if a path does not resolve, a line is out of
  range, or the anchor does not match the source, so a finding cannot
  reference code that was never there. Backed by 20 unit tests. The
  schema lives in `imbue:structured-output`; the verification gate is
  `imbue:review-core` Step 5; both are wired into 17 review skills
  (`math-review`, `bug-review`, `rust-review`, and the rest) and 12
  review/audit agents.

### Changed

- **tome/triz channel grounded in the canonical method.** The TRIZ
  channel previously advertised "full matrix" depths while shipping a
  six-entry hand-authored catalog. The channel now reflects the
  researched canonical TRIZ method, closing the gap between the
  advertised and implemented behavior.
- **scribe slop workflow normalizes British spellings to American.**
  The slop workflow now converts British spellings (colour, organise,
  catalogue) to American by default, with case preservation and
  opt-out support, skipping code, inline code, and URLs.

### Tests

- Added guards for workflow wiring and graceful degradation paths.

## [1.9.10] - 2026-05-29

### Added

- **imbue/assisted-mastery skill.** Addresses the assistance dilemma
  in agent-assisted coding: makes the agent's reasoning a first-class
  deliverable (assumptions, alternatives considered, ramifications),
  surfaces tradeoffs before a design is chosen, and fades assistance
  so the human builds judgment instead of dependence (explain mode
  versus produce mode). Grounded in the expertise reversal effect,
  productive failure, and cognitive offloading research.
- **imbue/graduated-implementation skill plus
  `guard_scope_ramp.py` hook.** The other direction of the
  assisted-mastery axis: assisted-mastery fades scaffolding, this
  ramps the ambition of the next increment. Start at the smallest
  intentional slice (~40 added lines) and widen the rung a notch
  only when the prior increment's understanding is demonstrated and
  recorded, low-stakes on an evidence gate, high-stakes on the human
  explaining the diff unaided (the aviation hand-fly check). The
  PreToolUse Write/Edit/MultiEdit hook holds each increment to the
  current rung, halves it for high-stakes paths, and defaults to
  shadow mode. Research basis in the graduated-implementation skill's
  `modules/research-basis.md` (Wilson 2019 85% rule; Platanios 2019
  competence gate; GDL clean-record gating).
  The rung is driven by the full `leyline:risk-classification` tier
  scale (GREEN/YELLOW keep the rung, RED halves it, CRITICAL quarters
  it) via an `IMBUE_STAKES` signal, not path-regex alone. A
  `ramp-ledger` module records each notch climbed for later audit
  (pairing with `leyline:decision-journal`), and `attune`'s
  project-execution loop gains a ramp gate that demonstrates
  understanding of each increment before ramping to the next.
- **imbue/dependency-verification skill plus
  `guard_package_hallucination.py` hook.** Confirms a suggested
  package exists before install, defending against package
  hallucination (5.2-21.7% of LLM-recommended packages do not exist)
  and slopsquatting. The PreToolUse Bash hook flags typosquats of
  popular packages offline and looks up unknown names in the registry,
  defaulting to shadow mode and never blocking on a network failure.
- **imbue/proof-of-work: independent-verification module.** For
  high-stakes changes, the producing agent may no longer be its own
  sole verifier; a second independent check (fresh agent, untuned
  gate, or human) is required, per the four-eyes and nuclear
  independent-verification principles.
- **leyline/risk-classification: automation-tiers module.** Pairs each
  risk tier with a default automation tier (A3 autonomous to A0
  manual) and a pre-licensed downgrade trigger that drops the agent a
  tier on repeated failure, confidence loss, or a stakes spike (the
  aviation "children of the magenta" fix), rather than re-prompting at
  the same level. Research basis recorded in the assisted-mastery
  skill's `modules/research-basis.md`.
- **conserve, memory-palace: MMPO anchor-clarity gates (#550, #551,
  #552).** Skill descriptions and memory summaries are now scored for
  anchor clarity and fail fast when an anchor is too vague to act on,
  applying the Minimal Meaningful Probe Output method from the MMPO
  paper.
- **leyline/decision-journal: project decision journal contract.** A
  new shared contract creates and maintains `docs/tradeoffs.md` and
  `docs/lessons-learned.md` as append-only logs with stable IDs and a
  supersede-don't-delete discipline (MADR plus Y-statement for
  tradeoffs, PMI register plus blameless postmortem for lessons).
  `attune:project-init` scaffolds both files, and the decision and
  lesson workflows across attune, sanctum, spec-kit, and imbue record
  entries at their natural endpoints with a draft-and-confirm step.
  Captures the decisions, tradeoffs, and rework that AI-assisted
  workflows tend to drop.
- **memory-palace/memory-clarity-probe skill.** A dual-anchor probe
  (task progress, information gaps) for verifying session state or a
  summary before handoff or compression, derived from the MMPO paper.
- **pensive/safety-critical-patterns via `/full-review` (#538).** The
  NASA Power of 10 ruleset is now reachable from the unified review
  command for financial, medical, and high-reliability code paths.
- **sanctum/validate-pr skill (#548).** Generates and self-executes a
  diff-derived test plan: groups changed files by area, runs targeted
  verifications, and proves revert-tests are genuine guards rather than
  dead assertions.
- **sanctum/output-hygiene shared module.** A single source of truth
  for the text every sanctum workflow emits (commit messages, PR
  comments, thread replies, summaries). Contract A strips
  character-level slop markers (a `+` used as a conjunction, em-dashes,
  double-dashes, arrow connectors, and smart quotes) that the
  word-level checks let through; Contract B requires commit messages to
  state a change's reader-facing effect rather than the cleanup process
  behind it. Consumed by `commit-msg`, `commit-messages`, `pr-review`
  Phase 1.7, and `fix-pr`, each with an inline fallback for partial
  installs. Covered by `test_output_hygiene.py`.
- **scribe: Tier 5 slop patterns wired into the runtime.** The
  2026 cross-source slop patterns (spatial copula, negative
  parallelism, throat-clearing) now run in the detector path, not just
  the markdown skill.
- **herald/double-shot-latte Stop-hook continuation judge.** A
  cross-platform Stop hook that reads the last assistant message and
  continues only on explicit intent to keep working, defaulting to stop
  so finished work is not nagged. It is pure standard library, so it
  needs no `jq`, `claude` CLI, or `/tmp`. A throttle allows up to 10
  auto-continue cycles within a 5-minute window, then pauses and invites
  the user to resume with a fresh budget; the cap is configurable via
  `DOUBLE_SHOT_LATTE_MAX_CONTINUATIONS`. An optional LLM second shot
  (`DOUBLE_SHOT_LATTE_LLM=1`) breaks ties on ambiguous turns and falls
  back to the deterministic verdict when `claude` is unavailable.

### Changed

- **README simplified to an index (435 to 200 lines).** The root README
  now leads with everyday workflows and links depth out to `book/`
  instead of inlining a 95-line "What's New" history and a 23-row
  plugin catalog.
- **sanctum/update-readme teaches the index-not-manual shape.** The
  skill now favors concision with a soft line budget and a concrete,
  falsifiable Exit Criteria so future README passes default to linking
  over inlining.
- **sanctum: renamed `validate-mr` to `validate-pr` for naming
  consistency** with `pr-review`, `fix-pr`, and `prepare-pr`. MR
  references became PR throughout; the `leyline:git-platform`
  dependency stays so GitLab CLI mapping still works.

### Fixed

- **memory-palace/knowledge-intake rejects non-2xx fetches (#547).** A
  fetch that returns an error page no longer gets stored as if it were
  the requested resource.
- **conserve: pinned frozen benchmark fixture for the log-hygiene test
  (#540).** The test no longer drifts with the live corpus.

## [1.9.9] - 2026-05-26

### Added

- **`plugins/abstract/scripts/finding_verifier.py`**: shared verifier
  that checks whether an auto-promoted finding's referenced locations
  still exist at HEAD. Parses a finding's `Where:` string or a
  `plugin:skill` id into file references, then reports `present`,
  `missing`, `stale_lines`, or `no_refs`. Scope boundary: it verifies
  location existence, not concern resolution, so a missing file is
  strong staleness evidence while a present file proves nothing.
  Covered by `test_finding_verifier.py`.
- **abstract/auto_promote_learnings: verify-before-promote gate.**
  `run_auto_promote` now skips a finding whose every referenced
  location has been removed, recording it as `stale-skipped` instead of
  minting a phantom issue. Motivated by a 2026-05 sweep that found 8 of
  11 auto-promoted issues already resolved by later work. Covered by
  the promotion-gate tests in `test_auto_promote_learnings.py`.
- **sanctum/do-issue: Step 1.4 verify-against-HEAD triage.** The
  interactive workflow now classifies each auto-promoted finding as
  outstanding, already resolved, or uncertain before implementing,
  backed by the same `finding_verifier.py` module so the gate and the
  command agree on what "stale" means.

### Changed

- **CHANGELOG/skill-graph-audit: PR #470 finding traceability.** Label
  the AR-30 (git_platform wrapper) and AR-15 (bootstrap helper) entries
  in the 1.9.4 section for grep-traceability (#502), surface the
  C-series IDs (C-13, C-20, C-21, C-46) in the aggregate refinement
  entry (#503), and replace 10 ASCII `--` prose connectors in
  `skill-graph-audit/SKILL.md` with commas and colons per the project
  slop rules (#507).

### Fixed

- **sanctum/create-tag: release tags now trigger the pipeline.**
  `create-tag` pushed bare version tags (for example `1.9.9`), which
  never matched the cross-framework-publish workflow's `v*` trigger, so
  no release run started. Tags are normalized to a `v` prefix, then the
  command verifies the run appeared via `gh run list --branch "$TAG"`
  and surfaces its URL.
- **`scripts/clawhub_export.py`: emit valid YAML scalars.** Unquoted
  scalars containing `": "` or a leading indicator character re-parsed
  to an empty mapping and failed `clawhub-export --validate`, breaking
  the v1.9.4 through v1.9.7 release runs. New `_yaml_scalar` and
  `_needs_yaml_quoting` helpers quote scalars correctly, with tests
  covering the edge cases.

## [1.9.8] - 2026-05-21

### Added

- **`scripts/fix_coverage_threshold.py`**: one-shot migration script that
  removes `--cov-fail-under` from `addopts` and `fail_under` from
  `[tool.coverage.report]`, then writes the threshold into a
  `[tool.nightmarket]` section so `run-plugin-tests.sh` can enforce it
  explicitly for full-suite runs only. Supports `--dry-run` and processes
  all 20 plugin `pyproject.toml` files.
- **pensive/unified-review: sub-agent isolation guidance.** Step 3 now
  requires all review agents to be dispatched in a single parallel call
  and all results collected before synthesis begins. Prevents
  first-result anchoring, where the first returned agent report skews
  evaluation of the remaining results.
- **sanctum/pr-review: understanding-probe anti-pattern and quality gate.**
  New anti-pattern "Merge Code You Cannot Explain" documents the risk of
  approving AI-generated changes the author cannot trace through. The
  quality gate now requires the author to explain how each changed section
  works and how it could fail, not just that tests pass.
- **`docs/skill-description-guide.md`**: authoring guide for SKILL.md
  `description:` fields. Covers hard constraints (160 char max, third
  person), the format template, four skill categories with patterns and
  examples, a before/after table, common mistakes, and how to run the
  budget validator (`plugins/abstract/scripts/validate_budget.py`).
- **hookify: `destructive-command-guard` security rule (#488).**
  New rule in `plugins/hookify/skills/rule-catalog/rules/security/`
  warns when a destructive command (`rm -rf`, `git push --force`,
  `kubectl delete`, `terraform destroy`, `DROP TABLE`,
  `DELETE FROM`) is paired with a production-shaped path or
  environment variable (`prod`, `production`, `live`, `PROD_*`).
  Motivated by the Replit/SaaStr incident (July 2025) where an
  agent reached a self-destruct button without friction.
  Rule defaults to `warn` (not `block`) so legitimate ops can
  proceed; disable temporarily via the local override file.
  Covered by `test_destructive_command_guard_rule.py`.

### Changed

- **All 188 SKILL.md `description:` fields rewritten to action-oriented format.**
  Every skill now starts with an action-oriented verb phrase and includes a
  trigger condition (Use when/before/after/for). Anthropic recommends this
  format for accurate Claude-driven skill activation. Previously 173/188
  descriptions were noun phrases that told Claude what a skill does but gave
  no signal for when to invoke it. The `description:` field is the only signal
  in the system-reminder Claude uses for skill selection; trigger phrasing
  makes activation accurate. Raw description budget grew from ~16k to ~35k
  chars, a deliberate trade-off within the 1M context window's ~80k available
  for descriptions.
  See `docs/skill-description-guide.md` and ADR-0004.
- **pensive: `shell-review` skill hardened with POSIX structure
  patterns.** New module `structure-patterns.md` in
  `plugins/pensive/skills/shell-review/modules/` covers the
  library/executable distinction, the required preamble,
  `main "${@}"` as the last line, top-down execution prohibition,
  `depcheck()`, `usage()`, xtrace support, `readonly` globals,
  platform detection via `uname -s`, `case` over `[ ]`, and
  `shfmt -p -i 2 -ci` formatting.
  `safety-patterns.md` rewritten to match CLAUDE.md shell rules:
  no `echo`, braced variable references, `:?` expansion, `cd` in
  subshells, `${0%/*}` for script-relative paths, no
  `basename`/`dirname`, library-guard `case` form, and no
  `set -e`/`set -u` in libraries.
  Exit criteria now uses the required checkbox format per
  `.claude/rules/skill-exit-criteria.md`.
- **pensive: six review modules refactored into mixin packages
  (#486).** `math_review`, `performance_review`, `bug_review`,
  `api_review`, `test_review`, and `makefile_review` each moved
  from a single `.py` file into a package directory with focused
  submodules (`_analysis.py`, `_constants.py`, `_helpers.py`,
  `_quality.py`, `_reporting.py`, etc.). Public API unchanged;
  callers import from the same package name. Each refactor is
  guarded by a `test_*_package_structure.py` test that verifies
  importability and re-exports.

### Fixed

- **Coverage threshold enforcement decoupled from pytest `addopts` across
  all 20 plugins.** Previously `--cov-fail-under=N` in `addopts` and
  `fail_under` in `[tool.coverage.report]` caused subset test runs
  (content-assertion tests that import no Python source) to fail with
  low total coverage. Both keys are now removed from every plugin's
  `pyproject.toml`. The threshold is stored in a `[tool.nightmarket]`
  section (unknown to coverage.py) and read by `run-plugin-tests.sh`
  via awk; the `--cov-fail-under` flag is passed explicitly only for
  full-suite runs.
- **abstract/skills: compress 37 skill descriptions to ≤100 chars
  and fix stale `shared-patterns` module refs.** Skill frontmatter
  `description` fields exceeding 100 characters were trimmed
  across `abstract`, `pensive`, `minister`, and other plugins to
  stay within the token budget enforced by the system prompt.
  Stale `@include shared-patterns.md` references in `abstract`
  skills were replaced with the correct module path.

### Tests

- `test(scripts)`: 18 BDD unit tests for `fix_coverage_threshold.py`
  covering threshold extraction, addopts cleanup, report-section removal,
  `[tool.nightmarket]` insertion, and end-to-end migration in dry-run and
  write modes.
- `test(scripts)`: 7 unit tests for `run-plugin-tests.sh` awk threshold
  extraction covering the 90%/85% standard cases, absent section, multiple
  tool sections, first-match semantics, and both `pensive` and `gauntlet`
  real `pyproject.toml` files.
- `test(scribe)`: removed stale `version:` frontmatter assertions from
  `test_voice_extract.py` and `test_voice_generate.py`; fixed
  `_check_line_lengths` in `test_tech_tutorial.py` to skip YAML
  frontmatter blocks so long `description:` values no longer trigger
  false 80-char violations.
- `test(pensive)`: cover `analyze()` edge cases in `bug_review`
  and `performance_review` for empty input, single-file input, and
  paths that raise `OSError` during analysis.

## [1.9.7] - 2026-05-18

### Added

- **conserve: `log-debugging-hygiene` module + `/filter-log`
  command.** New progressive-loading module under
  `compression-strategy` documents a three-tier workflow for
  handling pasted log output. Tier 1 (filter at source) beats
  tier 3 (compression) by 25 percentage points on the committed
  `intake_queue.jsonl` fixture; the asymmetry is guarded by
  `test_log_debugging_hygiene.py::test_filter_first_claim_is_reproducible`.
  The companion `/conserve:filter-log` command routes users to
  tier-1 filters (`tail`, `head`, `rg`, `jq`, `awk`) without
  auto-invoking compression. Honest framing of LLM accuracy
  claims cites LLMLingua, LogFiT, LogLLM, and CompressionAttack
  rather than asserting the unsupported claim that LLMs work
  better on compressed logs.
- **conserve: no-bundled-compressor invariant test.** New
  `test_conserve_does_not_bundle_runtime_compressor` asserts
  that `plugins/conserve/pyproject.toml` `[project].dependencies`
  contains no log compressor (llmlingua, drain3, lognplus,
  logparser, loghub). Bundling one would contradict the module
  doctrine and the `shared-utility-consumer-rule`; the failure
  surfaces three deliberate options (preserve, layer, revise).
- **conserve: hypothesis-based tier-1 subset property tests.**
  New `test_log_filter_properties.py` fuzzes log content shapes
  and verifies that `tail`/`head` outputs remain literal
  suffixes/prefixes of the input and never exceed the requested
  line budget. The subset property is what distinguishes tier 1
  from tier 3; a "smart filter" that paraphrased would break
  these tests. Hypothesis added to conserve dev-deps only;
  runtime deps stay empty, preserving the no-bundle invariant
  the test guards.

## [1.9.6] - 2026-05-10

### Added

- **`minister:dora-metrics` skill (#487).** Computes the four
  DORA delivery-performance metrics (deployment frequency, lead
  time for changes, change failure rate, time to restore service,
  median) from GitHub PR and deployment data, and classifies
  the result into the Elite / High / Medium / Low tier from the
  Accelerate research. Intended for quarterly delivery retros. See
  `plugins/minister/skills/dora-metrics/` and the entry in
  `book/src/reference/capabilities-reference.md`.
- **In-loop variation provider for gauntlet (#464).** When
  gauntlet runs inside Claude Code, the new
  `gauntlet.providers.in_loop` module replaces the default
  Anthropic-SDK variation provider with a deterministic local
  one that perturbs integers and small numeric tokens in the
  seed prompt. This avoids spawning a sibling Claude through
  the API just to vary a challenge wording. The default
  provider is unchanged outside Claude Code. The challenge
  skill registers the in-loop provider via
  `register_in_loop_provider_if_inside_claude_code()`. See
  `plugins/gauntlet/src/gauntlet/providers/in_loop.py` and
  the "In-Loop Provider Setup" section of
  `plugins/gauntlet/skills/challenge/SKILL.md`.

### Changed

- **`memory-palace` deduplication index validates
  `importance_score` bounds.** `update_index()` in
  `plugins/memory-palace/hooks/shared/deduplication.py` now
  raises `ValueError` when `importance_score` falls outside
  the documented closed range `[0, 100]`. Validation runs
  before any cache or on-disk mutation, so a bad score cannot
  poison the index. The `knowledge-intake` SKILL.md now
  states the `[0, 100]` bound explicitly alongside the field.

### Fixed

- **`fix(tome)`: register `tome:research` as dispatchable
  agent (#465).** The research agent was discoverable as a
  skill but missing from the agent registry, so other plugins
  could not invoke it through the Agent tool. Adding it to
  the registry restores the documented dispatch path.
- **`fix(scripts)`: remove false-positive
  `deprecated-pre-decision` rule.** The hook-modernization
  scanner was flagging a pattern that the deprecation policy
  no longer treats as deprecated. The rule and its tests were
  removed; remaining rules are unchanged.

### Tests

- `test(minister)`: cover `project_tracker` CLI surface.
- `test(tome)`: backfill coverage for channels and output
  modules.
- `test(sanctum)`: regression test for stale module references
  (#468).
- `test(imbue)`: scope `os.open` patch to hook module to avoid
  masking init calls (#496).

### Documentation

- `docs(abstract)`: refresh effort levels and add
  2.1.97-2.1.138 compat notes.
- `docs(pensive)`: add Verification and Testing sections to
  `performance-review` (#469).
- `docs(archetypes)`: restore paradigm-component vocabulary
  in 13 SKILL.md files (#463).

## [1.9.5] - 2026-05-07

### Added

- **`/fix-pr` Step 5: HTTP, browser, and Playwright
  verification strategies.** The agent-verify manual test
  plan flow (Section 5.4) previously documented only
  shell, validator, and grep strategies. Reviewer test
  plan items like "verify the dashboard renders X" or
  "POST /api returns 200" had no documented strategy and
  fell back to LOW-confidence prose. Section 5.4.2 now
  covers HTTP probes (`curl -sf` + `jq -e`), DOM checks
  via the `mcp__plugin_superpowers-chrome_chrome__use_browser`
  MCP tool, multi-step Playwright specs, visual regression,
  and `phantom:computer-control` as last resort. New
  Section 5.4.5 ranks the three browser tiers (CDP MCP,
  Playwright, Computer Use) by cost and pins Tier 1 as
  the default to avoid spawning a Playwright instance per
  DOM assertion.
- **Invariant-encoding regression tests for `/fix-pr`
  Section 5.4.** New `test_fix_pr_validate_strategies.py`
  guards three load-bearing decisions: 5.4.x sub-section
  ordering (regression guard for a prior reorder bug),
  presence of all five verification surfaces (shell, HTTP,
  CDP MCP, Playwright, computer-control), and the browser
  tier ordering. Mutation-tested: breaking the MCP tool
  name fails the two relevant tests.

### Changed

- **Removed `version:` field from skill frontmatter** (170
  SKILL.md files + dispatch tooling). The field was a
  duplicate of the per-plugin version in `plugin.json` /
  `openpackage.yml`, kept in sync by the release script
  per issue #484. Issue #484 explicitly listed removal as
  one of two acceptable resolutions; the auto-bump path
  was chosen at the time, but the field had no runtime
  consumers. Removing it eliminates 170 file edits per
  release. The plugin version remains the single source
  of truth.
  - Removed: `update_skill_md_version()` and the
    `**/SKILL.md` entry from `update_versions.py`.
  - Removed: `version` from `skill_validator.py` required
    fields and the `_validate_version` semver check.
  - Removed: tests asserting `version` presence in skill
    frontmatter (5 plugins, ~10 tests).
  - Unrelated: per-skill *adaptation* versioning
    (`adaptation.current_version` / `version_history`
    consumed by `abstract.skill_versioning`) is unchanged;
    that's a different feature.

### Fixed

- **PR #511 review batch (23 threads resolved)**:
  - Python 3.9 compatibility: replaced `from datetime import
    UTC` (3.11+ alias) with `from datetime import timezone`
    plus `timezone.utc` across 11 files in leyline, minister,
    and sanctum tests. Most consequential fix was
    `plugins/leyline/src/leyline/deferred_capture.py`, which
    is library code documented as 3.9-compatible.
  - Removed `auto_improvement_gate` frozenset from
    `auto_promote_learnings.py` and its three supporting
    tests. The gate was suppressing recurring
    `abstract:skill-auditor` failures (issue #461) instead
    of fixing them; with the gate removed, normal auto-promote
    will surface the failures so root cause can be addressed.
  - Merged `docs/observability-hook-audit.md` into a new
    module `plugins/abstract/skills/hook-authoring/modules/
    observability-warnings.md` (registered in the
    hook-authoring SKILL.md module references) and deleted
    the source. The pattern, three-category classification
    (binary-actionable, observe-only, needs-triage),
    counter-examples, and authoring checklist are preserved.
  - Replied to and resolved 19 "Why is this being removed?"
    threads. All flagged the same change: removing
    `#!/usr/bin/env python3` shebangs from non-executable
    Python modules and test files per PEP 394 and ruff's
    EXE001 rule. Shebangs belong only on entry-point
    scripts.
- **PR #417 review batch (24 issues closed)**: bugfix-only
  release rolling up the imbue hook hardening, imbue test
  reliability, docs slop fixes, cross-plugin refactors,
  abstract plugin work, and policy / research / features
  threads tracked under issues #420--#462. Resolves
  #420, #421, #422, #423, #438, #439, #440, #441, #442,
  #443, #444, #450, #451, #452, #453, #454, #455, #456,
  #457, #458, #459, #460, #461, and #462. Test suites
  pass: imbue 635, leyline 656 (89.58% coverage), abstract
  2186 (3 xfailed). See commit `237e4819` for the file map.

## [1.9.4] - 2026-05-03

### Session summaries (PR #470)

- **PR #470 deferred items closed on this branch**:
  the eight S-series suggestions (#484) and both
  C-series architectural follow-ups (#485) are now
  resolved on `ai-slop-1.9.4` instead of being deferred
  to 1.10.x. See "PR #470 deferred-items closure" under
  the Internal heading below for the per-finding map.
- **PR #470 fix-pr session (50 review threads closed)**:
  37 placeholder modules implemented across 6 skills
  (~6,931 new lines), 12 ephemeral docs and reports
  consolidated into the CHANGELOG and removed, deferred
  follow-ups tracked in issue #486. See "PR #470 fix-pr
  session" under the Internal heading below.

### Added

- **AI slop playbook (2025-26) integrated into scribe**:
  `slop-detector` gains seven new modules covering
  identity-and-voice leaks, hallucination detection,
  stub-and-deferral handling, document economy,
  empirical baseline calibration, evidence-backed
  claim auditing, and an explicit anti-goals list to
  prevent over-correction. A `cleanup-workflow` module
  walks editors through Layer 0 to Layer 3 remediation.
  `doc-generator`, `style-learner`, `tech-tutorial`,
  `voice-generate`, and `voice-review` were updated to
  consume the new modules. Backed by 718 new test cases
  across `test_slop_detector.py`,
  `test_slop_detector_new_modules.py`,
  `test_doc_generator.py`, `test_style_learner.py`, and
  `test_tech_tutorial.py`.
- **AI slop playbook extended to other plugins**:
  pensive `rust-review` adds four modules
  (`async-slop`, `iterator-and-allocation-slop`,
  `model-specific-tells`, `test-slop`); conserve
  `ai-hygiene-auditor` agent integrates the playbook;
  scribe slop-detector adds `structured-finding-output`
  for cross-tool consistency. New top-level
  `CONSTITUTION.md` codifies AI hygiene guardrails.
- **leyline `git_platform` Python wrapper (AR-30)**
  (`plugins/leyline/src/leyline/git_platform.py`):
  cross-platform helpers for `gh api` and `gh api graphql`
  calls. Adopted by `post_learnings_to_discussions.py`,
  `promote_discussion_to_issue.py`, and `verify_plugin.py`.
  7 unit tests in `test_git_platform.py` (128-line file).
- **leyline `bootstrap` cross-plugin sys.path helper (AR-15)**
  (`plugins/leyline/src/leyline/bootstrap.py`):
  eliminates ad-hoc `sys.path` manipulation in plugin
  scripts. First adopter: `plugins/imbue/scripts/imbue_validator.py`.
  4 unit tests in `test_bootstrap.py` (109-line file).
- **abstract `hook-scope-guide` skill**: decision
  framework for choosing hook scope (plugin / project /
  global). Promoted from a single-file skill into a
  proper directory structure with frontmatter and
  registration in `plugin.json`. Indexed in
  `book/src/reference/capabilities-reference.md`.
- **slop-scan-for-docs Layer 0**: `.claude/rules/slop-scan-for-docs.md`
  extended with three categorical critical patterns
  (identity leaks, hallucinations, bare stubs in
  production paths) that fail a doc outright before
  any structural or sentence-level checks run.
- **imbue `karpathy-principles` skill + `/karpathy-check`
  command**: four-principle pre-implementation gate
  (think first, simplicity, surgical edits, verify)
  shipped as a 246-line SKILL.md plus `references/`
  and `modules/`, bound to a 79-line `/karpathy-check`
  command. Backed by 11 unit tests in
  `test_karpathy_principles.py`. Source design brief
  retained at `docs/karpathy-derivation/project-brief.md`.
  See commit `bdf77595`.
- **attune `mission-orchestrator` skill**: lifecycle
  router across the attune brainstorm, specify,
  blueprint, and execute phases, with adaptive
  constraints in `modules/adaptive-constraints.md`.
  29 unit tests in `test_mission_orchestrator.py`.
  See commit `bdf77595`.

### Changed

- **Quality refinement waves 1, 2, and 3 complete**:
  24 review findings closed across abstract, conserve,
  imbue, leyline, memory-palace, pensive, sanctum, and
  scribe, including the C-series architectural follow-ups
  C-13 (conserve CLI `main` decomposition), C-20
  (memory-palace CLI typed-error narrowing), C-21 (vow hook
  exception surfacing), and C-46 (`memory_palace_cli`
  `build_parser` decomposition). Deferred follow-ups tracked
  in issue #486 (per-finding detail recoverable from git
  history at commit `a50a9352`).
- **Shared-helper extraction (D-series)**: `json_utils.sh`
  vendored per-plugin (D-01); `parse_frontmatter`
  unified on the leyline canonical implementation
  (D-02); `extract_section` shared across abstract
  scripts (D-03); `dir_utils` facade shared by abstract
  hooks (D-04); duplicated hook helpers consolidated
  (D-05 / D-06 / D-12); `get_plugin_version` shared
  between root scripts (D-11); CLI JSON envelope
  helpers shared via leyline (D-13).
- **God-function decompositions (F06 / F07 / F10 / F16)**:
  large multi-responsibility functions split into focused
  helpers across multiple plugins.
- **Architecture-review split (AR-01)**: pensive
  `architecture_review` now lives in a mixin package
  rather than a single 1000+ line module.
- **memory-palace `project_palace` split into a package**
  (AR-05); sanctum `validators.py` split into per-class
  package (AR-06); scribe `slop-detector` modules
  consolidated (P-14); sanctum `_extract_skill_refs`
  promoted to `_shared` module (AR-F3).
- **Performance wins (Tier 3 A-series)**: pensive
  `rust_review` regex patterns pre-compiled at module
  load (A-01); pensive language detection now
  single-walks (A-02 / A-03); conserve `safe_replacer`
  walks the `SKILL.md` tree once (A-04); additional
  algorithmic wins applied (A-07, A-11, A-12).

### Fixed

- **sanctum: path-prefixed frontmatter `modules:`
  entries**: registration audit no longer false-flags
  entries written as `./modules/foo.md` or
  `../skills/.../modules/foo.md`.
- **sanctum `scan_disk_files` audit bug** (B-08, B-10):
  vacuous tests deleted, scan logic corrected.
- **pensive code-refinement workflow**: Step 6 and a
  completion gate added to `fix-workflow` (closes a
  silent-success edge case).
- **eight quality-review findings (F1-F5, AR-F1 / F2)**:
  abstract `utils.py`, conserve `safe_replacer.py`,
  imbue `session-start.sh`, leyline `cli_envelope.py`
  and `frontmatter.py`, pensive
  `architecture_review/__init__.py`, sanctum
  `test_generator.py` and `update_plugin_registrations.py`,
  memory-palace README: all corrected with
  regression coverage.
- **slop-scan-for-docs Layer 0 P0 hits**: corrected
  identity-leak / hallucination patterns in
  `book/src/getting-started/first-plugin.md`,
  `docs/guides/README.md`, and sanctum
  `tutorial-updates` module.
- **PR #446 review threads resolved (42 threads)**:
  obsolete docs removed (`audit-2026-04-25-comprehensive-skill-audit.md`,
  `karpathy-derivation/{implementation-plan,specification}.md`
  superseded by the karpathy-principles skill itself,
  `quality-gate-orchestration.md`, `skill-taxonomy.md`);
  replaced by `quality-gates.md` and
  `skill-integration-guide.md`. The
  `karpathy-derivation/project-brief.md` source brief
  was kept as the design record.
  Skill role taxonomy findings applied across abstract,
  archetypes, and other plugin SKILL.md files.

### Internal

- **sanctum `scan_disk_files` decomposition**:
  monolithic disk-scan logic split into four typed
  helpers (`_scan_commands_dir`, `_scan_skills_dir`,
  `_scan_agents_dir`, `_scan_hooks_dir`).
- **sanctum pytest coverage scope**:
  `plugins/sanctum/pyproject.toml` adds `scripts` to
  both `--cov` addopts and `coverage.run.source` so
  code under `plugins/sanctum/scripts/` is instrumented
  during the test run. Previously only `src/sanctum`
  and hooks were measured.
- **Unbloat phases 1-6**: archived stale tracked
  artifacts (F14, F17); deleted five orphaned plugin
  scripts; deleted residual `scripts/test-lsp-manually.sh`;
  cleared 91 deferred docstring-restate hits;
  structural cleanup (Phase 3) and refactor passes
  (Phase 5 R1-R7, Phase 6).
- **Hygiene fixes (Tier 3)**: F-01, F-04, F-06 through
  F-13, F-17 applied across the codebase.
- **Em-dash polish and "actionable" purge** (slop Phase 4):
  prose cleanup pass across documentation.
- **Truthful docstrings for stub safety / dependency
  methods** (B-03, B-15): docstrings now match the
  stub return contract.
- **conserve `substantive-commits` filter**:
  documented as the canonical churn-detection
  predicate (excludes whitespace, format, and
  generated-file commits).
- **memory-palace**: indexed 23 web-fetch captures.
- **Refinement records consolidated**: dimension reports
  (synthesis, architecture, clean code, algorithm
  efficiency, additive bias, plugin patterns) merged into
  this CHANGELOG entry and the deferred-items tracker
  (issue #486). Per-finding detail recoverable from git
  history at commit `a50a9352`.
- **PR #470 deferred-items closure** (#484, #485):
  closed on this branch instead of carrying to 1.10.x.
  - **S2**: `gh_graphql` widens ``variables`` to
    ``dict[str, Any]``; ``int`` / ``float`` / ``bool`` /
    ``None`` are routed via ``gh -F`` (typed-field) so
    GraphQL ``Int!`` / ``Boolean!`` / nullable variables
    match their schema types.
  - **S3**: `bootstrap.add_plugin_src_to_path` swaps
    CPython-private ``sys._getframe(1)`` for
    ``inspect.stack()[1].filename`` and falls back to
    ``Path.cwd()`` when the caller frame is synthetic.
  - **S6**: the residual "future GitLab/Bitbucket"
    sentence is removed from the `git_platform`
    docstring's user story in the test file.
  - **S8**: `PROJECT_PALACE_ROOMS` /
    `REVIEW_CHAMBER_ROOMS` are typed via
    ``dict[RoomType, RoomMetadata]`` /
    ``dict[ReviewSubroom, RoomMetadata]`` with a frozen
    ``RoomMetadata`` dataclass; the manager preserves
    string-keyed palace JSON via ``RoomType.value``.
  - **S9**: `cli_envelope` exports ``SuccessEnvelope``
    / ``ErrorEnvelope`` ``TypedDict``s plus a
    discriminated ``Envelope`` union; ``success_envelope``
    / ``error_envelope`` return the typed shapes.
  - **S10**: ``GhCommandError`` now carries ``cmd:
    list[str]``, ``returncode: int | None``, and
    ``stderr: str | None`` for programmatic error
    handling; ``str(exc)`` stays human-readable.
  - **S11**: `test_dir_utils` adds three negative-path
    scenarios: ``CLAUDE_HOME`` unset (falls back to
    ``HOME``), ``not-a-dir`` collision (raises
    ``FileExistsError``), unwritable parent (raises
    ``PermissionError``, skipped under root).
  - **gh_api `=` field key guard**: ``gh_api`` raises
    ``ValueError`` if a field key contains ``=`` so the
    argv pair cannot be split to smuggle extra fields.
  - **C7**: `ReviewEntry` is now
    ``@dataclass(frozen=True, slots=True)``;
    ``from_dict`` is a regular constructor call (no
    post-hoc attribute mutation), and read-tracking
    flows through a new ``with_access()`` method that
    returns a new instance.
  - **C9**: `TestQualityMixin` and
    `TestRecommendationMixin` are demoted to
    module-level functions in ``_quality`` /
    ``_recommendations``; ``TestingGuideSkill`` becomes
    a thin facade that delegates to them. Behavioural
    surface unchanged for downstream consumers.
  - **SKILL.md `version:` frontmatter drift**: 170
    SKILL.md files were stuck at ``version: 1.9.3``
    while ``plugin.json`` was at 1.9.4. ``update_versions``
    learns to bump the frontmatter ``version:`` (only
    inside the leading YAML block; body code-block
    examples are preserved). All in-tree SKILL.md
    frontmatters synced to 1.9.4.
- **PR #470 fix-pr session** (50 review threads closed):
  - **Cluster A: 37 placeholder modules implemented**
    (~6,931 lines) across six skills:
    - ``leyline:progressive-loading`` (20 modules):
      advanced-patterns, api-patterns, api-review,
      cargo-patterns, document-analysis-patterns,
      git-catchup-patterns, git-patterns, large-reference,
      legacy-python, linux-patterns, log-analysis-patterns,
      macos-patterns, modern-python, performance,
      python-packaging, python-patterns, python-testing,
      rust-review, troubleshooting, windows-patterns
    - ``abstract:skill-authoring`` (7 modules):
      advanced-patterns, authentication, error-handling,
      examples, testing-with-subagents, troubleshooting,
      validation
    - ``abstract:shared-patterns`` (4 modules):
      advanced, creation, editing, troubleshooting
    - ``leyline:evaluation-framework`` (3 modules):
      evaluation-rubric, multi-metric-evaluation-methodology,
      quality-metrics
    - ``imbue:feature-review`` (1 module):
      multi-metric-evaluation-methodology
    - ``leyline:storage-templates`` (1 module):
      storage-patterns
    - ``abstract:skills-eval`` (1 module):
      skill-authoring-best-practices
  - **Cluster B + C: 12 ephemeral docs and reports
    consolidated into this CHANGELOG entry and removed**:
    ``docs/refinement/2026-05-02/`` (7 dimension reports)
    and ``reports/`` (3 cleanup scans plus 2 unbloat
    session logs). Per-finding detail recoverable from
    git history at commit ``a50a9352``.
  - **Cluster D: CHANGELOG entries for the fix-pr
    session** captured under this heading.
  - All 37 implemented modules passed independent
    layer-0 + layer-2 slop scan: zero em dashes outside
    code spans, zero tier-1 banned words, zero banned
    phrases, zero identity leaks, zero hallucinated
    file/function references (every cited path verified
    via ``ls`` / ``head`` before being written into the
    module).
  - Plugin tests post-implementation: leyline 655
    passing, imbue 624 passing, abstract skill-structure
    61 passing.



## [1.9.3] - 2026-04-26

### Added

- **gauntlet ImportError observability**: opt-in stderr
  diagnostic in `precommit_gate.generate_challenge_for_files`
  gated on `GAUNTLET_DEBUG=1`. The function still returns
  `None` silently by default (unchanged graceful-degradation
  contract), but a developer hitting an unexpected import
  failure can now see the cause without instrumenting the
  hook. Two new tests in `test_precommit.py` guard both
  paths (silent without env, diagnostic with env).
- **release-consistency tests** (`plugins/sanctum/tests/test_release_consistency.py`):
  filesystem-walking parity tests that catch real
  ecosystem drift instead of asserting hardcoded fixtures.
  Four invariants: all `plugin.json` versions agree;
  each `pyproject.toml` matches its sibling `plugin.json`;
  every Makefile `find commands/ ... *.md` invocation
  uses `-maxdepth 1`; top-level `commands/*.md` count
  equals `plugin.json.commands.length` for every plugin.
  RED-proof: reverting `-maxdepth 1` in any Makefile
  fails the static check immediately.
- **inclusive-defaults policy**: `docs/inclusive-defaults.md`
  codifies the project rule that features default ON and
  expose `--no-X` opt-out, with nine TRUE-exception
  categories (heavy install, irreversible state, no-default
  value, OS-level state, user-project overrides, per-rule
  consent, full-codebase scans, block-mode enforcement,
  prescriptive modes). Tracks the audit at #445.
- **hookify safe-defaults bundle**: new `--bundle <name>`
  install mode with built-in `safe-defaults` bundle
  shipping six warn-only rules (slop scan, large commits,
  risky git, large file ops, print statements, plan-before-
  large-dispatch). Tests guard the bundle composition so
  any future block-action rule added to safe-defaults will
  fail CI. Run with
  `python3 plugins/hookify/scripts/install_rule.py --bundle safe-defaults`.
- **pensive performance-review skill + command**: new
  `/performance-review` slash command and matching skill detect
  time- and space-complexity hotspots via Python AST. Six
  time-complexity detectors (T1 nested loops over the same
  iterable; T2 list `in` lookup in a loop; T3 `re.compile()`
  in a loop; T4 string `+=` accumulator; T5 unmemoized
  recursion; T6 list comprehension passed to a reducer) and
  three space-complexity detectors (S1 unbounded `.append()`
  in nested loops; S2 list-wrapping a generator inside a
  reducer; S3 per-iteration `.copy()` / `dict()` / `list()`).
  Tier 2 (`gauntlet.treesitter_parser`) and Tier 3
  (`gauntlet.graph.GraphStore`) extend coverage to non-Python
  languages and transitive call-chain severity upgrades when
  gauntlet is installed; sentinel-pattern fallback keeps Tier
  1 working when gauntlet is missing. Implementation lives at
  `plugins/pensive/src/pensive/skills/performance_review.py`
  with 15 BDD-style tests at
  `plugins/pensive/tests/skills/test_performance_review.py`.
  `make demo-performance-review` dogfoods on pensive's own
  source (98 real findings on first run). Full pensive suite:
  368 passed.
- **gauntlet Makefile demo + test targets**: 12 new
  per-command targets (`demo-gauntlet`, `demo-gauntlet-extract`,
  `demo-gauntlet-curate`, `demo-gauntlet-graph`,
  `demo-gauntlet-progress`, `demo-gauntlet-onboard`,
  plus `demo-all`, and matching `test-*` targets). Demos
  are LIVE (e.g. `demo-gauntlet-extract` runs
  `scripts/extractor.py src/gauntlet` and prints real
  knowledge entries dogfooded from gauntlet's own source).
  Per-command test targets use `--no-cov` since they
  exercise a slice rather than the full plugin surface;
  use `make test` for the 85% coverage gate.
  `makefile_dogfooder.py` coverage: 0% → 85%.

### Changed

- **spec-kit speckit-tasks now generates test tasks by
  default**. Previously the wording said "Tests are
  OPTIONAL: only generate test tasks if explicitly
  requested", defaulting away from the project's
  iron-law TDD posture. New default is ON; opt-out via
  `--no-tdd` or explicit spec opt-out for
  spikes/throwaways.
- **sanctum update-docs slop-scan default-ON wording**:
  the scan was already non-blocking by default; the new
  wording says "default ON" not "non-blocking", since the
  latter implied opt-in.
- **per-plugin TRUE-exception callouts**: hookify, oracle,
  egregore, conjure, phantom, imbue, leyline, and pensive
  READMEs (or relevant skill modules) now reference
  `docs/inclusive-defaults.md` and explain why each
  feature stays opt-in.
- **pensive performance-review detector hardening**:
  iteratively suppressed false-positive classes that surfaced
  during dogfooding. T2 (`x in <Name>` membership): string-literal
  LHS, dict/set/string RHS Names tracked module-wide, string-
  returning methods (`.lower`, `.upper`, `.strip`, `.read`, etc.),
  `str`/`bytes`-annotated function params, `.split()`/`.splitlines()`
  iter vars, comprehension generators, Name-to-Name assignment
  propagation. S1 (`.append()` in nested loops): suppresses when
  the target Name is initialized to an empty list in the same
  function (Assign + List, AnnAssign + List, `list()` call). Net
  result on pensive's own source: 98 to 10 total findings
  (-90 percent), HIGH 64 to 2 (-97 percent), MEDIUM 32 to 6
  (-81 percent), zero regressions in 376/376 pensive tests.
  Iron Law followed for every classifier extension: failing
  test first, minimum implementation, all-green verification
  (23 BDD-style tests covering each detector and each
  suppression class).
- **pensive `common_phony` list to frozenset**:
  `plugins/pensive/src/pensive/skills/makefile_review.py` was a
  7-element list scanned inside the per-target loop. Converted
  to `frozenset` for O(1) membership.
- **pensive `unified_review.detect_languages` repo-file scan**:
  `plugins/pensive/src/pensive/skills/unified_review.py` built
  a `set(files)` once outside the per-language loop so the
  per-config-file membership probe is O(1) regardless of
  repository size.
- **pensive `makefile_review` regex hoist**:
  `plugins/pensive/src/pensive/skills/makefile_review.py` had
  `re.compile(...)` inside the per-makefile loop. Hoisted above
  the loop so the static pattern compiles once.
- **pensive `repository_analyzer` materialization removal**:
  `plugins/pensive/src/pensive/analysis/repository_analyzer.py`
  used `len(list(repo_path.rglob(...)))` in two places. Replaced
  with `sum(1 for _ in repo_path.rglob(...))` so the iterator
  is consumed without an intermediate list allocation.

### Fixed

- **sanctum brainstorm SessionStart hook permission**:
  `plugins/sanctum/hooks/brainstorm_session_warn.py` was
  committed with mode 100644 and registered as a direct
  `"type": "command"` hook in `hooks.json`. Without the
  exec bit the kernel returned `EACCES` on every
  SessionStart. Restored mode to 100755 via
  `git update-index --chmod=+x` to match the six sibling
  hooks in the same file.
- **gauntlet precommit_gate Bash PreToolUse traceback**:
  the hook imported `gauntlet.challenges` at module
  scope, which transitively imports `anthropic`. Claude
  Code invokes the hook via system `python3` (no
  `anthropic`), so every `Bash` PreToolUse raised
  `ModuleNotFoundError` before the hook's own
  early-return for non-`git commit` commands. Moved
  `from gauntlet.challenges import ...` inside
  `generate_challenge_for_files()` with
  `try/except ImportError: return None` for graceful
  degradation. All 15 unit tests in
  `tests/unit/test_precommit.py` still pass.
- **gauntlet challenges module-scope anthropic import**:
  closed the same import trap at the source.
  `plugins/gauntlet/src/gauntlet/challenges.py` now
  imports `anthropic` and `TextBlock` lazily inside
  `_generate_problem_variation()` so any caller (not
  just the precommit hook) can import
  `gauntlet.challenges` from a Python interpreter
  lacking `anthropic`. The pre-existing
  `except Exception` already catches `ImportError` and
  falls back to the verbatim YAML problem.
- **command-counting bug across 14 Makefiles + 1 doc
  module**: every per-plugin `make status` target and the
  `sanctum:doc-updates` accuracy-scanning module used
  `find commands/ -name '*.md'` to count slash commands.
  In plugins with modular commands (sanctum's
  `fix-pr-modules/`, `update-plugins/modules/`,
  `pr-review/modules/`) this counted helper sub-files as
  separate commands, reporting `Commands: 46` for sanctum
  (canonical: 19) and `155` for the project (canonical:
  128). Added `-maxdepth 1` to all 15 invocations so the
  count matches `plugin.json.commands.length` exactly.
  Verified: top-level `commands/*.md` count equals
  registered command count for all 23 plugins.
- **README and pensive book doc stale counts** (consequence
  of the command-counting bug above): corrected stale
  skill/command counts and per-plugin catalog rows
  (`abstract` 13→14, `sanctum` 14→18, `imbue` 12→13/4→5,
  `pensive` 13→14/12→13, `gauntlet` 6→7). Headline command
  count fixed from `155` to `128`. Added missing
  `performance-review`, `blast-radius`, `/performance-review`,
  and `/refine-code` rows to `book/src/plugins/pensive.md`.
- **`update_versions.py` CACHE_EXCLUDES missing
  project-local tool/cache dirs**: the script's exclusion
  list omitted `.typecheck-venv`, `.uv-tools`, `.xdg-cache`,
  and `.tools`, so dry-run reported 137 candidate version
  files including dozens inside installed Python packages.
  Added the four missing entries to
  `plugins/sanctum/scripts/update_plugins_modules/constants.py`
  with a regression test
  (`test_cache_excludes_contains_project_local_tool_dirs`).
  Dry-run noise dropped from 137 to 97 files (95 actually
  changed by the 1.9.2 to 1.9.3 bump).

### Notes

- **Correction to release commit `22423bca` message**: the
  commit body says the new ImportError test "guards the
  precommit hook surface when `anthropic` is unavailable
  in the system python3". The test actually patches
  `gauntlet.challenges` (not `anthropic`); a missing
  `anthropic` would surface inside
  `gauntlet.challenges._generate_problem_variation` and is
  caught by a different `except Exception` listed under
  the `Fixed` section above. The test file's own docstring
  is correct; only the commit message overstates the
  trigger.

## [1.9.2] - 2026-04-23

### Added

- **abstract review insight publishing**:
  `post_review_insights.py` parses `/pr-review` and
  `/fix-pr` review markdown and posts each blocker as a
  high-severity `[PR Finding]` Insight discussion (medium
  severity for non-blocking findings). Uses the existing
  InsightRegistry for content-hash dedup with 30-day
  staleness, so re-running on the same review is
  idempotent.
- **abstract discussion enrichment**:
  `discussion_enrichment.py` enriches Phase 6a
  `[Learning]` posts with lens analysis, trend deltas, and
  named failure-mode clusters by running the existing
  analysis lenses against `LEARNINGS.md` and embedding the
  results in the discussion body. Prior Learning posts
  surfaced raw metrics without the corresponding
  recommendations; this closes that loop.
- **sanctum review insights wiring**: `/pr-review` and
  `/fix-pr` now post their findings to GitHub Discussions
  via `post_review_insights.py` after the review/validate
  step succeeds. Default behavior; opt out with
  `--no-insights` for trivial reviews (typo fixes,
  version bumps).

### Changed

- **imbue bounded-reads hook split**: `vow_bounded_reads.py` now matches
  only Read, Grep, and Glob calls.
  A new companion script `vow_bounded_reads_reset.py` handles Write, Edit,
  and MultiEdit: it resets the per-session counter with no budget logic,
  eliminating a Python startup cost on every write during implementation.
- **imbue bounded-reads blocking support**: `vow_bounded_reads.py` now
  respects `VOW_SHADOW_MODE`, matching the pattern of
  `vow_no_ai_attribution.py` and `vow_no_emoji_commits.py`.
  Default (shadow mode on) continues to warn only;
  set `VOW_SHADOW_MODE=0` to block when the read budget is exceeded.

### Fixed

- **abstract synthetic session filter**:
  `aggregate_skill_logs.py` now filters out synthetic
  test sessions when aggregating skill logs, preventing
  fixture data from contaminating Learning post metrics.
- **abstract `_safe_pct` whitespace handling**: order-
  sensitive `.rstrip("%").strip()` returned `0.0` for
  percentage strings with surrounding whitespace
  (`"  40.0%  "`). Swapped to `.strip().rstrip("%")` so
  outer whitespace is removed first. Surfaced by the
  invariant-encoding test pass.
- **imbue vow hook executable bits**: added executable
  permissions to `vow_bounded_reads.py`,
  `vow_bounded_reads_reset.py`,
  `vow_no_ai_attribution.py`, and
  `vow_no_emoji_commits.py` so PreToolUse hooks invoke
  correctly on systems where umask strips `+x`.

## [1.9.1] - 2026-04-20

### Added

- **imbue hard vow hooks**: Three PreToolUse hooks that enforce
  constraints mechanically rather than through willpower.
  `vow_no_emoji_commits.py` blocks emoji in git commit messages.
  `vow_no_ai_attribution.py` blocks AI attribution strings
  ("Co-authored-by: Claude", "Generated by Claude", etc.).
  `vow_bounded_reads.py` warns when discovery read budget (15
  reads per session) is exceeded. All three default to shadow
  mode (warn only); set `VOW_SHADOW_MODE=0` for full blocking.
  Includes 116 unit tests covering all code paths and the
  modern `hookSpecificOutput.permissionDecision` protocol.

### Fixed

- **imbue hook modernization**: Replaced deprecated top-level
  `{"decision": ..., "reason": ...}` output format in three new
  vow hooks with the current `hookSpecificOutput.permissionDecision`
  / `permissionDecisionReason` structure required by Claude Code.
- **imbue test lint**: Added `check=False` to
  `subprocess.run` call in `test_scope_guard_hook.py` to fix
  `PLW1510` ruff warning.

## [1.9.0] - 2026-04-14

### Added

- **invariant-judgment framework**: Cross-cutting detection
  and escalation for design invariant conflicts across 6
  skills in 4 plugins (imbue, pensive, sanctum). When a
  change conflicts with an existing invariant (architecture
  pattern, data structure choice, API contract), the agent
  surfaces three options (preserve, layer, revise) and
  escalates to human judgment rather than silently resolving.
  Includes invariant-encoding test guidance and 30 content
  assertion tests protecting the framework itself.
- **abstract friction-detector**: Detects friction signals
  during execution and graduates recurring patterns into
  declarative rules for session retrospectives and learning
  pipeline automation.
- **imbue vow-enforcement**: Three-layer constraint
  enforcement (soft vows, hard vows, Nen Court external
  validators) that classifies constraints by reliability
  and graduates them when violation rates climb.
- **attune mission-orchestrator modules**: Added
  adaptive-constraints, reflexion-buffer, and trust-tier
  modules for dynamic constraint adjustment and execution
  feedback loops.
- **egregore model-routing module**: Model selection
  routing for the summon skill.
- **attune interactive plan review**: Review loop between
  planning and execution phases. Users approve, request
  revisions, or reject plans before implementation begins.
  Includes feedback collection, plan versioning with diffs,
  context injection for revision prompts, and a 3-round
  iteration governor to prevent unbounded revision cycles.
- **attune war-room**: Prosecution Counsel role that
  stress-tests proposals by probing failure modes, hidden
  costs, and unstated assumptions.
- **leyline additive-bias-defense**: Cross-cutting contract
  that inverts the burden of proof for code additions.
  Every proposed addition must justify its presence against
  scrutiny questions.

### Changed

- **abstract skills-eval**: Consolidated evaluation modules.
  Removed multi-metric-evaluation-methodology, quality-metrics,
  and skill-authoring-best-practices in favor of streamlined
  evaluation-criteria and authoring-checklist modules.
- **conserve context_scanner**: Refactored monolith script
  into a package with separate modules for detection,
  ecosystems, caching, rendering, import graph analysis,
  and CLI. Public API preserved via `__init__.py` re-exports.
- **imbue/leyline/abstract skill modules**: Token optimization
  pass reducing module sizes across red-flags, interactive-auth,
  configuration, and sdk-hook-types modules.

### Fixed

- **sanctum validators**: Restored defensive `try/except
  ImportError` fallback for leyline frontmatter parser.
  Direct import broke tests in environments without leyline
  installed.
- **leyline test_sqlite_graph_base**: Replaced blind
  `pytest.raises(Exception)` with specific exception types
  (`sqlite3.ProgrammingError`, `sqlite3.OperationalError`).

## [1.8.4] - 2026-04-10

### Fixed

- **sanctum hooks**: Replaced broad `except Exception:` in
  `deferred_item_sweep` and `deferred_item_watcher` __main__
  guards with specific exception tuples.
- **cartograph hook**: Added stderr logging to silent
  `except Exception` in `graph_community_refresh`.
- **leyline sem-integration**: Clarified unverified brew
  formula in detection docs. Fixed fallback regex to match
  `async def` functions.

### Added

- **gauntlet tests**: Entry-type filtering and flow sorting
  tests in `test_flows.py`.
- **cartograph tests**: Exception path test for community
  refresh hook.

## [1.8.3] - 2026-04-08

### Added

- **imbue justify**: `/justify` command and skill that
  audits changes for AI additive bias. Scores changes
  on line ratio, new files, test tampering, and new
  abstractions. Enforces Iron Law compliance and weights
  minimal-intervention approaches.

### Changed

- **gauntlet models**: Narrowed difficulty range from
  1-5 to 1-4 across KnowledgeEntry, Challenge, and
  AnswerRecord. Aligns scoring with the four onboarding
  stages.
- **conserve context-map**: Removed `--no-schema` flag
  (schema detection is now always included).
- **pensive blast-radius**: Shell snippet skips dotfiles
  and documents file-type filtering for reduced false
  positives.

### Fixed

- **conserve context_scanner**: Prevented mutation of
  ScanResult during JSON rendering via `_copy_result`.
  Fixed duplicate filename collisions in import graph
  with `setdefault`. Graceful handling of read-only
  filesystems when saving cache.
- **gauntlet incremental**: `_get_staged_files` returns
  empty list on non-zero git exit code instead of
  parsing empty output.
- **gauntlet graph_auto_update**: Moved `logging` import
  to module level instead of inside exception handler.
- **sanctum security_pattern_check**: Early exit after
  first highest-severity match avoids redundant pattern
  evaluation. Broader exception tuple (TypeError,
  AttributeError) in crash handler.
- **leyline supply_chain_check**: Broader exception tuple
  (TypeError, AttributeError) in crash handler.
- **conserve tool_output_summarizer**: Downgraded
  "no session file" log from warning to debug.

## [1.8.2] - 2026-04-05

### Added

- **leyline:sem-integration**: Foundation skill for
  [sem](https://github.com/Ataraxy-Labs/sem) semantic
  diff CLI. Provides detection, install-on-first-use,
  and output normalization with graceful fallback to
  git diff when sem is unavailable.
- **imbue:diff-analysis**: Entity-level diffs via sem
  as primary categorization path.
- **imbue:catchup**: Semantic delta capture with sem
  diff and sem log for entity history.
- **pensive:blast-radius**: Three-tier impact analysis
  (gauntlet graph, sem impact, rg/grep fallback).
- **sanctum:git-workspace-review**: Entity-level summary
  alongside git diff --stat when sem is available.
- **sanctum:commit-messages**: Entity names from sem
  for more precise commit subjects.

## [1.8.1] - 2026-04-03

### Added

- **cartograph plugin**: Codebase visualization through
  Mermaid Chart MCP. Five diagram skills (architecture,
  data-flow, dependency-graph, workflow, class-diagram),
  one command (`/visualize`), and a codebase-explorer agent.

### Fixed

- **hook SDK output format**: Modernized 6 hooks across
  abstract, conserve, gauntlet, and leyline to use the
  `hookSpecificOutput` nested format instead of the
  deprecated flat `{"decision": ...}` pattern. Hooks now
  return empty output for no-op cases instead of
  explicit allow responses.
- **scope-guard noise**: The UserPromptSubmit scope-guard
  hook no longer fires RED ZONE warnings on maintenance
  commands (`/reinstall-all-plugins`, `/update-plugins`,
  `/fix-workflow`, `/catchup`, etc.).
- **supply-chain-check**: Graceful handling of malformed
  blocklist JSON instead of crashing.
- **post-learnings-stop**: Properly parses JSON stdin
  payload instead of discarding it.

### Changed

- **hooks-eval documentation**: Updated return value
  examples to show current `hookSpecificOutput` format.
- **superpowers upstream sync** (v5.0.7): Updated
  integration docs and dependency matrix to reflect
  superpowers v3.4.1 to v5.0.7 evolution (20+ releases).
  Key changes integrated:
  - Added `dispatching-parallel-agents`,
    `using-git-worktrees`, `finishing-a-development-branch`
    to dependency matrix
  - Documented skill consolidation (testing-anti-patterns,
    root-cause-tracing, defense-in-depth,
    condition-based-waiting merged into parent skills)
  - Added inline self-review pattern and SUBAGENT-STOP
    gate awareness to integration docs
  - Fixed deprecated skill references across imbue,
    memory-palace, conserve plugins
  - Updated sanctum integration guide to v1.1.0
- **spec-kit upstream sync** (v0.5.0): Updated spec-kit
  plugin to align with upstream github/spec-kit changes
  (34 releases since v0.0.90). Key changes:
  - Renamed "Non-Functional Requirements" to "Success
    Criteria" across commands and skill modules
  - Added `argument-hint` frontmatter to all 10 spec-kit
    commands for Claude Code skill format compliance
  - Added Assumptions section to spec template structure
  - Updated checklist dimensions terminology

### References

- [Superpowers v5.0.7](https://github.com/obra/superpowers/releases/tag/v5.0.7)
- [Spec-Kit v0.5.0](https://github.com/github/spec-kit/releases/tag/v0.5.0)

## [1.8.0] - 2026-04-01

### Added

- **oracle plugin** (v1.0.0): ONNX Runtime inference
  daemon serving ML models over localhost HTTP.
  Opt-in activation via `/oracle:setup`, isolated
  Python 3.11+ venv managed by `uv`, SessionStart/Stop
  lifecycle hooks. See ADR-0009.
- **gauntlet ML scoring**: `score_answer_quality()` API
  with pluggable Scorer protocol. YamlScorer (default)
  uses heuristic YAML rules; OnnxSidecarScorer upgrades
  automatically when oracle is running. Configurable
  blend weights fall back gracefully when the sidecar
  is unavailable.
- **herald plugin** (v1.0.0): shared notification
  library extracted from egregore. Provides GitHub
  issue alerts and webhook support (Slack, Discord,
  generic). Pure library plugin with no skills or
  commands.
- **tome integration in feature-review**: `--research`
  flag triggers Phase 4.5 (Research Enrichment) which
  dispatches tome's code-search, discourse, papers,
  and TRIZ channel agents in parallel, synthesizes
  findings, and adjusts scoring factors with
  evidence-backed deltas clamped to the Fibonacci
  scale. Tome is an optional dependency;
  feature-review degrades gracefully when
  tome is not installed. Adds 9 new tests covering
  delta calculation, Fibonacci clamping, max-delta
  constraint, evidence thresholds, graceful
  degradation, and channel-factor mapping.
- ADR-0009: Sidecar Service Discovery via Port Files.
  Formalizes port-file discovery, PID tracking,
  localhost binding, health endpoints, and opt-in
  activation for sidecar daemons.
- ADR-0001 updated with herald as an approved
  cross-plugin dependency exception.

### Changed

- Claude Code 2.1.78-2.1.85 compatibility: hook
  conditional `if` field (2.1.85), MCP headersHelper
  server env vars (2.1.85), PreToolUse AskUserQuestion
  support (2.1.85), MCP OAuth RFC 9728 (2.1.85), org
  plugin blocking (2.1.85), OTEL tool_parameters gated
  (2.1.85), `/compact` context exceeded fix (2.1.85),
  PowerShell tool preview (2.1.84), model capability
  env vars (2.1.84), TaskCreated hook (2.1.84),
  WorktreeCreate HTTP hooks (2.1.84), idle-return prompt
  (2.1.84), MCP tool desc 2KB cap (2.1.84), YAML glob
  paths for rules/skills (2.1.84), system-prompt caching
  fix (2.1.84), managed-settings.d/ drop-in (2.1.83),
  CwdChanged/FileChanged hooks (2.1.83), sandbox
  failIfUnavailable (2.1.83), subprocess env scrub
  (2.1.83), agent initialPrompt (2.1.83), plugin
  userConfig (2.1.83), MEMORY.md 25KB limit (2.1.83),
  TaskOutput deprecated (2.1.83), --bare flag (2.1.81),
  --channels preview (2.1.80), rate_limits statusline
  (2.1.80), effort frontmatter for skills (2.1.80),
  source:settings plugins (2.1.80), --console auth
  (2.1.79), StopFailure hook (2.1.78), CLAUDE_PLUGIN_DATA
  (2.1.78), agent effort/maxTurns/disallowedTools (2.1.78)
- Added hook `if` field, StopFailure, TaskCreated,
  CwdChanged/FileChanged, WorktreeCreate HTTP, PreToolUse
  AskUserQuestion to all 4 hook reference files
- Updated abstract model-optimization-guide with
  PowerShell tool, model capability env vars, effort
  frontmatter, agent frontmatter fields, --bare flag
- Updated conserve mecw-principles with /compact fix,
  MCP tool cap, idle-return prompt, system-prompt caching,
  MEMORY.md 25KB limit
- Updated conjure agent-teams spawning-patterns with
  --bare flag, agent initialPrompt, agent frontmatter
  fields, worktree non-git fix
- Updated conjure agent-teams health-monitoring (no new
  entries for 2.1.78-2.1.85 beyond 2.1.77)
- Updated egregore budget with rate_limits statusline
- Updated leyline update-all-plugins with CLAUDE_PLUGIN_DATA,
  multi-dir seed dir, source:settings, managed-settings.d/,
  plugin userConfig, org plugin blocking
- Updated compatibility-features index and recent file
  with 2.1.78-2.1.85 feature timelines (8 versions)
- Claude Code 2.1.77 compatibility: Opus 4.6 output
  tokens default 64k (upper bound 128k), `allowRead`
  sandbox setting, `/copy N`, PreToolUse "allow" bypass
  deny fix (security), compound bash "Always Allow" fix,
  auto-updater memory leak fix, `--resume` truncation
  race fix, Write tool CRLF fix, progress message memory
  growth fix, Agent `resume` parameter removed (use
  SendMessage), SendMessage auto-resumes stopped agents,
  `/fork` renamed to `/branch`, background bash 5GB
  limit, `plugin validate` frontmatter checking,
  macOS startup and `--resume` performance improvements,
  30+ bug fixes
- Updated abstract model-optimization-guide with output
  token limits (64k default, 128k upper bound)
- Updated conserve mecw-principles with progress message
  memory fix and output token impact on compaction
- Added PreToolUse "allow" bypass fix (2.1.77+) to all
  4 hook reference files
- Updated conjure agent-teams spawning-patterns with
  Agent resume removal, stale worktree race fix
- Updated conjure agent-teams health-monitoring with
  SendMessage auto-resume, background bash 5GB limit,
  teammate pane close fix
- Updated leyline update-all-plugins with git-subdir
  cache collision fix, plugin validate improvements,
  headless plugin seed dir fix
- Updated compatibility-features index and recent file
  with full 2.1.77 feature timeline
- Claude Code 2.1.76 compatibility: MCP elicitation
  support (form fields and URL mode), Elicitation and
  ElicitationResult hooks (blockable), PostCompact hook
  (non-blockable), `-n`/`--name` CLI flag,
  `worktree.sparsePaths` for monorepos, `/effort` slash
  command, `feedbackSurveyRate` setting, deferred tools
  schema fix (post-compaction), auto-compaction circuit
  breaker (3 attempts), spurious "Context limit reached"
  fix with `model:` frontmatter on 1M sessions, adaptive
  thinking error fix for non-standard models, Bash `#`
  permission fix, worktree startup performance, background
  agent partial results preserved, model fallback always
  visible, stale worktree cleanup, `--plugin-dir` single
  path change, Remote Control fixes, 20+ additional bug
  fixes
- Added MCP Elicitation/ElicitationResult hooks and
  PostCompact hook to all 4 hook reference files
  (hook-types, sdk-hook-types, capabilities-hooks,
  hook-types-comprehensive)
- Updated abstract model-optimization-guide with `/effort`
  command, model fallback visibility, adaptive thinking
  fix, and context limit fix with `model:` frontmatter
- Updated conserve mecw-principles with deferred tools
  schema fix, auto-compaction circuit breaker, and
  context limit fix on 1M sessions
- Updated conjure agent-teams spawning-patterns with
  `-n`/`--name`, `worktree.sparsePaths`, worktree startup
  performance, stale worktree cleanup, `--plugin-dir`
  single path change
- Updated conjure agent-teams health-monitoring with
  background agent partial results preservation
- Updated leyline update-all-plugins with LSP registration
  fix and `--plugin-dir` single path change
- Updated compatibility-features index and recent file
  with full 2.1.76 feature timeline
- Claude Code 2.1.75 compatibility: 1M context window
  default for Opus 4.6 on Max/Team/Enterprise plans,
  `/color` command, session name on prompt bar, last-
  modified timestamps on memory files, hook source
  display in permission prompts, token estimation
  over-counting fix (premature compaction), Bash `!`
  pipe fix, managed-disabled plugins hidden, async hook
  messages suppressed, macOS startup performance,
  Windows managed settings path removal (breaking change)
- Updated abstract model-optimization-guide with 1M
  context default and `CLAUDE_CODE_DISABLE_1M_CONTEXT`
  opt-out env var
- Updated conserve mecw-principles with 1M context
  default for Max/Team/Enterprise and token estimation
  over-counting fix
- Added hook source display (2.1.75+) and async hook
  message suppression (2.1.75+) to all 4 hook reference
  files (hook-types, sdk-hook-types, capabilities-hooks,
  hook-types-comprehensive)
- Updated conjure agent-teams spawning-patterns with
  `/color` command and session name on prompt bar
- Updated conjure agent-teams health-monitoring with
  agent teams footer hint fix
- Updated egregore summon budget module with token
  estimation fix impact on orchestration sessions
- Updated leyline update-all-plugins with managed-
  disabled plugins fix, corrupted marketplace config
  fix, and Windows managed settings breaking change
- Updated compatibility-features index and recent file
  with full 2.1.75 feature timeline
- Claude Code 2.1.71 compatibility: corrected CronCreate
  auto-expiry from 3 days to 7 days across all plugin
  docs (hook-authoring, hooks-eval, capabilities-hooks,
  hook-types-comprehensive, egregore orchestrator/summon)
- Added `durable` parameter documentation for CronCreate
  (persists tasks to `.claude/scheduled_tasks.json`
  across restarts) in all hook reference files
- Corrected CronCreate parameter name from
  `cron_expression` to `cron` in egregore orchestrator
  and summon skill/budget module
- Expanded CronCreate schema details (jitter behavior,
  REPL-idle firing, off-minute scheduling guidance) in
  hook-authoring hook-types module
- Updated compatibility-features index and recent file
  with full 2.1.71 CronCreate schema and durable
  persistence details
- Claude Code 2.1.72 compatibility: ExitWorktree tool,
  effort levels simplified (max removed), CLAUDE.md
  HTML comments hidden, skill hook double-fire fix,
  parallel tool call cascade fix, prompt cache 12x
  savings, team agent model inheritance, 6 plugin
  marketplace fixes, bash allowlist expansion (lsof,
  pgrep, tput, ss, fd, fdfind), permission rule
  matching fixes, /clear foreground-only behavior,
  CLAUDE_CODE_DISABLE_CRON mid-session stop
- Updated abstract escalation-governance and
  model-optimization-guide with 3-level effort system
- Added ExitWorktree tool docs to all 4 hook reference
  files (hook-types, sdk-hook-types, capabilities-hooks,
  hook-types-comprehensive)
- Added 2.1.72 hooks fixes (double-fire, transcript_path,
  agent prompt, PostToolUse block, async stdin, CLAUDE.md
  comments, parallel cascade) to all 4 hook reference
  files
- Updated conserve clear-context with /clear
  foreground-only behavior note
- Updated conjure agent-teams health-monitoring with
  team agent model inheritance
- Updated conserve mecw-principles with prompt cache
  12x fix
- Updated leyline update-all-plugins with 6 marketplace
  fixes (Azure DevOps URLs, Windows EEXIST, user-scope
  installs, tilde expansion, clone diagnostics,
  marketplace-only fields)

### Removed

- Tier 3 unbloat: deleted 182 dead files (66K lines)
  across 9 plugins (abstract, attune, conjure, conserve,
  egregore, leyline, memory-palace, sanctum, tome) per
  issues #345-#351

### Fixed

- Restored scripts referenced by pre-commit hooks and
  skill definitions that were incorrectly flagged as dead
  code during unbloat (validate_plugin.py,
  abstract_validator.py, hook_validator.py, and others)
- Replaced inline lint suppressions (type: ignore, noqa)
  with proper fixes: `cast()` for type overrides,
  `importlib.util.find_spec()` for import detection,
  `__all__` re-exports for F401, constants for magic
  values, per-file-ignores for structural patterns
- Fixed script permissions: 0755 for files with shebangs,
  removed executable bit from non-executable modules

## [1.7.2] - 2026-03-27

### Added

- Session-replay skill and command in scribe: converts
  Claude Code and Codex session JSONL files into
  GIF/MP4/WebM replays via VHS tape generation
- Supply chain security in leyline: `supply-chain-advisory`
  skill, `supply_chain_check` SessionStart hook, and
  `make supply-chain-scan` target for detecting known
  compromised package versions in lockfiles
- Known-bad-versions blocklist (`known-bad-versions.json`)
  with LiteLLM 1.82.7/1.82.8 credential stealer entry
- Phantom plugin registered in marketplace.json and added
  to api-overview.md, domain-specialists.md book page

### Fixed

- Removed dead `ConservationValidator` import and mock
  fixture from conserve test conftest
- Converted abstract `meta-architect` and `skill-auditor`
  agent definitions from JSON to required markdown format
- Closed unclosed command substitution in release CI
  heredoc

## [1.7.1] - 2026-03-25

### Changed

- Skill frontmatter descriptions expanded across attune,
  tome, leyline, egregore, pensive, and phantom plugins
  for better Claude Code matching and discoverability
- Added "When To Use" and "When NOT To Use" sections to
  15 skills that lacked usage guidance (content-sanitization,
  deferred-capture, markdown-formatting, stewardship,
  quality-gate, computer-control, metacognitive-self-mod,
  and all six tome research skills)
- Normalized heading case from "When to Use" to
  "When To Use" across damage-control, utility,
  tiered-audit, and computer-control skills

### Fixed

- pytest `norecursedirs` added to root `pyproject.toml` to
  prevent plugin conftest.py import conflicts when running
  top-level tests
- `scripts/fix_descriptions.py` now detects embedded
  `Triggers:` patterns in skill descriptions alongside
  existing custom description and truncated "DO NOT."
  checks

## [1.7.0] - 2026-03-21

### Added

- ADR-0001 amendment: `abstract` declared as a second
  intentional cross-plugin dependency alongside leyline,
  with the same try/except ImportError guard requirements
- Shell metacharacter rejection in conserve
  `permission_request.py`: commands containing `;`, `|`,
  `&&`, backticks, or `$()` are never auto-approved,
  preventing bypass via `ls; dangerous_command`
- Inlined-copy sync notice in `scripts/shared/json_utils.sh`
  listing the five plugin hooks that inline these functions
- New tests for conserve `growth_analyzer.py` and
  `permission_request.py` hooks

### Changed

- Egregore `learning.py`: replaced floating-point
  `success_rate` field with integer `success_count` and a
  computed property to prevent cumulative drift; includes
  backward-compatible deserialization from the old format
- Conserve `growth_analyzer.py`: all return paths in
  `estimate_turns_to_violation` now return `float` for
  type consistency
- All six `deferred_capture.py` wrappers (abstract, attune,
  egregore, imbue, pensive, sanctum) now guard their leyline
  import with try/except ImportError and exit with a message
  when leyline is absent
- Leyline `auto-star-repo.sh` emits SessionStart JSON with
  `hookSpecificOutput` fields instead of raw text, including
  opt-out and fallback paths
- Shell hooks in conserve and imbue updated to return
  SessionStart JSON with `additionalContext` field
- `json_utils.sh` `escape_for_json` uses `jq -Rs 'rtrimstr'`
  instead of the fragile `.[:-1] // ""` slice

### Fixed

- Growth analyzer `estimate_turns_to_violation` returned
  `int` on some code paths and `float` on others; all paths
  now return `float`

## [1.6.7] - 2026-03-19

### Added

- Invisible text injection detection in leyline:
  identifies hidden Unicode characters and zero-width
  sequences in external content
- Dorodango polishing workflow in attune: iterative
  refinement cycle for project artifacts
- Spec review loop and unit decomposition teaching in
  attune: structured feedback for specifications with
  unit-level breakdown guidance
- Cheapest-capable model selection heuristic in conjure:
  routes delegation tasks to the most cost-effective
  model that meets capability requirements
- Mandatory file structure section in attune planning:
  implementation plans now require explicit directory
  and file layout
- Deferred-item capture system in sanctum: PostToolUse
  watcher detects deferred items from skill output,
  Stop hook sweeps the session ledger and files GitHub
  issues via `deferred_capture.py`
- Deferred-capture contract skill in leyline: defines
  the CLI interface, issue template, and label taxonomy
  that all plugin capture wrappers implement
- Per-plugin `deferred_capture.py` wrappers for attune,
  conserve, egregore, imbue, and pensive, each routing
  to the sanctum reference implementation
- Makefile `deferred-capture-test` target for running
  the deferred-capture test suite

### Fixed

- PR review findings from #283 and #292: formatting
  fixes in test files, corrected Brooks's Law threshold
  assertions, removed duplicate verdict calculation code
- Tiered audit skill: added table of contents and
  verification steps for each tier

## [1.6.6] - 2026-03-16

### Added

- Parallel work item execution via git worktrees in
  egregore, with independence detection and
  configurable concurrency (`max_concurrent_worktrees`)
- Parallel pipeline stages in egregore quality gate:
  dependency-graph scheduling splits steps into waves
  that run concurrently
- Agent specialization in egregore: reviewer,
  documenter, and tester specialists accumulate context
  across sessions
- Cross-item learning in egregore: decision log
  analysis extracts reusable patterns (tech stack,
  failure modes, architecture) with success rate
  tracking
- Multi-repository support in egregore via
  `RepoRegistry` for routing work items across repos
- GitHub Discussions publishing in egregore for
  discoveries, insights, and retrospectives with
  rate limiting
- Output contracts for agent dispatch: bloat-auditor
  and code-reviewer agents now declare required output
  sections, minimum evidence counts, and strictness
  levels validated by proof-of-work
- Tiered audit skill in pensive: three-tier escalation
  model (git history, targeted, full codebase) that
  defaults to Tier 1 and requires approval for Tier 3
- UserPromptSubmit hook in egregore: lets users
  interact with running orchestrator sessions without
  breaking the pipeline loop
- Self-healing heartbeat cron in egregore: detects
  stalled pipelines every 5 minutes and re-enters the
  orchestration loop automatically
- New modules in conserve context-optimization:
  findings-format, memory-tiers, session-routing
- New modules in imbue proof-of-work: output-contracts,
  retry-protocol
- Integration tests for egregore hook `main()` entry
  points
- Pytest markers (`unit`, `integration`) in egregore
  and scribe `pyproject.toml`
- Missing YAML dependency test in scribe
  `test_pattern_loader.py`

### Fixed

- Webhook URL scheme validation in egregore to prevent
  SSRF (only `https://` allowed)
- YAML import guard and encoding parameter in hookify
  `pattern_loader`
- Merkle sealed-node verification strengthened in
  conjure and sanctum
- Manifest collision handling, forward-compatibility,
  and history field fixes in egregore

### Changed

- Egregore manifest utilities: extract `get_items()`
  helper and `ACTIVE_STATUSES` constant to support both
  `work_items` and `items` keys
- Egregore orchestrator checks pending items (not just
  active) before allowing exit
- Plan-before-large-dispatch rule reformatted with
  80-char wrapping and tiered audit preference
- Egregore README: replace roadmap with documentation
  of implemented features (parallel execution, agent
  specialization, cross-item learning, multi-repo,
  Discussions publishing)
- 80-char prose wrapping applied across book content,
  plugin READMEs, and reference documentation

### Removed

- Duplicate tests in hookify `test_rule_suggester.py`

## [1.6.5] - 2026-03-16

### Added

- Six Rust review checks in pensive rust-review skill:
  silent-returns, collection-types, sql-injection,
  cfg-test-misuse, error-messages, duplicate-validators
- Shared CLI scaffolding module (`cli_scaffold.py`) in
  abstract, extracted from five wrapper scripts
- Tasks API mode test coverage in abstract

### Changed

- O(n) session chain traversal in memory-palace
  session history (was O(n^2) linked-list walk)

### Fixed

- PYTHONPATH in pensive pytest config so tests
  resolve plugin imports correctly
- `tool_result` content counting in conserve context
  warning hook and `json.loads` guards in conjure
  war room persistence

## [1.6.4] - 2026-03-15

### Added

- ERC-8004 behavioral contract verification command
  (`/verify-plugin`) in leyline for querying on-chain
  plugin trust scores
- Star prompt SessionStart hook in leyline that asks
  users if they want to star anthropics/claude-code
  (opt-out via CLAUDE_NIGHT_MARKET_NO_STAR_PROMPT=1)
- Remote-control/headless subagent hang warnings in
  sanctum do-issue parallel-execution and
  troubleshooting modules with upstream bug references

### Changed

- Alphabetize leyline skill listing in openpackage.yml
  and register newly added skills (content-sanitization,
  damage-control, markdown-formatting, stewardship)

## [1.6.3] - 2026-03-15

### Added

- Tooling reflection step (Step 6.7) in sanctum fix-pr
  completion workflow for posting night-market
  observations to GitHub Discussions
- Tooling reflection section in sanctum do-issue
  completion module with Discussions routing
- Star History chart and "Powered by Night Market"
  badge in README
- BDD tests for conserve context_warning session
  discovery and content counting helpers

### Changed

- Update context window defaults from 200K to 1M
  for Opus 4.6 GA across conserve plugin
- Marketplace schema: promote version and description
  to top-level fields with `$schema` URL
- Workflow-improvement skill: route tooling learnings
  to GitHub Discussions instead of local memory palace
- Refactor conserve context_warning: extract
  `_find_current_session`, `_resolve_session_file`,
  and `_count_content` helpers from monolithic
  estimator function
- Replace `@lru_cache` global with instance-scoped
  caching in sanctum security pattern check hook
- Line-wrap fixes in sanctum post-implementation
  policy and security pattern check hooks

### Fixed

- Use `datetime.timezone.utc` instead of
  `datetime.UTC` for Python 3.9 compatibility
- Dynamic repo detection for Discussions posting
  in abstract plugin (no longer hardcoded)
- Add cache directory exclusions to 26 `find`
  commands across 6 plugins to prevent scanning
  `.venv`, `__pycache__`, `node_modules`, `.git`

### Removed

- Dead code cleanup across 6 plugins: 6K+ lines
  removed in three refactoring waves, including
  unused dependencies and stale test files

## [1.6.2] - 2026-03-11

### Added

- Five stewardship virtues (Care, Curiosity, Humility,
  Diligence, Foresight) connecting Claude's trained
  character dispositions to engineering practices in
  leyline stewardship skill with one module per virtue
  plus reflection template
- Virtue-grounded rule messages in hookify: reason-first
  openings that explain WHY before WHAT, each tagged
  with the virtue it expresses
- Disposition preambles in imbue proof-of-work and
  scope-guard skills linking enforcement to underlying
  virtues
- Virtue practice as sixth health dimension in
  `/stewardship-health` command
- Stewardship tracker `virtue` parameter for
  virtue-aligned action recording

## [1.6.1] - 2026-03-10

### Changed

- Bump all plugin versions to 1.6.1

## [1.6.0] - 2026-03-08

### Added

- Tiered plugin review workflow in abstract plugin:
  `/plugin-review --tier branch|pr|release` with
  dependency-aware scoping via
  `docs/plugin-dependencies.json`. Branch tier runs
  quick quality gates; PR tier adds skills-eval,
  hooks-eval, test-review, bloat-scan scoring; release
  tier audits all 17 plugins with plan mode dispatch.
  `/update-plugins` triggers it as Phase 2.
- Plugin dependency map generator script
  (`scripts/generate_dependency_map.py`) scanning
  Makefile includes, pyproject.toml deps, and Python
  imports to produce `docs/plugin-dependencies.json`
- Egregore plugin: autonomous agent orchestrator for
  full development lifecycles with session budget
  management, crash recovery, and watchdog monitoring
- `CLAUDE_CODE_PLUGIN_GIT_TIMEOUT_MS` documentation in
  leyline reinstall/update plugin commands for
  troubleshooting slow git operations (2.1.51)
- npm registry plugin installation notes in leyline
  reinstall command (2.1.51)
- Workspace trust security note for `statusLine` and
  `fileSuggestion` hook commands across 4 hook reference
  files (hook-types skill, sdk-hook-types skill,
  capabilities-hooks reference,
  hook-types-comprehensive example) (2.1.51)
- Tool result disk persistence threshold (50K chars)
  documentation in conserve context-optimization
  mecw-principles module (2.1.51)
- Managed settings documentation (macOS plist, Windows
  Registry) with full precedence hierarchy and
  managed-only settings reference (2.1.51)
- Account environment variables documentation
  (`CLAUDE_CODE_ACCOUNT_UUID`, `CLAUDE_CODE_USER_EMAIL`,
  `CLAUDE_CODE_ORGANIZATION_UUID`) for SDK callers in
  conjure delegation docs (2.1.51)
- Bulk agent kill (ctrl+f) aggregate notification note
  in conjure agent-teams spawning-patterns module
  (2.1.53)
- Subagent task state release note in conserve
  subagent-coordination module (2.1.59)
- Auto-memory layer comparison update in memory-palace
  README (2.1.59, replaces "Native Memory 2.1.32+"
  with "Auto-Memory 2.1.59+")
- HTTP hooks reference in hook-types skill,
  sdk-hook-types skill, and capabilities-hooks book
  reference (2.1.63)
- Memory leak fixes (12+ sites) note in conserve
  subagent-coordination module (2.1.63)
- `ENABLE_CLAUDEAI_MCP_SERVERS=false` opt-out in
  conserve mcp-subagents module (2.1.63)
- Teammate memory management note in conjure
  agent-teams health-monitoring module (2.1.63)
- Opus 4.6 medium effort default, "ultrathink" keyword,
  and Opus 4/4.1 removal in escalation-governance skill
  and model-optimization-guide (2.1.68)
- `${CLAUDE_SKILL_DIR}` variable and description colon
  fix documentation in skill-authoring SKILL.md (2.1.69)
- Hook event field enrichment (`agent_id`, `agent_type`,
  `worktree`) across 4 hook reference files:
  hook-types skill, sdk-hook-types skill,
  capabilities-hooks reference,
  hook-types-comprehensive example (2.1.69)
- TeammateIdle/TaskCompleted `continue: false` teammate
  shutdown in conjure health-monitoring module and all
  4 hook reference files (2.1.69)
- WorktreeCreate/WorktreeRemove plugin hook fix note
  across 4 hook reference files (2.1.69)
- `/reload-plugins` command reference in leyline
  update-all-plugins command (2.1.69)
- Sonnet 4.5 → 4.6 migration note in
  escalation-governance skill and
  model-optimization-guide (2.1.69)
- Explicit `model:` field added to 10 agent definitions
  across 6 plugins (pensive, spec-kit, imbue,
  memory-palace, egregore, conserve) to prevent
  silent model inheritance from parent session
- Fixed non-standard `model_preference: default` field
  in egregore sentinel and conserve continuation-agent
  to use proper `model: haiku` / `model: inherit`
- Cron scheduling tools (`CronCreate`, `CronList`,
  `CronDelete`) and bash auto-approval expansion
  (`fmt`, `comm`, `cmp`, `numfmt`, `expr`, `test`,
  `printf`, `getconf`, `seq`, `tsort`, `pr`) across 4
  hook reference files: hook-types skill, sdk-hook-types
  skill, capabilities-hooks reference,
  hook-types-comprehensive example (2.1.71)
- Heredoc permission fix note across 4 hook reference
  files (2.1.71)
- Background agent notification fix and `--print` team
  agent hang fix in conjure health-monitoring
  module (2.1.71)
- Read tool image overflow fix in conserve
  context-optimization mecw-principles module (2.1.71)
- `/plugin uninstall` team safety note in leyline
  update-all-plugins command (2.1.71)
- Egregore `/loop` integration: in-session rate limit
  recovery via CronCreate (replaces exit-and-watchdog
  pattern), progress pulse via `/loop 5m /egregore:status`,
  CronCreate/CronList/CronDelete added to orchestrator
  tools (2.1.71)
- Moved `/loop`, voice:pushToTalk, stdin freeze, plugin
  installation fix, MCP server dedup, and startup
  performance fixes from 2.1.69 to 2.1.71 in
  compatibility tracker (version correction)
- Compaction image preservation and resume token savings
  (~600 tokens) in conserve context-optimization
  mecw-principles module (2.1.70)
- Effort parameter Bedrock fix note in
  escalation-governance skill (2.1.70)
- Plugin installation status accuracy note in leyline
  update-all-plugins command (2.1.70)

### Changed

- Updated escalation-governance effort control table
  to reflect medium as default effort (2.1.68)
- Updated model-optimization-guide effort controls
  section with medium default and ultrathink (2.1.68)
- Updated hook event version annotations for
  WorktreeCreate/WorktreeRemove (2.1.49+ to 2.1.50+)
  across 7 files (hook validator, frontmatter parser,
  hook-types skill, sdk-hook-types skill,
  capabilities-hooks reference,
  hook-types-comprehensive example, test suite)
- Added WorktreeCreate/WorktreeRemove input data schemas
  and behavioral documentation (command-only, stdout path
  output, no matchers, no blocking for Remove)

## [1.5.7] - 2026-03-06

### Added

- `STEWARDSHIP.md` manifesto with five principles drawn from
  biblical stewardship, Boy Scout Rule, Peter Block, Kaizen,
  and Seventh Generation thinking
- Per-plugin stewardship sections in all 16 plugin READMEs
  with plugin-specific improvement opportunities
- `leyline:stewardship` cross-cutting skill with principles,
  layer-specific guidance, and decision heuristics
- Stewardship action tracker
  (`plugins/leyline/scripts/stewardship_tracker.py`) with
  JSONL append-only logging
- Plugin health dimensions script
  (`plugins/leyline/scripts/plugin_health.py`) measuring
  documentation freshness, test coverage, code quality,
  contributor friendliness, and improvement velocity
- `/stewardship-health` command (imbue) for per-plugin and
  ecosystem-wide health display
- Campsite check hookify rule
  (`plugins/hookify/skills/rule-catalog/rules/stewardship/`)
  surfacing 1-2 improvement suggestions on session completion
- Stewardship context in sanctum `verify_workflow_complete`
  hook and abstract `homeostatic_monitor`
- Tests for stewardship tracker and plugin health scripts

### Changed

- Updated imbue and leyline `plugin.json` with stewardship
  skill and command registrations
- Python 3.9 compatibility fixes in abstract hooks, scripts,
  and memory-palace source modules

## [1.5.6] - 2026-03-05

### Added

- Shared test plan injection module for sanctum
  (`commands/shared/test-plan-injection.md`) with
  detection, generation, and injection logic
- Test plan injection step in `/fix-pr` (step 6.5b)
  and `/pr-review` (step 17.5) workflows
- 627-line BDD test suite for test plan injection
  covering detection patterns, generation templates,
  and cross-reference validation
- Educational insights in PR review findings
  (sanctum, pensive)
- GitHub Discussions publishing wired into war-room
  (Phase 8), scope-guard (deferral linking), and
  knowledge-intake (Step 7 promotion for score 80+)
- `tech-tutorial` skill for scribe with 3 modules
  (planning, drafting, refinement)
- `damage-control` skill for leyline (crash recovery,
  context overflow, merge conflict resolution)
- 93 placeholder Makefile targets across 9 plugins
- Python 3.9 compatibility CI workflow
- `--dry-run` flag for abstract wrapper_generator
- Stop-word filtering for abstract find_similar

### Changed

- Modularized `makefile_dogfooder.py` into dogfooder
  package (abstract)
- Raised abstract test coverage target to 90%

## [1.5.5] - 2026-03-04

### Added

- Code execution risk detection for memory-palace safety
  checks (YAML deserialization, eval/exec injection,
  os.system, subprocess shell=True, dunder traversal)
  with backtick-aware filtering
- Importance-weighted decay floors for knowledge entries
  (constitutional 0.5, architectural 0.4, significant
  0.3, standard 0.1, ephemeral 0.0)
- Content sanitization hook for leyline (two-tier threat
  detection with prompt injection prevention)
- Configurable complexity/confidence thresholds for
  hookify rule suggestions
- Tool-type detection in hookify event mapping (Bash
  subcommand classification, WebFetch/WebSearch
  identification)
- Importance score field on ReviewEntry with room-type
  defaults (decisions: 70, others: 40)
- Constitutional entry exclusion from stale entry lists
  in decay model
- Pinned learnings preservation across LEARNINGS.md
  regeneration in abstract aggregate script
- Expanded GitHub Discussions fetch from 5 to 10 results
  in leyline session-start hook
- Shared `leyline:markdown-formatting` skill with hybrid
  wrapping rules (80 chars, sentence-boundary preference)
  and structural conventions (ATX headings, blank lines
  around headings/lists, reference-style links)
- New `.claude/rules/markdown-formatting.md` rule for
  enforcing formatting during documentation generation
- Prune-check tests for memory-palace palace manager
  (stale entry, duplicate, low-quality detection)
- Leyline Makefile `demo-formatting` target for skill
  structure validation
- 56 integration tests for sanctum
  session_complete_notify hook (platform mocking, state
  management, deduplication layers)

### Fixed

- Replaced inline `__import__("datetime").timedelta` with
  proper import in `palace_manager.py`
- D413 and PLR2004 lint violations in
  session_complete_notify.py (missing blank line after
  docstring section, magic number constants)

### Changed

- Updated scribe doc-generator generation-guidelines with
  line wrapping section
- Updated sanctum directory-style-rules shared rules with
  formatting conventions
- Updated sanctum update-readme, tutorial-updates, and
  doc-consolidation skills with formatting references
- Updated slop-scan-for-docs rule to include line length
  verification as first post-write check

## [1.5.4] - 2026-03-03

### Added

- Session lifecycle hooks for memory-palace (session history tracking)
- Audit trail module for conjure war room persistence
- Italian (it) and Portuguese (pt) language patterns for scribe slop detection
- New test suites: CLI framework, skill tools, utils extended, wrapper base (abstract)

### Changed

- Improved tasks manager base with updated unit tests (abstract)
- Enhanced rule suggester with updated tests (hookify)
- Refined review analyst agent and proof enforcement hook (imbue)
- Updated code reviewer, architecture reviewer, and code refiner agents (pensive)
- Improved PR agent and meta evaluation script (sanctum)
- Enhanced pattern loader with i18n test coverage (scribe)
- Updated speckit orchestrator skill (spec-kit)
- Expanded book reference documentation for capabilities, agents, and skills

### Fixed

- Web research handler test updates (memory-palace)
- Conftest improvements for conserve and imbue test suites
- Memory-palace hooks.json configuration update

## [1.5.3] - 2026-03-02

### Changed

- **Context warning hook delegates instead of wrapping up** (conserve) - EMERGENCY alerts now direct Claude to invoke `Skill(conserve:clear-context)` and chain to a continuation agent rather than stopping work. Recommendations changed from "summarize remaining tasks" to "delegate via continuation."
- **Tail-based context estimation** (conserve) - `estimate_context_from_session()` reads only the last 800KB of a JSONL session file and counts actual content text. The previous file-size approach over-reported context usage on long sessions with compressed history.
- **Dash-convention project directory resolution** (conserve) - Replaced MD5-hash-based directory naming with Claude Code's actual convention (`/home/user/project` becomes `-home-user-project`). The old hash approach never matched real session directories.
- **Continuation agent chaining protocol** (conserve) - Agent instructions now state: ignore "wrap up" signals from the context warning hook; chain to another continuation agent at 80% context instead of stopping.

## [1.5.1] - 2026-02-27

### Added

- **Content assertion levels framework** (L1/L2/L3) for testing execution markdown
  - `leyline:testing-quality-standards/modules/content-assertion-levels.md` - canonical taxonomy
  - `sanctum:test-updates/modules/content-test-discovery.md` - execution markdown detection
  - `sanctum:test-updates/modules/generation/content-test-templates.md` - BDD scaffolding
  - `pensive:test-review/modules/content-assertion-quality.md` - review scoring dimension
- Claude Code 2.1.49-2.1.63 compatibility entries in abstract docs
- 35 content assertion tests across leyline (8), conserve (included in 143), abstract (6), sanctum (15), pensive (6)
- 14 tests for enriched update-plugins output (TestReadModuleDescription, TestPrintModuleIssuesEnriched)

### Changed

- Enrich update-plugins orphaned module output with inline descriptions
- Split update-plugins command doc from 397 to 91 lines + 3 on-demand modules
- Wire ci-integration, config-file, progress-indicators into scribe slop-detector
- Iron Law enforcement now recognizes execution markdown as code (imbue)
- Test discovery reclassifies execution markdown from Low to High/Medium priority (sanctum)
- Scribe agents updated to claude-sonnet-4-6 model ID

### Fixed

- Invalid JSON code block in hook-authoring skill (removed // comments)
- Conjure bridge truncation limit corrected (100k to 50k chars)

## [1.5.0] - 2026-02-26

### Changed

- **Cross-plugin skill consolidation** - Merged 7 redundant skills into parent skills as modules, eliminated 6 commands, and consolidated 2 hooks. Net reduction: ~7,200 lines removed across 90 files.
  - `fpf-review` → `pensive:architecture-review/fpf-methodology` module
  - `evidence-logging` → `imbue:proof-of-work/evidence-logging` module
  - `damage-control` → `leyline:error-patterns/agent-damage-control` module
  - `optimizing-large-skills` → `abstract:modular-skills/optimization-techniques` module
  - `makefile-dogfooder` → `pensive:makefile-review/plugin-dogfood-checks` module
  - `performance-optimization` → `leyline:progressive-loading/performance-budgeting` module
  - `mecw-patterns` → `conserve:context-optimization/mecw-theory` module

- **Command consolidation** - Removed 6 duplicate or overlapping commands:
  - `/estimate-tokens` merged into `/context-report`
  - `/analyze-growth` merged into `/bloat-scan`
  - `/cleanup` merged into `/unbloat`
  - `/update-readme` merged into `/update-docs`
  - `/analyze-hook` merged into `/validate-hook`
  - `/skill-logs` removed (namespace collision with memory-palace)
  - `/doc-verify` and `/slop-scan` removed (agent-only, no command wrapper needed)
  - `/feature-review` removed (merged into `imbue:scope-guard`)

- **Hook consolidation** - Merged 4 hooks into 1:
  - `web_content_processor.py` + `research_storage_prompt.py` → `web_research_handler.py` (memory-palace)
  - `skill_tracker_pre.py` + `skill_tracker_post.py` removed (duplicate of abstract's canonical tracking)

- **Cross-plugin delegation** - attune skills now delegate to spec-kit rather than duplicating:
  - `attune:project-specification` delegates to `spec-kit:spec-writing`
  - `attune:project-planning` delegates to `spec-kit:task-planning`

- **Plan-before-dispatch rule** - Added enforcement requiring `EnterPlanMode` before dispatching 4+ parallel agents. Documented in `parallel-execution.md` and enforced via hookify rule.

## [1.4.5] - 2026-02-23

### Added

- **Rules evaluation skill** (abstract): `rules-eval` skill and `/rules-eval` command validate Claude Code rules in `.claude/rules/` directories for YAML frontmatter, glob pattern quality, content metrics, and organization patterns
- **Daily learning aggregation hook** (abstract): `aggregate_learnings_daily.py` UserPromptSubmit hook runs on a 24h cadence to generate LEARNINGS.md, then chains to `auto_promote_learnings.py` for severity-based GitHub Issue creation (score > 5.0) or Discussion posting (score 2.0–5.0)
- **Research storage prompt** (memory-palace): PostToolUse hook detects WebSearch usage and prompts user to store findings via `memory-palace:knowledge-intake` skill

### Fixed

- **Mermaid rendering in mdbook**: CDN-based mermaid.js initialization so diagrams render in the published book
- **Sanctum 6-complete modularization**: split 26KB hub into slim hub + 6 sub-modules for on-demand loading
- **Shared CACHE_EXCLUDES**: extract duplicate exclude lists into `update_plugins_modules/constants.py`
- **Skill frontmatter cleanup**: improved pytest-config description and verification steps

## [1.4.4] - 2026-02-19

### Added

- **GitHub Discussions as agent collective memory**: Cross-session decision retrieval and knowledge sharing via GitHub Discussions GraphQL API
  - **Discussion CRUD operations** (leyline): `command-mapping.md` extended with create, comment, search, mark-as-answer, get, update, and list-by-category GraphQL templates; GitHub-only with graceful degradation for GitLab/Bitbucket
  - **Discussion category templates**: `.github/DISCUSSION_TEMPLATE/` with 4 structured forms: decisions (announcement), deliberations (open), learnings (retrospective), knowledge (Q&A)
  - **War room discussion publishing** (attune): `discussion-publishing` module publishes completed deliberations to a "Decisions" Discussion after user approval; checks for prior decisions to avoid duplicates
  - **Session-start discussion retrieval** (leyline): `fetch-recent-discussions.sh` SessionStart hook queries the 5 most recent Decisions discussions via a bounded GraphQL query (3s timeout, <600 tokens)
  - **Knowledge promotion to Discussions** (memory-palace): `discussion-promotion` module promotes evergreen corpus entries to a "Knowledge" Discussion category; supports both create and update flows
  - **Scope-guard discussion linking** (imbue): `github-integration.md` extended with optional Step 4 that creates a companion Discussion with full scoring breakdown when deferring features

### Fixed

- **Minister playbook broken CLI commands** (minister): Replaced non-functional `gh discussion create/comment/list` CLI calls with working GraphQL mutations in `github-program-rituals.md` and `release-train-health.md`

### Changed

- **TDD gate relaxed for markdown modules** (imbue): `tdd_bdd_gate.py` no longer gates `.md` files in `modules/` and `commands/` directories; these are agent instruction documents tested by `abstract:skills-eval`, not pytest. `SKILL.md` files remain gated.

- **Claude Code compatibility updates 2.1.41–2.1.47** (abstract, conserve, sanctum, conjure, leyline, scribe): Documented 7 new Claude Code releases:
  - 2.1.47: `last_assistant_message` hook field, background agent transcript fix, parallel file write resilience, plan mode compaction fix, bash permission validation, concurrent agent streaming fix, memory improvements, Edit tool unicode fix, LSP gitignore filter
  - 2.1.46: Claude.ai MCP connectors, macOS orphan process fix
  - 2.1.45: Sonnet 4.6, plugin hot-loading, subagent skill compaction fix, background agent crash fix, SDK rate limit types
  - 2.1.44: ENAMETOOLONG fix, auth refresh fix
  - 2.1.43: AWS auth timeout, agents dir warning fix, structured-outputs header fix
  - 2.1.42: Deferred schema init, prompt cache improvement, /resume interrupt title fix
  - 2.1.41: `claude auth` CLI, `/rename` auto-name, streaming notifications, plan mode tick fix, permission rule refresh

- **Agent worktree isolation** (abstract, attune, conserve, pensive, sanctum, spec-kit): Added `isolation: worktree` frontmatter to 6 agents: skill-improver, project-implementer, unbloat-remediator, code-refiner, dependency-updater, workflow-improvement-implementer. Documented worktree isolation patterns in conjure agent-teams, delegation-core, conserve subagent-coordination, and sanctum parallel-execution.

- **Agent background execution** (conserve, scribe): Added `background: true` to 4 agents: ai-hygiene-auditor, bloat-auditor, doc-verifier, slop-hunter. Documented background agent MCP restriction (background agents cannot use MCP tools).

- **Learnings-to-Discussions pipeline** (abstract): `aggregate-logs` command extended with Phase 6a (post learnings to Discussions) and linked to new `/promote-discussions` command (Phase 6c).

- **Configuration change audit hook** (sanctum): `config_change_audit.py` ConfigChange hook logs all settings mutations (user, project, local, policy, skills) to stderr for security audit trail; observe-only, never blocks changes.

## [1.4.3] - 2026-02-15

### Added

- **Self-adapting skill system** (abstract) - Closed-loop homeostatic monitoring with 6 components:
  - `homeostatic_monitor.py` PostToolUse hook reads stability gap metrics from memory-palace and queues degrading skills for improvement
  - `improvement_queue.py` module with flag/trigger logic (3+ flags auto-triggers skill-improver agent)
  - `skill_versioning.py` manages YAML frontmatter versions on skill modifications
  - `experience_library.py` stores successful execution trajectories for future skill context
  - `rollback_reviewer.py` creates human-gated GitHub issues when skill regressions are detected
  - Evaluation window tracks next 10 executions after improvement to detect regressions

### Fixed

- **Continuation agent task duplication** (conserve) - Agents spawned via `Task` tool no longer create duplicate task list entries when resuming from session state checkpoints
- **Benchmark pytest marker** (sanctum) - Registered `benchmark` marker in `pyproject.toml` to eliminate `PytestUnknownMarkWarning`

## [1.4.2] - 2026-02-11

### Added

- **Mission orchestrator** (attune) - `/attune:mission` command and `mission-orchestrator` skill wrap the full brainstorm→specify→plan→execute lifecycle into a single resumable command with artifact-based state detection, phase routing, and session recovery via `leyline:damage-control`

- **Damage control** (leyline) - `damage-control` skill provides agent-level error recovery for multi-agent coordination, covering crash recovery, context overflow, and merge conflict resolution

- **Risk classification** (leyline) - `risk-classification` skill implements 4-tier inline risk routing (GREEN/YELLOW/RED/CRITICAL) with heuristic matching for low-risk tasks and war-room-checkpoint escalation for high-risk decisions

- **Agent teams coordination** (conjure) - New `crew-roles` module defines agent role taxonomy and `health-monitoring` module adds health checks for multi-agent workflows

### Fixed

- **Python 3.9 compatibility** (memory-palace) - Lowered hooks `requires-python` from `>=3.10` to `>=3.9` and updated mypy/ruff targets to match macOS system Python

### Changed - Claude Code Compatibility Updates (abstract, conserve, sanctum, conjure)

- **Compatibility tracker update** - Documented Claude Code 2.1.38 and 2.1.39 features and fixes
  - 2.1.39: Nested session guard, hook exit code 2 stderr fix, agent teams model fix for Bedrock/Vertex/Foundry, MCP image streaming crash fix, OTel speed attribute, terminal rendering improvements, fatal error display, process hang fix
  - 2.1.38: Heredoc delimiter parsing hardened against command smuggling (security), sandbox blocks writes to `.claude/skills` directory (security), bash permission matching for env variable wrapper commands (`KEY=val cmd`), VS Code terminal scroll-to-top regression fix, tab key autocomplete restored, text between tool uses preserved in non-streaming mode, VS Code duplicate sessions on resume fixed

- **Hook authoring updates** (abstract) - Added hook exit codes reference table, exit code 2 blocking documentation with examples and troubleshooting; bash permission matching notes for env var wrappers; heredoc delimiter security guidance; sandbox `.claude/skills` write restriction awareness

- **Agent teams updates** (conjure) - Added nested session guard explanation to spawning patterns, Bedrock/Vertex/Foundry model fix note, provider compatibility troubleshooting

- **Security patterns update** (docs) - Added heredoc smuggling and skills directory injection to threat model table

- **Session management** (sanctum) - Added VS Code duplicate sessions troubleshooting section

- **Sanctum conventions** - Updated HEREDOC guidance to recommend single-quoted delimiters with 2.1.38 security context

- **Skill authoring** (abstract) - Added sandbox compatibility checklist item for skills that create/modify other skills at runtime

## [1.4.1] - 2026-02-07

### Changed - Claude Code Compatibility Updates (abstract, conserve, sanctum)

- **Compatibility tracker update** - Documented Claude Code 2.1.20 through 2.1.34 features and fixes
  - Background agent permissions, session resume compaction, Task tool metrics
  - Agent teams experimental feature (2.1.32+), sub-agent spawning restrictions (2.1.33+)
  - Sandbox permission bypass fix (2.1.34), auto-compact threshold fix (2.1.21+)
  - Variable context windows for Opus 4.6 (200K standard, 1M beta)

- **Session management enhancements** (sanctum) - Documented PR-linked sessions, resume hints on exit, automatic memory, agent persistence on resume, and multiple resume reliability fixes

- **Token conservation updates** (conserve) - Added PDF reading with `pages` parameter, "Summarize from here" partial compaction, automatic memory awareness, native tool preference over bash equivalents

- **Subagent coordination** (conserve) - Documented Task tool metrics, TaskStop display improvements, agent teams vs Task tool comparison, and sub-agent spawning restrictions

### Changed - Attune Command Rename

- **`/attune:plan` renamed to `/attune:blueprint`** - All cross-references in brainstorm, execute, specify, do-issue, and fix-pr commands updated

### Changed - Description Optimization (hookify)

- **Shorter command descriptions** - Removed redundant plugin name prefixes from hookify command descriptions to stay within token budgets

### Changed - Hook Reliability (conserve, imbue)

- **Inlined JSON utilities** in conserve session-start hook - Eliminates broken relative path when plugin runs from Claude Code cache directory
- **Native tool preference notes** added to bloat-detector and ai-hygiene-auditor agents

### Changed - TodoWrite Patterns (sanctum)

- **Task deletion documentation** (Claude Code 2.1.20+) - When and how to delete completed workflow items, including the 2.1.21 ID reuse fix

### Removed

- **Shared SKILL.md wrappers** deleted from imbue, leyline, pensive, sanctum, scribe, and spec-kit - These infrastructure skill files added context overhead without providing value; shared modules remain available via direct module references

## [1.4.0] - 2026-02-05

### Added - Attune Discoverability Enhancement (attune)

- **Discoverability pattern** - All 20 attune components (9 skills, 9 commands, 2 agents) now feature enhanced automatic discovery through optimized descriptions
  - Pattern: `[WHAT]. Use when: [triggers]. Do not use when: [boundaries].`
  - "When To Use" and "When NOT To Use" sections guide users to correct components
  - Trigger keyword optimization (5-10 keywords per component)
  - Explicit boundaries prevent false positive matches

- **Contributor templates** - Reusable templates in `plugins/attune/templates/`
  - `skill-discoverability-template.md` - For skills
  - `command-discoverability-template.md` - For commands
  - `agent-discoverability-template.md` - For agents
  - `TEMPLATE-GUIDE.md` - Quick reference with YAML quoting rules and token budgets

- **Pre-commit validation** - Hook validates discoverability metadata on commit

### Changed - Token Budget Management

- **Description optimization** - Attune descriptions total 3,920 chars (196 avg per component)
  - Skills: 100-150 chars target
  - Commands: 50-100 chars target
  - Agents: 75-125 chars target
  - Well under 20% of ecosystem's 15,000 char budget

## [1.3.8] - 2026-02-01

### Changed - Conserve Plugin Improvements

- **Test fixture consolidation** - Unified test fixtures and synced emergency workflow
- **Context measurement documentation** - Documented precise vs fast context measurement methods
- **Headless context reading** - Added documentation for headless context reading feature
- **Clear-context cleanup** - Removed Task tool references from clear-context skill
- **Context warnings cleanup** - Removed impossible Task tool references from context warnings

## [1.3.7] - 2026-01-28

### Changed - File & Code Cleanup

- **Script filename normalization** - Renamed script files from kebab-case to snake_case
  for Python module consistency across the ecosystem

- **Dead wrapper detection** - `conserve:bloat-scan` and `unbloat` now detect dead wrapper
  scripts that simply delegate to other commands without adding value

### Removed

- **Unused conserve services directory** - Cleaned up `conserve/services/` directory
  that contained no active code

## [1.3.6] - 2026-01-26

### Added - Hookify Enhanced Tooling (hookify)

- **Context-aware rule suggestions** - `rule_suggester.py` analyzes project patterns
  - Scans `.claude/` files, existing rules, and common tools
  - Suggests rules matching detected patterns (git workflows, linters, test runners)
  - Confidence scoring based on frequency and importance
  - Supports custom rule templates for project-specific needs

- **Hook-to-hookify conversion tool** - `hook_to_hookify.py` migrates legacy hooks
  - Converts Claude Code hook scripts to hookify rule format
  - Extracts patterns, conditions, and actions from existing hooks
  - Preserves hook metadata (event type, matcher) in rule config
  - Generates equivalent hookify YAML rules

### Changed - Makefile Dogfooding

- **Live demo requirement** - `/abstract:make-dogfood` now requires actual command execution
  - Replaced static `echo` statements with real command invocations
  - Validates that Makefile targets produce meaningful output
  - Better testing of actual tool integration

### Improved - Attune Task Integration

- **Project execution skill** - Enhanced task workflow documentation
  - Improved TasksManager integration guidance
  - Clearer phase transitions and checkpoint handling

## [1.3.5] - 2026-01-25

### Fixed - Context Handoff Execution Mode

- **Execution mode propagation** - Context handoffs now preserve `--dangerous` mode
  - Session state captures execution mode (interactive/unattended/dangerous)
  - Continuation agents inherit `auto_continue` flag from parent
  - Batch operations (e.g., `/do-issue 42 43 44 --dangerous`) complete fully
  - Fixes workflow stopping unexpectedly at 80% context handoffs

- **Updated components**:
  - `conserve:clear-context` skill - Added execution mode detection and propagation
  - `conserve:continuation-agent` - Respects execution mode, continues without prompts
  - `sanctum:do-issue` command - Added `--dangerous` flag documentation
  - Session state module - Added execution_mode metadata (v1.1)

### Changed - Attune Command Naming

- **Command rename** - `/attune:init` renamed to `/attune:project-init` for consistency with skill naming
  - Matches the underlying `project-init` skill name
  - Clearer distinction from `/attune:arch-init`

- **New command** - `/attune:arch-init` now available as documented in README
  - Previously referenced in docs but command file was missing
  - Invokes `architecture-aware-init` skill for research-based project setup

### Added - Conserve Context Optimization

- **Fallback context estimation** - `conserve` now gracefully handles missing `CLAUDE_CONTEXT_USAGE` environment variable
  - Provides alternative estimation methods when native context tracking unavailable
  - Maintains functionality across different Claude Code versions
  - Improves robustness of context optimization workflows

- **Batch implementation** - Implemented issues #55-68 for conserve plugin
  - Multiple enhancements to bloat detection and context optimization
  - Updated token estimation scripts with better accuracy
  - Enhanced MCP code execution skills

### Added - Attune War Room Checkpoint

- **War-room-checkpoint skill** - New embedded escalation support for attune
  - Enables checkpoint creation during war-room sessions
  - Supports resuming complex troubleshooting workflows
  - Improves session management for long-running debugging tasks

### Improved - Documentation Quality

- **Token efficiency improvements** - Reduced verbosity across guides and READMEs
  - Condensed documentation to save tokens while maintaining clarity
  - Added Table of Contents to 19 skills over 100 lines
  - Removed AI slop from commands and agents
  - Improved clarity in all plugin guides

- **Skills infrastructure** - Enhanced skill evaluation and testing
  - Fixed script paths in skills-eval
  - Updated PATH to TARGET naming to avoid environment conflicts
  - Restored frontmatter and version fields across all skills

### Fixed - Dependency Management

- **Optional dependencies** - Moved tiktoken and leyline to optional dependencies
  - Reduces base installation footprint
  - Allows selective installation of resource-heavy packages
  - Improves startup performance for core functionality

- **Tasks manager consolidation** - Differentiated tasks_manager.py per plugin
  - Each plugin now has its own specialized tasks manager
  - Better encapsulation of plugin-specific workflow logic
  - Maintained consistency across implementations

### Improved - Sanctum Git Workflows

- **Module auditing** - Enhanced update-plugins command with module auditing
  - Validates plugin structure before updates
  - Detects and reports configuration issues
  - Improves reliability of bulk plugin operations

## [1.3.4] - 2026-01-23

### Analyzed - Claude Code 2.1.16 Compatibility

- **Subagent memory fixes** - Critical out-of-memory crashes when resuming sessions with heavy subagent usage are now fixed
  - Addresses JavaScript heap OOM errors (Issue #19100)
  - Fixes subagent process cleanup (Issue #19045)
  - Resolves memory leaks during initialization (Issue #7020)
  - **Impact**: All our subagent-heavy workflows (attune, spec-kit, sanctum) are now more stable

- **New Tasks system** - Claude Code 2.1.16 introduces a proper task management system
  - **Task tools**: `TaskCreate`, `TaskList`, `TaskGet`, `TaskUpdate`, `TaskOutput`
  - **Shared state**: `CLAUDE_CODE_TASK_LIST_ID` env var shares tasks across sessions
  - **Dependency tracking**: Tasks can define prerequisites
  - **Background execution**: Tasks run independently with `TaskOutput` to retrieve results
  - **Impact**: Potential replacement for custom state files (`.attune/execution-state.json`)
  - **Exploration document**: `docs/exploration/tasks-integration-exploration-2026-01.md`

- **Context management improvements** - "/compact" warning now hides properly, more predictable cleanup

- **Native plugin management** - VSCode now has native plugin support (we're already compatible)

**Assessment**: No breaking changes required. Our plugins work better with Claude Code 2.1.16.

### Added - Tasks Integration POC (attune)

- **TasksManager** (`plugins/attune/scripts/tasks_manager.py`) - Core implementation for Claude Code Tasks integration
  - Lazy task creation (tasks created when execution reaches them, not upfront)
  - Ambiguity detection with user prompts (multiple components, cross-cutting concerns, large scope, circular dependencies)
  - Dual-mode operation: native Tasks API (2.1.16+) with file-based fallback
  - Dependency tracking and enforcement
  - Resume detection for interrupted sessions

- **BDD Test Suite** (`plugins/attune/tests/test_tasks_integration.py`)
  - 24 behavior-driven tests covering all TasksManager features
  - Tests for availability detection, lazy creation, ambiguity, dual-mode, resume, and dependencies

- **Integration with `/attune:execute`**
  - Updated `commands/execute.md` with Tasks integration documentation
  - Updated `agents/project-implementer.md` with TasksManager workflow

- **Integration Test Results**:
  - Claude Code 2.1.17 detected, Tasks available
  - Lazy creation verified (tasks created on-demand)
  - Dependency enforcement working (blocked until prerequisites complete)
  - Ambiguity detection functional (cross-cutting concerns flagged)

**Branch**: `attune-tasks-poc`

### Added - Tasks Integration (spec-kit, sanctum)

- **spec-kit integration** (`plugins/spec-kit/scripts/tasks_manager.py`)
  - Updated `speckit-implement.md` with Tasks integration
  - Progress tracking for multi-phase implementation workflows
  - Cross-session state via `CLAUDE_CODE_TASK_LIST_ID="speckit-{project}"`

- **sanctum integration** (`plugins/sanctum/scripts/tasks_manager.py`)
  - Updated `fix-pr.md` with Tasks integration
  - Workflow step tracking (analyze → triage → plan → fix → validate → complete)
  - Resume interrupted PR fix workflows across sessions
  - Cross-session state via `CLAUDE_CODE_TASK_LIST_ID="sanctum-fix-pr-{pr_number}"`

**Next Steps**:
- [ ] Real-world testing with actual Claude Code Tasks tools
- [ ] Create PR for review

**Documentation**:
- `docs/claude-code-2.1.16-impact-analysis.md` - Comprehensive analysis
- `docs/claude-code-2.1.16-quick-reference.md` - Quick reference guide

**Testing Recommendations** (see `docs/testing/subagent-stability-testing-2026-01.md`):
- [ ] Test attune `/attune:execute` with heavy subagent usage
- [ ] Test spec-kit multi-phase workflows
- [ ] Test sanctum `/fix-pr` with complex PRs
- [ ] Verify subagents terminate correctly

**Testing Infrastructure Created**:
- `docs/testing/subagent-stability-testing-2026-01.md` - Comprehensive test plan with checklists

**Sources**:
- [Claude Code 2.1.16 Changelog](https://code.claude.com/docs/en/changelog)
- [Subagent Memory Issues](https://github.com/anthropics/claude-code/issues/19100)

### Updated - Superpowers & Spec-Kit Integration Documentation

- **Documentation alignment** - Updated all references to match superpowers v4.1.0 and spec-kit v0.0.90
  - Replaced obsolete skill references with consolidated skill names
  - Added comprehensive update notes to integration guides
  - Documented new superpowers capabilities (two-stage review, DOT flowcharts, etc.)
  - No breaking changes for claude-night-market plugins

- **Skill reference updates**
  - `superpowers:defense-in-depth` → bundled in `superpowers:systematic-debugging`
  - `superpowers:condition-based-waiting` → bundled in `superpowers:systematic-debugging`
  - `superpowers:testing-anti-patterns` → bundled in `superpowers:test-driven-development`

- **New documentation**
  - `docs/superpowers-spec-kit-update-analysis.md` - Comprehensive analysis of changes
  - `docs/superpowers-spec-kit-update-summary.md` - Summary of implemented updates
  - Updated integration guides with version information and breaking changes

**Files modified:**
- `plugins/sanctum/docs/superpowers-integration-guide.md`
- `plugins/abstract/skills/skills-eval/modules/integration-testing.md`
- `docs/superpowers-integration.md`
- `docs/guides/superpowers-integration.md`

**Impact:** Documentation only - no code changes required. All plugins remain fully compatible with latest superpowers and spec-kit versions.

**Sources:**
- [Superpowers v4.1.0 Release](https://github.com/obra/superpowers/releases/tag/v4.1.0)
- [Spec-Kit v0.0.90 Release](https://github.com/github/spec-kit/releases/tag/v0.0.90)

## [1.3.3] - 2026-01-23

### Added - Session Complete Notifications (sanctum)

- **`session_complete_notify.py` hook** - Cross-platform toast notification when Claude awaits input
  - **Linux**: Uses `notify-send` (libnotify)
  - **macOS**: Uses `osascript` display notification with Glass sound
  - **Windows**: Uses PowerShell toast API with BurntToast fallback
  - **WSL**: Detects WSL and routes to Windows PowerShell
  - **Terminal context**: Shows Zellij/tmux session, terminal program, or project name
  - **Non-blocking**: Spawns background process to avoid hook timeout
  - **Disable**: Set `CLAUDE_NO_NOTIFICATIONS=1` to disable
  - **Test coverage**: 35 BDD tests covering all platforms and edge cases

### Added - Testing Infrastructure Improvements

- **Conditional test output verbosity** - Test script now shows full error details on failure
  - Success: Brief `✓ Tests passed` message with quiet output
  - Failure: Automatic re-run with verbose output for debugging
  - No need to manually re-run failed tests to see errors
  - File: `scripts/run-plugin-tests.sh`

- **Mutation testing targets** - Added to 7 plugins for test quality validation
  - Plugins: abstract, conserve, imbue, leyline, memory-palace, minister, conjure
  - Usage: `make mutation-test` (requires `pip install mutmut`)
  - Graceful fallback when mutmut not installed

- **Performance benchmarking targets** - Added to 4 performance-sensitive plugins
  - Plugins: conjure (API latency), memory-palace (memory ops), leyline (token estimation), conserve (bloat detection)
  - Usage: `make benchmark` (requires `pip install pytest-benchmark`)
  - Includes `memory-profile` target placeholder for memory profiling

### Fixed - Testing Configuration

- **pytest-cov path mapping** (abstract) - Coverage now reports accurately
  - Changed `--cov=src/abstract` to `--cov=abstract` to match import structure
  - Coverage report now shows 68% instead of 0%
  - File: `plugins/abstract/pyproject.toml`

### Verified - Existing Test Coverage

- **sanctum doc-updates workflow** - 25 integration tests confirmed passing
  - Phase 2.5: Consolidation detection (bloat, untracked reports)
  - Phase 5: Accuracy verification (versions, counts)
  - Directory-specific rules (docs/ strict, book/ lenient)

- **scry content validation** - 37 tests confirmed passing
  - Skill frontmatter schema validation
  - Agent capabilities validation
  - Command parameter documentation validation

- **scry VHS→GIF workflow** - 11 integration tests confirmed passing
  - VHS recording with `@pytest.mark.requires_vhs`
  - FFmpeg conversion with `@pytest.mark.requires_ffmpeg`
  - Full pipeline with graceful dependency skipping

### Documentation

- Updated `docs/testing-guide.md` with:
  - New Advanced Testing section (mutation, benchmarking, memory profiling, integration)
  - Updated test coverage table (938+ tests across 12 plugins)
  - Conditional verbosity documentation
  - Integration testing patterns

- Updated `plugins/sanctum/README.md` with:
  - New Hooks section documenting all 4 sanctum hooks
  - Session Complete Notifications subsection
  - Added hooks/ directory to Plugin Structure

## [1.3.2] - 2026-01-22

### Enhanced - Claude Code 2.1.14+ Compatibility (conserve)

- **Parallel subagents**: Added version compatibility note to `mcp-coordination.md` documenting improved stability with Claude Code 2.1.14+ memory fixes
- **Continuation-agent**: Benefits from upstream memory leak fix for long-running sessions (stream resources now properly cleaned up after shell commands)
- **MECW guidance unchanged**: Our 50% quality threshold is independent of the 65%→98% blocking fix (quality vs operational limits)

## [1.3.1] - 2026-01-21

### Added - Hookify v1.1.0 (hookify)

- **block-destructive-git rule**: Blocks dangerous git commands that cause irreversible data loss
  - `git reset --hard` - Destroys all uncommitted changes
  - `git checkout -- .` - Discards all unstaged changes
  - `git clean -fd` - Permanently deletes untracked files
  - `git stash drop` - Permanently deletes stashed changes
  - `git branch -D` - Force-deletes branches (even unmerged)
  - `git reflog expire` / `git gc --prune` - Destroys recovery points
- **warn-risky-git rule**: Warns about git operations that modify history
  - `git reset` (soft/mixed) - Moves HEAD, may unstage files
  - `git checkout <branch> -- <file>` - Replaces file from another branch
  - `git rebase -i` / `git rebase --onto` - Rewrites commit history
  - `git cherry-pick/merge/am --abort` - Discards in-progress operations
- **Recovery-first guidance**: Each blocked command shows diagnostic commands to review changes before discarding
- **Safer alternatives**: Comprehensive alternative workflows (stash, backup branches, selective operations)

### Removed - Command Deduplication (sanctum)

- **Removed `sanctum:skill-review`** - Duplicate of `pensive:skill-review` and `abstract:skill-auditor`
  - `pensive:skill-review` handles runtime metrics (execution counts, stability gaps)
  - `abstract:skill-auditor` handles static quality analysis
  - Updated cross-references in `update-plugins.md` and `skill-logs.md`

### Added - Attune v1.2.0 War Room (attune)

- **`/attune:war-room` command**: Convene expert panel for strategic decisions
- **`Skill(attune:war-room)`**: Full deliberation skill with 7 phases
- **Expert panel**: 7 specialized AI roles (Supreme Commander, Chief Strategist, etc.)
- **Deliberation phases**: Intel, Assessment, COA Development, Red Team, Voting, Premortem, Synthesis
- **Merkle-DAG anonymization**: Contributions anonymized during deliberation, unsealed after decision
- **Borda count voting**: Rank-based aggregation for fair expert voting
- **Escalation logic**: Automatic escalation from lightweight to full council on complexity
- **War Room Modules**:
  - `modules/expert-roles.md` - Expert panel configuration and invocation patterns
  - `modules/deliberation-protocol.md` - Phase definitions and flow control
  - `modules/merkle-dag.md` - Anonymization and integrity verification
- **Strategeion**: Dedicated Memory Palace chamber for war council sessions
- **Conjure delegation**: Expert dispatch via conjure delegation framework

### Added - War Room Multi-LLM Deliberation (attune/conjure)

- **War Room framework** - Multi-LLM expert council for strategic decisions
  - 7 deliberation phases: Intel, Assessment, COA Development, Red Team, Voting, Premortem, Synthesis
  - Expert panel: Supreme Commander (Opus), Chief Strategist (Sonnet), Intelligence Officer (Gemini Pro), Field Tactician (GLM-4.7), Scout (Qwen Turbo), Red Team Commander (Gemini Flash), Logistics Officer (Qwen Max)
  - Lightweight mode (3 experts) with auto-escalation to full council (7 experts)
  - Merkle-DAG anonymization: contributions anonymized during deliberation, unsealed after decision
  - Borda count voting for fair expert aggregation

- **`war_room_orchestrator.py`** (conjure) - Async orchestration engine
  - Parallel expert dispatch with timeout handling
  - Session persistence to Strategeion (Memory Palace war chamber)
  - Graceful degradation on expert failures
  - Full test coverage (17 tests)

- **War Room skill and command** (attune)
  - `Skill(attune:war-room)` - Full deliberation skill
  - `/attune:war-room` - Command interface with options: `--full-council`, `--delphi`, `--resume`
  - Modular design: expert-roles, deliberation-protocol, merkle-dag modules

- **Phase 3: Strategeion persistence**
  - Enhanced session persistence with organized subdirectories
  - `intelligence/` - Scout and Intel Officer reports
  - `battle-plans/` - COA documents from all experts
  - `wargames/` - Red Team challenges and premortem analyses
  - `orders/` - Final Supreme Commander decision
  - Session archiving to `campaign-archive/{project}/{date}/`
  - MerkleDAG reconstruction on session load

- **Phase 4: Delphi mode and hook triggers**
  - `convene_delphi()` - Iterative convergence until expert agreement
  - Convergence scoring based on Borda count spread
  - Hook auto-trigger detection with keyword analysis
  - Configurable complexity threshold (default 0.7)

## [1.3.0] - 2026-01-19

### Added - Scribe Plugin

- **New scribe plugin** - Documentation quality and AI-generated content detection
  - `doc-verifier` agent - Multi-pass documentation QA with AI slop detection
  - AI slop pattern detection: marketing speak, buzzwords, excessive enthusiasm
  - Quality checks: completeness, accuracy, consistency, examples, clarity
  - Multi-tier review: quick scan → detailed analysis → slop detection
  - Integration with `/sanctum:pr-review` and `/sanctum:update-docs` workflows

### Enhanced - Sanctum Workflows

- **Scribe integration** - Documentation review in PR and doc update workflows
  - `/pr-review` now includes scribe's doc-verifier for documentation changes
  - `/update-docs` invokes scribe for AI-generated content detection
  - Hooks.json indirect reference resolution in plugin auditor
  - Zellij session detection for smarter notifications
  - GitHub API PATCH method for PR description updates

### Enhanced - Plugin Quality Tools

- **Conserve plugin** - AI hygiene auditing and duplication detection
  - AI-generated bloat patterns module
  - Duplicate detection script for codebase hygiene
  - AI hygiene auditor agent for proactive quality checks
  - Agent psychosis and codebase hygiene documentation

- **Memory Palace** - Knowledge corpus validation and semantic memory
  - ACE Playbook semantic memory integration
  - Knowledge corpus validation script with automated testing
  - Cargo cult programming prevention documentation

### Documentation

- Added scribe plugin documentation to book
- Updated capability references with scribe agents, commands, and skills
- Enhanced plugin domain specialists section
- Updated sanctum PR workflow and README update documentation

## [1.2.9] - 2026-01-16

### Added - PermissionRequest Hook (conserve)

- **`permission_request.py` hook** - Workflow automation via auto-approve/deny (Claude Code 2.0.54+)
  - Auto-approve safe patterns: `ls`, `cat`, `head`, `tail`, `grep`, `rg`, `find`, `git status/log/diff`
  - Auto-deny dangerous patterns: `rm -rf /`, `sudo`, `curl | bash`, `git push --force main`
  - Security model: denylist checked first, then allowlist, unknown shows dialog
  - Issue #55: PermissionRequest hooks for workflow automation

- **`test_permission_request.py`** - Test coverage for hook patterns
  - Dangerous pattern detection tests
  - Safe pattern approval tests
  - Unknown command dialog tests

### Added - Session Management Skill (sanctum)

- **`session-management` skill** - Named session workflows (Issue #57)
  - `/rename` - Name current session for later resumption
  - `/resume` - Resume previous sessions from REPL or terminal
  - Patterns: debugging sessions, feature checkpoints, PR reviews, investigations
  - Best practices: naming conventions, session cleanup

### Documentation

- Updated conserve README with Hooks section documenting PermissionRequest
- Updated sanctum README with session-management skill
- Added "Permission Automation" to main README Key Features

## [1.2.8] - 2026-01-15

### Added - Interactive Authentication System (leyline)

- **`interactive-auth.sh` module** - Centralized OAuth authentication for external services
  - Multi-service support: GitHub, GitLab, AWS, GCP, Azure
  - Token caching with 5-minute TTL, session persistence with 24-hour TTL
  - Interactive OAuth prompts with CI/CD detection and automatic fallback
  - Retry logic with exponential backoff (max 3 attempts)
  - Wrapper functions: `gh_with_auth`, `glab_with_auth`, `aws_with_auth`

- **`authentication-patterns` skill enhancements**
  - New `interactive-auth.md` module (634 lines) - comprehensive implementation guide
  - New `workflow-integration.md` examples - real-world integration patterns
  - New `README.md` quick-start guide (457 lines)
  - Shell test suite: 14 tests covering syntax, functions, caching, sessions

- **`docs/guides/authentication-integration.md`** - Implementation summary and usage guide

### Added - Anti-Cargo-Cult Framework (imbue)

- **`anti-cargo-cult.md` shared module** - Understanding verification protocols
  - The Five Whys of Understanding framework
  - Understanding Checklist for code review
  - Recovery Protocol for cargo cult code
  - Integration with proof-of-work and rigorous-reasoning skills

- **Fourth Iron Law: NO CODE WITHOUT UNDERSTANDING**
  - Added to `iron-law-enforcement.md` module
  - Integration with proof-of-work TodoWrite items
  - Expanded red flags for cargo cult patterns

- **Enhanced `red-flags.md`** (+184 lines)
  - New "Cargo Cult" Family section
  - AI suggestion patterns, best practice patterns
  - Copy-paste without understanding patterns

- **`rigorous-reasoning` cargo cult patterns** (+21 lines)
  - Cargo cult reasoning detection in conflict analysis
  - Pattern recognition for "best practice" and "everyone does it" justifications

- **Knowledge corpus**: `cargo-cult-programming-prevention.md` (memory-palace)

### Added - Test Coverage Improvements (leyline)

- **`test_tokens.py`** (+10 tests)
  - JSON/default ratio handling, OSError handling, directory walking
  - tiktoken encoder paths, file encoding success/error cases
  - Coverage: 60% → 94%

- **`test_quota_tracker.py`** (+15 tests)
  - Status levels (healthy/warning/critical), RPM/daily/token warnings
  - All `can_handle_task` edge cases, storage persistence, CLI modes
  - Coverage: 74% → 97%

- **`test_anti_cargo_cult.py`** (imbue) - 16 BDD tests
  - Module structure and content validation
  - Cross-skill integration verification
  - Red flags content validation

## [1.2.7] - 2026-01-14

### Added - New Skills (Issues #39, #40)

- **`imbue:workflow-monitor` skill (skeleton)** - Monitor workflow executions for errors and inefficiencies
  - Detection patterns for command failures, timeouts, retry loops, context exhaustion
  - Efficiency detection for verbose output, redundant reads, sequential vs parallel
  - Issue templates for automatic GitHub issue creation
  - Configuration: severity thresholds, auto-create toggle, efficiency metrics

- **`pensive:fpf-review` skill (skeleton)** - FPF (Functional Programming Framework) architecture review
  - Three-perspective analysis: Functional, Practical, Foundation
  - Feature inventory and capability gap identification
  - Performance assessment and usability evaluation
  - Pattern recognition and technical debt assessment
  - Structured report generation

- **`imbue:rigorous-reasoning` skill** - Prevent sycophantic reasoning through checklist-based analysis
  - Priority signals: no courtesy agreement, checklist over intuition, categorical integrity
  - Conflict analysis protocol with harm/rights checklist
  - Red flag self-monitoring for sycophantic patterns
  - Debate methodology for truth claims in contested territory
  - Modules: priority-signals, conflict-analysis, engagement-principles, debate-methodology, correction-protocol, incremental-reasoning, pattern-completion

### Added - Feature Review Tests (Issue #41)

- **`test_feature_review.py`** - 25 comprehensive tests for feature-review skill
  - Scoring framework tests: value/cost calculation, weighted scores, priority thresholds
  - Classification system tests: proactive/reactive, static/dynamic, 2x2 matrix
  - Kano classification tests: basic, performance, delighter categories
  - Tradeoff dimension tests: minimum dimensions, scale validation
  - Integration tests: issue title format, suggestion labels, backlog limits

### Fixed - Defensive .get() Usage (Issue #44)

- **`compliance.py`** - Consistent defensive dict access
  - Changed `self.rules["max_tokens"]` to `self.rules.get("max_tokens", 4000)`
  - Changed `self.rules["required_fields"]` to `self.rules.get("required_fields", [...])`
  - Added 3 tests: partial rules, malformed rules, empty rules file handling
  - Prevents KeyError when rules file is incomplete or malformed

### Enhanced - `/fix-pr` Workflow (Issues #46, #47, #48, #49)

- **Context budget tracking** (Issue #46)
  - Added context_budget configuration with warn/checkpoint/mandatory thresholds
  - Context usage warnings at 50%, 70%, 90%
  - Mandatory phases (3.5, 4, 6) that must not be skipped
  - Checkpoint/resume pattern documentation

- **Thread vs comment distinction** (Issue #47)
  - Added section 1.5: Review Feedback Type Detection
  - Decision tree for PRRT_* threads vs general comments vs aggregated reviews
  - Guidance for handling reviews without line-specific thread IDs

- **Triage output grouping** (Issue #48)
  - Added section 2.0: Triage Output Format
  - Four categories: Fix Now, This PR, Backlog, Skip
  - Actionable table format with IDs, issues, files, rationale

- **`--continue` flag** (Issue #49)
  - Resume from last incomplete phase
  - Phase completion markers for detection
  - Example resume scenarios

### Enhanced - `/update-docs` Output Examples (Issue #51)

- **Added Output Examples section** to update-docs.md
  - Consolidation Detection Output: untracked reports, bloated files tables
  - Accuracy Verification Output: version/count mismatch warnings
  - Style Violation Output: directory-specific rules, filler phrase detection

## [1.2.6] - 2026-01-13

### Added - Self-Improvement Patterns and Research (Issues #7, #37)

- **`/fix-workflow` enhanced with self-improvement patterns**
  - Added Phase 1.5: Reflexion (self-critique loop before implementation)
  - Added Plan-Do-Check-Act (PDCA) cycle to implementation phase
  - Added difficulty-aware orchestration (simple/medium/complex)
  - Added Phase 2: Outcome feedback loop for self-evolution
  - New `--difficulty auto|simple|complex` flag
  - Complexity scoring based on files affected, cross-plugin changes, prior failures

- **ACE Playbook research for memory-palace** (Issue #7)
  - Documented semantic deduplication patterns via FAISS (0.8 cosine threshold)
  - Captured Generator-Reflector-Curator triad architecture
  - Identified counter-based reinforcement pattern (helpful/harmful/neutral)
  - Recommended per-room semantic indices for domain isolation
  - Research document: `memory-palace/docs/knowledge-corpus/queue/ace-playbook-research.md`

### Added - Plugin Root Validation (Issue #34)

- **imbue_validator now warns about missing/invalid plugin roots**
  - Logs warning when plugin root directory doesn't exist
  - Logs warning when plugin root is empty
  - Logs warning when plugin lacks expected structure (no skills/ or plugin.json)
  - New properties: `root_exists`, `root_empty`, `has_valid_structure`
  - 4 new tests covering all notification scenarios

### Added - MECW Optimization Implemented (Issues #28, #29)

- **Module bloat consolidation executed**
  - `testing-hooks.md` reduced from 627 to 118 lines (81% reduction)
  - Examples archived to `docs/examples/hook-testing/comprehensive-examples.md`
  - Module now references archived examples via links
  - Token savings: ~500 lines per skill load

### Added - Counter-Based Reinforcement (ACE Enhancement)

- **`counter_reinforcement.py` module** - ACE Playbook semantic memory pattern
  - `ReinforcementCounter` class with helpful/harmful/neutral counters
  - `CounterReinforcementTracker` for entry-level tracking
  - `helpfulness_ratio` and `confidence_score` computed properties
  - `needs_review` detection for problematic entries
  - `should_deduplicate()` using 0.8 cosine similarity threshold
  - Export/import for persistence
  - 22 new tests with full coverage

### Added - Minister Label Management

- **`/update-labels` command** - Professional GitHub label taxonomy management
  - Creates type labels: `feature`, `bugfix`, `test`, `docs`, `refactor`, `performance`, `ci-cd`, `research`
  - Creates priority labels: `high-priority`, `medium-priority`, `low-priority`
  - Creates effort labels: `small-effort`, `medium-effort`, `large-effort`
  - Replaces catch-all `enhancement` label with specific types
  - Auto-classifies issues based on title patterns
  - Supports `--dry-run`, `--preserve`, `--repo` flags
  - Integrates with minister's issue lifecycle commands

### Added - Iron Law Interlock Enforcement

- **`iron-law-interlock.md` shared module** - Hard gate enforcement for creation workflows
  - Transforms Iron Law from advisory to structural enforcement
  - Provides mandatory checklist before Write tool invocation
  - Requires test file creation BEFORE implementation
  - Captures RED state evidence as precondition
  - Defines exemption categories (documentation, configuration, user-directed)
  - Located at `abstract/shared-modules/iron-law-interlock.md`

- **Updated `/create-command`** - Phase 0 now enforces Iron Law
  - Must create test file before command file
  - Must capture failing test evidence
  - Phase 6 added: GREEN state verification
  - TodoWrite items: `proof:iron-law-red`, `proof:iron-law-interlock-satisfied`, `proof:iron-law-green`

- **Updated `/create-skill`** - Phase -1 Iron Law interlock added
  - Blocking gate before methodology curation and brainstorming
  - Quick reference for test-first workflow
  - Links to full interlock documentation

- **Updated `/create-hook`** - Phase -1 Iron Law interlock added
  - Blocking gate before brainstorming
  - Quick reference for test-first workflow
  - Links to full interlock documentation

- **Updated `imbue:proof-of-work`** - Cross-skill module reference
  - Added link to iron-law-interlock shared module
  - Connects TDD enforcement with creation workflows

## [1.2.5] - 2026-01-11

### Added - Continuous Improvement Integration

- **/update-plugins Phase 2: Automatic improvement analysis** - Plugin maintenance now includes performance review
  - Invokes `/skill-review` to identify unstable skills (stability_gap > 0.3)
  - Queries `/skill-logs` for recent failures and patterns
  - Checks git history for recurring fixes (instability signals)
  - Generates prioritized improvement recommendations (Critical/Moderate/Low)
  - Creates TodoWrite items for actionable improvements
  - **No flags required** - improvement analysis runs by default after registration audit

- **/fix-workflow Phase 0: Improvement context gathering** - Retrospectives now leverage historical data
  - Queries skill execution metrics before starting analysis
  - Searches memory-palace review-chamber for related lessons
  - Analyzes git history for recurring patterns
  - Cross-references current friction with known failure modes
  - Prioritizes fixes for high stability_gap components
  - **Automatic by default** - no flags required

- **sanctum:workflow-improvement skill enhancements** - Step 0 context gathering
  - New TodoWrite item: `fix-workflow:context-gathered`
  - New TodoWrite item: `fix-workflow:lesson-stored`
  - Checks `/skill-logs` for recent failures in workflow components
  - Queries memory-palace for workflow-related lessons
  - Analyzes git commit patterns for recurring issues
  - Step 7: Close the loop by storing lessons for future reference
  - Metrics comparison template for before/after validation

- **Continuous improvement feedback loop** - Self-improving plugin ecosystem
  - `/update-plugins` identifies improvement opportunities
  - `/fix-workflow` implements improvements with historical context
  - Lessons stored in git history and memory-palace
  - Future runs reference past improvements
  - Reduces recurring issues through pattern learning

- **imbue:proof-of-work integration with improvement workflows** - Validation for continuous improvement
  - New section: "With Improvement Workflows (`/update-plugins`, `/fix-workflow`)"
  - `/update-plugins` Phase 2 validation examples with evidence format
  - `/fix-workflow` Phase 0 validation examples for data source verification
  - `/fix-workflow` Step 7 validation for measuring improvement impact
  - Updated triggers: "improvement validated", "workflow optimized", "performance improved"
  - Ensures improvement claims are backed by quantitative metrics

- **Test coverage for continuous improvement integration** - Comprehensive test suite
  - New test file: `plugins/sanctum/tests/test_continuous_improvement.py`
  - 8 test cases covering all integration points
  - Tests Phase 2 and Phase 0 documentation
  - Tests workflow-improvement skill enhancements
  - Tests proof-of-work integration
  - Tests CHANGELOG and documentation completeness
  - Tests infrastructure accessibility
  - All tests passing with 100% success rate

### Added - Claude Code 2.1.4 Compatibility (2026-01-11)

- **`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS` environment variable** - Documented for CI/CD use cases
  - Disables auto-backgrounding and `Ctrl+B` shortcut
  - Useful for CI/CD pipelines, debugging, deterministic test environments
  - Does not affect Python subprocess spawning or asyncio tasks in hooks

### Added - Claude Code 2.1.3 Compatibility (2026-01-11)

- **Compatibility documentation for Claude Code 2.1.3** - Full documentation of new features and fixes
  - **Skills/Commands Merge**: Skills now appear in `/` menu alongside commands (no behavior change)
  - **Subagent Model Fix**: Model specified in agent frontmatter now respected during context compaction
  - **Web Search Fix**: Subagent web search now uses correct model
  - **Hook Timeout**: Extended from 60 seconds to 10 minutes (enables CI/CD and complex validation)
  - **Permission Diagnostics**: `/doctor` now detects unreachable permission rules
  - **Plan File Fix**: Fresh plan files after `/clear` commands
  - **ExFAT Compatibility**: Fixed skill duplicate detection on large inode filesystems

- **Updated hook-authoring skill** - Timeout guidance updated for 10-minute limit
  - Best practice: Aim for < 30s for typical hooks
  - Extended time available for CI/CD integration, complex validation, external APIs

- **Updated compatibility reference** - Version matrix includes 2.1.3+ as recommended
  - All 29 ecosystem agents verified to have `model:` specification (benefits from subagent fix)
  - No breaking changes - existing plugin.json structure remains valid

### Added - Claude Code 2.1.2 Compatibility (2026-01-11)

- **Agent-aware SessionStart hooks** - Hooks now leverage `agent_type` input field
  - `sanctum/hooks/post_implementation_policy.py` - Skips governance for review agents
  - `conserve/hooks/session-start.sh` - Abbreviated context for lightweight agents
  - `imbue/hooks/session-start.sh` - Minimal scope-guard for review/optimization agents
  - Pattern: Read JSON from stdin, check `agent_type`, customize context injection
  - Reduces context overhead by ~200-800 tokens for non-implementation agents

- **SessionStart input schema documentation** - Updated skill documentation
  - `abstract:hook-authoring` - Documents `agent_type`, `source`, `session_id` fields
  - `abstract:hook-scope-guide` - Explains agent-aware hook patterns
  - Includes Python and Bash examples for reading hook input

- **Large output persistence documentation** - Notes on behavior change
  - `conserve:context-optimization` - Documents disk-based output storage
  - Best practices for leveraging full output access without context bloat

- **`FORCE_AUTOUPDATE_PLUGINS` environment variable** - Documented for developers
  - Forces plugin auto-update even when main auto-updater disabled
  - Useful for CI/CD pipelines and controlled update rollouts

### Changed

- Hook input reading uses non-blocking patterns (`read -t 0.1` in bash)
- Backward compatible: gracefully handles missing stdin from older Claude Code versions

### Added - Iron Law TDD Enforcement (2026-01-11)

- **New `iron-law-enforcement.md` module** - Comprehensive TDD enforcement patterns
  - Defines the Iron Law: "NO IMPLEMENTATION WITHOUT A FAILING TEST FIRST"
  - Prevents "Cargo Cult TDD" where tests validate pre-conceived implementations
  - Five enforcement levels: self-enforcement, adversarial verification, git history analysis, pre-commit hooks, coverage gates
  - Self-check protocol with red flags table for TDD violations
  - RED/GREEN/REFACTOR subagent pattern for adversarial verification
  - Git history audit commands to detect TDD compliance
  - Pre-commit hook template to block implementation-only commits
  - Three-pillar coverage requirements: line, branch, and mutation testing
  - Recovery protocols for Iron Law violations
  - Self-improvement loop: learn from violations, strengthen rules

- **Updated proof-of-work skill** - Integrated Iron Law enforcement
  - Added Iron Law section with self-check table
  - New TodoWrite items: `proof:iron-law-red`, `proof:iron-law-green`, `proof:iron-law-refactor`, `proof:iron-law-coverage`
  - Cross-referenced iron-law-enforcement.md module

- **Updated skill-authoring skill** - Extended Iron Law to all implementation work
  - Skills: No skill without documented Claude failure
  - Code: No implementation without failing test
  - Claims: No completion claim without evidence
  - Cross-referenced proof-of-work Iron Law module

- **Updated proof-enforcement.md** - Added Rule 4: Iron Law TDD Compliance
  - Blocks completion claims lacking TDD evidence
  - Checks for failing test evidence, design emergence, commit patterns
  - Includes recovery protocol for violations

- **Updated post_implementation_policy.py** - Strengthened governance injection
  - Added Iron Law self-check table to session start
  - Extended red flags with TDD-specific patterns
  - Added iron-law TodoWrite items to required protocol

- **Updated imbue session-start.sh** - Added Iron Law quick reference
  - Iron Law statement and self-check table
  - TDD TodoWrite items reminder

### Fixed - Proof-of-Work Enforcement Gap (2026-01-11)

- **Integrated proof-of-work into governance protocol** - `post_implementation_policy.py`
  - Proof-of-work is now STEP 1 (before doc updates)
  - Added red flag table to catch rationalization patterns
  - Requires TodoWrite items: `proof:solution-tested`, `proof:evidence-captured`

- **Added proof-of-work reminder to Stop hook** - `verify_workflow_complete.py`
  - End-of-session checklist now includes proof-of-work items
  - Warning if proof-of-work was skipped

- **Added proof-of-work to imbue session start** - `session-start.sh`
  - Quick reference table alongside scope-guard
  - Red flags table for common rationalization patterns

**Root Cause**: `proof-enforcement.md` was a design document referencing non-existent
`PreMessageSend` hook type. Implementation now uses available hooks (SessionStart, Stop)
to enforce proof-of-work discipline through governance injection and checklists

- **Cleaned up unsupported hook type reference** - `imbue/hooks/proof-enforcement.md`
  - Updated frontmatter to reference actual triggers (SessionStart, Stop)
  - Added Implementation Status section explaining actual enforcement mechanism
  - Updated Configuration section to reflect automatic enforcement
  - Preserved detection patterns as self-enforcement guidance

## [1.2.4] - 2026-01-10

### Added - Shell Review Skill and Security Guardrails (2026-01-10)

- **pensive:shell-review** - New skill for auditing shell scripts
  - Exit code analysis and error handling validation
  - POSIX portability checks (bash-specific vs portable constructs)
  - Safety pattern verification (quoting, word splitting, globbing)
  - Modular design with `exit-codes.md`, `portability.md`, `safety-patterns.md` modules
  - Integration with `imbue:evidence-logging` for structured findings

- **sanctum:security-pattern-check hook** - Context-aware security checking
  - Distinguishes code files from documentation (reduces false positives)
  - Detects patterns in context (ignores examples showing what NOT to do)
  - Checks for dynamic code execution, shell injection, SQL injection, hardcoded secrets
  - Configurable via `hooks.json` with environment variable overrides

- **Commit workflow guardrails** - Prevention of quality gate bypass
  - Added guardrails against `--no-verify` in commit-messages skill
  - Updated git-workspace-review to run `make format && make lint` proactively
  - Skills now block if code quality checks fail (no bypass allowed)

### Changed - Bloat Reduction Phases 6-9 (2026-01-10)

#### Phase 6: Pensive Code Refactoring (~2,400 tokens saved)
- Created shared utilities module (`pensive/utils/`)
  - `content_parser.py`: File parsing and snippet extraction utilities
  - `severity_mapper.py`: Centralized severity categorization
  - `report_generator.py`: Reusable markdown report formatting
- Enhanced `BaseReviewSkill` with shared helper methods
- Reduced code duplication across 4 review skills (rust, architecture, bug, makefile)

#### Phase 8: Examples Repository (~5,540 tokens saved)
- Created centralized `/examples/attune/` directory
- Moved large example files from plugin to examples directory
  - `microservices-example.md` (726 lines → 20 line stub)
  - `library-example.md` (699 lines → 18 line stub)
- Replaced with lightweight stub files that reference full content

#### Phase 9: Script Data Extraction - Complete (~10,192 tokens saved)
Applied systematic data extraction to 4 large Python scripts:

1. **seed_corpus.py** (1,117 → ~285 lines)
   - Extracted: `data/seed_topics.yaml` (topic catalog)
   - Savings: ~832 lines

2. **makefile_dogfooder.py** (793 → ~200 lines)
   - Extracted: `data/makefile_target_catalog.yaml` (target definitions)
   - Savings: ~593 lines

3. **template_customizer.py** (792 → ~130 lines)
   - Extracted: `data/architecture_templates.yaml` (480 lines of templates)
   - Savings: ~662 lines

4. **architecture_researcher.py** (641 → ~180 lines)
   - Extracted: `data/paradigm_decision_matrix.yaml` (decision logic)
   - Savings: ~461 lines

**Pattern**: Identify embedded data → Extract to YAML → Add load functions → Update scripts
**Result**: 3,343 → ~795 lines (76% code reduction)

**Total token savings (Phases 6-9)**: ~18,132 tokens
**Combined total (all phases)**: ~70,772 tokens (28-33% context reduction)

### Added

- **Skills Separation Guide** - Comprehensive guide for separating development skills from runtime agent skills
  - **Problem**: Namespace collision when using Claude Code to build AI agents (development skills vs runtime skills)
  - **New Guides**: 4 complementary resources (~16,300 words total)
    - `docs/guides/development-vs-runtime-skills-separation.md` - Full technical guide (11K words)
    - `docs/guides/skills-separation-quickref.md` - One-page quick reference
    - `docs/guides/skills-separation-diagram.md` - Visual diagrams (Mermaid + ASCII)
    - `docs/reddit-response-skills-separation.md` - Conversational response format
  - **4 Separation Patterns**: Physical directory, namespace prefixing, context forking, scoped loading
  - **SDK Integration**: Complete examples for composing system prompts from skill files
  - **Example Project**: TodoAgent with separated development (.claude/skills/) and runtime (src/agent/prompts/) namespaces
  - **Workflow Coverage**: 3-phase workflow (build, test, deploy) with context isolation
  - **Troubleshooting**: Common issues and solutions for namespace bleeding
  - **Integration**: References abstract, conserve, pensive, spec-kit plugins
  - **Updated**: README.md with link to Advanced Guides, docs/guides/README.md with new section
  - **Use Case**: Essential for anyone building AI agent applications with Claude Code assistance

- **Documentation Standards** - NEW guide codifying documentation debloating methodology
  - **New Guide**: `docs/guides/documentation-standards.md` enforces directory-specific line limits
  - **Directory Limits**: docs/=500 lines (strict reference), book/=1000 lines (lenient tutorial)
  - **Debloating Techniques**: Progressive disclosure, consolidation, cross-referencing, deletion
  - **Anti-Patterns**: Complete-guide files, verbose examples, redundant code, monolithic files
  - **Enforcement**: Pre-commit checks, monthly reviews, PR checklist
  - **Phase 5 Results**: Applied to 8 files, 3,421 lines saved (55% reduction, ~3,200 tokens)

- **Data Extraction Pattern Guide** - Comprehensive guide for separating data from code
  - **New Guide**: `docs/guides/data-extraction-pattern.md` documents the data-to-YAML refactoring pattern
  - **5-Step Process**: Identify → Extract → Deserialize → Update → Validate
  - **Real Examples**: 4 production refactorings from claude-night-market (seed_corpus, makefile_dogfooder, template_customizer, architecture_researcher)
  - **Results**: 75% average code reduction (3,343 → ~795 lines across 4 scripts)
  - **Benefits**: Non-programmer editable configs, cleaner diffs, runtime flexibility
  - **Best Practices**: YAML schema documentation, error handling, defaults, version migration
  - **Code Templates**: Production-ready examples with comprehensive error handling
  - **Integration**: References optimization-patterns.md and documentation-standards.md

- **Optimization Patterns** - Battle-tested methodology for context reduction
  - **New Guide**: `docs/optimization-patterns.md` captures systematic optimization approach
  - **8 Patterns**: Archive cleanup, hub-and-spoke docs, data extraction, shared utilities, examples repo, progressive disclosure, TODO audit, anti-pattern removal
  - **Proven Results**: 9 phases achieving 28-33% context reduction (~70,772 tokens saved)
  - **5 Principles**: Separation of concerns, DRY, progressive disclosure, maintainability, backwards compatibility
  - **Phase-Based Workflow**: Discovery → Analysis → Planning → Execution → Validation
  - **Metrics**: Token estimation formulas, success criteria, tracking templates
  - **Real-World Data**: Complete phase-by-phase breakdown with measurable impact
  - **Future Opportunities**: Automation, configuration management, pattern library

- **Conjure: GeminiQuotaTracker Inheritance Refactoring** - Reduced code duplication through leyline.QuotaTracker base class
  - **Code Reduction**: 287 → 255 lines (-32 lines, -11.1% reduction)
  - **Inherited Methods**: 11 methods now inherited from `leyline.QuotaTracker` base class
    - `record_request()`, `get_quota_status()`, `can_handle_task()`, `get_current_usage()`
    - `_load_usage()`, `_save_usage()`, `_cleanup_old_data()`, `estimate_file_tokens()`
  - **Preserved Features**: Gemini-specific token estimation (tiktoken + heuristic fallback)
  - **Backward Compatibility**: 100% compatible with existing dict-based configuration
  - **Documentation**: Complete technical guide at `plugins/conjure/docs/quota-tracking.md`
  - **Testing**: All functionality verified (instantiation, quota checking, token estimation, file handling)
  - **Dependencies**: Added `leyline>=1.0.0` for base class inheritance
  - **See Also**: ADR-0002 for architecture decision rationale

- **Methodology Curator Skill** - Surface expert frameworks before creating OR evaluating skills/hooks/agents
  - **New Skill**: `methodology-curator` - Curates proven methodologies from domain masters
    - **Concept**: Based on skill-from-masters approach - ground work in battle-tested frameworks
    - **Creation Workflow**: Surfaces experts → select/blend methodologies → create methodology brief → handoff to create-skill
    - **Evaluation Workflow**: Identify domain → gap analysis vs masters → targeted improvements
    - **Pure Markdown**: No external dependencies, installs with plugin
  - **Domain Modules** (6 domains, 1500+ lines of curated expertise):
    - `instruction-design.md` - Mager (behavioral objectives), Bloom (taxonomy), Gagné (9 events), Sweller (cognitive load), Clark (evidence-based)
    - `code-review.md` - Google Engineering, Fowler (refactoring), Feathers (legacy code), Wiegers (peer reviews), Gee (practical review)
    - `debugging.md` - Zeller (scientific debugging), Agans (9 rules), Spinellis (effective debugging), Miller (debugging questions), Regehr (systems debugging)
    - `testing.md` - Kent Beck (TDD), Freeman/Pryce (GOOS), Meszaros (xUnit patterns), Feathers (legacy testing), Bach/Bolton (exploratory)
    - `knowledge-management.md` - Luhmann (Zettelkasten), Ahrens (smart notes), Bush (memex), Allen (GTD), Forte (PARA/Second Brain)
    - `decision-making.md` - Munger (mental models), Kahneman (System 1/2), Klein (RPD), Duke (thinking in bets), Dalio (principles)
  - **Integration**: Works with `/create-skill`, `/create-hook`, brainstorming workflows
  - **Extensible**: Template provided for adding new domain modules

- **Subagent Auto-Compaction Documentation** - Claude Code 2.1.1+ discovery
  - **New Section**: `conserve:context-optimization/modules/subagent-coordination` - Auto-compaction at ~160k tokens
  - **Model Optimization Guide**: Added context management section for long-running subagents
  - **Log Signature**: Documented `compact_boundary` system message format for debugging
  - **Design Patterns**: State preservation strategies for compaction-aware agent design
  - **Context Thresholds**: Documented warning zones (80%, 90%) and trigger point (~160k)

### Fixed

- **hooks.json validation errors**: Fixed hooks.json matcher format in abstract and memory-palace plugins - changed from object `{"toolName": "Skill"}` to string `"Skill"` per Claude Code SDK requirements
- **#25**: Optimized architecture-paradigms skill to index/router pattern (28.5% reduction)
- **#26**: Modularized optimizing-large-skills skill (38% reduction)
- **#27**: Split large command files with 72% average reduction (bulletproof-skill, validate-hook, pr-review)
- **#28**: Consolidated abstract module bloat to docs/examples/ directory
- **#29**: Optimized agent files with 62% reduction in mcp-subagents
- **#30**: Enhanced JSON escaping with complete control character handling in imbue hooks
- **#31**: Added logging to PyYAML warnings for better CI/CD visibility
- **#32**: Added comprehensive delegation error path tests (12 new test methods)
- **#33**: Added wrapper base validation tests and implemented detect_breaking_changes()
- **#93**: Merged README-HOOKS.md into docs/guides/skill-observability-guide.md
- **#94**: Consolidated conjure CHANGELOG to reference main CHANGELOG
- **#95**: Renamed /pr to /prepare-pr with expanded Mandatory Post-Implementation Protocol workflow
- **Bloat Report Updated**: bloat-scan-report-20260109.md now includes Phase 5 (~52,640 tokens total saved)

### Changed

- **Documentation Debloating (Phase 5)** - Enforced strict line limits across documentation files
  - **hook-types-comprehensive.md**: 748 → 147 lines (table-of-contents pattern)
  - **security-patterns.md**: 904 → 534 lines (consolidated redundant examples)
  - **authoring-best-practices.md**: 652 → 427 lines (removed verbosity)
  - **evaluation-methodology.md**: 653 → 377 lines (extracted implementations)
  - **error-handling-guide.md**: 580 → 316 lines (cross-referenced tutorial)
  - **Deleted outdated plans**: 2 historical files (1,685 lines)
  - **Total impact**: 6,222 → 1,801 lines (3,421 saved, ~3,200 tokens)
  - **Quality preserved**: All detail maintained via progressive disclosure

- **MECW Optimization**: Commands now use modular architecture with progressive loading pattern
  - Large skill modules moved to docs/examples/ for comprehensive guides
  - Stub files provide quick reference with links to detailed documentation
  - Total reduction: 70-79% in command files, 28-62% in skill files
- **Documentation Structure**: Comprehensive guides now centralized in docs/examples/ with categorization:
  - `docs/examples/hook-development/` - Hook types, security patterns
  - `docs/examples/skill-development/` - Authoring best practices, evaluation methodology
- **Testing Coverage**: Added 12+ new test methods for error paths and validation edge cases

## [1.2.3] - 2026-01-08

### Added

- **Error Handling Documentation** - Comprehensive guide for error handling across the ecosystem
  - **New Guide**: `docs/guides/error-handling-guide.md` with implementation patterns
  - **Error Classification**: Standardized system (E001-E099: Critical, E010-E099: Recoverable, E020-E099: Warnings)
  - **Plugin-Specific Patterns**: Detailed scenarios for abstract, conserve, memory-palace, parseltongue, sanctum
  - **Integration**: Connected to leyline:error-patterns for shared infrastructure
  - **Best Practices**: Recovery strategies, testing patterns, monitoring and alerting

- **Conjure Quota Tracking Documentation** - Technical implementation details
  - **New Guide**: `plugins/conjure/docs/quota-tracking.md` for Gemini API quota management
  - **Architecture Details**: Inheritance structure from leyline.QuotaTracker
  - **Token Estimation**: Multi-tier strategy (tiktoken + heuristic fallback)
  - **Usage Patterns**: CLI interface, hook integration, backward compatibility
  - **Performance**: Computational complexity, memory usage, testing patterns

- **Documentation Consolidation** - Merged ephemeral reports into permanent docs
  - **Error Handling Enhancement Report**: Consolidated into `docs/guides/error-handling-guide.md`
  - **GeminiQuotaTracker Refactoring Report**: Consolidated into `plugins/conjure/docs/quota-tracking.md`
  - **ADR-0002**: Already exists for quota tracker refactoring architecture decision
  - **Removed**: Temporary report files from worktrees

- **Branch Name Version Validation** - `/pr-review` now enforces branch name version consistency
  - **BLOCKING check**: If branch contains version (e.g., `skills-improvements-1.2.2`), it MUST match marketplace/project version
  - **Prevents incomplete version bumps**: Catches cases where branch naming indicates 1.2.2 but files still show 1.2.1
  - **Clear error messages**: Suggests either updating version files OR renaming branch to match
  - Supports all project types: Claude marketplace, Python, Node, Rust

- **Claude Code 2.1.0 Compatibility** - Full support for new frontmatter features and behaviors
  - **Skill Hot-Reload**: Skills now auto-reload without session restart
  - **Context Forking**: `context: fork` runs skills in isolated sub-agent context
  - **Agent Field**: `agent: agent-name` specifies agent type for skill execution
  - **Frontmatter Hooks**: Define PreToolUse/PostToolUse/Stop hooks in skill/agent/command frontmatter
  - **Once Hooks**: `once: true` executes hook only once per session
  - **YAML-Style allowed-tools**: Cleaner list syntax instead of comma-separated strings
  - **Wildcard Permissions**: `Bash(npm *)`, `Bash(* install)`, `Bash(git * main)`
  - **Skill Visibility**: `user-invocable: false` hides skills from slash command menu
  - **Agent Disabling**: `Task(AgentName)` syntax for disabling specific agents

- **Documentation Updates** - Comprehensive 2.1.0 feature documentation
  - **Plugin Development Guide**: New section covering all 2.1.0 frontmatter fields
  - **Common Workflows Guide**: Added 2.1.0 features section with examples (moved to `book/src/getting-started/common-workflows.md`)
  - **Skill Authoring Skill**: Updated frontmatter examples with 2.1.0 fields
  - **Hook Authoring Skill**: Added frontmatter hooks, `once: true`, and event types
  - **Documentation Consolidation**: Moved large guides to book/ for better organization
    - Common Workflows (722 lines), Function Extraction Guidelines (571 lines), Migration Guide (507 lines)
    - Archived temporary research and implementation reports to `docs/archive/2026-01-*/`
    - All documentation now complies with size guidelines (docs/ ≤ 500 lines, book/ ≤ 1000 lines)

- **Skill Observability System** (Issue #69) - Phases 4-5: Continual learning metrics and PreToolUse integration
  - **PreToolUse Hook**: `skill_tracker_pre.py` captures skill start time and invocation context
  - **PostToolUse Enhancement**: `skill_tracker_post.py` now calculates accurate duration and continual metrics
  - **Continual Learning Metrics**: Avalanche-style evaluation per skill execution
    - **Stability Gap Detection**: Automatic identification of performance inconsistency (avg - worst accuracy)
    - **Per-iteration metrics**: worst_case_accuracy, average_accuracy, avg_duration_ms
    - **Execution History**: Persistent tracking in `~/.claude/skills/logs/.history.json`
    - **Real-time Alerts**: stderr warnings when stability_gap > 0.3
  - **Skill Memory Storage**: memory-palace now handles all skill execution memory
    - Automatic tracking of every skill invocation across all plugins
    - JSONL log storage per plugin/skill/day with searchable history
    - Command: `/skill-logs` - view and manage skill execution memories
  - **Skill Review**: pensive now handles skill performance analysis
    - Commands: `/skill-review` - analyze skill metrics and stability gaps
    - Commands: `/skill-history` - view recent skill executions with context
    - Integration reference: `docs/guides/skill-observability-guide.md`

- **Parseltongue: Python Linter Agent** - Strict linting enforcement without bypassing checks
  - **New Agent**: `python-linter` - Expert agent for fixing lint errors properly
    - **Core Principle**: FIX, DON'T IGNORE - never add per-file-ignores to bypass lint checks
    - **Supported Rules**: E (pycodestyle), W (warnings), F (pyflakes), I (isort), B (bugbear), C4 (comprehensions), UP (pyupgrade), S (bandit), PL (pylint), D (pydocstyle)
    - **Common Fixes**: D205 (docstring format), E501 (line length), PLR2004 (magic values), PLC0415 (import location), PLR0915 (function length)
    - **Workflow**: Understand rule → fix actual code → refactor if needed → verify passes
  - **Only Acceptable Ignores**: `__init__.py` F401 (re-exports), `tests/**` S101/PLR2004/D103

### Changed

- **Agents Updated** - Added lifecycle hooks to key agents
  - `pensive:code-reviewer`: PreToolUse and Stop hooks for audit logging
  - Escalation configuration added to agents

- **Skill Patterns** - Updated skill patterns in documentation
  - YAML-style allowed-tools shown as preferred syntax
  - Wildcard permission patterns documented
  - Lifecycle hooks demonstrated in skill frontmatter

- **Agents Updated with Hooks** - Added lifecycle hooks to more agents
  - `sanctum:pr-agent`: PreToolUse, PostToolUse, Stop hooks for quality gate audit
  - `sanctum:git-workspace-agent`: PreToolUse hook for read-only validation
  - `conserve:context-optimizer`: PreToolUse, PostToolUse, Stop hooks for audit logging
  - `sanctum:commit-agent`: PreToolUse (Bash, Read), PostToolUse (Bash), Stop hooks for commit audit logging
  - `sanctum:dependency-updater`: PreToolUse (Bash, Write|Edit), PostToolUse (Bash), Stop hooks with security warnings
  - `pensive:architecture-reviewer`: PreToolUse (Read|Grep|Glob), PostToolUse (Bash), Stop hooks for review tracking
  - `pensive:rust-auditor`: PreToolUse (Bash, Grep), PostToolUse (Bash), Stop hooks for unsafe code audit trail

- **Commands Updated with Hooks** - Added lifecycle hooks to high-frequency user-facing commands
  - `/update-dependencies` (sanctum): PreToolUse (Task), Stop hooks with security-critical operation tracking and dry-run mode detection
  - `/pr` (sanctum): PreToolUse (Skill|Task), PostToolUse (Bash), Stop hooks tracking code review options and quality gates
  - `/bloat-scan` (conserve): PreToolUse (Task), Stop hooks tracking scan level and focus area for technical debt metrics

- **Skills Updated with Hooks** - Added lifecycle hooks to critical workflow skills
  - `pr-prep` (sanctum): PreToolUse (Bash), PostToolUse (Write), Stop hooks tracking quality gates and PR template generation
  - `git-workspace-review` (sanctum): PreToolUse (Bash), Stop hooks for git analysis tracking
  - `context-optimization` (conserve): PreToolUse (Read), PostToolUse (Bash), Stop hooks for context pressure monitoring

### Added

- **Frontmatter Validation Tests** - 33 new tests for Claude Code 2.1.0 validation
  - `TestValidate210Fields`: 19 tests for context, hooks, permissions, allowed-tools
  - `TestHas210Features`: 9 tests for feature detection
  - `TestAllHookEventTypes`: 2 tests for hook event validation
  - `TestConstantDefinitions`: 3 tests for constant verification
  - All 62 frontmatter tests pass (was 29, now 62)

- **Base Module Tests** - 25 new tests for abstract.base module
  - `TestSetupImports`: Backwards compatibility verification
  - `TestHasFrontmatterFile`: File reading with error handling
  - `TestFindMarkdownFiles`: Directory traversal and recursion
  - `TestAbstractScript`: Class initialization and lazy loading

### Removed

- **pensieve plugin** - Consolidated into memory-palace and pensive for better integration
  - **Memory storage** (hooks, logging) moved to memory-palace - uses existing observability infrastructure
  - **Review capabilities** (metrics, history) moved to pensive - extends code review toolkit
  - **No functionality lost** - all features preserved with better integration
  - **Migration path**: `/pensieve:metrics` → `/pensive:skill-review`, `/pensieve:history` → `/pensive:skill-history`

## [1.2.1] - 2026-01-05

### Added

- **Tutorials: Skills Showcase** - Interactive demo of skill discovery and usage
  - **New Tutorial**: Visual GIF demonstration of claude-night-market skill capabilities
    - **Skill Discovery**: Browse and count 105+ skills across all plugins
    - **Skill Anatomy**: Examine frontmatter, metadata, and structure
    - **Skill Validation**: Use `abstract:plugin-validator` to check quality
    - **Workflow Composition**: See how skills chain into complex workflows
    - **Dual Documentation**: Concise docs and detailed book chapter
  - **Assets**: VHS tape (`assets/tapes/skills-showcase.tape`) and generated GIF
  - **Integration**: Added to README demos section, book SUMMARY, and tutorials overview
  - **Target Audience**: Beginners learning the skill system, plugin developers understanding architecture

- **Minister: Issue Creation Command** - Complete GitHub issue lifecycle management
  - **New Command**: `/create-issue` - Create GitHub issues with formatting and reference links
    - **Interactive Template Mode**: Guided prompts for bug reports, feature requests, documentation
    - **Smart References**: Auto-fetch and format related issue/PR/doc links
    - **Cross-Repository**: Create issues in any accessible repository
    - **Label Management**: Apply multiple labels with validation
    - **Project Integration**: Auto-add to GitHub Projects v2
    - **Minister Tracker**: Optional auto-capture to project tracker
  - **Complements**: `/close-issue` command for full issue lifecycle coverage
  - **Integration**: Works with minister's initiative tracking and status dashboards

- **Quality Infrastructure** - Three-layer quality system for code standards
  - **New Scripts**:
    - `scripts/run-plugin-lint.sh` - Plugin-specific linting (all or changed plugins)
    - `scripts/run-plugin-typecheck.sh` - Plugin-specific type checking
    - `scripts/run-plugin-tests.sh` - Plugin-specific test execution
    - `scripts/check-all-quality.sh` - Comprehensive quality check with optional report
  - **Documentation**:
    - `docs/quality-gates.md` - Three-layer quality system documentation
    - `docs/testing-guide.md` - Testing patterns and troubleshooting
  - **Pre-Commit Integration**: Hooks run plugin-specific checks on changed files only
  - **Coverage**: ~400+ tests across 10 plugins with automated enforcement

### Changed

- **Pre-commit hooks enhanced** - Plugin-specific lint/typecheck/test hooks for changed plugins
- **README updated** - Added Quality Gates and Testing Guide to documentation table

### Fixed

- **Spec-Kit: Test Fixture Completion** - Fixed 3 skipped parametrized tests in task planning
  - **Fixture Update**: Completed `valid_task_list` fixture with phases 2-4 (Core Implementation, Integration, Polish)
  - **Test Coverage**: All 184 spec-kit tests now passing (previously 181 passed, 3 skipped)
  - **Phase Structure**: Added 8 new tasks across 3 phases with proper dependencies and time estimates
  - **Format Compliance**: Ensured time estimates match regex pattern and action verb requirements
  - **Documentation**: Updated testing guide to reflect spec-kit's 184 tests (up from ~60)

## [1.2.0] - 2026-01-02

### Added

- **Conserve: Static Analysis Integration** - Complete bloat-detector skill with 5 modules
  - **New Module**: `static-analysis-integration.md` - Bridges Tier 1 heuristics to Tier 2 tool-based detection
    - **Python Tools**: Vulture (programmatic API), deadcode (auto-fix), autoflake (import cleanup)
    - **JavaScript/TypeScript**: Knip CLI integration with JSON parsing, tree-shaking detection
    - **Multi-Language**: SonarQube Web API for cyclomatic complexity and duplication metrics
    - **Features**: Auto-detection of available tools, graceful fallback to heuristics, confidence boosting
  - **Total Bloat Detection Coverage**: 2,423 lines across 5 modules
    - `quick-scan.md` (237 lines) - Heuristic detection
    - `git-history-analysis.md` (276 lines) - Staleness and churn metrics
    - `code-bloat-patterns.md` (638 lines) - 5 duplication types, language-specific patterns
    - `documentation-bloat.md` (634 lines) - Readability metrics, 4 similarity algorithms
    - `static-analysis-integration.md` (638 lines) - Tool integration **← NEW**
  - **Validation**: All tests pass, hub-spoke pattern maintained, proper frontmatter

- **Memory Palace: Knowledge Corpus Integration** - Research queue processing and storage
  - **Queue System**: Staging area for research sessions with evaluation rubric
  - **Knowledge Entry**: `codebase-bloat-detection.md` - Comprehensive bloat detection research
    - 43 sources across static analysis, git history, documentation metrics
    - Memory palace format with spatial encoding and cross-references
    - Score: 87/100 (Evergreen threshold: 80+)
  - **Queue Processing**: Automated vetting, approval, and archival workflow
  - **Integration**: Research findings directly applied to conserve plugin implementation

- **Attune Plugin (v1.2.0)** - Full-cycle project development from ideation to implementation
  - **New Commands**:
    - `/attune:brainstorm` - Brainstorm project ideas using Socratic questioning (integrates superpowers)
    - `/attune:specify` - Create detailed specifications from brainstorm session (integrates spec-kit)
    - `/attune:blueprint` - Plan architecture and break down into tasks (integrates superpowers)
    - `/attune:init` - Initialize new project with complete development infrastructure
    - `/attune:execute` - Execute implementation tasks systematically (integrates superpowers)
    - `/attune:upgrade-project` - Add or update configurations in existing projects
    - `/attune:validate` - Validate project structure against best practices
  - **New Agents**:
    - `project-architect` - Guides full-cycle workflow from brainstorming through planning
    - `project-implementer` - Executes implementation with TDD discipline and progress tracking
  - **New Skills**:
    - `project-brainstorming` - Socratic ideation and problem space exploration
    - `project-specification` - Specification creation workflow
    - `project-planning` - Architecture design and task breakdown
    - `project-execution` - Systematic implementation with tracking
    - `project-init` - Interactive project initialization workflow with language detection
    - `makefile-generation` - Generate language-specific Makefiles with standard targets
    - `workflow-setup` - Configure GitHub Actions workflows for CI/CD
    - `precommit-setup` - Set up pre-commit hooks for code quality enforcement
  - **Supported Languages**:
    - **Python**: uv-based dependency management, pytest, ruff, mypy, pre-commit hooks
    - **Rust**: cargo builds, clippy, rustfmt, CI workflows
    - **TypeScript/React**: npm/pnpm/yarn, vite, jest, eslint, prettier
  - **Features**:
    - Hybrid template + dynamic generation approach
    - Non-destructive initialization (prompts before overwriting)
    - Git initialization with comprehensive .gitignore
    - GitHub Actions workflows (test, lint, typecheck/build)
    - Pre-commit hooks configuration
    - Makefile with development targets (help, test, lint, format, build, clean)
    - Project structure creation (src/, tests/, README.md)
    - Version fetching for GitHub Actions and dependencies
    - Project validation with detailed scoring
  - **Phase 1 (Complete)**: Python-only MVP
  - **Phase 2 (Complete)**: Multi-language support (Rust, TypeScript)
  - **Phase 3 (Complete)**: Advanced features (version fetching, validation)
  - **Phase 4 (Complete)**: Integration features
    - `/attune:upgrade-project` - Add missing configs to existing projects with status reporting
    - Custom template locations (~/.claude/attune/templates/, .attune/templates/, $ATTUNE_TEMPLATES_PATH)
    - Plugin project initialization (attune + abstract integration)
    - Reference project template synchronization (auto-update from simple-resume, skrills)
    - Template composition and override system
  - **Templates Based On**: Reference projects (simple-resume, skrills, importobot)

## [1.1.2] - 2026-01-01

### Added

- **Conserve: Bloat Detection & Remediation** - Full codebase cleanup workflow
- **Codebase-wide AI Slop Cleanup** - Systematic removal of AI-generated language patterns
  - Removed ~628 instances of vague AI slop words across 356 files
  - Replaced "comprehensive" with context-specific terms (detailed/deep/thorough/full)
  - Replaced "ensures/ensure" with precise verbs (validates/verify/maintains)
  - Replaced "robust" with "production-grade" or "solid"
  - Replaced marketing language (powerful/seamless/leverage/utilize) with plain terms
  - Affected all file types: Markdown (487 instances), Python (91), Shell/YAML/Makefiles (50)
  - No functional changes, purely stylistic improvements for clarity
  - **New Commands**:
    - `/bloat-scan` - Progressive bloat detection (3 tiers: quick scan, targeted analysis, deep audit)
    - `/unbloat` - Safe bloat remediation with interactive approval and automatic backups
  - **New Agents**:
    - `bloat-auditor` - Orchestrates bloat detection scans and generates prioritized reports
    - `unbloat-remediator` - Executes safe deletions, refactorings, and consolidations with rollback support
  - **New Skill**:
    - `bloat-detector` - Detection algorithms for dead code, God classes, documentation duplication, and dependency bloat
  - **Detection Capabilities**:
    - Tier 1 (2-5 min): Heuristic-based detection using git history (no external tools required)
    - Tier 2 (10-20 min): Static analysis integration (Vulture, Knip) with anti-pattern detection
    - Tier 3 (30-60 min): Deep audit with cyclomatic complexity and cross-file redundancy
  - **Safety Features**:
    - Automatic backup branches before any changes
    - Interactive approval workflow with dry-run mode
    - Test verification after each change with auto-rollback on failure
    - Reversible git operations (git rm/git mv)
  - **Benefits**: 10-20% context reduction on average, identifies technical debt hotspots

## [1.1.1] - 2025-12-30

### Added

- **Project-level agent configuration**: Added `.claude/agents/` with main-thread agent definitions
  - `plugin-developer.md` - Default agent for night-market plugin development (set in `.claude/settings.json`)
  - `code-review-mode.md` - Evidence-based code review sessions with imbue/pensive integration
  - `documentation-mode.md` - Documentation-focused workflows with sanctum integration
  - Enables consistent multi-session agent configuration across all project work
  - Automatic agent loading when starting sessions in project directory

- **LSP setup guidance in main README**: Quick start guide for Language Server Protocol integration
  - Added "Recommended Setup: LSP Integration" section prominently in README
  - Step-by-step setup instructions (enable environment variable, install language servers, verify)
  - Comparison table showing LSP advantages (900x performance, 90% token reduction)
  - List of plugins benefiting from LSP (pensive, sanctum, conserve)
  - Graceful degradation explanation (grep fallback when LSP unavailable)
  - Reference to detailed compatibility documentation

- **Claude Code compatibility reference**: New documentation tracking version-specific features and fixes
  - `plugins/abstract/docs/claude-code-compatibility.md` - Detailed compatibility matrix
  - Version support matrix for ecosystem compatibility
  - Migration guides for Claude Code version upgrades
  - Testing checklist for compatibility verification

### Documentation

- **Claude Code 2.0.74 compatibility**: Updated documentation and agent capabilities for latest release
  - **LSP (Language Server Protocol) Tool**: **Now the preferred default** for code navigation and analysis
    - Added detailed LSP integration patterns section to compatibility documentation
    - Updated `plugins/pensive/agents/code-reviewer.md` with LSP-enhanced review capabilities
    - Updated `plugins/pensive/agents/architecture-reviewer.md` with semantic architecture analysis
    - Updated `plugins/pensive/agents/rust-auditor.md` with rust-analyzer integration
    - Updated `plugins/sanctum/commands/update-docs.md` with LSP documentation verification
    - Updated `plugins/sanctum/skills/doc-updates/SKILL.md` with LSP accuracy checking
    - Updated `plugins/conserve/skills/context-optimization/modules/mecw-principles.md` with LSP token optimization
    - Documented 900x performance improvement for reference finding (50ms vs 45s)
    - Language support: TypeScript, Rust, Python, Go, Java, Kotlin, C/C++, PHP, Ruby, C#, PowerShell, HTML/CSS
    - **Strategic Positioning**: LSP is now the **default/preferred** approach across all plugins
      - Pensive agents default to LSP for code review, architecture analysis, Rust audits
      - Sanctum commands default to LSP for documentation verification
      - Conserve skills recommend LSP for token optimization
      - Grep positioned as fallback when LSP unavailable
      - Recommendation: Enable `ENABLE_LSP_TOOL=1` permanently in environment
  - **Security Fix - allowed-tools enforcement**: Documented critical security bug fix
    - Created "Tool Restriction Patterns" section in compatibility documentation
    - Documented previous bug: `allowed-tools` restrictions were NOT being enforced (< 2.0.74)
    - Documented fix: Tool restrictions now properly applied (2.0.74+)
    - Added security patterns for read-only analysis, safe execution, and untrusted input processing
    - Audit results: No current plugins use `allowed-tools` (verified via ecosystem scan)
    - Added best practices for tool restriction design
  - **Improved /context visualization**: Documented enhanced context monitoring
    - Updated `plugins/conserve/skills/context-optimization/modules/mecw-principles.md`
    - Skills/agents now grouped by source plugin
    - Better visibility into plugin-level context consumption
    - Sorted token counts for optimization
    - Improved MECW compliance monitoring
  - **Terminal setup improvements**: Documented extended terminal support
    - Added support for Kitty, Alacritty, Zed, Warp terminals
    - Enhanced cross-platform compatibility
  - **User Experience**: Documented UX improvements
    - ctrl+t shortcut in /theme to toggle syntax highlighting
    - Syntax highlighting info in theme picker
    - macOS keyboard shortcut improvements (opt vs alt display)
  - **Bug Fixes**: Documented resolved issues
    - Fixed visual bug in /plugins discover selection indicator
    - Fixed syntax highlighting crash
    - Fixed Opus 4.5 tip incorrectly showing

- **Claude Code 2.0.73 compatibility**: Updated documentation for latest Claude Code release
  - **Session Forking**: Documented `--session-id` + `--fork-session` workflow patterns (2.0.73+)
    - Added detailed session forking patterns section to compatibility documentation
    - Documented use cases for sanctum (git workflows), imbue (parallel analysis), pensive (code reviews), memory-palace (knowledge intake)
    - Added best practices, naming conventions, and lifecycle management guidance
    - Created advanced patterns: decision tree exploration, experiment-driven development, parallel testing
    - Integration guidance with subagent delegation patterns
  - **Plugin Discovery**: Enhanced metadata best practices for search filtering (2.0.73+)
    - Plugin discover screen now supports search by name, description, marketplace
    - Recommendations for search-friendly plugin descriptions
    - Guidelines for descriptive keywords in plugin.json metadata
  - **Image Viewing**: Documented clickable [Image #N] links for media workflows (2.0.73+)
    - Updated scry plugin compatibility (media generation preview)
    - Updated imbue plugin compatibility (visual evidence artifacts)
    - Quick preview support for attached and generated images
  - **User Experience**: Documented UX improvements
    - alt-y yank-pop for kill ring history cycling
    - Improved /theme command and theme picker UI
    - Unified SearchBox across resume, permissions, and plugins screens
  - **Performance**: Fixed slow input history cycling and message submission race condition
  - **VSCode Extension**: Tab icon badges for pending permissions (blue) and unread completions (orange)

- **Claude Code 2.0.72 compatibility**: Updated documentation for latest Claude Code release
  - **Claude in Chrome (Beta)**: Documented native browser control integration
    - Complements scry plugin's Playwright-based browser recording
    - Added compatibility guidance to `plugins/scry/README.md`
    - Updated `plugins/scry/skills/browser-recording/SKILL.md` with Chrome integration notes
    - Updated `plugins/scry/commands/record-browser.md` with usage recommendations
    - Positioning: Native Chrome for interactive debugging, Playwright for automation/CI/CD
  - **User experience improvements**: Thinking toggle changed from Tab to Alt+T
  - **Performance improvements**: 3x faster @ mention file suggestions in git repositories
  - **Bug fixes**: `/context` command now respects custom system prompts in non-interactive mode

- **Claude Code 2.0.71 compatibility**: Updated documentation for Claude Code release
  - **Bash glob pattern support**: Documented fix for shell glob patterns (`*.txt`, `*.png`) in permission system
    - Updated `plugins/abstract/skills/hook-authoring/modules/hook-types.md`
    - Updated `plugins/abstract/skills/hook-authoring/modules/security-patterns.md`
    - Added migration guidance for removing glob pattern workarounds
  - **MCP server loading fix**: Documented fix for `.mcp.json` loading with `--dangerously-skip-permissions`
    - Enables fully automated CI/CD workflows with MCP servers
    - Updated hook authoring documentation with CI/CD examples
  - **New commands**: Documented `/config toggle` and `/settings` alias for configuration management

### Compatibility

- **Verified**: Tested with Claude Code 2.0.74
- **Recommended**: Claude Code 2.0.74+ for LSP integration, tool restrictions, and improved /context visualization
- **Notable Features**:
  - 2.0.74+: LSP tool, allowed-tools security fix, improved /context grouping
  - 2.0.73+: Session forking, plugin discovery, image viewing
  - 2.0.72+: Claude in Chrome integration
  - 2.0.71+: Bash glob patterns, MCP loading fix
  - 2.0.70+: Wildcard permissions, improved context accuracy
- **Minimum**: Claude Code 2.0.65+ for full feature support

## [1.1.0] - 2025-12-27

### Changed

- **Version alignment**: All plugins and the root workspace now report version 1.1.0
- **Spec-kit command naming**: Standardized to `/speckit-*` for naming consistency

### Documentation

- **API references**: Updated spec-kit command names and version tables to match 1.1.0

## [1.0.4] - 2025-12-22

### Added

- **Abstract skill assurance framework**: Reliable skill discovery and validation infrastructure
- **Compliance tests**: Trigger isolation and enforcement level tests for skill assurance

### Changed

- **Sanctum fix-pr**: Out-of-scope issue creation now mandatory for PR workflows
- **Commands restructured**: Eliminated duplicate command names across plugins (do-issue, reinstall-all-plugins)
- **Capabilities documentation**: Added feature-review and standardized hook types

### Fixed

- **Compliance**: Addressed PR #42 review feedback for skill assurance

## [1.0.3] - 2025-12-19

### Added

- **Imbue feature-review skill**: Evidence-based prioritization for feature requests and bug triage
- **Memory-palace PreToolUse hook**: Persist intake queue directly from hook for reliable queue management

### Changed

- **Sanctum do-issue command**: Modularized for better token efficiency
- **Imbue tests**: Test updates across review analyst, catchup, and skill modules

### Fixed

- **Sanctum fix-pr**: Removed emojis from example outputs for cleaner formatting
- **Lock files**: Updated across imbue, memory-palace, pensive, and spec-kit plugins

## [1.0.2] - 2025-12-18

### Added

- **Conservation hooks**: Session-start integration that automatically loads optimization guidance
- **Conservation bypass modes**: `CONSERVATION_MODE` environment variable (quick/normal/deep)
- **Sanctum do-issue command**: New workflow for addressing GitHub issues
- **Sanctum session notifications**: `session_complete_notify.py` hook for session completion alerts
- **Minister plugin**: Officially added to marketplace (project management with GitHub integration)

### Changed

- **Documentation overhaul**: Expanded `book/src/reference/capabilities-reference.md` with complete skill, command, agent, and hook listings for all plugins
- **Conserve README**: Added session start integration docs, bypass modes table, and threshold guidelines
- **Plugin versions**: All plugins bumped to 1.0.2 for consistency
- **Skill modules**: Refined content across abstract, conserve, imbue, leyline, pensive, sanctum, and spec-kit

### Improved

- **Context optimization**: Updates to MECW patterns and monitoring across conserve and leyline
- **Skill authoring docs**: Enhanced persuasion principles, TDD methodology, and anti-rationalization modules
- **Hook authoring**: Updated security patterns and performance guidelines

## [1.0.1] - 2025-12-18

### Fixed

- **Security scanning**: Exclude `.venv` and non-code directories from Bandit and other security scans
- **Hook portability**: Improved cross-platform hook execution

### Changed

- **Scope-guard modularization**: Broke down scope-guard into smaller, focused modules
- **Workflow-improvement**: Added workflow-improvement capability to sanctum
- **Plugin versions**: Updated versions across all plugins

### Technical

- Merged from PR #24

## [1.0.0] - 2025-12-15

### Added

- **Initial release** of the Claude Night Market plugin ecosystem
- **11 plugins**: abstract, archetypes, conjure, conserve, imbue, leyline, memory-palace, parseltongue, pensive, sanctum, spec-kit
- **Core infrastructure**: Skills, commands, agents, and hooks framework
- **Documentation**: README, capabilities reference, and per-plugin documentation

### Plugins Overview

| Plugin | Purpose |
|--------|---------|
| abstract | Meta-skills infrastructure for plugin development |
| archetypes | Architecture paradigm selection (14 paradigms) |
| conjure | Intelligent delegation to external LLMs |
| conserve | Resource optimization and context management |
| imbue | Workflow methodologies and review scaffolding |
| leyline | Storage patterns and data persistence |
| memory-palace | Spatial memory techniques (method of loci) |
| parseltongue | Language detection and multi-language support |
| pensive | Code review toolkit (7 specialized skills) |
| sanctum | Git operations and workspace management |
| spec-kit | Specification-driven development |

### Technical

- Merged from PR #8
- Commit: bd7d2ce

[1.3.6]: https://github.com/athola/claude-night-market/compare/v1.3.5...v1.3.6
[1.3.5]: https://github.com/athola/claude-night-market/compare/v1.3.4...v1.3.5
[1.3.4]: https://github.com/athola/claude-night-market/compare/v1.3.3...v1.3.4
[1.3.3]: https://github.com/athola/claude-night-market/compare/v1.3.2...v1.3.3
[1.3.2]: https://github.com/athola/claude-night-market/compare/v1.3.1...v1.3.2
[1.3.1]: https://github.com/athola/claude-night-market/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/athola/claude-night-market/compare/v1.2.9...v1.3.0
[1.2.5]: https://github.com/athola/claude-night-market/compare/v1.2.4...v1.2.5
[1.2.4]: https://github.com/athola/claude-night-market/compare/v1.2.3...v1.2.4
[1.2.3]: https://github.com/athola/claude-night-market/compare/v1.2.1...v1.2.3
[1.2.1]: https://github.com/athola/claude-night-market/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/athola/claude-night-market/compare/v1.1.2...v1.2.0
[1.1.2]: https://github.com/athola/claude-night-market/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/athola/claude-night-market/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/athola/claude-night-market/compare/v1.0.4...v1.1.0
[1.0.4]: https://github.com/athola/claude-night-market/compare/v1.0.3...v1.0.4
[1.0.3]: https://github.com/athola/claude-night-market/compare/v1.0.2...v1.0.3
[1.0.2]: https://github.com/athola/claude-night-market/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/athola/claude-night-market/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/athola/claude-night-market/releases/tag/v1.0.0
