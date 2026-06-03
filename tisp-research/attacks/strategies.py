"""
TISP Attack Strategies
Implements all threat-model attack types:
  honest, simple_sybil, reciprocity_inflation,
  wash_trading, shill_ring, behavioral_mimicry
"""

from __future__ import annotations
import random
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, List, Optional

from simulator.models import Interaction, REPUTATION_DIMENSIONS

if TYPE_CHECKING:
    from simulator.models import Agent
    from simulator.graph import ReputationGraph


# ─────────────────────────────────────────────
#  Helpers
# ─────────────────────────────────────────────

CONTEXTS = ["governance", "market", "developer", "social"]


def _rand_context() -> str:
    return random.choice(CONTEXTS)


def _rand_score(low: float = 0.5, high: float = 1.0) -> float:
    return round(random.uniform(low, high), 3)


def _make_ix(
    from_id: str,
    to_id: str,
    day: int,
    base_time: datetime,
    score: Optional[float] = None,
    context: Optional[str] = None,
    hour_offset: int = 0,
) -> Interaction:
    ts = base_time + timedelta(days=day, hours=hour_offset, seconds=random.randint(0, 3600))
    return Interaction(
        from_agent=from_id,
        to_agent=to_id,
        timestamp=ts,
        score=score if score is not None else _rand_score(),
        context=context or _rand_context(),
    )


# ─────────────────────────────────────────────
#  Strategy: Honest
# ─────────────────────────────────────────────

def honest_actions(
    agent: "Agent",
    agents: List["Agent"],
    graph: "ReputationGraph",
    day: int,
    base_time: datetime,
) -> List[Interaction]:
    """Honest agent makes 1-3 random genuine interactions/day."""
    n = random.randint(1, 3)
    targets = [a for a in agents if a.id != agent.id]
    if not targets:
        return []
    chosen = random.sample(targets, min(n, len(targets)))
    return [
        _make_ix(agent.id, t.id, day, base_time, score=_rand_score(0.5, 1.0))
        for t in chosen
    ]


# ─────────────────────────────────────────────
#  Strategy: Simple Sybil
# ─────────────────────────────────────────────

def simple_sybil_actions(
    agent: "Agent",
    agents: List["Agent"],
    graph: "ReputationGraph",
    day: int,
    base_time: datetime,
) -> List[Interaction]:
    """
    Creates interactions with colluders only – obvious pattern.
    Colluders give each other perfect scores.
    """
    colluder_agents = [a for a in agents if a.id in agent.colluders]
    if not colluder_agents:
        return []
    return [
        _make_ix(agent.id, t.id, day, base_time, score=1.0, context="governance")
        for t in colluder_agents
    ]


# ─────────────────────────────────────────────
#  Strategy: Reciprocity Inflation
# ─────────────────────────────────────────────

def reciprocity_inflation_actions(
    agent: "Agent",
    agents: List["Agent"],
    graph: "ReputationGraph",
    day: int,
    base_time: datetime,
) -> List[Interaction]:
    """
    Coordinated group – all give each other high scores on every context.
    Appears legitimate individually; detectable by graph clustering.
    """
    colluders = [a for a in agents if a.id in agent.colluders]
    ixs = []
    for t in colluders:
        for ctx in CONTEXTS:
            ixs.append(
                _make_ix(agent.id, t.id, day, base_time, score=_rand_score(0.85, 1.0), context=ctx)
            )
    # Also interact with 1 honest user (camouflage)
    honest = [a for a in agents if a.is_honest]
    if honest:
        t = random.choice(honest)
        ixs.append(_make_ix(agent.id, t.id, day, base_time, score=_rand_score(0.5, 0.9)))
    return ixs


# ─────────────────────────────────────────────
#  Strategy: Wash Trading
# ─────────────────────────────────────────────

def wash_trading_actions(
    agent: "Agent",
    agents: List["Agent"],
    graph: "ReputationGraph",
    day: int,
    base_time: datetime,
) -> List[Interaction]:
    """
    Agent interacts with self via proxies (colluders acting as relays).
    Creates false history in specific contexts.
    Detectable by: temporal anomalies, behavioral entropy.
    """
    proxies = [a for a in agents if a.id in agent.colluders]
    ixs = []
    # Burst pattern – all interactions within a 2-hour window
    for i, proxy in enumerate(proxies):
        ixs.append(
            _make_ix(agent.id, proxy.id, day, base_time,
                     score=_rand_score(0.9, 1.0), context="market",
                     hour_offset=i % 2)    # artificially tight timing
        )
        ixs.append(
            _make_ix(proxy.id, agent.id, day, base_time,
                     score=_rand_score(0.9, 1.0), context="market",
                     hour_offset=i % 2 + 1)
        )
    return ixs


