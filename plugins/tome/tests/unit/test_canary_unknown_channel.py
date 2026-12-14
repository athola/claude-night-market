"""A control that cannot be defined must fail loudly, not return a placeholder.

Feature: Asking for a canary on a channel that has none.

As a caller that routes channels to controls
I want a KeyError that names the channel and the valid ones
So that a generative channel is never recorded as a passing control
"""

from __future__ import annotations

import pytest

from tome.channels.canary import (
    CANARY_TARGETS,
    build_canary_query,
    describe_canary_target,
)
from tome.models import RETRIEVAL_CHANNELS


class TestUnknownChannelRaises:
    """Scenario: The channel has no index to probe."""

    def test_build_query_for_unknown_channel_names_it_and_the_valid_ones(self) -> None:
        """
        Given triz, which generates rather than retrieves
        When a canary query is requested
        Then a KeyError names triz and lists every retrieval channel

            The list is what tells the caller the mistake was the
            channel, not the spelling of a valid one.
        """
        with pytest.raises(KeyError) as raised:
            build_canary_query("triz")

        message = raised.value.args[0]
        assert "'triz'" in message
        assert str(sorted(RETRIEVAL_CHANNELS)) in message

    def test_describe_for_unknown_channel_names_it_and_the_valid_ones(self) -> None:
        """
        Given triz, which generates rather than retrieves
        When its target description is requested
        Then a KeyError names triz and lists every retrieval channel
        """
        with pytest.raises(KeyError) as raised:
            describe_canary_target("triz")

        message = raised.value.args[0]
        assert "'triz'" in message
        assert str(sorted(RETRIEVAL_CHANNELS)) in message

    @pytest.mark.parametrize(
        "lookup",
        [build_canary_query, describe_canary_target],
        ids=["query", "describe"],
    )
    def test_error_does_not_chain_the_internal_dict_lookup(self, lookup) -> None:
        """
        Given an unknown channel
        When either lookup fails
        Then the raised error hides the bare dict KeyError behind it

            The traceback should show one message about channels, not a
            second one about a dictionary key the caller never wrote.
        """
        with pytest.raises(KeyError) as raised:
            lookup("not-a-channel")

        assert raised.value.__suppress_context__ is True
        assert raised.value.__cause__ is None

    @pytest.mark.parametrize(
        "lookup",
        [build_canary_query, describe_canary_target],
        ids=["query", "describe"],
    )
    def test_channel_names_are_matched_exactly(self, lookup) -> None:
        """
        Given a valid channel name in the wrong case
        When either lookup runs
        Then it raises rather than guessing the intended channel
        """
        with pytest.raises(KeyError):
            lookup("Academic")


class TestKnownChannelLookups:
    """Scenario: Valid channels return their recorded target."""

    @pytest.mark.parametrize("channel", sorted(CANARY_TARGETS))
    def test_query_is_the_recorded_url(self, channel: str) -> None:
        """
        Given a channel with a target
        Then its query is exactly the recorded URL, with no topic appended
        """
        assert build_canary_query(channel) == CANARY_TARGETS[channel].url

    @pytest.mark.parametrize("channel", sorted(CANARY_TARGETS))
    def test_description_joins_expected_text_and_verification_date(
        self, channel: str
    ) -> None:
        """
        Given a channel with a target
        Then its description is the expected prose followed by the date the
        target was last verified live

            The date is what lets a maintainer judge whether a failure
            is a moved target or a broken channel.
        """
        target = CANARY_TARGETS[channel]

        assert describe_canary_target(channel) == (
            f"{target.expected} (target verified {target.verified_on})"
        )
