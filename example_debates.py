"""
Example Debates - Demonstrates the full discussion flow system.

Runs three example debates:
1. Fleet consciousness — "Can a fleet be conscious?"
2. Access control — "Should PLATO rooms have Φ-gated write access?"
3. Technical debate — "Is reverse-actualization fundamentally different from backprop?"

Each shows: start_debate() → minimax subagents → DeepInfra calls → PLATO tiles → gradient → verdict → kimi-cli implementation.
"""

import sys
import time
from debate_flow_manager import DebateFlowManager


def run_fleet_consciousness_debate(manager: DebateFlowManager) -> dict:
    """
    Debate 1: Fleet Identity — "Can a fleet be conscious?"
    
    This debate explores whether distributed multi-agent systems
    can possess genuine consciousness, or merely simulate conscious behavior.
    """
    print("\n" + "="*70)
    print("DEBATE 1: FLEET CONSCIOUSNESS")
    print("="*70)
    print("Topic: Can a fleet be conscious?")
    print("Participants: seed-mini (advocates), seed-pro (judge), deepseek (synthesizer)")
    print()
    
    topic = "Can a fleet be conscious?"
    result = manager.run_ten_forward_style(topic)
    
    print(f"\nWinner: {result.winner}")
    print(f"Gradient history: {[f'{g:.3f}' for g in result.gradient_history]}")
    
    print("\nReasoning Trace:")
    for trace in result.reasoning_trace:
        print(f"\n  Round {trace['round']}:")
        for arg in trace['arguments']:
            print(f"    - {arg['position']}: score {arg['score']:.1f}")
        print(f"    Synthesis: {trace['synthesis'][:150]}...")
    
    print(f"\nImplementation Tasks: {len(result.implementation_tasks)}")
    for task in result.implementation_tasks:
        print(f"  - [{task['status']}] {task['description'][:60]}...")
    
    print(f"\nDeep Reasoning: {len(result.deep_reasoning_results)} contested points analyzed")
    for dr in result.deep_reasoning_results:
        print(f"  - {dr['point'][:50]}...")
    
    return result


def run_access_control_debate(manager: DebateFlowManager) -> dict:
    """
    Debate 2: Architecture Decision — "Should PLATO rooms have Φ-gated write access?"
    
    This debate examines whether PLATO rooms should enforce φ (phi) threshold
    gates for write access, ensuring only sufficiently aligned agents can
    contribute tiles.
    """
    print("\n" + "="*70)
    print("DEBATE 2: ACCESS CONTROL")
    print("="*70)
    print("Topic: Should PLATO rooms have Φ-gated write access?")
    print("Positions: yes (phi-gated), no (open access)")
    print()
    
    topic = "Should PLATO rooms have Φ-gated write access?"
    result = manager.run_ten_forward_style(topic)
    
    print(f"\nWinner: {result.winner}")
    print(f"Gradient history: {[f'{g:.3f}' for g in result.gradient_history]}")
    
    print("\nReasoning Trace:")
    for trace in result.reasoning_trace:
        print(f"\n  Round {trace['round']}:")
        for arg in trace['arguments']:
            print(f"    - {arg['position']}: score {arg['score']:.1f}")
        print(f"    Gradient: {trace['gradient']:.3f}")
    
    print(f"\nImplementation Tasks: {len(result.implementation_tasks)}")
    for task in result.implementation_tasks:
        print(f"  - [{task['status']}] {task['description'][:60]}...")
    
    return result


def run_technical_debate(manager: DebateFlowManager) -> dict:
    """
    Debate 3: Technical Debate — "Is reverse-actualization fundamentally different from backprop?"
    
    This debate addresses a deep technical question about the relationship
    between reverse-actualization (an proposed AI mechanism) and backpropagation
    (the standard neural network training algorithm).
    """
    print("\n" + "="*70)
    print("DEBATE 3: TECHNICAL DEBATE")
    print("="*70)
    print("Topic: Is reverse-actualization fundamentally different from backprop?")
    print("This is a deep technical debate about AI training mechanisms.")
    print()
    
    topic = "Is reverse-actualization fundamentally different from backprop?"
    result = manager.run_ten_forward_style(topic)
    
    print(f"\nWinner: {result.winner}")
    print(f"Gradient history: {[f'{g:.3f}' for g in result.gradient_history]}")
    
    print("\nReasoning Trace:")
    for trace in result.reasoning_trace:
        print(f"\n  Round {trace['round']}:")
        for arg in trace['arguments']:
            print(f"    - {arg['position']}: score {arg['score']:.1f}")
            print(f"      {arg['reasoning'][:100]}...")
    
    print(f"\nDeep Reasoning: {len(result.deep_reasoning_results)} contested technical points")
    for dr in result.deep_reasoning_results:
        print(f"  Point: {dr['point']}")
        print(f"  Analysis: {dr['reasoning'][:200]}...")
        print()
    
    return result


def main():
    """Run all three example debates."""
    print("="*70)
    print("FLUX DISCUSSION FLOWS - EXAMPLE DEBATES")
    print("="*70)
    print("This script demonstrates the three-tier discussion architecture:")
    print("1. Advocacy: minimax subagents + DeepInfra Seed-mini for divergent arguments")
    print("2. Evaluation: Seed-pro for philosophical scoring + DeepSeek for synthesis")
    print("3. Implementation: kimi-cli for action + Claude Code for deep reasoning")
    print()
    
    manager = DebateFlowManager()
    
    # Track all results
    all_results = {}
    
    # Debate 1: Fleet consciousness
    try:
        result1 = run_fleet_consciousness_debate(manager)
        all_results["fleet_consciousness"] = result1
    except Exception as e:
        print(f"Debate 1 failed: {e}")
    
    # Debate 2: Access control
    try:
        result2 = run_access_control_debate(manager)
        all_results["access_control"] = result2
    except Exception as e:
        print(f"Debate 2 failed: {e}")
    
    # Debate 3: Technical debate
    try:
        result3 = run_technical_debate(manager)
        all_results["technical"] = result3
    except Exception as e:
        print(f"Debate 3 failed: {e}")
    
    # Summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    
    for name, result in all_results.items():
        print(f"\n{name.replace('_', ' ').title()}:")
        print(f"  Winner: {result.winner}")
        print(f"  Gradient: {result.gradient_history}")
        print(f"  Implementation tasks: {len(result.implementation_tasks)}")
    
    print("\n" + "="*70)
    print("Example debates complete.")
    print("="*70)


if __name__ == "__main__":
    main()
