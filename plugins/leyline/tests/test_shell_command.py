"""Behavior of the canonical git commit detector in leyline/shell_command.py."""

from __future__ import annotations

import time

import pytest

from leyline.shell_command import (
    git_commit_end,
    git_commit_message_offset,
    git_commit_spans,
    is_git_commit,
)


@pytest.mark.parametrize(
    "command",
    [
        "if true; then git commit -m x; fi",
        "for f in a; do git commit -m x; done",
        "{ git commit -m x; }",
        "time git commit -m x",
        "! git commit -m x",
        "out=$(git commit -m x)",
        "`git commit -m x`",
        "git -C 'my repo' commit -m x",
        'git -C "my repo" commit -m x',
        "sudo -u bob git commit -m x",
        "sudo -E git commit -m x",
        "/usr/bin/env git commit -m x",
        "git \\\n  commit -m x",
    ],
)
def test_compound_and_wrapped_commits_are_detected(command: str) -> None:
    """Shell keywords, groups, substitutions and quoted option values hid commits."""
    assert is_git_commit(command)


@pytest.mark.parametrize(
    "command",
    [
        "git commit-tree HEAD^{tree}",
        'echo "then git commit"',
        "git log --grep commit",
        "timeout git-status",
        "sudo -u bob git status",
    ],
)
def test_non_commits_stay_undetected(command: str) -> None:
    assert not is_git_commit(command)


@pytest.mark.parametrize(
    ("command", "feeder"),
    [
        ("printf 'fix' | git commit -F -", "printf"),
        ("cat msg | sed s/a/b/ | git commit --file=-", "cat"),
        ("git add -A && printf 'fix' | git commit --file - -q", "printf"),
        ("printf 'fix' | git commit -F-", "printf"),
        ("printf 'fix' | git commit -qF-", "printf"),
        ("printf 'fix' | git commit --file=-", "printf"),
        ("printf 'fix' | git commit --file -", "printf"),
        ("git add -A; printf 'fix' | git commit -F -", "printf"),
        ("git add -A && cat msg | git commit -F -", "cat"),
        ("git add -A || true; echo fix | tr a b | git commit -F -", "echo"),
    ],
)
def test_message_read_from_stdin_starts_at_the_pipeline(
    command: str, feeder: str
) -> None:
    """With ``-F -`` the message arrives from the commands piped into the commit."""
    offset = git_commit_message_offset(command)
    assert offset is not None
    assert command[offset:].startswith(feeder)


@pytest.mark.parametrize(
    "command",
    [
        "printf 'x' > notes.txt && git commit -m clean",
        "printf 'x' | tee notes.txt; git commit -F msg.txt",
        "echo hi | git commit -m clean",
    ],
)
def test_message_offset_is_the_commit_when_stdin_is_not_the_message(
    command: str,
) -> None:
    offset = git_commit_message_offset(command)
    assert offset is not None
    assert command[offset:].startswith("git commit")


def test_message_offset_is_none_without_a_commit() -> None:
    assert git_commit_message_offset("git status") is None


@pytest.mark.parametrize(
    "flags",
    [
        "git " + "-C " * 200 + "x",
        "git " + "-C 'a' " * 200 + "x",
        "git " + "-c a=b " * 200 + "x",
        "git " + "--git-dir x " * 200 + "x",
        "a=$( " * 200 + "x",
        "sudo " + "-a sudo " * 200 + "x",
    ],
)
def test_repeated_options_and_prefixes_are_scanned_in_linear_time(
    flags: str,
) -> None:
    """Overlapping patterns made 38 repeated flags take 46 seconds.

    A hook killed at 2s is treated as allow, so a slow scan let the commit
    through unchecked.
    """
    command = f"{flags}; git commit -m fix"
    began = time.perf_counter()
    assert is_git_commit(command)
    assert time.perf_counter() - began < 0.1


@pytest.mark.parametrize(
    "command",
    [
        "cat <<-EOF > notes\n\tit's\n\tEOF\ngit commit -m x",
        "cat <<'EOF' > notes\nit's\nEOF\ngit commit -m x",
        'cat <<"EOF" > notes\nit\'s\nEOF\ngit commit -m x',
        "echo ${#x} # it's\ngit commit -m x",
        "echo 'a # b'; git commit -m x",
    ],
)
def test_quotes_in_comments_and_heredocs_do_not_hide_a_later_commit(
    command: str,
) -> None:
    """An apostrophe in a comment or heredoc body swallowed the next lines."""
    assert is_git_commit(command)


def test_every_commit_in_a_chain_has_its_own_message_span() -> None:
    """A vow that read only the first commit missed an amend chained after it."""
    command = "git commit -m a && printf 'b' | git commit --amend -F - ; git status"
    spans = [command[start:end] for start, end in git_commit_spans(command)]
    assert spans == ["git commit -m a ", "printf 'b' | git commit --amend -F - "]


