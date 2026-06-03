"""
TISP Anomaly Detection Stack
Layer 1: Deterministic Rules
Layer 2: Graph Heuristics
Layer 3: ML Anomaly (Isolation Forest)
Layer 4: Human Governance interface (simulated)
"""

from __future__ import annotations
import math
from datetime import datetime
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

import numpy as np

from simulator.models import (
    Agent, AnomalyFlags,
    MIN_INTERACTION_DELAY, MAX_REALISTIC_RATE, HIGH_THRESHOLD, HIGH_CLUSTERING,
)

if TYPE_CHECKING:
    from simulator.graph import ReputationGraph

# Optional sklearn import
try:
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler
    _SKLEARN = True
except ImportError:
    _SKLEARN = False


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


# ══════════════════════════════════════════════════════════════
#  LAYER 1 – Deterministic Rules
# ══════════════════════════════════════════════════════════════

def detect_layer1_deterministic(
    agent: Agent,
    now: datetime,
) -> Tuple[bool, List[str]]:
    """
    Returns (flagged, signals).
    Catches *impossible* patterns – 0 false positives.
    """
    signals: List[str] = []
    flagged = False

    # Check 1: Self-interaction
    self_ixs = [i for i in agent.interactions if i.to_agent == agent.id]
    if self_ixs:
        signals.append("self_interaction_detected")
        flagged = True

    # Check 2: Impossible timing (< MIN_INTERACTION_DELAY seconds between ixs)
    ixs_sorted = sorted(agent.interactions, key=lambda x: x.timestamp)
    for i in range(len(ixs_sorted) - 1):
        delta = (ixs_sorted[i + 1].timestamp - ixs_sorted[i].timestamp).total_seconds()
        if 0 < delta < MIN_INTERACTION_DELAY:
            signals.append("impossible_timing_detected")
            flagged = True
            break

    # Check 3: Unrealistic interaction rate
    age_days = agent.account_age_days(now)
    rate = len(agent.interactions) / max(age_days, 1)
    if rate > MAX_REALISTIC_RATE:
        signals.append(f"interaction_rate_exceeded_{rate:.1f}/day")
        flagged = True

    if not flagged:
        signals.append("layer1_clear")

    return flagged, signals


# ══════════════════════════════════════════════════════════════
#  LAYER 2 – Graph Heuristics
# ══════════════════════════════════════════════════════════════

def detect_reciprocity_inflation(
    agent: Agent,
    graph: "ReputationGraph",
) -> float:
    """
    High score: many mutual high-score relationships → suspicious.
    Returns suspicion ∈ [0, 1].
    """
    given    = {k: v for k, v in agent.given_scores().items()    if v >= HIGH_THRESHOLD}
    received = {k: v for k, v in agent.received_scores().items() if v >= HIGH_THRESHOLD}
    mutual   = set(given.keys()) & set(received.keys())

    if not agent.interactions:
        return 0.0

    ratio = len(mutual) / (1 + len(set(i.to_agent for i in agent.interactions)))
    return _clamp(ratio * 2.0)  # amplify


def detect_cluster_anomaly(
    agent: Agent,
    graph: "ReputationGraph",
) -> float:
    """
    Highly-clustered agents are suspicious (tight sybil ring).
    Returns suspicion ∈ [0, 1].
    """
    cc = graph.clustering_coefficient(agent.id)
    if cc > HIGH_CLUSTERING:
        return 0.75
    return _clamp(cc * 0.5)


def detect_score_variance(agent: Agent) -> float:
    """
    Agent always gives perfect scores = suspicious.
    Returns suspicion ∈ [0, 1].
    """
    if len(agent.interactions) < 3:
        return 0.0
    scores = [i.score for i in agent.interactions]
    mean_s = float(np.mean(scores))
    std_s  = float(np.std(scores))

    # Suspicious: very high mean + very low variance
    if mean_s > 0.90 and std_s < 0.05:
        return 0.80
    if mean_s > 0.85 and std_s < 0.10:
        return 0.50
    return 0.0


def detect_layer2_heuristics(
    agent: Agent,
    graph: "ReputationGraph",
) -> Tuple[float, List[str]]:
    """
    Returns (suspicion_score ∈ [0,1], signals).
    ~85% precision per the research design.
    """
    signals: List[str] = []

    rec = detect_reciprocity_inflation(agent, graph)
    clu = detect_cluster_anomaly(agent, graph)
    var = detect_score_variance(agent)

    if rec > 0.5:
        signals.append(f"reciprocity_inflation:{rec:.2f}")
    if clu > 0.5:
        signals.append(f"cluster_anomaly:{clu:.2f}")
    if var > 0.5:
        signals.append(f"score_variance_anomaly:{var:.2f}")

    combined = _clamp(rec * 0.40 + clu * 0.35 + var * 0.25)

    if not signals:
        signals.append("layer2_clear")

    return combined, signals


# ══════════════════════════════════════════════════════════════
#  LAYER 3 – ML Anomaly Detection (Isolation Forest)
# ══════════════════════════════════════════════════════════════

