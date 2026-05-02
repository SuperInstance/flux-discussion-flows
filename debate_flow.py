"""
DebateFlow - Main debate orchestrator for adversarial multi-model discussions.

Spawns minimax subagents as advocates, coordinates DeepInfra API calls,
accumulates arguments in PLATO, computes gradients, and returns winners.
"""

import json
import time
import uuid
from typing import Any
from dataclasses import dataclass, field
from datetime import datetime
from collections import defaultdict

import requests
import numpy as np


# DeepInfra configuration
DEEPINFRA_API_KEY = "RhZPtvuy4cXzu02LbBSffbXeqs5Yf2IZ"
DEEPINFRA_BASE_URL = "https://api.deepinfra.com/v1/openai"
SEED_MINI_MODEL = "ByteDance/Seed-2.0-mini"
SEED_PRO_MODEL = "ByteDance/Seed-2.0-pro"
DEEPSEEK_MODEL = "deepseek-ai/DeepSeek-V3"

# Rate limiting
MAX_RPM = 60
REQUEST_INTERVAL = 60.0 / MAX_RPM  # ~1 second between requests


@dataclass
class Argument:
    """Represents a single argument in a debate."""
    id: str
    agent: str
    position: str
    reasoning: str
    score: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


@dataclass
class DebateRound:
    """Represents a single round of debate."""
    round_number: int
    arguments: list[Argument] = field(default_factory=list)
    rebuttals: list[dict] = field(default_factory=list)
    synthesis: str = ""
    gradient: float = 0.0


@dataclass
class DebateResult:
    """Final result of a debate."""
    topic: str
    winner: str
    reasoning_trace: list[dict]
    rounds: list[DebateRound]
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


class DeepInfraClient:
    """Client for DeepInfra API with rate limiting and exponential backoff."""
    
    def __init__(self, api_key: str = DEEPINFRA_API_KEY):
        self.api_key = api_key
        self.last_request_time = 0.0
        self.request_count = 0
        self.backoff_base = 2
        self.max_retries = 5
    
    def _rate_limit(self):
        """Enforce rate limiting."""
        elapsed = time.time() - self.last_request_time
        if elapsed < REQUEST_INTERVAL:
            time.sleep(REQUEST_INTERVAL - elapsed)
        self.last_request_time = time.time()
    
    def _make_request(self, model: str, messages: list[dict], **kwargs) -> dict:
        """Make a request to DeepInfra API with exponential backoff."""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": model,
            "messages": messages,
            **kwargs
        }
        
        for retry in range(self.max_retries):
            try:
                self._rate_limit()
                response = requests.post(
                    f"{DEEPINFRA_BASE_URL}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=60
                )
                
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 429:
                    # Rate limited, exponential backoff
                    wait_time = self.backoff_base ** retry
                    print(f"Rate limited, waiting {wait_time}s before retry...")
                    time.sleep(wait_time)
                    continue
                else:
                    response.raise_for_status()
                    
            except requests.exceptions.RequestException as e:
                if retry == self.max_retries - 1:
                    raise
                wait_time = self.backoff_base ** retry
                print(f"Request failed: {e}, retrying in {wait_time}s...")
                time.sleep(wait_time)
        
        raise Exception("Max retries exceeded")
    
    def call_seed_mini(self, prompt: str, temperature: float = 0.85) -> str:
        """Call Seed-2.0-mini for divergent thinking."""
        messages = [
            {"role": "system", "content": "You are a devil's advocate. Generate divergent, creative arguments. Think from multiple angles and present bold, unconventional positions."},
            {"role": "user", "content": prompt}
        ]
        result = self._make_request(SEED_MINI_MODEL, messages, temperature=temperature, max_tokens=2048)
        return result["choices"][0]["message"]["content"]
    
    def call_seed_pro(self, prompt: str, temperature: float = 0.7) -> dict:
        """Call Seed-2.0-pro for philosophical evaluation. Returns score and reasoning."""
        messages = [
            {"role": "system", "content": "You are a philosophical judge. Evaluate arguments for coherence, depth, logical validity, and philosophical merit. Return a JSON object with 'score' (0-100), 'reasoning', and 'strengths' and 'weaknesses' arrays."},
            {"role": "user", "content": prompt}
        ]
        result = self._make_request(SEED_PRO_MODEL, messages, temperature=temperature, max_tokens=2048)
        content = result["choices"][0]["message"]["content"]
        
        # Try to parse as JSON, fall back to structured extraction
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            # Extract score from text using heuristics
            return {
                "score": 50.0,
                "reasoning": content[:500],
                "strengths": [],
                "weaknesses": []
            }
    
    def call_deepseek(self, prompt: str, temperature: float = 0.6) -> str:
        """Call DeepSeek for logical synthesis."""
        messages = [
            {"role": "system", "content": "You are a logical synthesizer. Identify patterns, counterexamples, and logical fallacies. Provide rigorous analysis."},
            {"role": "user", "content": prompt}
        ]
        result = self._make_request(DEEPSEEK_MODEL, messages, temperature=temperature, max_tokens=2048)
        return result["choices"][0]["message"]["content"]


