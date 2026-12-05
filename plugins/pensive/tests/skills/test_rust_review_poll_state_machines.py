"""BDD tests for the rust-review take-and-put-back detector (#1303).

Feature: Rust Review Flags a Placeholder Variant That Only Moves a Value Out and Back
  As a Rust code reviewer
  I want a `match mem::replace(x, E::Poisoned)` flagged when every arm
    writes the binding it took straight back
  So that the shared resource becomes a field polled through `&mut`, and
    the `unreachable!()` arm and the state it guards go away.

The fixtures are the shapes in issue #1303 and in
modules/poll-state-machines.md: the issue's "before" is flagged, and its
"after", a move that consumes what it took, and a move that transforms
the value on `Ready` are not. The stored-waker pattern stays manual,
because whether a waker is dead depends on the driver's source.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pensive.skills.rust_review import RustReviewSkill

SKILL_DIR = (
    Path(__file__).resolve().parent.parent.parent / "skills" / "rust-review-playbook"
)
MODULE = SKILL_DIR / "modules" / "poll-state-machines.md"

ISSUE_BEFORE = """\
fn poll_inbound(held: &mut ReadState, cx: &mut Context<'_>) -> Poll<Message> {
    match std::mem::replace(held, ReadState::Poisoned) {
        ReadState::Reading(mut stream) => match stream.poll_next_unpin(cx) {
            Poll::Ready(Some(Ok(message))) => {
                *held = ReadState::Reading(stream);
                return Poll::Ready(message);
            }
            Poll::Ready(Some(Err(_)) | None) => *held = ReadState::Closing(stream),
            Poll::Pending => *held = ReadState::Reading(stream),
        },
        ReadState::Closing(mut stream) => {
            *held = ReadState::Closing(stream);
        }
        ReadState::Poisoned => unreachable!(),
    }
    Poll::Pending
}
"""

ISSUE_AFTER = """\
struct Inbound {
    stream: Substream,
    closing: bool,
}