class MLAnomalyDetector:
    """
    Isolation Forest trained on network-wide agent features.
    Must call fit() before score().
    """

    def __init__(self, contamination: float = 0.10) -> None:
        self.contamination = contamination
        self._trained = False
        if _SKLEARN:
            self._model  = IsolationForest(contamination=contamination, random_state=42)
            self._scaler = StandardScaler()

    def _extract_features(
        self,
        agent: Agent,
        graph: "ReputationGraph",
    ) -> List[float]:
        return [
            # Behavioural
            float(agent.interaction_count()),
            agent.behavioral.avg_score_given,
            agent.behavioral.std_score_given,
            agent.behavioral.interaction_rate,
            agent.behavioral.temporal_entropy,
            agent.behavioral.partner_diversity,
            agent.behavioral.context_diversity,
            # Graph
            float(graph.degree(agent.id)),
            graph.betweenness_centrality(agent.id),
            graph.closeness_centrality(agent.id),
            graph.clustering_coefficient(agent.id),
            # Reputation dims
            agent.reputation.governanceTrust.score,
            agent.reputation.marketTrust.score,
            agent.reputation.developerTrust.score,
            agent.reputation.socialAuthenticity.score,
        ]

    def fit(self, agents: List[Agent], graph: "ReputationGraph") -> None:
        if not _SKLEARN or len(agents) < 10:
            return
        X = [self._extract_features(a, graph) for a in agents]
        Xa = np.array(X, dtype=float)
        self._scaler.fit(Xa)
        self._model.fit(self._scaler.transform(Xa))
        self._trained = True

    def score(self, agent: Agent, graph: "ReputationGraph") -> float:
        """Returns anomaly score ∈ [0, 1].  0 = normal, 1 = highly anomalous."""
        if not _SKLEARN or not self._trained:
            # Fallback heuristic when sklearn unavailable / not fitted
            return _clamp(agent.behavioral.avg_score_given - 0.3)

        features = self._extract_features(agent, graph)
        Xf = np.array([features], dtype=float)
        Xs = self._scaler.transform(Xf)
        pred = self._model.predict(Xs)[0]      # -1 = anomaly, +1 = normal
        return (1 - int(pred)) / 2             # → 0 normal, 1 anomaly


def detect_layer3_ml(
    agent: Agent,
    graph: "ReputationGraph",
    ml_detector: MLAnomalyDetector,
) -> Tuple[float, List[str]]:
    score = ml_detector.score(agent, graph)
    signals = ["ml_anomaly_score_high" if score > 0.6 else "ml_normal_behavioral_entropy"]
    return score, signals


# ══════════════════════════════════════════════════════════════
#  LAYER 4 – Human Governance (Simulated)
# ══════════════════════════════════════════════════════════════

def detect_layer4_governance(
    combined_score: float,
    layer_scores: Dict[str, float],
) -> Tuple[bool, str, List[str]]:
    """
    Simulates the governance tier decision.
    Returns (flagged, tier, signals).
    Tier 1 = auto-clear, Tier 2 = human review, Tier 3 = DAO vote.
    """
    if combined_score < 0.40:
        return False, "auto_clear", ["confidence_high_all_clear"]
    elif combined_score >= 0.40 and combined_score < 0.70:
        return True, "human_review", ["marginal_case_flagged_for_review"]
    else:
        return True, "dao_vote", ["high_confidence_flagged_for_dao"]


# ══════════════════════════════════════════════════════════════
#  AGGREGATE DETECTOR
# ══════════════════════════════════════════════════════════════

class AnomalyDetector:
    """
    Combines all 4 layers into a final AnomalyFlags verdict.
    """

    def __init__(self, contamination: float = 0.10) -> None:
        self.ml = MLAnomalyDetector(contamination=contamination)
        self._fit_called = False

    def fit(self, agents: List[Agent], graph: "ReputationGraph") -> None:
        self.ml.fit(agents, graph)
        self._fit_called = True

    def detect(
        self,
        agent: Agent,
        graph: "ReputationGraph",
        now: datetime,
    ) -> AnomalyFlags:
        """Run all layers and produce final AnomalyFlags."""

        # Layer 1
        l1_flagged, l1_signals = detect_layer1_deterministic(agent, now)

        # Layer 2
        l2_score, l2_signals = detect_layer2_heuristics(agent, graph)

        # Layer 3
        l3_score, l3_signals = detect_layer3_ml(agent, graph, self.ml)

        # Aggregate (weighted combination)
        # Layer 1 is deterministic – if it flags, combined score ≥ 0.9
        l1_val = 0.95 if l1_flagged else 0.0
        combined = _clamp(
            max(l1_val, l2_score * 0.45 + l3_score * 0.45 + l1_val * 0.10)
        )

        layer_scores = {"layer1": l1_val, "layer2": l2_score, "layer3": l3_score}

        # Layer 4
        final_flagged, tier, l4_signals = detect_layer4_governance(combined, layer_scores)

        all_signals = l1_signals + l2_signals + l3_signals + l4_signals

        flags = AnomalyFlags(
            flagged         = final_flagged,
            risk_score      = combined,
            layer_scores    = layer_scores,
            signals         = all_signals,
            detection_layer = tier,
        )
        agent.anomaly = flags
        return flags
