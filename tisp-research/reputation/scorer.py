"""
TISP Reputation Scoring Engine
Multi-dimensional scoring with temporal decay, confidence weighting.
"""

from __future__ import annotations
import math
from datetime import datetime
from typing import TYPE_CHECKING, Dict, List, Tuple

import numpy as np

from simulator.models import (
    Agent, DimensionScore, Interaction, ReputationVector,
    DECAY_HALF_LIFE, REPUTATION_DIMENSIONS,
)

if TYPE_CHECKING:
    from simulator.graph import ReputationGraph


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _decay_factor(days_since_activity: int) -> float:
    """Exponential decay: halves every DECAY_HALF_LIFE days."""
    return math.exp(-math.log(2) * days_since_activity / DECAY_HALF_LIFE)


def _confidence(
    interaction_count: int,
    diversity: float,
    recency_days: int,
) -> float:
    """
    Confidence rises with more data and diversity, falls with age.
    Returns [0, 1].
    """
    count_factor     = 1.0 - math.exp(-interaction_count / 20.0)
    recency_factor   = math.exp(-recency_days / 180.0)
    conf = count_factor * 0.5 + diversity * 0.25 + recency_factor * 0.25
    return _clamp(conf)


# ─────────────────────────────────────────────────────
#  Per-dimension scorers
# ─────────────────────────────────────────────────────

def _score_governance(agent: Agent, graph: "ReputationGraph", now: datetime) -> DimensionScore:
    gov_ixs = [i for i in agent.received if i.context == "governance"]
    if not gov_ixs:
        return DimensionScore(0.0, 0.0, [])

    participation_count = len(gov_ixs)
    scores = [i.score for i in gov_ixs]
    voting_consistency = 1.0 - float(np.std(scores)) if len(scores) > 1 else 0.5

    # Simple proposal quality proxy: how many unique senders praised governance
    unique_senders = len({i.from_agent for i in gov_ixs})
    proposal_quality = _clamp(unique_senders / 10.0)

    weighted = (
        np.mean(scores) * 0.5
        + voting_consistency * 0.3
        + proposal_quality * 0.2
    )
    days_since = (now - agent.creation_time).days
    conf = _confidence(participation_count, agent.behavioral.partner_diversity, days_since)
    adj = _clamp(float(weighted) * conf * _decay_factor(days_since))

    return DimensionScore(
        score=adj, confidence=conf,
        source_signals=["governance_participation_count", "voting_consistency", "proposal_quality"],
    )


def _score_market(agent: Agent, graph: "ReputationGraph", now: datetime) -> DimensionScore:
    mkt_ixs = [i for i in agent.received if i.context == "market"]
    if not mkt_ixs:
        return DimensionScore(0.0, 0.0, [])

    scores = [i.score for i in mkt_ixs]
    success_rate = float(np.mean([s for s in scores if s >= 0.5])) if scores else 0.0
    dispute_ratio = len([s for s in scores if s < 0.3]) / max(len(scores), 1)
    volume_proxy = _clamp(len(scores) / 50.0)

    weighted = success_rate * 0.5 + (1 - dispute_ratio) * 0.3 + volume_proxy * 0.2
    days_since = (now - agent.creation_time).days
    conf = _confidence(len(mkt_ixs), agent.behavioral.context_diversity, days_since)
    adj = _clamp(float(weighted) * conf)

    return DimensionScore(
        score=adj, confidence=conf,
        source_signals=["transaction_success_rate", "dispute_ratio", "volume"],
    )


def _score_developer(agent: Agent, graph: "ReputationGraph", now: datetime) -> DimensionScore:
    dev_ixs = [i for i in agent.received if i.context == "developer"]
    # Attestations boost developer score
    dev_atts = [a for a in agent.attestations if "developer" in a.claim.lower()]

    if not dev_ixs and not dev_atts:
        return DimensionScore(0.0, 0.0, [])

    base = float(np.mean([i.score for i in dev_ixs])) if dev_ixs else 0.3
    att_boost = _clamp(len(dev_atts) * 0.05)   # each attestation adds 5%
    weighted = _clamp(base * 0.7 + att_boost * 0.3)

    days_since = (now - agent.creation_time).days
    conf = _confidence(len(dev_ixs) + len(dev_atts) * 3,
                        agent.behavioral.context_diversity, days_since)
    adj = _clamp(weighted * conf)

    return DimensionScore(
        score=adj, confidence=conf,
        source_signals=["code_contributions", "documentation", "community_support"],
    )


def _score_social(agent: Agent, graph: "ReputationGraph", now: datetime) -> DimensionScore:
    soc_ixs = [i for i in agent.received if i.context == "social"]
    all_recv = agent.received

    if not all_recv:
        return DimensionScore(0.0, 0.0, [])

    interaction_diversity = agent.behavioral.partner_diversity
    temporal_score = agent.behavioral.temporal_entropy
    # Network position proxy
    degree = len(set(i.from_agent for i in all_recv))
    network_position = _clamp(degree / 20.0)

    weighted = (
        interaction_diversity * 0.40
        + temporal_score * 0.35
        + network_position * 0.25
    )
    days_since = (now - agent.creation_time).days
    conf = _confidence(len(all_recv), interaction_diversity, days_since)
    adj = _clamp(float(weighted) * conf)

    return DimensionScore(
        score=adj, confidence=conf,
        source_signals=["interaction_diversity", "temporal_patterns", "network_position"],
    )


# ─────────────────────────────────────────────────────
#  Public API
# ─────────────────────────────────────────────────────

def compute_reputation(agent: Agent, graph: "ReputationGraph", now: datetime) -> ReputationVector:
    """
    Full multi-dimensional reputation computation.
    Updates agent.reputation in-place and returns it.
    """
    agent.refresh_behavioral(now)

    vec = ReputationVector(
        governanceTrust    = _score_governance(agent, graph, now),
        marketTrust        = _score_market(agent, graph, now),
        developerTrust     = _score_developer(agent, graph, now),
        socialAuthenticity = _score_social(agent, graph, now),
    )
    agent.reputation = vec
    return vec


def compute_single_score(agent: Agent, graph: "ReputationGraph", now: datetime) -> float:
    """Single-dimensional legacy score (used for comparison experiments)."""
    all_recv = agent.received
    if not all_recv:
        return 0.0
    base = float(np.mean([i.score for i in all_recv]))
    days_since = (now - agent.creation_time).days
    conf = _confidence(len(all_recv), agent.behavioral.partner_diversity, days_since)
    return _clamp(base * conf * _decay_factor(days_since))