def test_message_spans_are_empty_without_a_commit() -> None:
    assert git_commit_spans("git status && echo commit") == []


@pytest.mark.parametrize(
    "command",
    [
        "bash -c 'git commit -m x'",
        'sh -c "git commit -m x"',
        "sh -lc 'git commit -m x'",
        "bash -o pipefail -c 'git commit -m x'",
        "bash +o history -c 'git commit -m x'",
        "bash --norc -c 'git commit -m x'",
        "bash --rcfile rc -c 'git commit -m x'",
        "/bin/zsh -c 'git commit -m x'",
        "sudo bash -c 'git commit -m x'",
        'bash -c "git commit -m \\"two words\\""',
        "bash -c git\\ commit",
        "eval git commit -m x",
        'eval "git commit -m x"',
        "bash -c \"bash -c 'git commit -m x'\"",
        'bash -c "bash -c \'bash -c \\"git commit -m x\\"\'"',
        "echo ok && bash -c 'git commit -m x'",
    ],
)
def test_commit_inside_a_shell_script_argument_is_detected(command: str) -> None:
    """GIVEN a shell or eval as the segment's command, THEN its script is read.

    ``bash -c 'git commit'`` runs the commit as surely as the bare form.
    """
    assert is_git_commit(command)


@pytest.mark.parametrize(
    "command",
    [
        "bash -c",
        "bash",
        "bash script.sh",
        "bash -x script.sh",
        "bash --version",
        "bash -c 'git status'",
        "eval echo git commit",
        "eval",
        "echo \"bash -c 'git commit -m x'\"",
        "echo eval git commit -m x",
        "grep 'sh -c' notes # git commit",
    ],
)
def test_shell_invocations_without_a_commit_script_stay_undetected(
    command: str,
) -> None:
    """GIVEN a shell with no -c script, or text that merely mentions one."""
    assert not is_git_commit(command)


def test_script_nesting_is_followed_three_shells_deep_and_no_further() -> None:
    """The depth cap bounds recursion; a fourth nested shell is not read."""
    three_deep = 'bash -c "bash -c \'bash -c \\"git commit -m x\\"\'"'
    four_deep = 'bash -c "bash -c \'bash -c \\"bash -c \\\\\\"git commit\\\\\\"\\"\'"'

    assert is_git_commit(three_deep)
    assert not is_git_commit(four_deep)


@pytest.mark.parametrize(
    "suffix",
    [" 2>&1", " >&2", " &> /dev/null", " &>> log"],
    ids=["dup-stdout", "dup-stderr", "redirect-both", "append-both"],
)
def test_redirection_ampersand_does_not_end_the_commit_span(suffix: str) -> None:
    """GIVEN a commit with a redirection, THEN the span runs to the real separator."""
    command = f"git commit -m x{suffix}; git status"

    assert git_commit_spans(command) == [(0, command.index(";"))]


def test_background_ampersand_ends_the_commit_span() -> None:
    """A bare ``&`` is a separator: the next command is not the message."""
    command = "git commit -m x & git status"

    assert git_commit_spans(command) == [(0, command.index("&"))]


@pytest.mark.parametrize(
    "opener",
    ["<<EOF", "<<-EOF", "<<'EOF'", '<<"EOF"'],
    ids=["plain", "dash", "single-quoted", "double-quoted"],
)
def test_heredoc_message_keeps_its_separators_inside_the_span(opener: str) -> None:
    """GIVEN a heredoc message holding ``;`` and ``&&``, THEN the span ends after it.

    The body is the message, so separators in it must not end the commit.
    The indented ``EOF`` under ``<<-`` must still close the body, or the
    ``&&`` after it would be read as message text.
    """
    closing = "\tEOF" if opener == "<<-EOF" else "EOF"
    command = (
        f"git commit -F - {opener}\nsubject; more && text\n{closing}\n&& echo done"
    )

    assert git_commit_spans(command) == [(0, command.index("&& echo done"))]


def test_unterminated_heredoc_message_runs_to_the_end_of_the_command() -> None:
    """A heredoc with no closing line must not raise or hang the hook."""
    command = "git commit -F - <<EOF\nsubject; more && text"

    assert git_commit_spans(command) == [(0, len(command))]


def test_commands_inside_a_shell_heredoc_body_are_scanned() -> None:
    """``bash <<EOF`` runs its body, so a commit on a body line is a commit."""
    command = "bash <<EOF\necho ready\ngit commit -m x\nEOF"

    assert is_git_commit(command)
    assert git_commit_message_offset(command) == command.index("git commit")


def test_escaped_quote_inside_double_quotes_does_not_close_the_string() -> None:
    """GIVEN a backslash-escaped quote in a string, THEN a later ``;`` stays quoted."""
    assert not is_git_commit('echo "a\\"; git commit -m x"')


