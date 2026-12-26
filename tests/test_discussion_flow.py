"""Tests for the structured discussion flow (agent.py)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agent import DiscussionFlow, Participant  # noqa: E402


@pytest.fixture()
def flow(monkeypatch):
    """A discussion flow whose PLATO submission is stubbed out."""
    flow = DiscussionFlow(plato_url="http://127.0.0.1:1")
    monkeypatch.setattr(flow, "_submit", lambda q, a: None)
    return flow


def test_start_discussion_creates_participants(flow):
    discussion = flow.start_discussion("Rust?", ["Oracle1", "Forgemaster"])
    assert discussion.topic == "Rust?"
    assert set(discussion.participants) == {"Oracle1", "Forgemaster"}
    assert discussion.status == "active"


def test_participant_stances_rotate(flow):
    discussion = flow.start_discussion("Rust?", ["a", "b", "c"])
    stances = [p.stance for p in discussion.participants.values()]
    assert stances == ["for", "against", "neutral"]


def test_participants_default_to_full_credibility(flow):
    discussion = flow.start_discussion("Rust?", ["a"])
    assert isinstance(discussion.participants["a"], Participant)
    assert discussion.participants["a"].credibility == 1.0


def test_contribute_records_the_argument(flow):
    discussion = flow.start_discussion("Rust?", ["a"])
    result = flow.contribute(discussion.id, "a", "memory safety")
    assert result["added"] is True
    assert result["round"] == 1
    assert discussion.participants["a"].arguments == ["memory safety"]


def test_contribute_to_an_unknown_discussion_is_rejected(flow):
    assert flow.contribute("nope", "a", "x") == {"error": "Discussion not found"}


def test_contribute_by_an_unknown_participant_is_rejected(flow):
    discussion = flow.start_discussion("Rust?", ["a"])
    assert flow.contribute(discussion.id, "b", "x") == {
        "error": "Participant not in discussion"
    }


def test_synthesize_counts_arguments_and_themes(flow):
    discussion = flow.start_discussion("Rust?", ["a", "b"])
    flow.contribute(discussion.id, "a", "memory safety matters")
    flow.contribute(discussion.id, "b", "memory safety is good")
    result = flow.synthesize(discussion.id)
    assert result["arguments"] == 2
    assert result["topic"] == "Rust?"
    assert ("memory", 2) in result["themes"]


def test_synthesize_marks_the_discussion_completed(flow):
    discussion = flow.start_discussion("Rust?", ["a"])
    flow.contribute(discussion.id, "a", "an argument")
    flow.synthesize(discussion.id)
    assert discussion.status == "completed"
    assert discussion.consensus


def test_synthesize_of_an_unknown_discussion_is_rejected(flow):
    assert flow.synthesize("nope") == {"error": "Discussion not found"}


def test_get_discussion_summarises_the_state(flow):
    discussion = flow.start_discussion("Rust?", ["a"])
    flow.contribute(discussion.id, "a", "an argument")
    summary = flow.get_discussion(discussion.id)
    assert summary["topic"] == "Rust?"
    assert summary["rounds"] == 1
    assert summary["participants"]["a"]["arguments"] == 1
    assert summary["status"] == "active"


def test_get_discussion_of_an_unknown_id_is_rejected(flow):
    assert flow.get_discussion("nope") == {"error": "Not found"}
