"""Tests for the PLATO debate room primitives (debate_rooms.py).

The project is not installed by CI in a way that puts the repository root on
sys.path for a bare interpreter, so the root is added explicitly here.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import debate_rooms  # noqa: E402
from debate_rooms import DebateRoom, DebateRoomManager  # noqa: E402


@pytest.fixture()
def room():
    return DebateRoom(room_id="debate_test", topic="Should we ship on Friday?")


def test_add_argument_returns_an_id_and_starts_a_round(room):
    argument_id = room.add_argument("alice", "yes", "we should ship")
    assert argument_id
    assert room.current_round == 1
    # A round only counts as completed once it has a synthesis.
    assert room.get_round_count() == 0
    assert len(room.get_all_arguments()) == 1


def test_argument_ids_are_unique(room):
    first = room.add_argument("alice", "yes", "a")
    second = room.add_argument("bob", "no", "b")
    assert first != second


def test_arguments_of_the_same_round_share_a_round(room):
    room.add_argument("alice", "yes", "a")
    room.add_argument("bob", "no", "b")
    assert room.current_round == 1
    assert len(room.rounds[0].arguments) == 2


def test_a_new_round_starts_after_a_synthesis(room):
    room.add_argument("alice", "yes", "a")
    room.add_synthesis("carol", "summary")
    room.add_argument("bob", "no", "b")
    assert room.current_round == 2
    # Only the synthesised round counts as completed.
    assert room.get_round_count() == 1


def test_add_rebuttal_is_recorded(room):
    argument_id = room.add_argument("alice", "yes", "a")
    rebuttal_id = room.add_rebuttal(argument_id, "bob", "disagree")
    assert rebuttal_id
    assert len(room.get_all_rebuttals()) == 1
    assert room.get_all_rebuttals()[0].argument_id == argument_id


def test_gradient_of_an_empty_room_is_zero(room):
    assert room.compute_gradient() == 0.0


def test_gradient_of_a_single_argument_is_zero(room):
    room.add_argument("alice", "yes", "a", score=0.7)
    assert room.compute_gradient() == 0.0


def test_gradient_is_positive_when_one_position_leads(room):
    room.add_argument("alice", "yes", "a", score=1.0)
    room.add_argument("bob", "no", "b", score=0.0)
    assert room.compute_gradient() > 0


def test_gradient_history_records_every_computation(room):
    room.add_argument("alice", "yes", "a", score=1.0)
    room.add_argument("bob", "no", "b", score=0.0)
    room.compute_gradient()
    room.compute_gradient()
    assert len(room._gradient_history) == 2


def test_verdict_without_arguments_is_a_draw(room):
    verdict = room.get_verdict()
    assert verdict.winner == "draw"
    assert verdict.confidence == 0.0
    assert "No arguments" in verdict.reasoning


def test_verdict_picks_the_highest_scoring_position(room):
    room.add_argument("alice", "yes", "a", score=0.9)
    room.add_argument("bob", "no", "b", score=0.1)
    verdict = room.get_verdict()
    assert verdict.winner == "yes"
    assert verdict.reasoning.startswith("Winner: yes")


def test_verdict_confidence_is_bounded(room):
    room.add_argument("alice", "yes", "a", score=1.0)
    room.add_argument("bob", "no", "b", score=0.0)
    room.compute_gradient()
    verdict = room.get_verdict()
    assert 0.0 <= verdict.confidence <= 1.0


def test_floor_lists_unanswered_arguments(room):
    argument_id = room.add_argument("alice", "yes", "a", score=0.0)
    floor = room.get_floor()
    assert argument_id in [f["id"] for f in floor]


def test_floor_drops_answered_and_scored_arguments(room):
    argument_id = room.add_argument("alice", "yes", "a", score=0.5)
    room.add_rebuttal(argument_id, "bob", "no")
    assert argument_id not in [f["id"] for f in room.get_floor()]


def test_floor_keeps_unscored_arguments_even_when_rebutted(room):
    """An argument with score 0.0 is still awaiting scoring."""
    argument_id = room.add_argument("alice", "yes", "a", score=0.0)
    room.add_rebuttal(argument_id, "bob", "no")
    floor = room.get_floor()
    assert argument_id in [f["id"] for f in floor]
    assert [f["awaiting"] for f in floor if f["id"] == argument_id] == ["scoring"]


def test_to_dict_describes_the_room(room):
    room.add_argument("alice", "yes", "a")
    payload = room.to_dict()
    assert payload["room_id"] == "debate_test"
    assert payload["topic"] == "Should we ship on Friday?"
    assert payload["current_round"] == 1


def test_manager_creates_and_lists_rooms(monkeypatch):
    monkeypatch.setattr(debate_rooms.requests, "post", lambda *a, **k: None)
    manager = DebateRoomManager(plato_url="http://127.0.0.1:1")
    created = manager.create_debate_room("topic")
    assert manager.get_room(created.room_id) is created
    listed = manager.list_rooms()
    assert [entry["room_id"] for entry in listed] == [created.room_id]
    assert listed[0]["argument_count"] == 0


def test_manager_returns_none_for_an_unknown_room():
    manager = DebateRoomManager(plato_url="http://127.0.0.1:1")
    assert manager.get_room("nope") is None
