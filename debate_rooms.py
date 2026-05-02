"""
DebateRooms - PLATO debate room manager.

Manages debate rooms that track:
- Arguments from multiple positions
- Rebuttals between positions
- Synthesis across rounds
- Gradient history per round
- Verdict computation
"""

import json
import uuid
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

import requests
import numpy as np


PLATO_URL = "http://localhost:8847"


@dataclass
class StoredArgument:
    """An argument stored in a debate room."""
    id: str
    agent: str
    position: str
    reasoning: str
    score: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


@dataclass
class StoredRebuttal:
    """A rebuttal stored in a debate room."""
    id: str
    argument_id: str
    agent: str
    reasoning: str
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


@dataclass
class StoredSynthesis:
    """A synthesis stored in a debate room."""
    id: str
    synthesizer: str
    reasoning: str
    round: int
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


@dataclass
class RoundState:
    """State of a single debate round."""
    round_number: int
    arguments: list[StoredArgument] = field(default_factory=list)
    rebuttals: list[StoredRebuttal] = field(default_factory=list)
    synthesis: Optional[StoredSynthesis] = None
    gradient: float = 0.0


@dataclass
class Verdict:
    """Final verdict of a debate."""
    winner: str
    reasoning: str
    confidence: float
    gradient_history: list[float]
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


