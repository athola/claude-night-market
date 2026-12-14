"""The MECW guide must say how to set a window smaller than 1M.

leyline reads LEYLINE_CONTEXT_WINDOW (1067a1072) because a 200K model
reported usage past half its window as compliant. Undocumented, the knob
reaches no one who runs such a model.
"""

from __future__ import annotations

from pathlib import Path

MODULE = (
    Path(__file__).resolve().parents[3]
    / "skills"
    / "context-optimization"
    / "modules"
    / "mecw-principles.md"
)


def test_mecw_guide_names_the_window_override_and_when_to_set_it() -> None:
    """GIVEN a session on a model whose window is under 1M tokens.

    WHEN the reader checks MECW compliance without max_tokens
    THEN the guide names LEYLINE_CONTEXT_WINDOW as the setting to use
    """
    text = " ".join(MODULE.read_text().split())
    assert "`LEYLINE_CONTEXT_WINDOW`" in text
    assert "a smaller window" in text
