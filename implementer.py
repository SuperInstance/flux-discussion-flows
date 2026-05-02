"""
DiscussionImplementer - Handles implementation of debate conclusions.

After a debate concludes, this module:
1. Extracts action items from debate tiles
2. Spawns kimi-cli to implement winning position's recommendations
3. Spawns Claude Code on glm-5.1 for deep reasoning on contested points
4. Tracks implementation status in PLATO
"""

import json
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import requests


# Configuration
PLATO_URL = "http://localhost:8847"
KIMI_CLI_PATH = "/home/ubuntu/.local/bin/kimi-cli"
GLM_MODEL = "z.ai/glm-5.1"


@dataclass
class ImplementationTask:
    """Represents an implementation task derived from a debate."""
    id: str
    debate_id: str
    description: str
    source_position: str
    priority: str = "medium"  # high, medium, low
    status: str = "pending"  # pending, in_progress, completed, failed
    result: str = ""
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    completed_at: str = ""


@dataclass
class DeepReasoningTask:
    """Represents a deep reasoning task on contested points."""
    id: str
    debate_id: str
    contested_point: str
    reasoning: str = ""
    status: str = "pending"
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())


class PLATOAggregator:
    """Simplified PLATO client for implementer."""
    
    def __init__(self, plato_url: str = PLATO_URL):
        self.plato_url = plato_url
        self._local_storage = {}
    
    def create_room(self, debate_id: str) -> str:
        """Create implementation tracking room."""
        room_id = f"impl_{debate_id}"
        self._local_storage[room_id] = {
            "room_id": room_id,
            "debate_id": debate_id,
            "tiles": [],
            "implementation_tasks": [],
            "deep_reasoning_tasks": []
        }
        return room_id
    
    def add_tile(self, room_id: str, tile_type: str, content: dict) -> str:
        """Add a tile to a room."""
        tile = {
            "id": uuid.uuid4().hex[:12],
            "type": tile_type,
            "content": content,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        if room_id in self._local_storage:
            self._local_storage[room_id]["tiles"].append(tile)
        else:
            try:
                response = requests.post(
                    f"{self.plato_url}/room/{room_id}/tile",
                    json=tile,
                    timeout=10
                )
            except requests.exceptions.RequestException:
                pass
        
        return tile["id"]
    
    def get_tiles(self, room_id: str, tile_type: str = None) -> list[dict]:
        """Get tiles from a room."""
        if room_id in self._local_storage:
            tiles = self._local_storage[room_id]["tiles"]
            if tile_type:
                return [t for t in tiles if t["type"] == tile_type]
            return tiles
        
        try:
            response = requests.get(
                f"{self.plato_url}/room/{room_id}/tiles",
                timeout=10
            )
            if response.status_code == 200:
                tiles = response.json()
                if tile_type:
                    return [t for t in tiles if t["type"] == tile_type]
                return tiles
        except requests.exceptions.RequestException:
            pass
        
        return []
    
    def add_implementation_task(self, room_id: str, task: ImplementationTask) -> str:
        """Track an implementation task."""
        content = {
            "task_id": task.id,
            "description": task.description,
            "source_position": task.source_position,
            "priority": task.priority,
            "status": task.status
        }
        return self.add_tile(room_id, "implementation_task", content)
    
    def update_task_status(self, room_id: str, task_id: str, status: str, result: str = "") -> None:
        """Update task status in PLATO."""
        tiles = self.get_tiles(room_id, "implementation_task")
        for tile in tiles:
            if tile["content"].get("task_id") == task_id:
                tile["content"]["status"] = status
                if result:
                    tile["content"]["result"] = result
                tile["timestamp"] = datetime.utcnow().isoformat()
                break


class DiscussionImplementer:
    """
    Handles implementation of debate conclusions.
    
    After a debate concludes:
    1. Extracts action items from debate tiles
    2. Spawns kimi-cli to implement winning position
    3. Spawns Claude Code for deep reasoning on contested points
    4. Tracks status in PLATO
    """
    
    def __init__(self, plato_url: str = PLATO_URL):
        self.plato = PLATOAggregator(plato_url)
        self.implementation_tasks: dict[str, ImplementationTask] = {}
        self.deep_reasoning_tasks: dict[str, DeepReasoningTask] = {}
    
    def _extract_action_items(self, debate_id: str, winner_position: str, tiles: list[dict]) -> list[ImplementationTask]:
        """Extract actionable items from debate tiles based on winner position."""
        tasks = []
        
        # Look for argument tiles from the winning position
        argument_tiles = [t for t in tiles if t["type"] == "argument"]
        synthesis_tiles = [t for t in tiles if t["type"] == "synthesis"]
        verdict_tiles = [t for t in tiles if t["type"] == "verdict"]
        
        # Extract key claims from winner's arguments
        winner_args = [
            t for t in argument_tiles
            if t["content"].get("position", "").lower() == winner_position.lower()
        ]
        
        for i, arg_tile in enumerate(winner_args):
            reasoning = arg_tile["content"].get("reasoning", "")
            
            # Extract actionable recommendations (simplified extraction)
            # In production, this would use an LLM to extract specific actions
            task_desc = self._extract_task_from_reasoning(reasoning, winner_position)
            
            if task_desc:
                task = ImplementationTask(
                    id=f"impl_{debate_id}_{i}",
                    debate_id=debate_id,
                    description=task_desc,
                    source_position=winner_position,
                    priority="high" if i == 0 else "medium"
                )
                tasks.append(task)
        
        # Add tasks from synthesis
        if synthesis_tiles:
            synthesis = synthesis_tiles[0]["content"].get("reasoning", "")
            task = ImplementationTask(
                id=f"impl_{debate_id}_synthesis",
                debate_id=debate_id,
                description=f"Implement synthesis recommendation: {synthesis[:200]}",
                source_position="synthesis",
                priority="medium"
            )
            tasks.append(task)
        
        return tasks
    
    def _extract_task_from_reasoning(self, reasoning: str, position: str) -> str:
        """Extract a specific task/implementation recommendation from reasoning text."""
        # Simplified extraction - looks for action-oriented language
        action_keywords = ["implement", "create", "build", "add", "enable", "deploy", "use", "adopt"]
        
        lines = reasoning.split("\n")
        for line in lines:
            line_lower = line.lower()
            if any(kw in line_lower for kw in action_keywords):
                # Clean and truncate
                task = line.strip()
                if len(task) > 20 and len(task) < 500:
                    return task
        
        # Fallback: create a task based on the position
        return f"Implement recommendation for: {position}"
    
    def _identify_contested_points(self, tiles: list[dict]) -> list[str]:
        """Identify the most contested points from debate tiles."""
        argument_tiles = [t for t in tiles if t["type"] == "argument"]
        
        # Group arguments by score to find contentious areas
        scored_args = []
        for tile in argument_tiles:
            score = tile["content"].get("score", 50.0)
            scored_args.append((tile, score))
        
        # Sort by score variance to find contested points
        # Arguments with similar scores suggest contested territory
        if len(scored_args) < 2:
            return []
        
        scores = [s for _, s in scored_args]
        score_range = max(scores) - min(scores)
        
        contested = []
        # If score range is small, the debate was close - everything is contested
        if score_range < 20:
            for tile, score in scored_args:
                position = tile["content"].get("position", "unknown")
                contested.append(f"Contested: {position}")
        else:
            # Find low-scoring arguments (areas of weakness to address)
            mean_score = sum(scores) / len(scores)
            for tile, score in scored_args:
                if score < mean_score:
                    position = tile["content"].get("position", "unknown")
                    contested.append(f"Weak point in {position}: needs resolution")
        
        return contested[:5]  # Limit to top 5 contested points
    
    def implement_winner(self, debate_id: str, debate_tiles: list[dict] = None) -> list[ImplementationTask]:
        """
        Implement the winning position's recommendations.
        
        1. Extract action items from debate tiles
        2. Spawn kimi-cli to implement each task
        3. Track implementation status
        
        Args:
            debate_id: ID of the completed debate
            debate_tiles: Optional pre-fetched tiles (will fetch from PLATO if not provided)
        
        Returns:
            List of implementation tasks with their status
        """
        if debate_tiles is None:
            # Fetch from PLATO
            debate_tiles = []
            try:
                response = requests.get(
                    f"{PLATO_URL}/room/{debate_id}/tiles",
                    timeout=10
                )
                if response.status_code == 200:
                    debate_tiles = response.json()
            except requests.exceptions.RequestException:
                pass
        
        # Get winner from verdict tile
        verdict_tiles = [t for t in debate_tiles if t["type"] == "verdict"]
        if not verdict_tiles:
            return []
        
        winner_position = verdict_tiles[0]["content"].get("winner", "unknown")
        
        # Create implementation tracking room
        impl_room_id = self.plato.create_room(debate_id)
        
        # Extract action items
        tasks = self._extract_action_items(debate_id, winner_position, debate_tiles)
        
        # Spawn kimi-cli for each task
        for task in tasks:
            self._spawn_kimi_implementation(task)
            
            # Track in PLATO
            self.plato.add_implementation_task(impl_room_id, task)
            self.implementation_tasks[task.id] = task
        
        return tasks
    
    def _spawn_kimi_implementation(self, task: ImplementationTask) -> bool:
        """Spawn kimi-cli to implement a task."""
        print(f"\nSpawning kimi-cli for task: {task.id}")
        print(f"Description: {task.description}")
        
        task.status = "in_progress"
        
        try:
            # Build the kimi-cli command
            cmd = [
                KIMI_CLI_PATH,
                "--work-dir", "/tmp/discussion-implementation",
                f"--prompt", f"Task: {task.description}\n\nImplement this recommendation. Create the necessary code, configuration, or documentation. Report what you created."
            ]
            
            # Run kimi-cli (non-blocking for now, just initiate)
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            
            # For now, mark as in_progress - in production would use callback/exec polling
            task.status = "in_progress"
            return True
            
        except Exception as e:
            task.status = "failed"
            task.result = str(e)
            return False
    
    def spawn_deep_reasoner(self, debate_id: str, contested_points: list[str] = None) -> list[DeepReasoningTask]:
        """
        Spawn Claude Code on glm-5.1 for deep reasoning on contested points.
        
        Args:
            debate_id: ID of the debate
            contested_points: Optional list of specific points to reason about
        
        Returns:
            List of deep reasoning tasks
        """
        if contested_points is None:
            # Fetch tiles and identify contested points
            try:
                response = requests.get(
                    f"{PLATO_URL}/room/{debate_id}/tiles",
                    timeout=10
                )
                if response.status_code == 200:
                    tiles = response.json()
                    contested_points = self._identify_contested_points(tiles)
            except requests.exceptions.RequestException:
                contested_points = []
        
        if not contested_points:
            return []
        
        tasks = []
        
        for i, point in enumerate(contested_points):
            task = DeepReasoningTask(
                id=f"reason_{debate_id}_{i}",
                debate_id=debate_id,
                contested_point=point
            )
            
            # Spawn deep reasoning via exec (using Claude Code with glm-5.1)
            reasoning = self._run_deep_reasoning(task)
            task.reasoning = reasoning
            task.status = "completed"
            
            self.deep_reasoning_tasks[task.id] = task
            tasks.append(task)
        
        return tasks
    
    def _run_deep_reasoning(self, task: DeepReasoningTask) -> str:
        """Run deep reasoning on a contested point using Claude Code."""
        print(f"\nRunning deep reasoning on: {task.contested_point}")
        
        # Use exec to spawn Claude Code with glm-5.1 for deep analysis
        prompt = f"""Deep Analysis Request:

Contested Point: {task.contested_point}

Provide a rigorous philosophical and technical analysis:
1. Why is this point contested?
2. What are the strongest arguments on each side?
3. What would resolve the tension?
4. What are the implications for the broader system?

Be thorough and precise. Use formal reasoning."""
        
        try:
            result = subprocess.run(
                ["claude", "--print", "--model", GLM_MODEL, prompt],
                capture_output=True,
                text=True,
                timeout=120
            )
            return result.stdout if result.returncode == 0 else f"Error: {result.stderr}"
        except Exception as e:
            return f"Deep reasoning failed: {str(e)}"
    
    def get_implementation_status(self, debate_id: str) -> dict:
        """Get implementation status for a debate."""
        tasks = [t for t in self.implementation_tasks.values() if t.debate_id == debate_id]
        
        if not tasks:
            return {"debate_id": debate_id, "tasks": [], "overall_status": "unknown"}
        
        statuses = [t.status for t in tasks]
        
        if all(s == "completed" for s in statuses):
            overall = "completed"
        elif any(s == "in_progress" for s in statuses):
            overall = "in_progress"
        elif any(s == "failed" for s in statuses):
            overall = "partial"
        else:
            overall = "pending"
        
        return {
            "debate_id": debate_id,
            "overall_status": overall,
            "tasks": [
                {
                    "id": t.id,
                    "description": t.description,
                    "status": t.status,
                    "result": t.result
                }
                for t in tasks
            ]
        }


def main():
    """Example usage of DiscussionImplementer."""
    import sys
    
    debate_id = sys.argv[1] if len(sys.argv) > 1 else "demo_debate_123"
    
    implementer = DiscussionImplementer()
    
    # Simulate with empty tiles - in production would come from PLATO
    tiles = [
        {
            "type": "argument",
            "content": {
                "position": "yes",
                "reasoning": "Fleet consciousness emerges from distributed processing. Each node contributes to collective intelligence. We should implement monitoring for emergent properties.",
                "score": 75.0
            }
        },
        {
            "type": "verdict",
            "content": {
                "winner": "yes",
                "reasoning": "The 'yes' position scored higher due to stronger evidence for emergent consciousness."
            }
        }
    ]
    
    # Implement winner
    tasks = implementer.implement_winner(debate_id, tiles)
    
    print(f"\nImplementation tasks created: {len(tasks)}")
    for task in tasks:
        print(f"  - {task.id}: {task.description[:60]}... ({task.status})")
    
    # Deep reasoning on contested points
    contested = ["Whether emergent properties constitute consciousness", "If distributed processing creates unified experience"]
    reasoning_tasks = implementer.spawn_deep_reasoner(debate_id, contested)
    
    print(f"\nDeep reasoning tasks: {len(reasoning_tasks)}")
    for rt in reasoning_tasks:
        print(f"  - {rt.id}: {rt.contested_point[:50]}... ({rt.status})")


if __name__ == "__main__":
    main()
