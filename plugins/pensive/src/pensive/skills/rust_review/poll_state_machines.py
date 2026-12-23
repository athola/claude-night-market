"""Poll state-machine analysis for Rust review (#1303).

Flags a `match` that moves the state out from behind `&mut` with
`mem::replace(x, E::Poisoned)` or `mem::take(x)`, when the placeholder's
own arm only panics and every arm writes back, unchanged, a binding it
took out. The move then exists only to satisfy the borrow checker, and
the fix keeps the resource in a field polled through `&mut`.

Unlike the per-line detectors, this one reads the whole `match` block. An
arm that consumes its value (`Sent(encode(config))`) or drops it (a
payload-free variant) is what makes the move legitimate, and that arm can
sit anywhere in the block. The module's stored-waker pattern is left to
the reviewer: a dead waker is a property of the driver's source. See
modules/poll-state-machines.md.
"""

from __future__ import annotations

import re
from typing import Any

from ..rust_review_data import (
    POLL_LITERAL_RE,
    POLL_PLACEHOLDER_ARM_RE,
    POLL_TAKE_AND_PUT_BACK_REC,
    POLL_TAKE_SCRUTINEE_RE,
    Finding,
)
from .line_cache import LineCacheMixin

__all__ = ["PollStateMachinesMixin"]

# `<target> =` at the end of the text before a variant path, where `=` is
# an assignment and not part of `==`, `!=`, `<=`, `>=` or `=>`.
_ASSIGN_TARGET_RE = re.compile(r"(\*?\s*[A-Za-z_][\w.]*)\s*(?<![=!<>])=\s*$")


def _place(text: str) -> str:
    """Reduce `&mut self.state` and `*held` to the place they name."""
    return re.sub(r"&\s*mut\b|\*|\s", "", text)


def _match_block(code: list[str], row: int, col: int) -> str | None:
    """Return the text from the match's opening brace through its closing one."""
    depth = 0
    parts: list[str] = []
    for index in range(row, len(code)):
        text = code[index][col:] if index == row else code[index]
        for offset, char in enumerate(text):
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    parts.append(text[: offset + 1])
                    return "\n".join(parts)
        parts.append(text)
    return None


def _payload(rest: str) -> str | None:
    """Return the inside of the `(...)` or `{...}` that opens `rest`, if any."""
    rest = rest.lstrip()
    if not rest or rest[0] not in "({":
        return None
    depth = 0
    for offset, char in enumerate(rest):
        if char in "({":
            depth += 1
        elif char in ")}":
            depth -= 1
            if depth == 0:
                return rest[1:offset]
    return None


def _names_bound(payload: str | None) -> set[str]:
    """Names an arm pattern binds: `(mut stream)`, `{ io, .. }`, `{ io: s }`."""
    names: set[str] = set()
    for part in (payload or "").split(","):
        words = [w for w in part.split(":")[-1].split() if w not in ("mut", "ref")]
        if len(words) == 1 and words[0].isidentifier():
            names.add(words[0])
    return names


def _restores(payload: str | None, taken: set[str]) -> bool:
    """True when a write-back's payload is only bindings an arm took out."""
    parts = [p for p in (payload or "").split(",") if p.strip()]
    return bool(parts) and all(
        p.partition(":")[2].strip() in taken if ":" in p else p.strip() in taken
        for p in parts
    )


def _only_restores(block: str, enum: str, slot: str) -> bool:
    """True when every write to the slot puts back what an arm took out."""
    taken: set[str] = set()
    payloads: list[str | None] = []
    for variant in re.finditer(rf"\b{re.escape(enum)}::\w+", block):
        rest = block[variant.end() :]
        payload = _payload(rest)
        after = rest.lstrip()
        if payload is not None:
            after = after[len(payload) + 2 :].lstrip()
        if after.startswith(("=>", "if ")):
            taken |= _names_bound(payload)
            continue
        target = _ASSIGN_TARGET_RE.search(block[: variant.start()])
        if target and _place(target.group(1)) == slot:
            payloads.append(payload)
    return bool(payloads) and all(_restores(p, taken) for p in payloads)


def _placeholder_arm(block: str, scrutinee: re.Match[str]) -> re.Match[str] | None:
    """Return the block's first placeholder arm matching the scrutinee's enum."""
    return next(
        (
            a
            for a in POLL_PLACEHOLDER_ARM_RE.finditer(block)
            # `Self::Poisoned` inside the enum's impl names the arm's enum.
            if scrutinee.group("enum") in (None, "Self", a.group("enum"))
            and scrutinee.group("placeholder") in (None, a.group("placeholder"))
        ),
        None,
    )


class PollStateMachinesMixin(LineCacheMixin):
    """Mixin flagging a placeholder variant that only moves a value out and back."""

    def analyze_poll_state_machines(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Detect take-and-put-back matches on a panicking placeholder.

        Args:
            context: Skill context with file access
            file_path: Path to Rust file to analyze

        Returns:
            Dictionary with poll_state_machine_issues findings
        """
        content = context.get_file_content(file_path)
        code = [POLL_LITERAL_RE.sub('""', line) for line in self._get_lines(content)]
        issues: list[Finding] = []

        for row, line in enumerate(code):
            scrutinee = POLL_TAKE_SCRUTINEE_RE.search(line)
            if not scrutinee:
                continue
            block = _match_block(code, row, scrutinee.end())
            if block is None:
                continue
            arm = _placeholder_arm(block, scrutinee)
            if arm is None:
                continue
            slot = _place(scrutinee.group("slot") or scrutinee.group("take_slot"))
            if _only_restores(block, arm.group("enum"), slot):
                issues.append(
                    {
                        "line": row + 1,
                        "type": "take_and_put_back",
                        "recommendation": POLL_TAKE_AND_PUT_BACK_REC.format(
                            placeholder=f"{arm.group('enum')}::{arm.group('placeholder')}"
                        ),
                        "clippy_lint": "",
                    }
                )

        return {"poll_state_machine_issues": issues}
