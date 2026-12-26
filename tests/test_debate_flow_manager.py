"""Tests for the debate flow manager (debate_flow_manager.py)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import debate_flow_manager  # noqa: E402
from debate_flow_manager import DebateFlowManager, DebateFlowResult  # noqa: E402


class _FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def json(self):
        return self._payload


class _FakeImplementer:
    def __init__(self):
        self.received_tiles = None
        self.received_debate_id = None

    def implement_winner(self, debate_id, tiles):
        self.received_debate_id = debate_id
        self.received_tiles = tiles
        return []


def test_manager_module_imports_requests():
    """The module used requests.get without importing it (flake8 F821).

    Without the import the call raises NameError, which the surrounding
    bare 'except' swallowed, so the PLATO tiles never reached the implementer.
    """
    assert hasattr(debate_flow_manager, "requests")


def test_trigger_implementation_passes_the_plato_tiles_to_the_implementer(monkeypatch):
    manager = DebateFlowManager(plato_url="http://127.0.0.1:1")
    implementer = _FakeImplementer()
    manager._implementer = implementer

    tiles = [{"id": "tile-1"}, {"id": "tile-2"}]
    monkeypatch.setattr(
        debate_flow_manager.requests, "get", lambda *a, **k: _FakeResponse(tiles)
    )

    manager._debate_results["d1"] = DebateFlowResult(
        debate_id="d1",
        topic="topic",
        winner="yes",
        reasoning_trace=[],
        gradient_history=[],
        implementation_tasks=[],
        deep_reasoning_results=[],
    )

    manager.trigger_implementation("d1")

    assert implementer.received_debate_id == "d1"
    assert implementer.received_tiles == tiles


def test_trigger_implementation_without_a_result_returns_empty():
    manager = DebateFlowManager(plato_url="http://127.0.0.1:1")
    manager._implementer = _FakeImplementer()
    assert manager.trigger_implementation("missing") == []


def test_contested_points_are_derived_from_low_scoring_arguments():
    manager = DebateFlowManager(plato_url="http://127.0.0.1:1")
    trace = [
        {
            "round": 1,
            "arguments": [
                {"position": "yes", "score": 80.0},
                {"position": "no", "score": 20.0},
            ],
        }
    ]
    contested = manager._extract_contested_points(trace)
    assert contested == ["Round 1: no"]


def test_contested_points_skip_rounds_with_a_single_argument():
    manager = DebateFlowManager(plato_url="http://127.0.0.1:1")
    trace = [{"round": 1, "arguments": [{"position": "yes", "score": 10.0}]}]
    assert manager._extract_contested_points(trace) == []
