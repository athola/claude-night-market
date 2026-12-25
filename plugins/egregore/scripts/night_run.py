"""The night-run driver: one task at a time, evidence before advancing.

This is the deterministic half of the harness. It is Python rather than
a ``Workflow`` script for two reasons, both checked against the harness
contract rather than assumed:

- A ``Workflow`` script has no filesystem or subprocess access, so it
  could not run a test suite or read a diff. Ground truth would have to
  come from an agent's report, which is the thing this design exists to
  avoid.
- A ``Workflow`` run does not outlive its session. The documentation is
  explicit that exiting Claude Code starts the next run fresh. A night
  is longer than a session is guaranteed to be.

A plain process, in contrast, is something a watchdog can restart.

The order of operations is the contract:

1. Dispatch the implementer off-plan, through conjure's delegation
   executor. What it says is no evidence of success. It is quoted only
   when the dispatch failed and changed no file, which is BLOCKED.
2. Read every path the implementer wrote, and revert anything out of
   scope **before** any judge is invoked. A judge that never sees the
   violation cannot be argued into permitting it. "Every path" is
   load-bearing and was once untrue: the fence read ``git diff
   --name-only``, which lists tracked modifications only, so an
   implementer that created a file was judged against an empty list.
   ``worktree_git.touched_files`` unions that diff with ``git status
   --porcelain -uall``, and ``worktree_git.revert_offenders`` reverts
   each kind with the command that works on it, since ``git checkout
   --`` cannot remove a file git has never seen.
3. Run the task's own evidence command and keep the exit code and the
   raw output.
4. Ask the babysitter for a verdict, showing it only the diff and the
   captured output.
5. Reconcile: past the two BLOCKED arms the verdict is the evidence's,
   in both directions. A babysitter FAIL over green evidence becomes a
   PASS with the objection recorded as dissent, on the reasoning that a
   model disagreeing with a passing test is a comment on the
   specification. See ``scripts/verdict.py``.

Every command runs as argv with no shell. The gate refuses any handoff
command containing a shell metacharacter, so by the time the driver sees
one it is already a plain word list.
"""

from __future__ import annotations

import argparse
import importlib
import os
import re
import shlex
import signal
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from budget import Budget
    from handoff_gate import Handoff

import budget as budget_mod
import scope
import verdict as verdict_mod
import window as window_mod
import worktree_git as wt
from worktree_git import Completed, GitFailed, Runner

#: Marker the delegation executor emits when no provider answered.
PROVIDERS_EXHAUSTED = "providers_exhausted"

#: Characters of a failed implementer's output kept in the reason.
IMPLEMENTER_TAIL_CHARS = 500

#: Repository-relative path to conjure's delegation entry point.
CONJURE_EXECUTOR = "plugins/conjure/scripts/delegation_executor.py"

#: Exit code used when a command exceeds its timeout, matching the
#: convention `timeout(1)` uses so logs read consistently.
TIMEOUT_EXIT = 124

#: Exit code when the walk broke after it had side effects. The gate's
#: refusals own 1 to 4 and mean nothing ran, so this sits outside them.
WALK_BROKEN_EXIT = 5


def _argv_from_text(text: str) -> list[str]:
    """Split a command an operator wrote as text into argv.

    Three commands reach the runner as text rather than as a word list:
    a task's ``evidence.command``, and a handoff's ``commands.setup``
    and ``commands.full_test``. All three are read from JSON someone
    wrote by hand, so text is the shape they genuinely arrive in.

    Splitting them here, and nowhere else, is the point. Every other
    caller already holds an argv and passes it through, so there is no
    join-then-split round trip left for a caller to imitate by building
    the string by hand. The gate refuses shell metacharacters before a
    handoff command gets this far, so this parses a plain word list.
    """
    return shlex.split(text)


class SubprocessRunner:
    """The real runner.

    Runs the given argv without a shell, so a metacharacter that slipped
    past the gate fails loudly as a literal argument rather than quietly
    executing. Stderr is merged into stdout because a crash is evidence
    too, and a filter that only reads stdout is silent on exactly the
    runs worth waking up for.
    """

    def run(
        self,
        command: Sequence[str],
        cwd: Path | None = None,
        timeout: int = 0,
        env: Mapping[str, str] | None = None,
    ) -> Completed:
        """Run ``command`` as argv and capture everything it printed."""
        argv = list(command)
        if not argv:
            return Completed(returncode=1, output="empty command")
        try:
            proc = subprocess.Popen(
                argv,
                cwd=cwd,
                # Nothing here sends input, and a CLI such as llm reads an
                # inherited pipe until it closes.
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                # A byte that is not UTF-8 must not discard the whole run's
                # output: the output is the evidence.
                errors="replace",
                env=dict(env) if env is not None else None,
                # Its own process group, so a timeout can kill what the
                # command spawned. ``uv run pytest`` leaves pytest as a
                # grandchild that killing the direct child would orphan.
                start_new_session=True,
            )
        except OSError as exc:
            return Completed(returncode=127, output=f"could not run {argv[0]!r}: {exc}")
        try:
            stdout, stderr = proc.communicate(timeout=timeout or None)
        except subprocess.TimeoutExpired as exc:
            os.killpg(proc.pid, signal.SIGKILL)
            try:
                stdout, stderr = proc.communicate(timeout=_DRAIN_TIMEOUT_S)
            except subprocess.TimeoutExpired:
                # A descendant that left the group still holds the pipe.
                # Keep what had arrived when the first wait expired.
                stdout, stderr = _text(exc.stdout), _text(exc.stderr)
            partial = stdout + stderr
            note = f"timed out after {timeout}s"
            return Completed(
                returncode=TIMEOUT_EXIT,
                output=f"{partial}\n{note}" if partial else note,
            )
        return Completed(
            returncode=proc.returncode, output=stdout + stderr, stdout=stdout
        )