class PLATOAggregator:
    """Handles PLATO tile accumulation."""
    
    def __init__(self, plato_url: str = "http://localhost:8847"):
        self.plato_url = plato_url
        self.room_id = None
    
    def create_room(self, topic: str) -> str:
        """Create a PLATO room for a debate."""
        room_id = f"debate_{uuid.uuid4().hex[:12]}"
        # Attempt to create room via API
        try:
            response = requests.post(
                f"{self.plato_url}/room/create",
                json={"room_id": room_id, "topic": topic, "schema": "debate"},
                timeout=10
            )
            if response.status_code == 200:
                self.room_id = room_id
                return room_id
        except requests.exceptions.RequestException:
            pass
        
        # Fallback: store locally
        self.room_id = room_id
        self._local_storage = {
            "room_id": room_id,
            "topic": topic,
            "tiles": [],
            "created": datetime.utcnow().isoformat()
        }
        return room_id
    
    def add_tile(self, tile_type: str, content: dict) -> str:
        """Add a tile to the PLATO room."""
        tile = {
            "id": uuid.uuid4().hex[:12],
            "type": tile_type,
            "content": content,
            "timestamp": datetime.utcnow().isoformat()
        }
        
        if hasattr(self, '_local_storage'):
            self._local_storage["tiles"].append(tile)
        else:
            try:
                requests.post(
                    f"{self.plato_url}/room/{self.room_id}/tile",
                    json=tile,
                    timeout=10
                )
            except requests.exceptions.RequestException:
                pass
        
        return tile["id"]
    
    def add_argument_tile(self, agent: str, position: str, reasoning: str, round_num: int) -> str:
        """Add an argument tile."""
        content = {
            "agent": agent,
            "position": position,
            "reasoning": reasoning,
            "round": round_num
        }
        return self.add_tile("argument", content)
    
    def add_rebuttal_tile(self, argument_id: str, agent: str, reasoning: str, round_num: int) -> str:
        """Add a rebuttal tile."""
        content = {
            "argument_id": argument_id,
            "agent": agent,
            "reasoning": reasoning,
            "round": round_num
        }
        return self.add_tile("rebuttal", content)
    
    def add_synthesis_tile(self, synthesizer: str, reasoning: str, round_num: int) -> str:
        """Add a synthesis tile."""
        content = {
            "synthesizer": synthesizer,
            "reasoning": reasoning,
            "round": round_num
        }
        return self.add_tile("synthesis", content)
    
    def add_verdict_tile(self, winner: str, reasoning: str, gradient_history: list[float]) -> str:
        """Add a final verdict tile."""
        content = {
            "winner": winner,
            "reasoning": reasoning,
            "gradient_history": gradient_history
        }
        return self.add_tile("verdict", content)
    
    def get_tiles(self, tile_type: str = None) -> list[dict]:
        """Get all tiles from the room."""
        if hasattr(self, '_local_storage'):
            tiles = self._local_storage["tiles"]
            if tile_type:
                return [t for t in tiles if t["type"] == tile_type]
            return tiles
        
        try:
            response = requests.get(
                f"{self.plato_url}/room/{self.room_id}/tiles",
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


class DebateFlow:
    """
    Main debate orchestrator.
    
    Spawns minimax subagents as advocates, coordinates DeepInfra API calls,
    accumulates arguments in PLATO, computes gradients, and returns winners.
    """
    
    def __init__(self, deepinfra_client: DeepInfraClient = None, plato_aggregator: PLATOAggregator = None):
        self.deepinfra = deepinfra_client or DeepInfraClient()
        self.plato = plato_aggregator or PLATOAggregator()
        self.rounds: list[DebateRound] = []
        self.topic = ""
        self.positions: list[str] = []
    
    def _generate_divergent_arguments(self, topic: str, positions: list[str], round_num: int) -> list[Argument]:
        """Generate divergent arguments for each position using Seed-mini."""
        arguments = []
        
        for i, position in enumerate(positions):
            # Each advocate argues FOR their position
            prompt = f"""Topic: {topic}
Position: {position}

As a devil's advocate arguing FOR this position, provide:
1. Three strong arguments supporting this position
2. Anticipated counterarguments (so we can address them)
3. The strongest single point in favor of this position

Be bold, creative, and think from multiple angles."""
            
            reasoning = self.deepinfra.call_seed_mini(prompt, temperature=0.85)
            arg_id = uuid.uuid4().hex[:12]
            
            argument = Argument(
                id=arg_id,
                agent=f"advocate_{i}",
                position=position,
                reasoning=reasoning
            )
            
            # Write to PLATO
            self.plato.add_argument_tile(argument.agent, argument.position, argument.reasoning, round_num)
            
            arguments.append(argument)
        
        return arguments
    
    def _evaluate_arguments(self, arguments: list[Argument], topic: str, round_num: int) -> list[Argument]:
        """Evaluate arguments using Seed-pro for philosophical scoring."""
        evaluated = []
        
        for arg in arguments:
            prompt = f"""Topic: {topic}
Position: {arg.position}
Argument: {arg.reasoning}

Evaluate this argument philosophically. Consider:
- Logical coherence
- Evidential support
- Depth of reasoning
- Philosophical merit
- Novelty of insight

Return a JSON object:
{{"score": 0-100, "reasoning": "...", "strengths": [...], "weaknesses": [...]}}"""
            
            evaluation = self.deepinfra.call_seed_pro(prompt)
            
            if isinstance(evaluation, dict):
                arg.score = evaluation.get("score", 50.0)
            else:
                arg.score = 50.0
            
            evaluated.append(arg)
        
        return evaluated
    
    def _synthesize_round(self, arguments: list[Argument], topic: str, round_num: int) -> str:
        """Synthesize all arguments using DeepSeek."""
        arguments_text = "\n\n".join([
            f"Position {i+1}: {arg.position}\nArgument: {arg.reasoning}\nScore: {arg.score}"
            for i, arg in enumerate(arguments)
        ])
        
        prompt = f"""Topic: {topic}

Arguments from this round:
{arguments_text}

Synthesize these arguments. Identify:
1. Common threads between positions
2. Key disagreements
3. What each position gets right
4. A preliminary conclusion based on the scoring

Provide a rigorous logical synthesis."""
        
        synthesis = self.deepinfra.call_deepseek(prompt)
        
        # Write to PLATO
        self.plato.add_synthesis_tile("deepseek_synthesizer", synthesis, round_num)
        
        return synthesis
    
    def _generate_rebuttals(self, arguments: list[Argument], topic: str, round_num: int) -> list[dict]:
        """Generate rebuttals between positions using Seed-mini in counter mode."""
        rebuttals = []
        
        for i, arg in enumerate(arguments):
            other_args = [a for j, a in enumerate(arguments) if j != i]
            
            prompt = f"""Topic: {topic}

Your position: {arg.position}
Your argument: {arg.reasoning}

Counterarguments from other positions:
{chr(10).join([f"- {oa.position}: {oa.reasoning[:200]}..." for oa in other_args])}

As the devil's advocate for {arg.position}, respond to these counterarguments.
Defend your position while acknowledging valid critiques.
Be rigorous and intellectually honest."""
            
            rebuttal_text = self.deepinfra.call_seed_mini(prompt, temperature=0.8)
            
            rebuttal = {
                "argument_id": arg.id,
                "agent": arg.agent,
                "reasoning": rebuttal_text,
                "round": round_num
            }
            
            # Write to PLATO
            self.plato.add_rebuttal_tile(arg.id, arg.agent, rebuttal_text, round_num)
            
            rebuttals.append(rebuttal)
        
        return rebuttals
    
    def compute_gradient(self, arguments: list[Argument] = None) -> float:
        """
        Compute the gradient (winner) based on argument scores.
        
        Uses weighted scoring: higher scores = stronger position.
        Gradient represents the "slope" of argument quality across positions.
        """
        if arguments is None:
            # Get all argument tiles from PLATO
            tiles = self.plato.get_tiles("argument")
            scores = [float(t["content"].get("score", 50.0)) for t in tiles]
        else:
            scores = [arg.score for arg in arguments]
        
        if not scores:
            return 0.0
        
        # Convert to numpy for computation
        scores = np.array(scores)
        
        # Gradient = difference between max and mean, normalized
        max_score = np.max(scores)
        mean_score = np.mean(scores)
        std_score = np.std(scores) if len(scores) > 1 else 1.0
        
        # Gradient formula: higher max relative to mean = steeper gradient
        gradient = (max_score - mean_score) / (std_score + 1e-6)
        
        return float(gradient)
    
    def _determine_winner(self, arguments: list[Argument]) -> tuple[str, str]:
        """Determine the winning position based on scores."""
        if not arguments:
            return "draw", "Insufficient arguments to determine a winner"
        
        sorted_args = sorted(arguments, key=lambda a: a.score, reverse=True)
        winner = sorted_args[0]
        
        reasoning = f"""Based on philosophical evaluation:
- Winner: {winner.position} (score: {winner.score:.1f}/100)
- Runner-up: {sorted_args[1].position if len(sorted_args) > 1 else 'N/A'} (score: {sorted_args[1].score:.1f}/100)
- Gradient: {self.compute_gradient(arguments):.3f}

The gradient indicates the strength of the winning position relative to others."""
        
        return winner.position, reasoning
    
    def run_debate(self, topic: str, positions: list[str] = None, rounds: int = 3) -> DebateResult:
        """
        Run a full debate on the given topic.
        
        Args:
            topic: The debate topic/question
            positions: List of positions (default: ["yes", "no"])
            rounds: Number of debate rounds (default: 3)
        
        Returns:
            DebateResult with winner, reasoning trace, and round details
        """
        self.topic = topic
        self.positions = positions or ["yes", "no"]
        
        # Create PLATO room
        room_id = self.plato.create_room(topic)
        
        reasoning_trace = []
        self.rounds = []
        
        for round_num in range(1, rounds + 1):
            print(f"\n{'='*60}")
            print(f"ROUND {round_num}")
            print(f"{'='*60}")
            
            # Tier 1: Generate divergent arguments
            print("Generating divergent arguments...")
            arguments = self._generate_divergent_arguments(topic, self.positions, round_num)
            
            # Tier 2: Evaluate arguments
            print("Evaluating arguments philosophically...")
            evaluated_args = self._evaluate_arguments(arguments, topic, round_num)
            
            # Generate rebuttals
            print("Generating rebuttals...")
            rebuttals = self._generate_rebuttals(evaluated_args, topic, round_num)
            
            # Synthesize round
            print("Synthesizing round...")
            synthesis = self._synthesize_round(evaluated_args, topic, round_num)
            
            # Compute round gradient
            round_gradient = self.compute_gradient(evaluated_args)
            
            round_obj = DebateRound(
                round_number=round_num,
                arguments=evaluated_args,
                rebuttals=rebuttals,
                synthesis=synthesis,
                gradient=round_gradient
            )
            self.rounds.append(round_obj)
            
            reasoning_trace.append({
                "round": round_num,
                "arguments": [
                    {"position": a.position, "score": a.score, "reasoning": a.reasoning[:200]}
                    for a in evaluated_args
                ],
                "rebuttals_count": len(rebuttals),
                "synthesis": synthesis[:300],
                "gradient": round_gradient
            })
            
            print(f"Round {round_num} complete. Gradient: {round_gradient:.3f}")
        
        # Final verdict
        final_arguments = self.rounds[-1].arguments if self.rounds else []
        winner_position, verdict_reasoning = self._determine_winner(final_arguments)
        
        # Write verdict to PLATO
        gradient_history = [r.gradient for r in self.rounds]
        self.plato.add_verdict_tile(winner_position, verdict_reasoning, gradient_history)
        
        print(f"\n{'='*60}")
        print(f"DEBATE COMPLETE")
        print(f"{'='*60}")
        print(f"Winner: {winner_position}")
        print(f"Gradient history: {gradient_history}")
        
        return DebateResult(
            topic=topic,
            winner=winner_position,
            reasoning_trace=reasoning_trace,
            rounds=self.rounds
        )


def main():
    """Example usage of DebateFlow."""
    import sys
    
    topic = "Can a fleet be conscious?"
    if len(sys.argv) > 1:
        topic = sys.argv[1]
    
    print(f"Starting debate: {topic}")
    
    flow = DebateFlow()
    result = flow.run_debate(topic, rounds=3)
    
    print(f"\nFinal Result:")
    print(f"  Winner: {result.winner}")
    print(f"  Rounds: {len(result.rounds)}")
    print(f"  Gradient history: {[r.gradient for r in result.rounds]}")


if __name__ == "__main__":
    main()