class DebateRoom:
    """
    A PLATO debate room that tracks arguments, rebuttals, synthesis, and gradients.
    
    Methods:
        add_argument(agent, position, reasoning) — Add an argument
        add_rebuttal(argument_id, agent, reasoning) — Add a rebuttal
        add_synthesis(synthesizer, reasoning) — Add synthesis
        compute_gradient() — Calculate gradient for the current round
        get_verdict() — Get the final verdict
        get_floor() — Get unresolved arguments awaiting judgment
    """
    
    def __init__(self, room_id: str, topic: str):
        self.room_id = room_id
        self.topic = topic
        self.rounds: list[RoundState] = []
        self.current_round: int = 0
        self._arguments: list[StoredArgument] = []
        self._rebuttals: list[StoredRebuttal] = []
        self._synthesis: Optional[StoredSynthesis] = None
        self._gradient_history: list[float] = []
        self._verdict: Optional[Verdict] = None
        self._created = datetime.utcnow().isoformat()
    
    def add_argument(self, agent: str, position: str, reasoning: str, score: float = 0.0) -> str:
        """
        Add an argument to the room.
        
        Args:
            agent: Name/ID of the agent making the argument
            position: The position being argued (e.g., "yes", "no", or specific stance)
            reasoning: The argument reasoning/text
            score: Optional initial score (0.0 = unscored)
        
        Returns:
            The argument ID
        """
        arg_id = uuid.uuid4().hex[:12]
        
        argument = StoredArgument(
            id=arg_id,
            agent=agent,
            position=position,
            reasoning=reasoning,
            score=score
        )
        
        self._arguments.append(argument)
        
        # If this is the first argument of a new round context
        if not self.rounds or self.rounds[-1].synthesis is not None:
            self.current_round += 1
            self.rounds.append(RoundState(round_number=self.current_round))
        
        self.rounds[-1].arguments.append(argument)
        
        return arg_id
    
    def add_rebuttal(self, argument_id: str, agent: str, reasoning: str) -> str:
        """
        Add a rebuttal to an argument.
        
        Args:
            argument_id: ID of the argument being rebutted
            agent: Name/ID of the rebutting agent
            reasoning: The rebuttal text
        
        Returns:
            The rebuttal ID
        """
        rebuttal_id = uuid.uuid4().hex[:12]
        
        rebuttal = StoredRebuttal(
            id=rebuttal_id,
            argument_id=argument_id,
            agent=agent,
            reasoning=reasoning
        )
        
        self._rebuttals.append(rebuttal)
        
        if self.rounds:
            self.rounds[-1].rebuttals.append(rebuttal)
        
        return rebuttal_id
    
    def add_synthesis(self, synthesizer: str, reasoning: str, round_number: int = None) -> str:
        """
        Add synthesis for a round.
        
        Args:
            synthesizer: Name/ID of the synthesizer agent
            reasoning: The synthesis text
            round_number: Which round this synthesis belongs to (default: current round)
        
        Returns:
            The synthesis ID
        """
        if round_number is None:
            round_number = self.current_round
        
        synth_id = uuid.uuid4().hex[:12]
        
        synthesis = StoredSynthesis(
            id=synth_id,
            synthesizer=synthesizer,
            reasoning=reasoning,
            round=round_number
        )
        
        self._synthesis = synthesis
        
        # Update the corresponding round
        for r in self.rounds:
            if r.round_number == round_number:
                r.synthesis = synthesis
                break
        
        return synth_id
    
    def compute_gradient(self) -> float:
        """
        Compute the gradient for the current state.
        
        The gradient represents the "slope" of argument quality - how decisively
        one position outperforms others. Higher gradient = clearer winner.
        
        Formula: (max_score - mean_score) / std_dev
        
        Returns:
            The gradient value (higher = clearer winner)
        """
        if not self._arguments:
            return 0.0
        
        scores = np.array([arg.score for arg in self._arguments])
        
        max_score = np.max(scores)
        mean_score = np.mean(scores)
        std_score = np.std(scores) if len(scores) > 1 else 1.0
        
        gradient = (max_score - mean_score) / (std_score + 1e-6)
        
        # Update gradient history
        self._gradient_history.append(float(gradient))
        
        # Update last round's gradient
        if self.rounds:
            self.rounds[-1].gradient = float(gradient)
        
        return float(gradient)
    
    def get_verdict(self) -> Verdict:
        """
        Get the final verdict based on all arguments and gradients.
        
        The verdict is determined by:
        1. Highest cumulative score across rounds
        2. Gradient strength (how decisively one position wins)
        3. Synthesis alignment
        
        Returns:
            Verdict object with winner, reasoning, and metadata
        """
        if not self._arguments:
            return Verdict(
                winner="draw",
                reasoning="No arguments were made",
                confidence=0.0,
                gradient_history=self._gradient_history
            )
        
        # Group arguments by position
        position_scores: dict[str, list[float]] = {}
        for arg in self._arguments:
            if arg.position not in position_scores:
                position_scores[arg.position] = []
            position_scores[arg.position].append(arg.score)
        
        # Compute average score per position
        position_averages = {
            pos: sum(scores) / len(scores)
            for pos, scores in position_scores.items()
        }
        
        # Find winner
        winner = max(position_averages.items(), key=lambda x: x[1])
        winner_position = winner[0]
        winner_score = winner[1]
        
        # Compute confidence based on gradient
        final_gradient = self._gradient_history[-1] if self._gradient_history else 0.0
        confidence = min(1.0, abs(final_gradient) / 10.0)  # Normalize to 0-1
        
        # Build reasoning
        reasoning_parts = [
            f"Winner: {winner_position} with average score {winner_score:.2f}",
            f"Gradient history: {[f'{g:.3f}' for g in self._gradient_history]}",
            f"Contenders: {', '.join([f'{p}: {s:.2f}' for p, s in sorted(position_averages.items(), key=lambda x: -x[1])])}"
        ]
        
        if self._synthesis:
            reasoning_parts.append(f"Synthesis: {self._synthesis.reasoning[:200]}")
        
        reasoning = "\n".join(reasoning_parts)
        
        self._verdict = Verdict(
            winner=winner_position,
            reasoning=reasoning,
            confidence=confidence,
            gradient_history=self._gradient_history.copy()
        )
        
        return self._verdict
    
    def get_floor(self) -> list[dict]:
        """
        Get all unresolved arguments awaiting judgment.
        
        An argument is "unresolved" if it has:
        - No rebuttal
        - Score of 0.0 (unscored)
        
        Returns:
            List of argument dicts awaiting judgment
        """
        unresolved = []
        
        for arg in self._arguments:
            # Check if argument has been rebutted
            has_rebuttal = any(r.argument_id == arg.id for r in self._rebuttals)
            
            if not has_rebuttal or arg.score == 0.0:
                unresolved.append({
                    "id": arg.id,
                    "agent": arg.agent,
                    "position": arg.position,
                    "reasoning": arg.reasoning,
                    "score": arg.score,
                    "timestamp": arg.timestamp,
                    "awaiting": "rebuttal" if not has_rebuttal else "scoring"
                })
        
        return unresolved
    
    def get_all_arguments(self) -> list[StoredArgument]:
        """Get all arguments in the room."""
        return self._arguments.copy()
    
    def get_all_rebuttals(self) -> list[StoredRebuttal]:
        """Get all rebuttals in the room."""
        return self._rebuttals.copy()
    
    def get_round_count(self) -> int:
        """Get the number of completed rounds."""
        return len([r for r in self.rounds if r.synthesis is not None])
    
    def to_dict(self) -> dict:
        """Serialize room state to dict for PLATO storage."""
        return {
            "room_id": self.room_id,
            "topic": self.topic,
            "current_round": self.current_round,
            "arguments": [
                {
                    "id": a.id,
                    "agent": a.agent,
                    "position": a.position,
                    "reasoning": a.reasoning,
                    "score": a.score,
                    "timestamp": a.timestamp
                }
                for a in self._arguments
            ],
            "rebuttals": [
                {
                    "id": r.id,
                    "argument_id": r.argument_id,
                    "agent": r.agent,
                    "reasoning": r.reasoning,
                    "timestamp": r.timestamp
                }
                for r in self._rebuttals
            ],
            "synthesis": {
                "id": self._synthesis.id,
                "synthesizer": self._synthesis.synthesizer,
                "reasoning": self._synthesis.reasoning,
                "round": self._synthesis.round,
                "timestamp": self._synthesis.timestamp
            } if self._synthesis else None,
            "gradient_history": self._gradient_history,
            "verdict": {
                "winner": self._verdict.winner,
                "reasoning": self._verdict.reasoning,
                "confidence": self._verdict.confidence,
                "gradient_history": self._verdict.gradient_history,
                "timestamp": self._verdict.timestamp
            } if self._verdict else None,
            "created": self._created
        }