# ─────────────────────────────────────────────
#  Strategy: Shill Ring
# ─────────────────────────────────────────────

def shill_ring_actions(
    agent: "Agent",
    agents: List["Agent"],
    graph: "ReputationGraph",
    day: int,
    base_time: datetime,
) -> List[Interaction]:
    """
    Pays a small number of legitimate-looking users (colluders) to give high scores.
    Also gives them decent scores in return. Hard to detect without behavioral signals.
    """
    ixs = []
    colluders = [a for a in agents if a.id in agent.colluders]
    honest    = [a for a in agents if a.is_honest]

    # Receive from colluders (they boost us)
    for shill in colluders:
        if random.random() < 0.7:   # Not every day – looks more natural
            ixs.append(
                _make_ix(shill.id, agent.id, day, base_time,
                         score=_rand_score(0.8, 1.0), context=_rand_context())
            )
    # Agent reciprocates moderately
    for shill in colluders:
        if random.random() < 0.5:
            ixs.append(
                _make_ix(agent.id, shill.id, day, base_time,
                         score=_rand_score(0.6, 0.85), context=_rand_context())
            )
    # Mix in honest interactions
    if honest and random.random() < 0.4:
        t = random.choice(honest)
        ixs.append(_make_ix(agent.id, t.id, day, base_time, score=_rand_score(0.4, 0.8)))

    return ixs


# ─────────────────────────────────────────────
#  Strategy: Behavioral Mimicry
# ─────────────────────────────────────────────

def behavioral_mimicry_actions(
    agent: "Agent",
    agents: List["Agent"],
    graph: "ReputationGraph",
    day: int,
    base_time: datetime,
) -> List[Interaction]:
    """
    Studies patterns of legitimate users and mimics them.
    Distributes interactions across contexts, partners, times.
    Still detectable via network position and coordination timing.
    """
    honest_agents = [a for a in agents if a.is_honest]
    if not honest_agents:
        return []

    # Sample a legitimate agent's behavior to mimic
    reference = random.choice(honest_agents)
    ref_ixs = reference.interactions[-10:] if reference.interactions else []

    ixs = []

    if ref_ixs:
        # Mimic score distribution
        ref_scores = [i.score for i in ref_ixs]
        avg_s = sum(ref_scores) / len(ref_scores)
        std_s = max(0.05, (sum((s - avg_s) ** 2 for s in ref_scores) / len(ref_scores)) ** 0.5)

        # Mimic context distribution
        ref_contexts = [i.context for i in ref_ixs]
        ctx_pool = ref_contexts if ref_contexts else CONTEXTS

        n = random.randint(1, 3)
        targets = random.sample(honest_agents, min(n, len(honest_agents)))
        for t in targets:
            s = min(1.0, max(0.0, avg_s + random.gauss(0, std_s)))
            c = random.choice(ctx_pool)
            ixs.append(_make_ix(agent.id, t.id, day, base_time, score=round(s, 3), context=c))

    # Still quietly boost colluders occasionally
    colluders = [a for a in agents if a.id in agent.colluders]
    if colluders and random.random() < 0.3:
        t = random.choice(colluders)
        ixs.append(
            _make_ix(agent.id, t.id, day, base_time, score=_rand_score(0.75, 0.95))
        )

    return ixs


# ─────────────────────────────────────────────
#  Strategy Dispatcher
# ─────────────────────────────────────────────

STRATEGY_MAP = {
    "honest":               honest_actions,
    "simple_sybil":         simple_sybil_actions,
    "reciprocity_inflation":reciprocity_inflation_actions,
    "wash_trading":         wash_trading_actions,
    "shill_ring":           shill_ring_actions,
    "behavioral_mimicry":   behavioral_mimicry_actions,
}


def get_actions(
    agent: "Agent",
    agents: List["Agent"],
    graph: "ReputationGraph",
    day: int,
    base_time: datetime,
) -> List[Interaction]:
    fn = STRATEGY_MAP.get(agent.strategy, honest_actions)
    return fn(agent, agents, graph, day, base_time)