def test_unterminated_double_quote_still_splits_later_separators() -> None:
    """An unclosed ``"`` is a plain character, so a later commit is not hidden."""
    assert is_git_commit('echo "unterminated && git commit -m x')


def test_unterminated_single_quote_still_splits_later_separators() -> None:
    assert is_git_commit("echo 'unterminated && git commit -m x")


def test_escaped_separator_does_not_split_the_command() -> None:
    """An escaped semicolon is an argument, so the words after it are not a command."""
    assert not is_git_commit("echo a\\; git commit -m x")


def test_comment_hides_a_commit_until_the_line_ends() -> None:
    command = "echo hi # git commit -m x\ngit status"

    assert not is_git_commit(command)


def test_hash_inside_a_word_does_not_start_a_comment() -> None:
    assert is_git_commit("echo a#b && git commit -m x")


def test_git_commit_end_is_where_the_first_commit_segment_ends() -> None:
    command = "git commit -m x && git status"

    assert git_commit_end(command) == command.index("&&")


def test_git_commit_end_is_none_without_a_commit() -> None:
    assert git_commit_end("git status && ls") is None


@pytest.mark.parametrize(
    "command",
    [
        "'git' commit -m x",
        '"git" commit -m x',
        "\\git commit -m x",
        "git 'commit' -m x",
        "env 'git' commit -m x",
    ],
    ids=["single-quoted", "double-quoted", "backslash", "quoted-subcommand", "wrapped"],
)
def test_quoted_or_escaped_git_is_still_detected(command: str) -> None:
    """GIVEN a quoted ``git``, THEN the commit is detected like the bare form."""
    assert is_git_commit(command)


@pytest.mark.parametrize(
    "command",
    [
        "setsid git commit -m x",
        "setsid -f git commit -m x",
        "flock /tmp/l git commit -m x",
        "flock -w 5 /tmp/l git commit -m x",
        "ionice -c3 git commit -m x",
        "ionice -c 3 -n 7 git commit -m x",
        "stdbuf -oL git commit -m x",
        "stdbuf -o L git commit -m x",
        "busybox sh -c 'git commit -m x'",
        "watch -n 5 git commit -m x",
        "watch -d git commit -m x",
        "flock /tmp/l -c 'git commit -m x'",
        "flock -w 5 /tmp/l -c 'git commit -m x'",
        "flock /tmp/l git commit -c x",
        "flock --wait 5 /tmp/l -c 'git commit -m x'",
        "flock -nw 5 /tmp/l -c 'git commit -m x'",
        "flock --wait 5 /tmp/l git commit -m x",
        "flock -nw 5 /tmp/l git commit -m x",
        "flock --timeout=5 /tmp/l git commit -m x",
        # getopt: the first value letter takes the rest of the bundle.
        "flock -wE /tmp/l git commit -m x",
        "flock -w5 /tmp/l git commit -m x",
        "flock -nw5 /tmp/l -c 'git commit -m x'",
        "flock /tmp/l git commit -m '-c'",
        "watch -n 1 git commit -c x",
        "watch 'git commit -m x'",
        'watch -n1 "git commit -m x"',
        "watch -x git commit -m x",
        "busybox ash -c 'git commit -m x'",
        "busybox hush -c 'git commit -m x'",
    ],
)
def test_more_process_wrappers_are_seen_through(command: str) -> None:
    """Each of these runs git commit, and a gate built on is_git_commit
    treated a False here as "no commit".
    """
    assert is_git_commit(command)


@pytest.mark.parametrize(
    "command",
    ["flock /tmp/l -c 'git log'", "watch 'git status'", "watch -n 2 ls"],
)
def test_wrapper_scripts_that_do_not_commit_stay_false(command: str) -> None:
    assert not is_git_commit(command)


@pytest.mark.parametrize("repeats", [50, 200, 5000])
def test_nested_watch_is_read_in_linear_time(repeats: int) -> None:
    """`watch`'s script and its arguments are the same words, read once."""
    began = time.perf_counter()
    assert not is_git_commit("watch " * repeats)
    assert time.perf_counter() - began < 0.5


@pytest.mark.parametrize("flag", ["-x", "-tx", "-xn1", "-n1 -x", "--exec", "--exe"])
def test_watch_in_exec_mode_reads_its_arguments_as_words(flag: str) -> None:
    """Exec mode runs argv with no shell, so a quoted word stays one word."""
    assert is_git_commit(f"watch {flag} env A='a b' git commit -m x")


def test_a_value_that_holds_an_x_is_not_exec_mode() -> None:
    """In ``-nx`` the x is the interval's value, so the rest is a script."""
    assert is_git_commit("watch -nx 'cd repo; git commit -m x'")


def test_watch_under_other_wrappers_still_reaches_the_commit() -> None:
    assert is_git_commit("sudo watch -n 5 nice git commit -m x")
    assert is_git_commit("watch watch watch watch watch git commit -m x")