#: Seconds to collect output after the process group is killed.
_DRAIN_TIMEOUT_S = 5


def _text(captured: bytes | str | None) -> str:
    """``TimeoutExpired`` carries bytes even when the pipe was text."""
    if captured is None:
        return ""
    if isinstance(captured, bytes):
        return captured.decode("utf-8", errors="replace")
    return captured


#: A babysitter takes the captured facts and answers with
#: ``(verdict, reason, next_instruction)``.
Babysitter = Callable[..., "tuple[str, str, str]"]


@dataclass
class TaskResult:
    """Everything the morning review needs about one task."""

    task_id: str
    verdict: str
    reason: str
    attempts: int = 0
    dissent: bool = False
    ledger: list[dict[str, Any]] = field(default_factory=list)


def _command_timeout(handoff: Handoff) -> int:
    """Seconds an evidence, setup or full-suite command may run.

    Without a bound one hung test run wedges the unattended night: the
    watchdog relaunches a dead session, not a live hang. Separate from
    implementer_timeout_s, because a suite slower than an implementer
    turn would otherwise read as exit 124 and BLOCKED.
    """
    return int(handoff.budget.get("command_timeout_s", 3600))


def _dispatch_implementer(
    runner: Runner,
    handoff: Handoff,
    task: Mapping[str, Any],
    workdir: Path,
    steer: str,
) -> Completed:
    """Hand the task to a non-Anthropic provider and log whatever it says."""
    provider = handoff.implementer.get("provider", "auto")
    timeout = int(handoff.budget.get("implementer_timeout_s", 900))
    files = [str(f) for f in task.get("files") or []]
    prompt = (
        f"Task {task.get('id')}: {task.get('title')}.\n"
        f"Change: {task.get('change')}\n"
        f"Touch only these files: {', '.join(files)}.\n"
        f"{steer}"
    )
    argv = [
        "python3",
        CONJURE_EXECUTOR,
        provider,
        prompt,
        "--timeout",
        str(timeout),
    ]
    if files:
        argv += ["--files", *files]
    return runner.run(argv, cwd=workdir, timeout=timeout)


def _record(
    result: TaskResult,
    attempt: int,
    evidence: Mapping[str, Any],
    observed: Completed,
    final: verdict_mod.Verdict,
) -> None:
    """Append one row to the proof ledger. Only this function writes it."""
    result.ledger.append(
        {
            "task": result.task_id,
            "attempt": attempt,
            "command": evidence.get("command", ""),
            "exit": observed.returncode,
            "expect": evidence.get("expect", "pass"),
            "output": observed.output,
            "verdict": final.verdict,
        }
    )
    result.verdict = final.verdict
    result.reason = final.reason
    result.dissent = final.dissent


def _revert_out_of_scope(
    runner: Runner,
    workdir: Path,
    scope_result: scope.ScopeResult,
    result: TaskResult,
) -> tuple[str, bool]:
    """Revert an attempt's out-of-scope edits and record the outcome.

    Returns the steer for the next attempt, and True when a revert
    failed, which blocks the task because the edits are still in the tree.
    """
    offenders = scope_result.violating
    unreverted = wt.revert_offenders(runner, workdir, offenders)
    if unreverted:
        result.verdict = "BLOCKED"
        result.reason = (
            f"out of scope ({scope_result.reason}): {offenders}; "
            f"{unreverted} could not be reverted"
        )
        steer = (
            "Your last attempt edited files outside the task's scope "
            f"({', '.join(offenders)}). Reverting "
            f"{', '.join(unreverted)} failed, so those edits are still "
            "in the tree. Touch only the files the task names."
        )
        return steer, True
    result.verdict = "FAIL"
    result.reason = f"out of scope ({scope_result.reason}): {offenders}"
    steer = (
        "Your last attempt edited files outside the task's scope "
        f"({', '.join(offenders)}). Those edits were reverted. Touch "
        "only the files the task names."
    )
    return steer, False