fn poll_inbound(held: &mut Inbound, cx: &mut Context<'_>) -> Poll<Message> {
    if !held.closing {
        match held.stream.poll_next_unpin(cx) {
            Poll::Ready(Some(Ok(message))) => return Poll::Ready(message),
            Poll::Ready(Some(Err(_)) | None) => held.closing = true,
            Poll::Pending => return Poll::Pending,
        }
    }
    Poll::Pending
}
"""

CONSUMES_WHAT_IT_TOOK = """\
match mem::replace(&mut self.state, State::Poisoned) {
    State::Hello(config) => {
        self.state = State::Sent(encode(config));
    }
    State::Sent(bytes) => {
        self.state = State::Sent(bytes);
    }
    State::Poisoned => unreachable!(),
}
"""

TRANSFORMS_ON_READY = """\
match mem::replace(&mut self.state, State::Invalid) {
    State::Expecting { mut io, protocol } => match io.poll_next_unpin(cx) {
        Poll::Pending => {
            self.state = State::Expecting { io, protocol };
            return Poll::Pending;
        }
        Poll::Ready(_) => {
            self.state = State::Completed { io: io.into_inner() };
        }
    },
    State::Completed { .. } => panic!("polled after completion"),
    State::Invalid => {
        unreachable!("state is never left invalid")
    }
}
"""


def _flagged(skill: RustReviewSkill, context, code: str) -> list[dict]:
    context.get_file_content.return_value = code
    return skill.analyze_poll_state_machines(context, "handler.rs")[
        "poll_state_machine_issues"
    ]


@pytest.mark.unit
class TestTakeAndPutBackDetector:
    """Detector: analyze_poll_state_machines flags only the restore-only move."""

    def setup_method(self) -> None:
        self.skill = RustReviewSkill()

    def test_flags_the_issue_before_shape_at_the_match(
        self, mock_skill_context
    ) -> None:
        """Every arm writes `stream` back: the move was never needed."""
        issues = _flagged(self.skill, mock_skill_context, ISSUE_BEFORE)
        assert [(i["line"], i["type"]) for i in issues] == [(2, "take_and_put_back")]
        assert "ReadState::Poisoned" in issues[0]["recommendation"]
        assert "poll-state-machines.md" in issues[0]["recommendation"]

    def test_flags_a_struct_variant_restored_field_by_field(
        self, mock_skill_context
    ) -> None:
        """`Open { stream }` written back as `Open { stream: stream }` is a restore."""
        code = (
            "match mem::replace(&mut self.state, Outbound::Taken) {\n"
            "    Outbound::Open { stream } => {\n"
            "        self.state = Outbound::Open { stream: stream };\n"
            "    }\n"
            '    Outbound::Taken => panic!("state taken twice"),\n'
            "}\n"
        )
        issues = _flagged(self.skill, mock_skill_context, code)
        assert [i["line"] for i in issues] == [1]

    def test_flags_mem_take_with_a_default_placeholder(
        self, mock_skill_context
    ) -> None:
        """`mem::take` leaves `Default`, here the `Empty` variant, in the slot."""
        code = (
            "match mem::take(&mut self.state) {\n"
            "    State::Idle(stream) => self.state = State::Busy(stream),\n"
            "    State::Busy(stream) => self.state = State::Idle(stream),\n"
            "    State::Empty => unreachable!(),\n"
            "}\n"
        )
        issues = _flagged(self.skill, mock_skill_context, code)
        assert [i["line"] for i in issues] == [1]
        assert "State::Empty" in issues[0]["recommendation"]

    def test_flags_self_placeholder_inside_the_enum_impl(
        self, mock_skill_context
    ) -> None:
        """`Self::Poisoned` in the enum's own `impl` names the same placeholder."""
        code = (
            "match mem::replace(self, Self::Poisoned) {\n"
            "    Harness::Setup { muxer } => *self = Harness::Running { muxer },\n"
            "    Harness::Running { muxer } => *self = Harness::Running { muxer },\n"
            "    Harness::Poisoned => unreachable!(),\n"
            "}\n"
        )
        issues = _flagged(self.skill, mock_skill_context, code)
        assert [i["line"] for i in issues] == [1]
        assert "Harness::Poisoned" in issues[0]["recommendation"]

    def test_issue_after_shape_not_flagged(self, mock_skill_context) -> None:
        """Polling the field through `&mut` has no placeholder to flag."""
        assert _flagged(self.skill, mock_skill_context, ISSUE_AFTER) == []

    def test_move_that_consumes_what_it_took_not_flagged(
        self, mock_skill_context
    ) -> None:
        """`Hello(config)` becomes `Sent(encode(config))`: the move is needed."""
        assert _flagged(self.skill, mock_skill_context, CONSUMES_WHAT_IT_TOOK) == []

    def test_transform_on_ready_not_flagged(self, mock_skill_context) -> None:
        """One arm turning `io` into `io.into_inner()` needs the move for the match."""
        assert _flagged(self.skill, mock_skill_context, TRANSFORMS_ON_READY) == []

    def test_arm_that_drops_the_resource_not_flagged(self, mock_skill_context) -> None:
        """Writing a payload-free variant drops what was taken: a real move."""
        code = (
            "match mem::replace(held, ReadState::Poisoned) {\n"
            "    ReadState::Reading(stream) => *held = ReadState::Reading(stream),\n"
            "    ReadState::Closing(stream) => *held = ReadState::Closed,\n"
            "    ReadState::Closed => *held = ReadState::Closed,\n"
            "    ReadState::Poisoned => unreachable!(),\n"
            "}\n"
        )
        assert _flagged(self.skill, mock_skill_context, code) == []

    def test_placeholder_arm_that_does_work_not_flagged(
        self, mock_skill_context
    ) -> None:
        """A placeholder the code expects to see is a state, not a borrow-checker slot."""
        code = (
            "match mem::replace(held, ReadState::Empty) {\n"
            "    ReadState::Reading(stream) => *held = ReadState::Reading(stream),\n"
            "    ReadState::Empty => return Poll::Pending,\n"
            "}\n"
        )
        assert _flagged(self.skill, mock_skill_context, code) == []

    def test_write_back_to_another_slot_not_flagged(self, mock_skill_context) -> None:
        """The stream moving to a different owner is a hand-off."""
        code = (
            "match mem::replace(&mut self.pending, Slot::Poisoned) {\n"
            "    Slot::Ready(stream) => self.active = Slot::Ready(stream),\n"
            "    Slot::Poisoned => unreachable!(),\n"
            "}\n"
        )
        assert _flagged(self.skill, mock_skill_context, code) == []

    @pytest.mark.parametrize(
        "literal",
        [
            'log::debug!("}} sent");',
            "let close = '}';",
            "// } stays open",
        ],
        ids=["string", "char", "comment"],
    )
    def test_brace_in_a_literal_does_not_end_the_match(
        self, mock_skill_context, literal: str
    ) -> None:
        """A `}` in a literal must not cut off the consuming arm that follows it."""
        code = (
            "match mem::replace(&mut self.state, State::Poisoned) {\n"
            "    State::Poisoned => unreachable!(),\n"
            "    State::Sent(bytes) => {\n"
            "        self.state = State::Sent(bytes);\n"
            f"        {literal}\n"
            "    }\n"
            "    State::Hello(config) => self.state = State::Sent(encode(config)),\n"
            "}\n"
        )
        assert _flagged(self.skill, mock_skill_context, code) == []

    def test_wired_into_analyze(self, mock_skill_context, tmp_path) -> None:
        """The audit registry runs the detector on every file review."""
        mock_skill_context.get_file_content.return_value = ISSUE_BEFORE
        info = self.skill.analyze(mock_skill_context, "handler.rs").info
        issues = info["poll_state_machines"]["poll_state_machine_issues"]
        assert [i["type"] for i in issues] == ["take_and_put_back"]


@pytest.mark.unit
class TestModuleNamesTheDetector:
    """The module says which pattern the analyzer runs and which stays manual."""

    def test_module_names_the_analyzer_for_pattern_one(self) -> None:
        text = " ".join(MODULE.read_text().split())
        assert "`analyze_poll_state_machines` flags Pattern 1" in text

    def test_module_keeps_the_waker_check_manual(self) -> None:
        text = " ".join(MODULE.read_text().split())
        assert "Pattern 2 stays manual" in text

    def test_skill_tracks_the_dimension_as_a_progress_item(self) -> None:
        """A detector-backed dimension gets a progress item, as its siblings do."""
        assert (
            "`rust-review:poll-state-machines`" in (SKILL_DIR / "SKILL.md").read_text()
        )

    def test_skill_checklist_names_the_placeholder_shape(self) -> None:
        text = " ".join((SKILL_DIR / "SKILL.md").read_text().split())
        assert "- [ ] No placeholder variant (`Poisoned`, `Taken`)" in text
