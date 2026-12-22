"""Tell whether a shell command posts to a forge, and what text to check.

``post_text`` answers for ``gh`` and ``glab`` commands. The command is
read as shell words, so ``gh -R o/r pr comment`` posts and
``gh api .../comments --jq ...`` does not. Text that can only match or
delete (a grep pattern, a sed deletion, a jq ``contains`` argument, the
query of a forge read) is blanked first: the command that removes a
footer names the footer without posting it.

Anything not recognized stays in the checked text, and a command the
reader cannot follow is scanned word by word with nothing blanked, so a
gap denies rather than allows. Every step is linear, because the harness
treats a hook past its timeout as an allow.
"""

from __future__ import annotations

import re
from typing import NamedTuple

_FORGE_CLIS = frozenset(("gh", "glab"))
_POST_NOUNS = frozenset(("pr", "issue", "mr", "incident"))
_NOUNS = _POST_NOUNS | {"api", "search"}
_POST_VERBS = frozenset(
    ("comment", "note", "review", "create", "new", "edit", "update")
    + ("merge", "accept", "close", "reopen")
)
_READ_VERBS = frozenset(("view", "show", "list", "ls", "status", "diff", "checks"))
_METHOD_RE = re.compile(r"(?:-i*X|--method)=?(.*)", re.DOTALL)
_BODY_FLAG_RE = re.compile(r"-i*[fF]|--(?:raw-)?field\b|--input\b|--form\b")
_POST_ENDPOINT_RE = re.compile(
    r"/(?:comments|reviews|replies|issues|pulls|notes|discussions|merge_requests)\b"
)
_GRAPHQL_READ_RE = re.compile(r"\bquery=\s*(?:query\b|\{)")

_KEYWORDS = frozenset(("{", "!", "if", "then", "elif", "else", "do", "while", "until"))
_ASSIGNMENT_RE = re.compile(r"[A-Za-z_]\w*=")
_QUOTING_RE = re.compile(r"\\\n|['\"\\]")
# The next token outside double quotes. A quoted string, an escape and a
# redirection that holds an operator character are plain word text.
_TOKEN_RE = re.compile(
    r"""(?P<space>(?:[^\S\n]|\\\n)+)
    |(?P<newline>\n)
    |(?P<heredoc><<-?[ \t]*
        (?:'(?P<single>[^'\n]+)'|"(?P<double>[^"\n]+)"|(?P<bare>[A-Za-z_][\w.-]*)))
    |(?P<quote>")
    |(?P<open>[(`])
    |(?P<close>\))
    |(?P<plain>\$'(?:[^'\\]|\\.)*'|'[^']*'|\\.|<<<|[<>]&|&>|>\||[^\s'"\\()`;&|<>$]+|[$<>])
    |(?P<separator>[;&|]+)""",
    re.VERBOSE | re.DOTALL,
)
_QUOTED_TEXT_RE = re.compile(r"(?:[^\"\\`$]|\\.|\$(?!\())+", re.DOTALL)
# What separates words when quotes and nesting are ignored.
_LOOSE_BREAK_RE = re.compile(r"[\s'\"`()\;&|]+")

_GREPS = frozenset(("grep", "egrep", "fgrep", "rg"))
_RG_REPLACE_RE = re.compile(r"-[A-Za-z]*r|--replace\b")
# A sed script that only deletes, quits or prints lines, or replaces a
# match with nothing.
_SED_ADDRESS = r"(?:\d+|\$|/(?:\\.|[^/\\])*/I?|\\([^\w\s])(?:(?!\{0}).)*\{0}I?)"
_SED_DROP_RE = re.compile(
    rf"\s*(?:{_SED_ADDRESS.format(1)}(?:,\s*{_SED_ADDRESS.format(2)})?\s*(?:!\s*)?[dpq]"
    r"|s([^\w\s\\])(?:\\.|(?!\3)[^\\])*\3\3[gIip\d]*)\s*",
    re.DOTALL,
)
_JQ_MATCH_RE = re.compile(
    r"(?:\b(?:contains|inside|test|match|startswith|endswith|ltrimstr|rtrimstr"
    r"|index|rindex|indices|split|sub|gsub)\(|[!=]=)\s*\\?\"([^\"]*)\""
)
_OUTPUT_FLAG_RE = re.compile(r"-[A-Za-z]*[qt]|--(?:jq|template)\b")


class _Word(NamedTuple):
    """One shell word, and whether it holds a substitution or subshell."""

    start: int
    end: int
    nested: bool


class _Frame:
    """An open quote or nesting level, closed by ``closer``."""

    def __init__(self, closer: str) -> None:
        self.closer = closer
        self.words: list[_Word] = []
        self.start = -1  # of the word being read, -1 between words
        self.nested = False


class _UnbalancedError(Exception):
    """A quote, substitution or parenthesis does not pair up."""