def _judge_attempt(
    task: Mapping[str, Any],
    handoff: Handoff,
    workdir: Path,
    runner: Runner,
    *,
    babysitter: Babysitter,
    implementer_output: str,
) -> tuple[Completed, verdict_mod.Verdict, str | None]:
    """Run the evidence command and reconcile it with the babysitter.

    Returns what the command printed, the final verdict, and the
    babysitter's next instruction (None when it was not consulted).
    """
    evidence = task.get("evidence") or {}
    observed = runner.run(
        _argv_from_text(str(evidence.get("command", ""))),
        cwd=workdir,
        timeout=_command_timeout(handoff),
    )
    _raise_if_usage_limited(observed)
    objective = verdict_mod.objective_check(
        evidence,
        exit_code=observed.returncode,
        output=observed.output,
        diff_lines=wt.diff_line_count(runner, workdir),
        cap=int(handoff.scope.get("max_diff_lines", 200)),
        implementer_output=implementer_output,
    )
    if objective.blocking:
        return observed, verdict_mod.reconcile("BLOCKED", objective), None
    sitter_verdict, sitter_reason, next_instruction = babysitter(
        task=task,
        diff=wt.review_diff(runner, workdir),
        test_output=observed.output,
        test_exit=observed.returncode,
    )
    final = verdict_mod.reconcile(sitter_verdict, objective, sitter_reason)
    return observed, final, next_instruction


def run_task(
    task: Mapping[str, Any],
    handoff: Handoff,
    workdir: Path,
    runner: Runner,
    *,
    babysitter: Babysitter,
    budget: Budget | None = None,
) -> TaskResult:
    """Drive one task to a verdict, retrying up to the item's budget.

    ``budget`` is egregore's own :class:`budget.Budget`. When it is in
    cooldown the task stops before anything is dispatched, so the night
    shift respects the same rate-limit window ``watchdog.sh`` reads. A
    second cooldown file would be a second source of truth.
    """
    max_attempts = int(handoff.budget.get("max_attempts_per_task", 3))
    allow_paths: Sequence[str] = handoff.scope.get("allow_paths") or []
    evidence = task.get("evidence") or {}
    allow_fallback = bool(handoff.implementer.get("allow_on_plan_fallback", False))

    result = TaskResult(task_id=str(task.get("id")), verdict="FAIL", reason="")
    steer = ""

    if budget is not None and budget_mod.is_in_cooldown(budget):
        result.verdict = "BLOCKED"
        result.reason = (
            f"cooldown active until {budget.cooldown_until}; the night shift "
            "waits out the same rate-limit window the watchdog reads"
        )
        return result

    base = wt.head(runner, workdir)
    for attempt in range(1, max_attempts + 1):
        result.attempts = attempt

        dispatched = _dispatch_implementer(runner, handoff, task, workdir, steer)
        wt.uncommit_since(runner, workdir, base)
        if PROVIDERS_EXHAUSTED in dispatched.output and not allow_fallback:
            result.verdict = "BLOCKED"
            result.reason = (
                f"{PROVIDERS_EXHAUSTED}: no delegation provider answered, and this "
                "item does not set implementer.allow_on_plan_fallback"
            )
            return result

        touched = wt.touched_files(runner, workdir)
        if dispatched.returncode != 0 and not touched:
            result.verdict = "BLOCKED"
            result.reason = (
                f"the implementer exited {dispatched.returncode} and changed no "
                f"file: {dispatched.output.strip()[-IMPLEMENTER_TAIL_CHARS:]}"
            )
            return result

        scope_result = scope.check(allow_paths, touched)
        if not scope_result.ok:
            steer, blocked = _revert_out_of_scope(runner, workdir, scope_result, result)
            if blocked:
                return result
            continue

        observed, final, next_instruction = _judge_attempt(
            task,
            handoff,
            workdir,
            runner,
            babysitter=babysitter,
            implementer_output=dispatched.output,
        )
        steer = next_instruction or steer
        _record(result, attempt, evidence, observed, final)
        if final.verdict in {"PASS", "BLOCKED"}:
            return result

    return result


#: Rough characters-per-token divisor used to estimate on-plan spend.
#: The divisor is a rough guess. It exists so the ceiling trips
#: on the right order of magnitude. When the real babysitter reports usage
#: from ``claude --output-format json``, prefer that number over this.
CHARS_PER_TOKEN = 4


#: Characters of the discarded diff kept in the proof. The same bound
#: the babysitter uses: enough to see what was attempted, not enough to
#: turn a ledger into a dump.
DISCARD_DIFF_CHARS = 4000