class DebateRoomManager:
    """
    Manager for creating and accessing debate rooms.
    
    Provides factory methods for creating rooms and accessing them.
    """
    
    def __init__(self, plato_url: str = PLATO_URL):
        self.plato_url = plato_url
        self._rooms: dict[str, DebateRoom] = {}
    
    def create_debate_room(self, topic: str) -> DebateRoom:
        """
        Create a new PLATO debate room for a specific topic.
        
        Sets up the room schema with:
        - Topic tracking
        - Round-based argument accumulation
        - Rebuttal tracking
        - Synthesis points
        - Gradient computation
        
        Args:
            topic: The debate topic/question
        
        Returns:
            A new DebateRoom instance
        """
        room_id = f"debate_{uuid.uuid4().hex[:12]}"
        
        room = DebateRoom(room_id=room_id, topic=topic)
        
        # Try to create in PLATO
        try:
            requests.post(
                f"{self.plato_url}/room/create",
                json={
                    "room_id": room_id,
                    "topic": topic,
                    "schema": "debate",
                    "created": datetime.utcnow().isoformat()
                },
                timeout=10
            )
        except requests.exceptions.RequestException:
            pass
        
        self._rooms[room_id] = room
        return room
    
    def get_room(self, room_id: str) -> Optional[DebateRoom]:
        """Get an existing debate room by ID."""
        return self._rooms.get(room_id)
    
    def list_rooms(self) -> list[dict]:
        """List all active debate rooms."""
        return [
            {
                "room_id": room.room_id,
                "topic": room.topic,
                "current_round": room.current_round,
                "argument_count": len(room._arguments),
                "gradient_history": room._gradient_history
            }
            for room in self._rooms.values()
        ]


# Module-level convenience function
_default_manager: Optional[DebateRoomManager] = None


def get_manager() -> DebateRoomManager:
    """Get the default DebateRoomManager instance."""
    global _default_manager
    if _default_manager is None:
        _default_manager = DebateRoomManager()
    return _default_manager


def create_debate_room(topic: str) -> DebateRoom:
    """
    Convenience function to create a debate room.
    
    Args:
        topic: The debate topic/question
    
    Returns:
        A new DebateRoom instance
    """
    return get_manager().create_debate_room(topic)


def get_floor(room_id: str = None) -> list[dict]:
    """
    Get unresolved arguments from a room.
    
    Args:
        room_id: Optional specific room ID (uses first room if not provided)
    
    Returns:
        List of unresolved arguments
    """
    manager = get_manager()
    if room_id:
        room = manager.get_room(room_id)
        if room:
            return room.get_floor()
    
    # Return floor from first room
    if manager._rooms:
        return list(manager._rooms.values())[0].get_floor()
    
    return []


def main():
    """Example usage of DebateRooms."""
    # Create a debate room
    room = create_debate_room("Can a fleet be conscious?")
    
    print(f"Created room: {room.room_id}")
    print(f"Topic: {room.topic}")
    
    # Add arguments
    arg1_id = room.add_argument(
        agent="advocate_yes",
        position="yes",
        reasoning="Fleet consciousness emerges from distributed processing. Each node contributes to a unified experience."
    )
    
    arg2_id = room.add_argument(
        agent="advocate_no",
        position="no",
        reasoning="Consciousness requires unified substrate. Distributed processing cannot create singular experience."
    )
    
    print(f"\nAdded {len(room._arguments)} arguments")
    
    # Score arguments
    room._arguments[0].score = 75.0
    room._arguments[1].score = 62.0
    
    # Add rebuttals
    room.add_rebuttal(arg1_id, "advocate_no", "Distributed systems can achieve unity through emergent properties.")
    room.add_rebuttal(arg2_id, "advocate_yes", "But emergence doesn't imply consciousness - it just creates complex behavior.")
    
    print(f"Added {len(room._rebuttals)} rebuttals")
    
    # Add synthesis
    room.add_synthesis("deepseek", "The debate centers on whether emergence can explain consciousness. Both positions present valid points about unity vs. distribution.")
    
    # Compute gradient
    gradient = room.compute_gradient()
    print(f"\nGradient: {gradient:.3f}")
    
    # Get floor (unresolved)
    floor = room.get_floor()
    print(f"\nUnresolved arguments: {len(floor)}")
    
    # Get verdict
    verdict = room.get_verdict()
    print(f"\nVerdict: {verdict.winner} (confidence: {verdict.confidence:.2f})")
    print(f"Reasoning:\n{verdict.reasoning}")


if __name__ == "__main__":
    main()