class _Shell:
    """The commands of *text* at every nesting level, and its heredocs.

    ``outer`` holds the commands outside any nesting, ``inner`` those in a
    substitution or subshell.
    """

    def __init__(self, text: str) -> None:
        self.text = text
        self.outer: list[list[_Word]] = []
        self.inner: list[list[_Word]] = []
        self.heredocs: list[str] = []
        self._stack = [_Frame("")]
        self._pending: list[str] = []
        index = 0
        while index < len(text):
            quoted = self._stack[-1].closer == '"'
            index = self._quoted(index) if quoted else self._token(index)
        self._end_command(index)
        if len(self._stack) > 1:
            raise _UnbalancedError

    def _quoted(self, index: int) -> int:
        """Read inside double quotes and return the next index."""
        plain = _QUOTED_TEXT_RE.match(self.text, index)
        if plain:
            return plain.end()
        if self.text[index] == '"':
            self._stack.pop()
            return index + 1
        if self.text[index] == "\\":
            raise _UnbalancedError  # the text ends in a bare backslash
        # `$(` or a backtick, in a word of the command around the quote.
        self._stack[-2].nested = True
        dollar = self.text[index] == "$"
        self._stack.append(_Frame(")" if dollar else "`"))
        return index + (2 if dollar else 1)

    def _token(self, index: int) -> int:
        """Read one token of a command and return the next index."""
        frame = self._stack[-1]
        if self.text[index] == "#" and frame.start < 0:
            newline = self.text.find("\n", index)
            return len(self.text) if newline < 0 else newline
        token = _TOKEN_RE.match(self.text, index)
        if token is None:
            raise _UnbalancedError  # an open single quote or a final backslash
        kind = token.lastgroup
        if kind in ("space", "heredoc"):
            self._end_word(index)
        elif kind in ("newline", "separator"):
            self._end_command(index)
        elif kind == "close" or token.group() == frame.closer:
            if token.group() != frame.closer:
                raise _UnbalancedError
            self._end_command(index)
            self._stack.pop()
        else:
            frame.start = index if frame.start < 0 else frame.start
            if kind == "quote":
                self._stack.append(_Frame('"'))
            elif kind == "open":
                frame.nested = True
                self._stack.append(_Frame(")" if token.group() == "(" else "`"))
        if kind == "heredoc":
            self._pending.append(token["single"] or token["double"] or token["bare"])
        return self._heredocs(token.end()) if kind == "newline" else token.end()

    def _end_word(self, index: int) -> None:
        frame = self._stack[-1]
        if frame.start >= 0:
            frame.words.append(_Word(frame.start, index, frame.nested))
            frame.start, frame.nested = -1, False

    def _end_command(self, index: int) -> None:
        self._end_word(index)
        frame = self._stack[-1]
        if frame.words:
            (self.outer if len(self._stack) == 1 else self.inner).append(frame.words)
            frame.words = []

    def _heredocs(self, index: int) -> int:
        """Record the bodies announced on the line before *index*."""
        for delimiter in self._pending:
            start = index
            line = ""
            while index < len(self.text) and line.strip() != delimiter:
                newline = self.text.find("\n", index)
                line_end = len(self.text) if newline < 0 else newline + 1
                line = self.text[index:line_end]
                index = line_end
            self.heredocs.append(self.text[start:index])
        self._pending = []
        return index


def _unquoted(raw: str) -> str:
    return _QUOTING_RE.sub("", raw)


def _program(word: str) -> str:
    return word.rsplit("/", 1)[-1]


def _operand(args: list[str], start: int, wanted: frozenset[str]) -> int:
    """Return the index of the next word that is neither a flag nor its value.

    Which flags take a value is not known here, so a word after a flag is
    its value unless it is one of the *wanted* words.
    """
    for index in range(start, len(args)):
        word = args[index]
        if word.startswith("-"):
            continue
        after_flag = index > start and args[index - 1].startswith("-")
        if after_flag and "=" not in args[index - 1] and word not in wanted:
            continue
        return index
    return len(args)


def _api_posts(args: list[str], exact: bool) -> bool:
    """Return True if this ``gh api`` or ``glab api`` call writes a post.

    Without a method flag the CLI sends POST once a field or input is
    given. An endpoint whose last part is a variable may be any of the
    posting ones. Only *exact* words show that a GET belongs to this call.
    """
    methods = []
    has_body = False
    for index, word in enumerate(args):
        method = _METHOD_RE.fullmatch(word)
        if method:
            following = args[index + 1] if index + 1 < len(args) else ""
            methods.append((method.group(1) or following).upper())
        elif _BODY_FLAG_RE.match(word):
            has_body = True
    reads_only = all(method in ("GET", "HEAD") for method in methods)
    if reads_only and not has_body:
        return False
    if reads_only and methods and exact:
        return False
    text = " ".join(args)
    if any(word.strip("/") == "graphql" for word in args):
        return "mutation" in text or not _GRAPHQL_READ_RE.search(text)
    return bool(_POST_ENDPOINT_RE.search(text)) or any(
        "$" in word.rsplit("/", 1)[-1] and "=" not in word and word[0] != "-"
        for word in args
        if word
    )


