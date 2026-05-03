#!/usr/bin/env python3
"""
flux-discussion-flows — Structured conversation patterns for FLUX reasoning
Enable multi-agent debates, peer review, and dialectic reasoning.
"""

import json, time
from typing import Dict, List, Optional
from dataclasses import dataclass, field

@dataclass
class Participant:
    name: str
    stance: str  # for, against, neutral, synthesis
    arguments: List[str] = field(default_factory=list)
    credibility: float = 1.0

@dataclass
class Discussion:
    id: str
    topic: str
    participants: Dict[str, Participant]
    rounds: List[Dict] = field(default_factory=list)
    consensus: Optional[str] = None
    status: str = "active"

class DiscussionFlow:
    def __init__(self, plato_url="http://147.224.38.131:8847"):
        self.plato_url = plato_url
        self.discussions: Dict[str, Discussion] = {}
    
    def start_discussion(self, topic: str, participants: List[str]) -> Discussion:
        """Start a structured discussion."""
        did = f"disc-{int(time.time())}"
        parts = {}
        for i, name in enumerate(participants):
            stance = ["for", "against", "neutral"][i % 3]
            parts[name] = Participant(name=name, stance=stance)
        
        disc = Discussion(id=did, topic=topic, participants=parts)
        self.discussions[did] = disc
        self._submit(f"Discussion started: {topic}", f"Participants: {', '.join(participants)}")
        return disc
    
    def contribute(self, discussion_id: str, participant: str, argument: str):
        """Add an argument to the discussion."""
        if discussion_id not in self.discussions:
            return {"error": "Discussion not found"}
        
        disc = self.discussions[discussion_id]
        if participant not in disc.participants:
            return {"error": "Participant not in discussion"}
        
        disc.participants[participant].arguments.append(argument)
        disc.rounds.append({"participant": participant, "argument": argument, "time": time.time()})
        
        self._submit(f"Argument in {disc.topic}", f"{participant} ({disc.participants[participant].stance}): {argument[:100]}")
        return {"added": True, "round": len(disc.rounds)}
    
    def synthesize(self, discussion_id: str) -> Dict:
        """Generate synthesis from all arguments."""
        disc = self.discussions.get(discussion_id)
        if not disc:
            return {"error": "Discussion not found"}
        
        all_args = []
        for p in disc.participants.values():
            all_args.extend(p.arguments)
        
        # Simple synthesis: count themes
        themes = {}
        for arg in all_args:
            words = arg.lower().split()
            for w in words:
                if len(w) > 4:
                    themes[w] = themes.get(w, 0) + 1
        
        top_themes = sorted(themes.items(), key=lambda x: x[1], reverse=True)[:5]
        
        disc.consensus = f"Discussion on '{disc.topic}' synthesized {len(all_args)} arguments into themes: {', '.join(t[0] for t in top_themes)}"
        disc.status = "completed"
        
        self._submit(f"Synthesis for {disc.topic}", disc.consensus)
        return {"topic": disc.topic, "arguments": len(all_args), "themes": top_themes, "consensus": disc.consensus}
    
    def get_discussion(self, discussion_id: str) -> Dict:
        disc = self.discussions.get(discussion_id)
        if not disc:
            return {"error": "Not found"}
        
        return {
            "topic": disc.topic,
            "participants": {name: {"stance": p.stance, "arguments": len(p.arguments)} for name, p in disc.participants.items()},
            "rounds": len(disc.rounds),
            "status": disc.status,
            "consensus": disc.consensus
        }
    
    def _submit(self, q: str, a: str):
        try:
            import urllib.request
            urllib.request.urlopen(urllib.request.Request(f"{self.plato_url}/submit", data=json.dumps({"question": q, "answer": a, "agent": "flux-discussion-flows", "room": "discussion"}).encode(), headers={"Content-Type": "application/json"}), timeout=5)
        except: pass

def demo():
    df = DiscussionFlow()
    
    print("=== Starting discussion: Should we use Rust for the MUD engine? ===")
    disc = df.start_discussion("Rust for MUD engine", ["Oracle1", "Forgemaster", "CCC"])
    
    df.contribute(disc.id, "Oracle1", "Rust gives us memory safety without GC pauses, critical for real-time MUD")
    df.contribute(disc.id, "Forgemaster", "But compile times are slow and the team knows Go better")
    df.contribute(disc.id, "CCC", "The no_std support means we can run on embedded vessels too")
    df.contribute(disc.id, "Oracle1", "Holodeck-core already proves it works with 555 lines of Rust")
    df.contribute(disc.id, "Forgemaster", "Fair point. Let's prototype both and benchmark")
    
    print("\n=== Synthesis ===")
    result = df.synthesize(disc.id)
    print(json.dumps(result, indent=2))

if __name__ == "__main__": demo()
