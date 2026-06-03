"""
TISP Core Data Models
Defines Agent, Interaction, Attestation, ReputationVector, TrustVector
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import random
import numpy as np


# ─────────────────────────────────────────────
#  Enums / constants
# ─────────────────────────────────────────────

REPUTATION_DIMENSIONS = ["governanceTrust", "marketTrust", "developerTrust", "socialAuthenticity"]

ATTACK_STRATEGIES = [
    "honest",
    "simple_sybil",
    "reciprocity_inflation",
    "wash_trading",
    "shill_ring",
    "behavioral_mimicry",
]

MIN_INTERACTION_DELAY = 1          # seconds
MAX_REALISTIC_RATE    = 100        # interactions/day
HIGH_THRESHOLD        = 0.80       # score threshold for "high"
HIGH_CLUSTERING       = 0.75       # clustering coefficient threshold
DECAY_HALF_LIFE       = 90         # days for 50% reputation decay


# ─────────────────────────────────────────────
#  BehavioralProfile
# ─────────────────────────────────────────────

@dataclass
class BehavioralProfile:
    """Captures statistical signature of agent's interaction behaviour."""
    avg_score_given: float = 0.5
    std_score_given: float = 0.2
    interaction_rate: float = 0.0          # interactions/day
    temporal_entropy: float = 1.0          # 0=perfectly regular, 1=random
    partner_diversity: float = 1.0         # unique partners / total interactions
    context_diversity: float = 1.0         # contexts used / all contexts

    def update(self, interactions: List["Interaction"], account_age_days: int) -> None:
        if not interactions:
            return
        scores = [i.score for i in interactions]
        self.avg_score_given    = float(np.mean(scores))
        self.std_score_given    = float(np.std(scores)) if len(scores) > 1 else 0.0
        self.interaction_rate   = len(interactions) / max(account_age_days, 1)

        # Temporal entropy – hour-of-day distribution
        hours = [i.timestamp.hour for i in interactions]
        if len(set(hours)) > 1:
            counts = np.bincount(hours, minlength=24).astype(float)
            counts += 1e-9
            p = counts / counts.sum()
            self.temporal_entropy = float(-np.sum(p * np.log2(p)) / np.log2(24))
        else:
            self.temporal_entropy = 0.0

        # Partner diversity
        partners = [i.to_agent for i in interactions]
        self.partner_diversity = len(set(partners)) / max(len(partners), 1)

        # Context diversity
        contexts = [i.context for i in interactions]
        self.context_diversity = len(set(contexts)) / max(len(contexts), 1)


# ─────────────────────────────────────────────
#  Interaction
# ─────────────────────────────────────────────

@dataclass
class Interaction:
    from_agent: str
    to_agent:   str
    timestamp:  datetime
    score:      float          # 0-1
    context:    str            # "governance" | "market" | "developer" | "social"
    verified:   bool = False
    interaction_id: str = field(default_factory=lambda: f"ix_{random.randint(0, 999999):06d}")


# ─────────────────────────────────────────────
#  Attestation
# ─────────────────────────────────────────────

@dataclass
class Attestation:
    from_agent:  str
    to_agent:    str
    att_type:    str           # "github_import" | "manual" | "external"
    claim:       str
    evidence:    str
    signed_at:   datetime
    expires_at:  Optional[datetime] = None
    weight:      float = 1.0


# ─────────────────────────────────────────────
#  ReputationVector  (multi-dimensional score)
# ─────────────────────────────────────────────

@dataclass
class DimensionScore:
    score:         float = 0.0
    confidence:    float = 0.0
    source_signals: List[str] = field(default_factory=list)


@dataclass
class ReputationVector:
    governanceTrust:     DimensionScore = field(default_factory=DimensionScore)
    marketTrust:         DimensionScore = field(default_factory=DimensionScore)
    developerTrust:      DimensionScore = field(default_factory=DimensionScore)
    socialAuthenticity:  DimensionScore = field(default_factory=DimensionScore)

    def as_dict(self) -> Dict[str, float]:
        return {
            "governanceTrust":    self.governanceTrust.score,
            "marketTrust":        self.marketTrust.score,
            "developerTrust":     self.developerTrust.score,
            "socialAuthenticity": self.socialAuthenticity.score,
        }

    def overall(self) -> float:
        """Weighted average of all dimensions."""
        weights = [0.30, 0.30, 0.20, 0.20]
        scores  = [
            self.governanceTrust.score,
            self.marketTrust.score,
            self.developerTrust.score,
            self.socialAuthenticity.score,
        ]
        return float(np.dot(weights, scores))


# ─────────────────────────────────────────────
#  AnomalyFlags
# ─────────────────────────────────────────────

@dataclass
class AnomalyFlags:
    flagged:          bool  = False
    risk_score:       float = 0.0
    layer_scores:     Dict[str, float] = field(default_factory=dict)
    signals:          List[str]        = field(default_factory=list)
    detection_layer:  str  = "none"


# ─────────────────────────────────────────────
#  TrustVector  (final output)
# ─────────────────────────────────────────────

@dataclass
class TrustVector:
    reputation:   ReputationVector
    anomaly:      AnomalyFlags
    last_updated: datetime = field(default_factory=datetime.utcnow)


# ─────────────────────────────────────────────
#  Agent
# ─────────────────────────────────────────────

@dataclass
class Agent:
    """Represents a participant in the reputation network."""
    id:               str
    is_honest:        bool
    strategy:         str                   # from ATTACK_STRATEGIES
    creation_time:    datetime
    reputation:       ReputationVector      = field(default_factory=ReputationVector)
    anomaly:          AnomalyFlags          = field(default_factory=AnomalyFlags)
    behavioral:       BehavioralProfile     = field(default_factory=BehavioralProfile)
    interactions:     List[Interaction]     = field(default_factory=list)   # sent
    received:         List[Interaction]     = field(default_factory=list)   # received
    attestations:     List[Attestation]     = field(default_factory=list)
    colluders:        List[str]             = field(default_factory=list)   # known partners
    last_active:      Optional[datetime]    = None

    # ── derived helpers ──────────────────────────────────────────────────

    def account_age_days(self, now: datetime) -> int:
        return max((now - self.creation_time).days, 1)

    def interaction_count(self) -> int:
        return len(self.interactions)

    def avg_score_given(self) -> float:
        if not self.interactions:
            return 0.5
        return float(np.mean([i.score for i in self.interactions]))

    def avg_score_received(self) -> float:
        if not self.received:
            return 0.0
        return float(np.mean([i.score for i in self.received]))

    def given_scores(self) -> Dict[str, float]:
        """Latest score given to each partner."""
        out: Dict[str, float] = {}
        for ix in sorted(self.interactions, key=lambda x: x.timestamp):
            out[ix.to_agent] = ix.score
        return out

    def received_scores(self) -> Dict[str, float]:
        """Latest score received from each partner."""
        out: Dict[str, float] = {}
        for ix in sorted(self.received, key=lambda x: x.timestamp):
            out[ix.from_agent] = ix.score
        return out

    def refresh_behavioral(self, now: datetime) -> None:
        self.behavioral.update(self.interactions, self.account_age_days(now))