def _call_posts(args: list[str], exact: bool) -> bool:
    """Return True if ``gh`` or ``glab`` with *args* posts."""
    noun = _operand(args, 0, _NOUNS)
    if noun == len(args):
        return False
    if args[noun] == "api":
        return _api_posts(args[noun + 1 :], exact)
    if args[noun] not in _POST_NOUNS:
        return False
    verb = _operand(args, noun + 1, _POST_VERBS)
    return verb < len(args) and args[verb] in _POST_VERBS


def _words_post(words: list[str], exact: bool) -> bool:
    """Return True if a ``gh`` or ``glab`` anywhere in *words* posts.

    Anywhere, because ``xargs gh``, ``env X=y gh`` and ``if gh`` all run it.
    """
    calls = [i for i, word in enumerate(words) if _program(word) in _FORGE_CLIS]
    return any(
        _call_posts(words[start + 1 : end], exact)
        for start, end in zip(calls, [*calls[1:], len(words)])
    )


def _loose_posts(text: str) -> bool:
    """Return True if *text*, split on any quote or operator, posts.

    This reads what the exact words cannot: a script in one quoted word
    (``bash -c '...'``), a heredoc fed to a shell, unbalanced text.
    """
    return _words_post(_LOOSE_BREAK_RE.split(text), exact=False)


def _posts(text: str, shell: _Shell) -> bool:
    """Return True if any command in *text* posts to a forge."""
    if any(_loose_posts(body) for body in shell.heredocs):
        return True
    for commands, outermost in ((shell.outer, True), (shell.inner, False)):
        for command in commands:
            raw = [text[word.start : word.end] for word in command]
            if _words_post([_unquoted(word) for word in raw], exact=True):
                return True
            # An outer word contains the inner ones, so each is read once.
            if outermost and any(
                _loose_posts(word) for word in raw if re.search(r"\s", word)
            ):
                return True
    return False


def _match_only_spans(text: str, command: list[_Word]) -> list[tuple[int, int]]:
    """Return the parts of *command* that match or delete, never print."""
    raw = [text[word.start : word.end] for word in command]
    words = [_unquoted(word) for word in raw]
    head = 0
    while head < len(words) and (
        words[head] in _KEYWORDS or _ASSIGNMENT_RE.match(words[head])
    ):
        head += 1
    if head == len(words):
        return []
    program, args = _program(words[head]), words[head + 1 :]
    forge = program in _FORGE_CLIS
    drops_all = _reads_forge(args) if forge else program in _GREPS
    if program == "rg" and any(_RG_REPLACE_RE.match(word) for word in args):
        drops_all = False
    if not (drops_all or forge or program in ("sed", "jq")):
        return []

    spans = []
    for index in range(head + 1, len(command)):
        word = command[index]
        previous = words[index - 1]
        if word.nested or words[index].startswith("<") or previous.endswith("<"):
            continue
        filters_output = forge and bool(
            _OUTPUT_FLAG_RE.match(words[index]) or _OUTPUT_FLAG_RE.fullmatch(previous)
        )
        if program == "jq" or filters_output:
            spans += [
                (word.start + match.start(1), word.start + match.end(1))
                for match in _JQ_MATCH_RE.finditer(raw[index])
            ]
        elif drops_all or (program == "sed" and _only_drops(raw[index])):
            spans.append((word.start, word.end))
    return spans


def _reads_forge(args: list[str]) -> bool:
    """Return True if ``gh`` or ``glab`` with *args* is a recognized read."""
    noun = _operand(args, 0, _NOUNS)
    if noun == len(args):
        return False
    if args[noun] == "api":
        return not _api_posts(args[noun + 1 :], exact=True)
    verb = _operand(args, noun + 1, _READ_VERBS)
    return args[noun] == "search" or (verb < len(args) and args[verb] in _READ_VERBS)


def _only_drops(raw: str) -> bool:
    """Return True if this sed word is a script that adds no text."""
    script = raw[1:-1] if raw[0] in "'\"" and raw[-1] == raw[0] else raw
    if raw[0] == '"':
        script = re.sub(r"\\([$`\"\\])", r"\1", script)
    position = 0
    while True:
        step = _SED_DROP_RE.match(script, position)
        if step is None:
            return False
        position = step.end()
        if position == len(script):
            return True
        if script[position] != ";":
            return False
        position += 1


def post_text(command: str) -> str | None:
    """Return the text to check if *command* posts to a forge, else None."""
    try:
        shell = _Shell(command)
    except _UnbalancedError:
        return command if _loose_posts(command) else None
    if not _posts(command, shell):
        return None
    spans = sorted(
        span
        for commands in (shell.outer, shell.inner)
        for words in commands
        for span in _match_only_spans(command, words)
    )
    kept = []
    position = 0
    for start, end in spans:
        kept.append(command[position:start])
        position = end
    return " ".join([*kept, command[position:]])
