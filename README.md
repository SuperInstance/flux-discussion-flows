# Flux Discussion Flows

A three-tier adversarial debate system that orchestrates multiple AI models to explore topics from divergent angles, evaluate them philosophically, synthesize positions, and implement conclusions.

## Architecture Overview

### Three-Tier Discussion Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  TIER 1: ADVOCACY          Minimax subagents spawn advocate agents         │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                         │
│  │ Advocate A  │  │ Advocate B  │  │ Advocate N  │  ... per position       │
│  │             │  │             │  │             │                         │
│  │ Seed-mini   │  │ Seed-mini   │  │ Seed-mini   │  divergent arguments    │
│  │ (devils     │  │ (devils     │  │ (devils     │                         │
│  │  advocate)  │  │  advocate)  │  │  advocate)  │                         │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘                         │
│         │                │                │                                │
│         └────────────────┴────────────────┘                                │
│                              │                                              │
│         ┌────────────────────▼────────────────────┐                         │
│         │           PLATO Room Accumulator        │                         │
│         │        (tiles from all advocates)       │                         │
│         └────────────────────┬────────────────────┘                         │
│                              │                                              │
├──────────────────────────────▼──────────────────────────────────────────────┤
│  TIER 2: EVALUATION                                                      │
│  ┌─────────────────────┐  ┌─────────────────────┐                            │
│  │ Judge Agent         │  │ Synthesizer Agent   │                            │
│  │                     │  │                     │                            │
│  │ Seed-pro           │  │ DeepSeek-v4-flash   │                            │
│  │ (philosophical     │  │ (logical counter/   │                            │
│  │  scoring)          │  │  synthesis)         │                            │
│  └─────────┬───────────┘  └─────────┬───────────┘                            │
│            │                       │                                        │
│            └───────────┬───────────┘                                        │
│                        ▼                                                    │
│              ┌─────────────────┐                                            │
│              │  Gradient Compute│ (winner determined by gradient)            │
│              └────────┬────────┘                                            │
│                       │                                                     │
├───────────────────────▼─────────────────────────────────────────────────────┤
│  TIER 3: IMPLEMENTATION                                                 │
│  ┌─────────────────────┐  ┌─────────────────────┐                            │
│  │ kimi-cli            │  │ Claude Code         │                             │
│  │                     │  │ (glm-5.1)           │                             │
│  │ Implementation of   │  │ Deep reasoning on   │                             │
│  │ winning position    │  │ contested points   │                             │
│  └─────────────────────┘  └─────────────────────┘                            │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Model Roles

| Model | Role | Purpose |
|-------|------|---------|
| **Seed-mini** (ByteDance/Seed-2.0-mini) | Devil's Advocate | Divergent thinking, generates multiple angles and counterpositions |
| **Seed-pro** (ByteDance/Seed-2.0-pro) | Philosophical Judge | Evaluates arguments for coherence, depth, and philosophical merit |
| **DeepSeek-v4-flash** | Logical Counter | Identifies logical fallacies, provides counterexamples, synthesizes patterns |
| **GLM** (glm-5.1 via z.ai) | Synthesizer | Integrates all positions into a coherent conclusion |
| **minimax** | Orchestrator | Spawns subagents, coordinates flow, manages rounds |
| **kimi-cli** | Implementer | Executes implementation tasks for winning position |
| **Claude Code** | Deep Reasoner | Handles complex reasoning on contested points |

## How the Flow Works

1. **minimax spawns subagents** as advocates (one per position on the topic)
2. **Each subagent calls DeepInfra API** (Seed-2.0-mini) to generate divergent arguments
3. **PLATO accumulates tiles** — all arguments are written to a PLATO room as tiles
4. **Judge agent calls Seed-2.0-pro** for philosophical scoring of each argument
5. **Synthesizer agent calls DeepSeek-v4-flash** for logical synthesis
6. **Gradient computed** — the `compute_gradient()` function determines the winning position based on scoring
7. **Conclusion written** — the synthesizer writes a final verdict to PLATO
8. **kimi-cli implements** the winning position's recommendations
9. **Claude Code** handles deep reasoning on contested points

## Installation

```bash
# Clone the repository
git clone https://github.com/SuperInstance/flux-discussion-flows.git
cd flux-discussion-flows

# Run install script
chmod +x install.sh
./install.sh

# Or install as package
pip install -e .
```

## Configuration

The install script creates `~/.config/flux-discussion-flow/config.toml`:

```toml
[plato]
url = "http://localhost:8847"
room_prefix = "debate_"

[deepinfra]
api_key = "YOUR_DEEPINFRA_API_KEY"

[models]
seed_mini = "ByteDance/Seed-2.0-mini"
seed_pro = "ByteDance/Seed-2.0-pro"
deepseek = "deepseek-ai/DeepSeek-V3"
glm = "glm-5.1"

[rate_limit]
max_rpm = 60
backoff_base = 2
max_retries = 5
```

## Usage Examples

### Basic Debate

```python
from debate_flow_manager import DebateFlowManager

manager = DebateFlowManager()
debate_id = manager.start_debate("Can a fleet be conscious?")

# Check status
status = manager.get_status(debate_id)
print(f"Round {status['round']}: {status['arguments_count']} arguments")

# Wait for completion and get verdict
verdict = manager.wait_for_verdict(debate_id)
print(verdict)
```

### Ten-Forward Style (3 rounds with minimax orchestrating)

```python
manager = DebateFlowManager()
result = manager.run_ten_forward_style("Is reverse-actualization fundamentally different from backprop?")
print(result['winner'])
print(result['reasoning_trace'])
```

### Custom Participants

```python
manager = DebateFlowManager()
debate_id = manager.start_debate(
    topic="Should PLATO rooms have Φ-gated write access?",
    participants=["seed-mini", "deepseek", "glm"]
)
```

### Example Debates

```bash
python example_debates.py
```

This runs three example debates:
1. **Fleet consciousness** — "Can a fleet be conscious?"
2. **Access control** — "Should PLATO rooms have Φ-gated write access?"
3. **Technical debate** — "Is reverse-actualization fundamentally different from backprop?"

## API Reference

### DebateFlowManager

- `start_debate(topic, participants)` — Start a new debate
- `get_status(debate_id)` — Get current round, arguments count, gradient history
- `wait_for_verdict(debate_id, timeout)` — Block until debate completes
- `run_ten_forward_style(topic)` — Run preset 3-round debate

### DebateRoom

- `add_argument(agent, position, reasoning)` — Add an argument to the room
- `add_rebuttal(argument_id, agent, reasoning)` — Add a rebuttal
- `add_synthesis(synthesizer, reasoning)` — Add synthesis
- `compute_gradient()` — Calculate gradient and determine winner
- `get_verdict()` — Get the final verdict
- `get_floor()` — Get unresolved arguments awaiting judgment

### DebateFlow

- `run_debate(topic, rounds)` — Run a full debate with multiple rounds
- `compute_gradient()` — Determine winning position

### DiscussionImplementer

- `implement_winner(debate_id)` — Spawn kimi-cli for implementation
- `spawn_deep_reasoner(contested_points)` — Spawn Claude Code for deep reasoning

## License

MIT
