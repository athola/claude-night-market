"""Read a handoff command's argv for what an unattended run must refuse.

``command_bypasses`` names the words that skip a quality gate or destroy
work: ``--no-verify``, ``SKIP=``, a forced or deleting push, a hard
reset, an ``rm`` both recursive and forced. ``inline_code`` names an interpreter handed code as a
string, which hides a command from the first check. Both judge words,
not text, so flag order, spacing and short-option bundling cannot change
the answer. ``handoff_gate`` calls both before any command runs.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

#: Git options that come before the subcommand and take the next word as
#: their value, so the subcommand is found by skipping both.
_GIT_GLOBAL_OPTIONS_WITH_VALUE = frozenset(
    {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
)

#: ``git -c`` keys that change what a later word means: an alias renames
#: a forbidden subcommand, and ``core.hooksPath`` disables the hooks.
_GIT_CONFIG_BYPASS_KEYS = ("alias.", "core.hookspath")

#: ``git commit`` short options that consume the rest of their bundle as
#: a value, so ``-mn`` is the message "n" and not ``--no-verify``.
_COMMIT_VALUE_SHORTS = "mFCctu"

#: Shells that run a string passed with ``-c``, bundled or not.
_SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "fish"})

#: Per interpreter: the short-option letters and the long options that
#: hand it code as a string. A letter counts inside a bundle (``-Ic``,
#: ``-pe``). ``ruby -r`` is absent: its argument names a library.
_CODE_OPTIONS = {
    "node": ("ep", ("--eval", "--print")),
    "perl": ("eE", ()),
    "ruby": ("e", ()),
    "php": ("r", ()),
    "lua": ("e", ()),
    "bun": ("ep", ("--eval", "--print")),
}

#: Interpreters that take code through a subcommand.
_CODE_SUBCOMMANDS = {"deno": "eval"}

#: Options that take the next word as their value, per interpreter. The
#: value is skipped, not read as the program. A shell's ``-o`` and ``-O``
#: also bundle (``bash -eo pipefail -c``), so ``_interpreter_options``
#: counts them instead.
_VALUE_OPTIONS = {
    "shell": frozenset({"--rcfile", "--init-file"}),
    "python": frozenset({"-W", "-X", "--check-hash-based-pycs"}),
    "node": frozenset({"-r", "--require", "--import", "--loader"}),
    "perl": frozenset({"-I", "-M", "-m"}),
    "ruby": frozenset({"-r", "-I", "-C"}),
    "deno": frozenset({"-L", "--log-level"}),
    "env": frozenset({"-u", "--unset", "-C", "--chdir"}),
}


def inline_code(argv: Sequence[str]) -> str | None:
    """Return the interpreter in ``argv`` that is handed code as a string.

    ``sh -c "git push --force"`` is one word to ``command_bypasses``, so
    whatever the string says is never judged. Only the interpreter's own
    options count: the scan skips the value of an option that takes one
    (``bash -o pipefail -c``) and stops at the first operand, at ``--``,
    and at python's ``-m``. ``python -m pytest -c pytest.ini`` passes
    ``-c`` to pytest, not to python.
    """
    for index, word in enumerate(argv):
        tool = word.rsplit("/", 1)[-1]
        family = (
            "shell"
            if tool in _SHELLS
            else "python"
            if tool.startswith(("python", "pypy"))
            else tool
        )
        options = _interpreter_options(argv[index + 1 :], family)
        if tool == "env" and any(
            o == "-S" or o.startswith("--split-string") for o in options
        ):
            return word
        if tool in _CODE_SUBCOMMANDS:
            takes_value = _VALUE_OPTIONS.get(family, frozenset())
            consumed = sum(1 + (o in takes_value) for o in options)
            if argv[index + 1 + consumed : index + 2 + consumed] == [
                _CODE_SUBCOMMANDS[tool]
            ]:
                return word
        letters, longs = _CODE_OPTIONS.get(tool, ("", ()))
        if family in ("shell", "python"):
            letters = "c"
        if any(_hands_over_code(o, letters, longs) for o in options):
            return word
    return None


def _interpreter_options(words: Sequence[str], family: str) -> list[str]:
    """Return the option words that belong to the interpreter itself."""
    takes_value = _VALUE_OPTIONS.get(family, frozenset())
    markers = ("-", "+") if family == "shell" else ("-",)
    options: list[str] = []
    values = 0
    for word in words:
        # No value here starts with a marker, so a shell option that turns
        # out to carry its value attached (``zsh -opipefail``) skips nothing.
        if values and not (family == "shell" and word.startswith(markers)):
            values -= 1
            continue
        if word == "--" or not word.startswith(markers):
            break
        options.append(word)
        if family == "python" and word == "-m":
            break
        values = int(word in takes_value)
        if family == "shell" and not word.startswith("--"):
            # A shell takes one name per o or O, wherever it is bundled.
            values = word.count("o") + word.count("O")
    return options


def _hands_over_code(option: str, letters: str, longs: Sequence[str]) -> bool:
    """Say whether one option word passes code to its interpreter."""
    if option.startswith("--"):
        return option.split("=", 1)[0] in longs
    return any(letter in option[1:] for letter in letters)


def command_bypasses(argv: Sequence[str]) -> list[str]:
    """Return what in ``argv`` bypasses a quality gate or destroys work.

    Judged on words, not text, so flag order, spacing and short-option
    bundling cannot change the answer. ``git`` and ``rm`` are looked for
    at every position because wrappers (``uv run``, ``env``) put them
    anywhere. An unattended run is exactly when nobody is watching the
    bypass, so an ambiguous word is refused rather than admitted.
    """
    found = [
        word
        for word in argv
        if word.startswith("SKIP=") or word.split("=", 1)[0] == "--no-verify"
    ]
    for index, word in enumerate(argv):
        tool = word.rsplit("/", 1)[-1]
        if tool == "git":
            found += _git_bypasses(argv[index + 1 :])
        elif tool == "rm":
            found += _rm_bypasses(argv[index + 1 :])
    return list(dict.fromkeys(found))


def _long_option(word: str, option: str) -> bool:
    """Match ``option`` or an abbreviation of it.

    git and GNU getopt both accept an unambiguous prefix of a long
    option, so ``--forc`` is ``--force``. An ambiguous prefix matches
    too, which only refuses a command git would reject anyway.
    """
    name = word.split("=", 1)[0]
    return len(name) > len("--") and name.startswith("--") and option.startswith(name)


def _git_bypasses(args: Sequence[str]) -> list[str]:
    """Judge one git invocation, given the words after ``git``."""
    found: list[str] = []
    index = 0
    while index < len(args) and args[index].startswith("-"):
        option, _, attached = args[index].partition("=")
        takes_value = option in _GIT_GLOBAL_OPTIONS_WITH_VALUE and not attached
        value = attached
        if takes_value and index + 1 < len(args):
            value = args[index + 1]
        if option in {"-c", "--config-env"} and value.lower().startswith(
            _GIT_CONFIG_BYPASS_KEYS
        ):
            found.append(f"{option} {value}")
        index += 2 if takes_value else 1
    if index >= len(args):
        return found

    subcommand, rest = args[index], args[index + 1 :]
    judge = _GIT_SUBCOMMAND_BYPASSES.get(subcommand)
    return found + judge(rest) if judge else found


def _short_letters(word: str, value_letters: str = "") -> str:
    """Return the letters of a short-option bundle, or "" for any other word.

    Reading stops at the first letter in ``value_letters``, because that
    option takes the rest of the bundle as its value.
    """
    if not word.startswith("-") or word.startswith("--"):
        return ""
    letters = word[1:]
    for index, letter in enumerate(letters):
        if letter in value_letters:
            return letters[: index + 1]
    return letters


def _push_bypasses(args: Sequence[str]) -> list[str]:
    """Force or delete in any spelling, including ``+ref`` and ``:ref``."""
    long_forms = (
        "--force",
        "--force-with-lease",
        "--no-verify",
        "--mirror",
        "--delete",
        "--prune",
    )
    return [
        word
        for word in args
        if set(_short_letters(word, "o")) & {"f", "d"}
        or any(_long_option(word, option) for option in long_forms)
        or word.startswith(("+", ":"))
    ]


def _commit_bypasses(args: Sequence[str]) -> list[str]:
    """``--no-verify`` in any spelling, including ``n`` in a short bundle."""
    found: list[str] = []
    for word in args:
        if word == "--":
            break
        if _long_option(word, "--no-verify") or "n" in _short_letters(
            word, _COMMIT_VALUE_SHORTS
        ):
            found.append(word)
    return found


def _reset_bypasses(args: Sequence[str]) -> list[str]:
    """``--hard`` discards the worktree."""
    return [word for word in args if _long_option(word, "--hard")]


def _clean_bypasses(args: Sequence[str]) -> list[str]:
    """Any forced clean deletes untracked files; ``-n`` alone is a dry run."""
    return [
        word
        for word in args
        if "f" in _short_letters(word, "e") or _long_option(word, "--force")
    ]


def _checkout_bypasses(args: Sequence[str]) -> list[str]:
    """Refuse ``--`` pathspecs, ``.``, force, or ``-B``: each overwrites work."""
    found: list[str] = []
    for index, word in enumerate(args):
        if word == "--":
            found += [f"-- {path}" for path in args[index + 1 :]]
            break
        if (
            word == "."
            or any(letter in _short_letters(word, "bB") for letter in "fB")
            or _long_option(word, "--force")
        ):
            found.append(word)
    return found


def _restore_bypasses(args: Sequence[str]) -> list[str]:
    """Refuse any restore that writes the worktree rather than only the index."""
    staged = worktree = False
    for word in args:
        if word == "--":
            break
        letters = _short_letters(word, "s")
        staged = staged or "S" in letters or _long_option(word, "--staged")
        worktree = worktree or "W" in letters or _long_option(word, "--worktree")
    if staged and not worktree:
        return []
    return ["restore " + " ".join(args)]


def _switch_bypasses(args: Sequence[str]) -> list[str]:
    """Force discards local changes; ``-C`` resets an existing branch."""
    return [
        word
        for word in args
        if set(_short_letters(word, "cC")) & {"f", "C"}
        or any(
            _long_option(word, option)
            for option in ("--force", "--discard-changes", "--force-create")
        )
    ]


def _worktree_bypasses(args: Sequence[str]) -> list[str]:
    """Refuse a forced ``remove``: the worktree may hold uncommitted work."""
    if args[:1] != ["remove"]:
        return []
    return [
        f"worktree remove {word}"
        for word in args[1:]
        if "f" in _short_letters(word) or _long_option(word, "--force")
    ]


def _stash_bypasses(args: Sequence[str]) -> list[str]:
    """``drop`` and ``clear`` delete stashed work."""
    if args and args[0] in {"drop", "clear"}:
        return [f"stash {args[0]}"]
    return []


def _branch_bypasses(args: Sequence[str]) -> list[str]:
    """Refuse deleting an unmerged branch, or renaming or copying over one.

    ``-D`` is ``-d --force``; ``-M`` and ``-C`` are ``-m``/``-c`` with
    ``--force``, which replace an existing branch of the target name.
    """
    letters = "".join(_short_letters(word) for word in args)
    force = "f" in letters or any(_long_option(w, "--force") for w in args)
    overwrites = any(
        letter in letters or any(_long_option(w, long) for w in args)
        for letter, long in (("d", "--delete"), ("m", "--move"), ("c", "--copy"))
    )
    if any(letter in letters for letter in "DMC") or (overwrites and force):
        return ["branch " + " ".join(w for w in args if w.startswith("-"))]
    return []


#: The git subcommands whose arguments are judged. Any other, such as
#: ``git update-ref`` or ``git reflog``, passes unread.
_GIT_SUBCOMMAND_BYPASSES: dict[str, Callable[[Sequence[str]], list[str]]] = {
    "push": _push_bypasses,
    "commit": _commit_bypasses,
    "reset": _reset_bypasses,
    "clean": _clean_bypasses,
    "checkout": _checkout_bypasses,
    "restore": _restore_bypasses,
    "switch": _switch_bypasses,
    "worktree": _worktree_bypasses,
    "stash": _stash_bypasses,
    "branch": _branch_bypasses,
}


def _rm_bypasses(args: Sequence[str]) -> list[str]:
    """Recursive plus force, however the two flags are split or combined."""
    flags: set[str] = set()
    for word in args:
        if word == "--":
            break
        if _long_option(word, "--recursive"):
            flags.add("r")
        elif _long_option(word, "--force"):
            flags.add("f")
        elif word.startswith("-") and not word.startswith("--"):
            flags.update(word[1:].replace("R", "r"))
    if {"r", "f"} <= flags:
        return ["rm " + " ".join(w for w in args if w.startswith("-"))]
    return []
