"""
DebateFlowManager - Main entry point for the discussion flow system.

Manages multiple concurrent debate rooms, orchestrates the full flow from
topic definition through debate execution to implementation.

Features:
- Multiple concurrent debate rooms
- Configurable participants (seed-mini, seed-pro, deepseek, glm)
- Status tracking with round/argument/gradient info
- Ten-forward style preset debates
- kimi-cli integration for implementation
"""

import json
import requests
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

import requests

from debate_flow import DebateFlow, DeepInfraClient, Argument
from debate_rooms import DebateRoom, DebateRoomManager, create_debate_room
from implementer import DiscussionImplementer


PLATO_URL = "http://localhost:8847"
KIMI_CLI_PATH = "/home/ubuntu/.local/bin/kimi-cli"
GLM_MODEL = "z.ai/glm-5.1"


@dataclass
class DebateStatus:
    """Current status of a debate."""
    debate_id: str
    topic: str
    current_round: int
    arguments_count: int
    rebuttals_count: int
    gradient_history: list[float]
    status: str  # pending, running, completed, failed
    winner: str = ""
    room_id: str = ""


@dataclass
class DebateFlowResult:
    """Result of a completed debate flow."""
    debate_id: str
    topic: str
    winner: str
    reasoning_trace: list[dict]
    gradient_history: list[float]
    implementation_tasks: list[dict]
    deep_reasoning_results: list[dict]
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