@dataclass
class Discarded:
    """What the working tree held when the item parked.

    ``files`` were reverted. ``untracked`` were left where they are: a
    blind ``git clean -fd`` would take the setup artifacts with them and
    make the resume pay for setup a second time.
    """

    files: list[str] = field(default_factory=list)
    untracked: list[str] = field(default_factory=list)
    diff: str = ""


@dataclass
class ItemResult:
    """The outcome of walking one work item to a stopping point."""

    item: str
    status: str
    reason: str = ""
    committed: list[str] = field(default_factory=list)
    tasks: list[TaskResult] = field(default_factory=list)
    full_suite: dict[str, Any] | None = None
    estimated_tokens: int = 0
    discarded: Discarded | None = None


def estimate_tokens(text: str) -> int:
    """Estimate the on-plan tokens a string costs. See ``CHARS_PER_TOKEN``."""
    return max(1, len(text) // CHARS_PER_TOKEN)


def topo_sort(tasks: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Order tasks so every dependency precedes its dependents.

    Ties keep declared order, so a reader of ``tasks.md`` sees the same
    sequence the night ran. A cycle raises rather than picking an order:
    the gate is supposed to have caught it, and a walker that quietly
    guessed would hide the gate being wrong.
    """
    by_id = {str(t.get("id")): t for t in tasks}
    if len(by_id) != len(tasks):
        raise ValueError("duplicate task ids; the gate is supposed to refuse them")
    ordered: list[Mapping[str, Any]] = []
    placed: set[str] = set()
    remaining = [str(t.get("id")) for t in tasks]

    while remaining:
        ready = [
            tid
            for tid in remaining
            if all(
                dep not in by_id or dep in placed
                for dep in by_id[tid].get("depends_on") or []
            )
        ]
        if not ready:
            raise ValueError(f"dependency cycle among tasks: {sorted(remaining)}")
        for tid in ready:
            ordered.append(by_id[tid])
            placed.add(tid)
            remaining.remove(tid)
    return ordered


def _headers_in(text: str) -> dict[str, str]:
    """Pull any rate-limit headers the CLI echoed into its error output.

    The CLI does not expose response headers as data, so the only place
    they appear is the error text it prints. Reading them there is a
    scrape, and it degrades to an empty mapping rather than a wrong
    answer when the format changes.
    """
    found: dict[str, str] = {}
    for name in (*window_mod.RESET_HEADERS, "retry-after"):
        match = re.search(rf"{re.escape(name)}\s*[:=]\s*(\S+)", text, re.IGNORECASE)
        if match:
            found[name] = match.group(1)
    return found


def _discard_uncommitted(runner: Runner, worktree: Path) -> Discarded | None:
    """Record what a parked task left behind, then revert it.

    The task that parked the item was dispatched before it was judged,
    so the implementer had already written something. Those edits carry
    no proof row and no commit: invisible to the morning review, and
    applied a second time on top of themselves when the task is
    dispatched again. Recording them keeps them reviewable, and
    reverting keeps the resume honest about what the diff contains.

    Returns None when there was nothing to discard, so a clean park does
    not grow an empty section.
    """
    files = wt.changed_files(runner, worktree)
    untracked = wt.untracked(runner, worktree)
    if not files and not untracked:
        return None

    diff = wt.git_query(runner, worktree, "diff", "HEAD")[-DISCARD_DIFF_CHARS:]
    if files:
        wt.git_query(runner, worktree, *wt.RESTORE_FROM_HEAD, ".")
    return Discarded(files=files, untracked=untracked, diff=diff)


class BudgetExhausted(Exception):
    """Raised when a babysitter call would cross the item's token ceiling."""


UsageLimited = window_mod.UsageLimited


def _raise_if_usage_limited(observed: Completed) -> None:
    """Turn a quota refusal into an exception, leaving real failures alone.

    A test that fails because the code is wrong and a test that fails
    because the account is out of tokens both exit non-zero. Only the
    second should stop the night, so the two are told apart here rather
    than by the retry loop, which would otherwise burn its attempts on a
    limit no retry can lift.
    """
    if observed.returncode == 0:
        return
    if not _looks_like_a_refusal(observed.output):
        return
    kind = window_mod.classify(observed.output)
    if kind in ("rate_limit", "spend_limit"):
        raise UsageLimited(kind, observed.output)


#: Text that only an API refusal produces. ``classify`` reads a bare
#: "429" anywhere in the output, which is right for a provider response
#: and wrong for the evidence command, because that command is a test
#: suite and a suite asserting on an HTTP status is ordinary. Parking on
#: one recorded no failure and had the watchdog relaunch every thirty
#: minutes against a red test that could never go green on its own. The
#: plain words "rate limit", "quota" and "anthropic" are absent for the
#: same reason: a failing assertion prints them as readily as a refusal.
_REFUSAL_MARKERS = (
    "rate_limit_error",
    "overloaded_error",
    "api error",
    "usage limit reached",
    "credit balance",
    *window_mod.SPEND_MARKERS,
)


def _looks_like_a_refusal(text: str) -> bool:
    """Return True if the output reads as an API refusal, not a test failure."""
    low = text.lower()
    return any(marker in low for marker in _REFUSAL_MARKERS)


def _metered_babysitter(
    babysitter: Babysitter,
    spend: list[int],
    budget: Budget | None,
    ceiling: int | None,
) -> Babysitter:
    """Wrap a babysitter so its cost is counted, and capped, before it runs.

    The check happens here rather than between tasks because this is
    where the spend happens. Checking between tasks lets a run overshoot
    by a whole task's cost, and a ceiling that can be exceeded is not a
    ceiling. ``spend`` is a one-element list so the count survives across
    calls without a class.

    The charge is the judge prompt as rendered, which shows only the tail
    of the diff and of the test output. Charging the whole of both parked
    items on budget the judge never saw.
    """
    # Imported at call time, as main() does, because claude_babysitter
    # imports this module.
    sitter_module = importlib.import_module("claude_babysitter")
    tail_chars: int = (
        babysitter.tail_chars
        if isinstance(babysitter, sitter_module.ClaudeBabysitter)
        else sitter_module.DEFAULT_TAIL_CHARS
    )

    def metered(**kwargs: Any) -> tuple[str, str, str]:
        shown: str = sitter_module.render_prompt(
            kwargs.get("task", {}),
            str(kwargs.get("diff", "")),
            str(kwargs.get("test_output", "")),
            kwargs.get("test_exit", 0),
            tail_chars,
        )
        cost = estimate_tokens(shown)
        if ceiling is not None and spend[0] + cost > ceiling:
            raise BudgetExhausted(
                f"this check would cost about {cost} on-plan tokens, taking the "
                f"run to {spend[0] + cost} against a ceiling of {ceiling}"
            )
        spend[0] += cost
        if budget is not None:
            budget.estimated_tokens_used += cost
        return babysitter(**kwargs)

    return metered


def _is_registered_worktree(runner: Runner, root: Path, worktree: Path) -> bool:
    """Report whether git already tracks ``worktree`` as a worktree of ``root``."""
    listing = wt.git(runner, root, "worktree", "list", "--porcelain")
    if listing.returncode != 0:
        return False
    wanted = str(worktree.resolve())
    return any(
        line in (f"worktree {wanted}", f"worktree {worktree}")
        for line in listing.output.splitlines()
    )


def _committed_task_ids(runner: Runner, worktree: Path, handoff: Handoff) -> set[str]:
    """Task ids already committed on the item branch (subjects ``<tid>: ...``).

    Raises ``GitFailed`` when the range does not resolve: an empty answer
    would dispatch every committed task again over its own changes.
    """
    log = wt.git_query(
        runner, worktree, "log", "--format=%s", f"{handoff.base_branch}..HEAD"
    )
    return {line.split(":", 1)[0] for line in log.splitlines() if ":" in line}


def _pending_tasks(
    tasks: Sequence[Mapping[str, Any]], done: set[str]
) -> list[Mapping[str, Any]]:
    """Tasks in dependency order, less those already committed."""
    return [task for task in topo_sort(tasks) if str(task.get("id")) not in done]


def _prepare_worktree(
    runner: Runner, root: Path, worktree: Path, handoff: Handoff
) -> str | None:
    """Cut the item's worktree and run its setup command.

    Returns ``None`` when the item is ready to walk, or the reason it
    cannot start. Both exit codes used to be discarded, so a branch name
    already in use, or a stale worktree, left the run executing tasks
    against whatever directory was already at that path, and a
    failed ``uv sync`` left every later test failing for a reason that
    had nothing to do with the task the babysitter was judging.
    """
    # A parked item resumes in the worktree it left; cutting the branch
    # again failed with "a branch named ... already exists". Setup still
    # runs on a resume, because the last run may have stopped on it.
    if not _is_registered_worktree(runner, root, worktree):
        added = wt.git(
            runner,
            root,
            "worktree",
            "add",
            "-b",
            handoff.branch,
            str(worktree),
            handoff.base_branch,
        )
        if added.returncode != 0:
            return f"git worktree add exited {added.returncode}: {added.output[:200]}"

    setup = handoff.commands.get("setup")
    if not setup:
        return None

    prepared = runner.run(
        _argv_from_text(str(setup)), cwd=worktree, timeout=_command_timeout(handoff)
    )
    if prepared.returncode != 0:
        return f"{setup} exited {prepared.returncode}: {prepared.output[:200]}"
    return None


def _commit_task(runner: Runner, worktree: Path, task: Mapping[str, Any]) -> str | None:
    """Commit one passing task. Returns the failure reason, or ``None``.

    Stages and commits the task's own files only. An implementer can
    stage a stray itself, and a commit without a pathspec takes the whole
    index, so the pathspec is what keeps the stray out.

    Both exit codes are read. They used to be discarded while the task id
    was appended to ``committed`` unconditionally, so the morning's proof
    named commits that do not exist. A pre-commit hook rejecting the
    change is the ordinary way that happens.
    """
    tid = str(task.get("id"))
    files = [str(f) for f in task.get("files") or []]
    staged = wt.git(runner, worktree, "add", "--", *files)
    committed = wt.git(
        runner, worktree, "commit", "-m", f"{tid}: {task.get('title')}", "--", *files
    )
    if staged.returncode == 0 and committed.returncode == 0:
        return None

    failure = staged if staged.returncode != 0 else committed
    return (
        f"{tid} passed but could not be committed (exit "
        f"{failure.returncode}): {failure.output[:200]}"
    )


def _final_full_suite(
    runner: Runner, worktree: Path, handoff: Handoff
) -> tuple[dict[str, Any], str | None]:
    """Run the item's last gate. Returns its record and any failure reason."""
    full = handoff.commands.get("full_test")
    if not full:
        # Recorded rather than skipped. Omitting the section made "the
        # gate passed" and "the gate was never asked to run" read
        # identically in the morning's proof.
        return (
            {
                "command": None,
                "skipped": True,
                "reason": "the handoff declares no commands.full_test",
            },
            None,
        )

    observed = runner.run(
        _argv_from_text(str(full)), cwd=worktree, timeout=_command_timeout(handoff)
    )
    record = {
        "command": str(full),
        "exit": observed.returncode,
        "output": observed.output,
        "skipped": False,
    }
    if observed.returncode != 0:
        return record, f"the full suite exited {observed.returncode}"
    return record, None


def _suite_on_committed_tree(
    runner: Runner, worktree: Path, handoff: Handoff, result: ItemResult
) -> tuple[dict[str, Any], str | None]:
    """Revert uncommitted edits, then run the final suite.

    Edits to allowed files that no task lists are never committed, so a
    suite run over them judged a tree the branch does not hold. They are
    recorded and reverted first, the same as at a park.
    """
    result.discarded = _discard_uncommitted(runner, worktree)
    return _final_full_suite(runner, worktree, handoff)


def _item_worktree(root: Path, item: str, declared: object) -> Path:
    """Resolve the item's worktree, refusing one that leaves the repository.

    ``root / declared`` is not a containment check. Python's path join
    discards the left side when the right is absolute, so a handoff
    naming ``/`` put the run in the filesystem root, and ``..`` segments
    walked out of it. Nothing validated this key, and what runs inside
    the result is ``git checkout -- .`` and ``git clean -fd``.
    """
    if declared is None or declared == "":
        # The default runs the same checks: `item` is a handoff field too.
        declared = f".egregore/worktrees/{item}"
    if not isinstance(declared, str):
        raise ValueError(
            f"handoff worktree must be a string, got {type(declared).__name__}"
        )

    candidate = PurePosixPath(declared)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(
            f"handoff worktree {declared!r} must be a relative path inside "
            "the repository, with no parent segments"
        )

    resolved = (root / candidate).resolve()
    if resolved != root.resolve() and root.resolve() not in resolved.parents:
        raise ValueError(f"handoff worktree {declared!r} resolves outside {root}")
    return resolved


def _discard_at_park(runner: Runner, worktree: Path, result: ItemResult) -> None:
    """Discard what a stopped item left, recording a git failure as the status.

    This runs outside the task loop's handler, and a raise here would
    leave the item with no proof at all.
    """
    try:
        result.discarded = _discard_uncommitted(runner, worktree)
    except GitFailed as failed:
        stopped = f"{result.reason}; then " if result.reason else ""
        result.status = "git_failed"
        result.reason = f"{stopped}discarding the parked edits failed: {failed}"


def run_item(  # noqa: PLR0913 - budget and budget_path travel together; bundling them into a holder would be ceremony for one call site
    handoff: Handoff,
    tasks: Sequence[Mapping[str, Any]],
    root: Path,
    runner: Runner,
    *,
    babysitter: Babysitter,
    budget: Budget | None = None,
    budget_path: Path | None = None,
) -> ItemResult:
    """Walk one item's tasks to a stopping point, committing as it goes.

    ``budget_path``, when given, is where the cooldown is written after a
    usage limit. Without it the cooldown lives only in memory and the
    watchdog relaunches into the same rate limit, which is what happened
    before: nothing in production called ``save_budget`` at all.

    Stops at the first task that does not pass, at the on-plan token
    ceiling, or at the end of the list. In every case the tasks that
    already passed stay committed. A stop is not a rollback: a task with
    a proof row is reviewable work whatever happened after it.
    """
    limits = handoff.budget
    ceiling = int(limits.get("claude_token_ceiling", 0)) or None
    result = ItemResult(item=handoff.item, status="ready")

    opened = _open_item(root, runner, handoff, result)
    if opened is None:
        return result
    worktree, done = opened

    spend = [0]
    for task in _pending_tasks(tasks, done):
        tid = str(task.get("id"))

        try:
            task_result = run_task(
                task,
                handoff,
                worktree,
                runner,
                babysitter=_metered_babysitter(babysitter, spend, budget, ceiling),
                budget=budget,
            )
        except (BudgetExhausted, GitFailed) as stopped:
            # A spent budget parks the item for a resume. A git failure
            # breaks the walk, and main exits WALK_BROKEN_EXIT on it.
            result.status = (
                "parked_budget"
                if isinstance(stopped, BudgetExhausted)
                else "git_failed"
            )
            result.reason = f"stopped at {tid}: {stopped}"
            break
        except UsageLimited as limited:
            result.status = f"parked_{limited.kind}"
            result.reason = _park_on_usage_limit(limited, tid, budget, budget_path)
            break
        result.tasks.append(task_result)

        if task_result.verdict != "PASS":
            result.status = "parked_task"
            result.reason = f"{tid} ended {task_result.verdict}: {task_result.reason}"
            break

        uncommitted = _commit_task(runner, worktree, task)
        if uncommitted is not None:
            result.status = "commit_failed"
            result.reason = uncommitted
            break
        result.committed.append(tid)

    result.estimated_tokens = spend[0]
    _close_item(runner, worktree, handoff, result)
    return result


def _open_item(
    root: Path, runner: Runner, handoff: Handoff, result: ItemResult
) -> tuple[Path, set[str]] | None:
    """Resolve and prepare the item's worktree, and read what it committed.

    Returns the worktree and the ids of tasks already committed there, or
    None after recording on *result* why the item could not start.
    """
    try:
        worktree = _item_worktree(root, handoff.item, handoff.worktree)
    except ValueError as exc:
        result.status = "setup_failed"
        result.reason = str(exc)
        return None

    unprepared = _prepare_worktree(runner, root, worktree, handoff)
    if unprepared is not None:
        result.status = "setup_failed"
        result.reason = unprepared
        return None

    # A resumed item keeps its committed tasks; running them again would
    # apply their changes twice.
    try:
        done = _committed_task_ids(runner, worktree, handoff)
    except GitFailed as unreadable:
        result.status = "git_failed"
        result.reason = f"cannot tell which tasks are committed: {unreadable}"
        return None
    return worktree, done


def _park_on_usage_limit(
    limited: UsageLimited,
    tid: str,
    budget: Budget | None,
    budget_path: Path | None,
) -> str:
    """Record the cooldown a usage limit starts, and return why the item parked.

    The cooldown is saved to ``budget_path`` when one is given, so the
    watchdog relaunches after the window rather than into it.
    """
    cooldown = budget if budget is not None else budget_mod.Budget()
    resume_at = window_mod.record_reset(
        cooldown,
        window_mod.parse_reset(_headers_in(limited.text), limited.text),
    )
    if budget_path is not None:
        budget_mod.save_budget(cooldown, budget_path)
    return (
        f"stopped at {tid}: {limited.kind}. Capacity is expected back "
        f"at {resume_at.isoformat()}; the watchdog resumes then."
    )


def _close_item(
    runner: Runner, worktree: Path, handoff: Handoff, result: ItemResult
) -> None:
    """Discard a stopped item's edits, or run the final suite on a ready one."""
    if result.status != "ready":
        _discard_at_park(runner, worktree, result)
        return
    result.full_suite, red = _suite_on_committed_tree(runner, worktree, handoff, result)
    if red is not None:
        result.status = "full_suite_red"
        result.reason = red


def write_proof(item_dir: Path, result: ItemResult) -> Path:
    """Write the item's proof ledger. Only this function writes it."""
    lines = [
        f"# Proof: {result.item}",
        "",
        f"**Status**: {result.status}",
    ]
    if result.reason:
        lines += ["", f"**Why it stopped**: {result.reason}"]
    lines += [
        "",
        f"**Estimated on-plan tokens**: {result.estimated_tokens}",
        "",
        "## Evidence",
        "",
        "| Task | Attempt | Evidence command | Exit | Expect | Verdict |",
        "|------|---------|------------------|------|--------|---------|",
    ]
    for task_result in result.tasks:
        for row in task_result.ledger:
            lines.append(
                f"| {row['task']} | {row['attempt']} | `{row['command']}` | "
                f"{row['exit']} | {row['expect']} | {row['verdict']} |"
            )
    dissenting = [t for t in result.tasks if t.dissent]
    if dissenting:
        lines += ["", "## Babysitter dissents (the evidence was green anyway)", ""]
        lines += [f"- {t.task_id}: {t.reason}" for t in dissenting]
    if result.full_suite:
        lines += ["", "## Full suite", ""]
        if result.full_suite.get("skipped"):
            lines.append(f"Skipped: {result.full_suite['reason']}")
        else:
            lines.append(
                f"`{result.full_suite['command']}` exited {result.full_suite['exit']}"
            )
    if result.discarded is not None:
        lines += [
            "",
            "## Discarded at park",
            "",
            "The task that parked this item had already been dispatched, so "
            "these edits existed with no proof row and no commit. They are "
            "recorded here and the tree was reverted, so a resume does not "
            "apply them twice.",
        ]
        if result.discarded.files:
            lines += ["", f"**Reverted**: {', '.join(result.discarded.files)}"]
        if result.discarded.untracked:
            lines += [
                "",
                "**Left in place, untracked**: "
                f"{', '.join(result.discarded.untracked)}",
            ]
        if result.discarded.diff:
            lines += ["", "```diff", result.discarded.diff.rstrip(), "```"]

    lines += ["", "## Committed", ""]
    lines += [f"- {tid}" for tid in result.committed] or ["- (nothing)"]
    lines.append("")

    item_dir.mkdir(parents=True, exist_ok=True)
    path = item_dir / "proof.md"
    # A path that is not UTF-8 holds surrogates, which strict encoding
    # refuses, and the proof is the record of the run.
    path.write_text("\n".join(lines), encoding="utf-8", errors="backslashreplace")
    return path


def _configured_judge(root: Path) -> list[str] | None:
    """Return the judge argv: the environment first, then config.json.

    None leaves the babysitter on the claude CLI. A setting that is
    present and unusable raises ``ValueError``.
    """
    sitter_module = importlib.import_module("claude_babysitter")
    from_env = sitter_module.judge_command_from_env()
    if from_env:
        return list(from_env)
    config_module = importlib.import_module("config")
    path = root / ".egregore" / "config.json"
    try:
        cfg = config_module.load_config(path)
    except (OSError, ValueError) as exc:
        raise ValueError(f"cannot read the judge from {path}: {exc}") from exc
    return list(cfg.agent.judge_command) or None


def _blocking_babysitter(reason: str) -> Babysitter:
    """Return a babysitter that blocks every task without calling a model."""

    def blocked(**_: Any) -> tuple[str, str, str]:
        return ("BLOCKED", reason, "")

    return blocked


def main(
    argv: Sequence[str] | None = None,
    *,
    runner: Runner | None = None,
    babysitter: Babysitter | None = None,
) -> int:
    """Walk one handed-off item unattended: gate, walk, proof.

    Exit codes: the gate's own (1 to 4) when the item is refused, and
    then nothing has run; 0 when the walk stopped somewhere the proof
    describes (every task passed, or parked on budget, usage, or a task
    that would not pass); 5 (``WALK_BROKEN_EXIT``) when the walk itself
    broke, on worktree setup, a git command, a commit, or the final full
    suite.

    ``runner`` and ``babysitter`` are injection points for tests. In
    production the babysitter is the real claude CLI, imported here and
    not at module level because it imports this module.
    """
    parser = argparse.ArgumentParser(description="Night-shift item runner")
    parser.add_argument("--item-dir", required=True, type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--budget-path",
        type=Path,
        default=None,
        help="Cooldown ledger (default: <root>/.egregore/budget.json)",
    )
    parser.add_argument("--model", default="sonnet", help="Babysitter model")
    parser.add_argument("--timeout", type=int, default=120, help="Babysitter seconds")
    args = parser.parse_args(argv)

    gate = importlib.import_module("handoff_gate")
    verdict = gate.check_item(args.item_dir)
    if verdict.code != gate.READY:
        print(f"{verdict.state}: {args.item_dir}", file=sys.stderr)
        for problem in verdict.problems:
            print(f"  - {problem}", file=sys.stderr)
        return int(verdict.code)
    handoff, tasks = gate.load_item(args.item_dir)

    runner = runner or SubprocessRunner()
    if babysitter is None:
        babysitter_module = importlib.import_module("claude_babysitter")
        try:
            babysitter = babysitter_module.ClaudeBabysitter(
                runner=runner,
                model=args.model,
                timeout=args.timeout,
                judge_cmd=_configured_judge(args.root),
            )
        except ValueError as exc:
            # The operator chose a judge that cannot be used. Claude is not
            # asked in its place, because the diff would go to it.
            print(f"BLOCKED: {exc}", file=sys.stderr)
            babysitter = _blocking_babysitter(str(exc))
    budget_path = args.budget_path or args.root / ".egregore" / "budget.json"

    result = run_item(
        handoff,
        tasks,
        args.root,
        runner,
        babysitter=babysitter,
        budget=budget_mod.load_budget(budget_path),
        budget_path=budget_path,
    )
    proof = write_proof(args.item_dir, result)
    print(f"{result.status}: {proof}")
    if result.status == "ready" or result.status.startswith("parked_"):
        return 0
    return WALK_BROKEN_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