class DebateFlowManager:
    """
    Main entry point for the discussion flow system.
    
    Manages multiple concurrent debate rooms, orchestrates the full flow from
    topic definition through debate execution to implementation.
    
    Features:
    - start_debate(topic, participants) — Start a new debate
    - get_status(debate_id) — Get current round, arguments count, gradient history
    - run_ten_forward_style(topic) — Run preset 3-round debate
    - Integrates with kimi-cli for implementation
    """
    
    def __init__(self, plato_url: str = PLATO_URL):
        self.plato_url = plato_url
        self._active_debates: dict[str, DebateStatus] = {}
        self._debate_results: dict[str, DebateFlowResult] = {}
        self._room_manager = DebateRoomManager(plato_url)
        self._implementer = DiscussionImplementer(plato_url)
        self._deepinfra = DeepInfraClient()
        self._flow = DebateFlow(self._deepinfra)
    
    def start_debate(
        self,
        topic: str,
        participants: list[str] = None,
        rounds: int = 3
    ) -> str:
        """
        Start a new debate on the given topic.
        
        Args:
            topic: The debate topic/question
            participants: List of participant types (default: ["seed-mini", "seed-pro", "deepseek", "glm"])
            rounds: Number of debate rounds (default: 3)
        
        Returns:
            The debate_id for tracking
        """
        debate_id = f"debate_{uuid.uuid4().hex[:12]}"
        
        if participants is None:
            participants = ["seed-mini", "seed-pro", "deepseek", "glm"]
        
        # Create a PLATO room for this debate
        room = self._room_manager.create_debate_room(topic)
        
        # Initialize status tracking
        status = DebateStatus(
            debate_id=debate_id,
            topic=topic,
            current_round=0,
            arguments_count=0,
            rebuttals_count=0,
            gradient_history=[],
            status="pending",
            room_id=room.room_id
        )
        
        self._active_debates[debate_id] = status
        
        # Start debate in background thread
        thread = threading.Thread(
            target=self._run_debate_async,
            args=(debate_id, topic, participants, rounds, room)
        )
        thread.daemon = True
        thread.start()
        
        return debate_id
    
    def _run_debate_async(
        self,
        debate_id: str,
        topic: str,
        participants: list[str],
        rounds: int,
        room: DebateRoom
    ):
        """Run the debate asynchronously."""
        status = self._active_debates.get(debate_id)
        if not status:
            return
        
        status.status = "running"
        
        try:
            # Define default positions based on topic
            positions = self._infer_positions(topic)
            
            # Run the debate
            result = self._flow.run_debate(topic, positions, rounds)
            
            # Update status
            status.current_round = rounds
            status.arguments_count = sum(len(r.arguments) for r in result.rounds)
            status.rebuttals_count = sum(len(r.rebuttals) for r in result.rounds)
            status.gradient_history = [r.gradient for r in result.rounds]
            status.winner = result.winner
            status.status = "completed"
            
            # Store result
            self._debate_results[debate_id] = DebateFlowResult(
                debate_id=debate_id,
                topic=topic,
                winner=result.winner,
                reasoning_trace=result.reasoning_trace,
                gradient_history=status.gradient_history,
                implementation_tasks=[],
                deep_reasoning_results=[]
            )
            
        except Exception as e:
            status.status = "failed"
            print(f"Debate {debate_id} failed: {e}")
    
    def _infer_positions(self, topic: str) -> list[str]:
        """Infer default positions from the topic."""
        # Simple heuristic - in production would use LLM to analyze topic
        topic_lower = topic.lower()
        
        if "can" in topic_lower or "is" in topic_lower or "are" in topic_lower:
            if "?" in topic:
                # Yes/No question
                return ["yes", "no"]
            return ["position_a", "position_b"]
        
        if "should" in topic_lower:
            return ["yes", "no"]
        
        if "how" in topic_lower or "what" in topic_lower or "why" in topic_lower:
            return ["mechanism_1", "mechanism_2", "mechanism_3"]
        
        # Default binary positions
        return ["pro", "con"]
    
    def get_status(self, debate_id: str) -> Optional[DebateStatus]:
        """
        Get the current status of a debate.
        
        Args:
            debate_id: The debate ID
        
        Returns:
            DebateStatus or None if not found
        """
        return self._active_debates.get(debate_id)
    
    def wait_for_verdict(self, debate_id: str, timeout: int = 300) -> Optional[DebateFlowResult]:
        """
        Wait for a debate to complete and return the result.
        
        Args:
            debate_id: The debate ID
            timeout: Maximum seconds to wait (default: 300)
        
        Returns:
            DebateFlowResult or None if timeout/exceeds
        """
        start = time.time()
        
        while time.time() - start < timeout:
            status = self.get_status(debate_id)
            
            if status is None:
                return None
            
            if status.status == "completed":
                return self._debate_results.get(debate_id)
            
            if status.status == "failed":
                return None
            
            time.sleep(2)  # Check every 2 seconds
        
        return None
    
    def run_ten_forward_style(self, topic: str) -> DebateFlowResult:
        """
        Run a preset debate that mimics the "ten forward" approach.
        
        This runs 3 rounds where:
        1. Each round uses minimax subagents to spawn advocate agents
        2. Advocates call DeepInfra Seed models for arguments
        3. A judge evaluates and scores
        4. A synthesizer provides intermediate conclusions
        5. The gradient is computed after each round
        
        Args:
            topic: The debate topic
        
        Returns:
            DebateFlowResult with winner, reasoning trace, and implementation tasks
        """
        debate_id = self.start_debate(topic, rounds=3)
        
        # Wait for completion
        result = self.wait_for_verdict(debate_id, timeout=600)
        
        if result is None:
            # Return pending status if timeout
            status = self.get_status(debate_id)
            return DebateFlowResult(
                debate_id=debate_id,
                topic=topic,
                winner="pending",
                reasoning_trace=[],
                gradient_history=status.gradient_history if status else [],
                implementation_tasks=[],
                deep_reasoning_results=[]
            )
        
        # Trigger implementation for winning position
        impl_tasks = self._implementer.implement_winner(debate_id)
        result.implementation_tasks = [
            {
                "id": t.id,
                "description": t.description,
                "status": t.status
            }
            for t in impl_tasks
        ]
        
        # Spawn deep reasoning on contested points
        contested_points = self._extract_contested_points(result.reasoning_trace)
        if contested_points:
            reasoner_tasks = self._implementer.spawn_deep_reasoner(debate_id, contested_points)
            result.deep_reasoning_results = [
                {
                    "point": t.contested_point,
                    "reasoning": t.reasoning[:500]
                }
                for t in reasoner_tasks
            ]
        
        return result
    
    def _extract_contested_points(self, reasoning_trace: list[dict]) -> list[str]:
        """Extract contested points from reasoning trace."""
        contested = []
        
        for trace in reasoning_trace:
            round_num = trace.get("round", 0)
            arguments = trace.get("arguments", [])
            
            if len(arguments) < 2:
                continue
            
            # Find low-scoring arguments (contested areas)
            scores = [a.get("score", 50.0) for a in arguments]
            mean_score = sum(scores) / len(scores)
            
            for i, arg in enumerate(arguments):
                if arg.get("score", 50.0) < mean_score - 5:
                    contested.append(f"Round {round_num}: {arg.get('position', 'unknown')}")
        
        return contested[:5]
    
    def trigger_implementation(self, debate_id: str) -> list[dict]:
        """
        Trigger kimi-cli implementation for a completed debate.
        
        Args:
            debate_id: The debate ID
        
        Returns:
            List of implementation task summaries
        """
        result = self._debate_results.get(debate_id)
        if not result:
            return []
        
        # Get tiles from PLATO for this debate
        tiles = []
        try:
            response = requests.get(
                f"{self.plato_url}/room/{debate_id}/tiles",
                timeout=10
            )
            if response.status_code == 200:
                tiles = response.json()
        except:
            pass
        
        # Run implementation
        tasks = self._implementer.implement_winner(debate_id, tiles)
        
        result.implementation_tasks = [
            {
                "id": t.id,
                "description": t.description,
                "status": t.status
            }
            for t in tasks
        ]
        
        return result.implementation_tasks
    
    def list_active_debates(self) -> list[dict]:
        """List all active debates."""
        return [
            {
                "debate_id": s.debate_id,
                "topic": s.topic,
                "status": s.status,
                "current_round": s.current_round,
                "winner": s.winner
            }
            for s in self._active_debates.values()
        ]


def main():
    """Example usage of DebateFlowManager."""
    import sys
    
    manager = DebateFlowManager()
    
    # Example 1: Start a simple debate
    if len(sys.argv) > 1:
        topic = sys.argv[1]
    else:
        topic = "Can a fleet be conscious?"
    
    print(f"Starting debate: {topic}")
    debate_id = manager.start_debate(topic)
    
    print(f"Debate ID: {debate_id}")
    
    # Monitor status
    for i in range(10):
        status = manager.get_status(debate_id)
        if status:
            print(f"Status: round {status.current_round}, {status.arguments_count} args, gradient: {status.gradient_history}")
            if status.status == "completed":
                print(f"Winner: {status.winner}")
                break
            if status.status == "failed":
                print("Debate failed")
                break
        time.sleep(2)
    
    # Example 2: Ten-forward style
    print("\n" + "="*60)
    print("Running ten-forward style debate...")
    
    result = manager.run_ten_forward_style("Is reverse-actualization fundamentally different from backprop?")
    
    print(f"\nResult:")
    print(f"  Winner: {result.winner}")
    print(f"  Gradient history: {[f'{g:.3f}' for g in result.gradient_history]}")
    print(f"  Implementation tasks: {len(result.implementation_tasks)}")
    print(f"  Deep reasoning results: {len(result.deep_reasoning_results)}")


if __name__ == "__main__":
    main()
