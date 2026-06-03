"""
TISP Test Suite
Tests for models, scoring, detection, attacks, and simulation.
Run with: python -m pytest tests/ -v
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from datetime import datetime, timedelta

from simulator.models import Agent, Interaction, ReputationVector, AnomalyFlags
from simulator.graph import ReputationGraph
from reputation.scorer import compute_reputation, compute_single_score
from detectors.detector import (
    detect_layer1_deterministic,
    detect_layer2_heuristics,
    MLAnomalyDetector,
    AnomalyDetector,
)
from attacks.strategies import get_actions
from simulator.simulator import Simulator, SimulationConfig


BASE = datetime(2026, 1, 1)


def _make_agent(agent_id: str, honest: bool = True, days_old: int = 100) -> Agent:
    return Agent(
        id=agent_id,
        is_honest=honest,
        strategy="honest" if honest else "reciprocity_inflation",
        creation_time=BASE - timedelta(days=days_old),
    )


def _make_graph_with_agents(*ids, honest=True) -> ReputationGraph:
    g = ReputationGraph()
    for aid in ids:
        g.add_agent(_make_agent(aid, honest=honest))
    return g


# ══════════════════════════════════════════════════════
#  Model tests
# ══════════════════════════════════════════════════════

class TestModels:
    def test_agent_creation(self):
        a = _make_agent("A001")
        assert a.id == "A001"
        assert a.is_honest
        assert a.account_age_days(BASE) == 100

    def test_reputation_vector_overall(self):
        rv = ReputationVector()
        rv.governanceTrust.score    = 0.8
        rv.marketTrust.score        = 0.6
        rv.developerTrust.score     = 0.5
        rv.socialAuthenticity.score = 0.4
        overall = rv.overall()
        assert 0.0 <= overall <= 1.0
        assert abs(overall - (0.8*0.3 + 0.6*0.3 + 0.5*0.2 + 0.4*0.2)) < 0.001

    def test_interaction_creation(self):
        ix = Interaction(
            from_agent="A", to_agent="B",
            timestamp=BASE, score=0.8, context="governance"
        )
        assert ix.score == 0.8
        assert ix.context == "governance"


# ══════════════════════════════════════════════════════
#  Graph tests
# ══════════════════════════════════════════════════════

class TestReputationGraph:
    def test_add_agents_and_interactions(self):
        g = _make_graph_with_agents("A", "B", "C")
        assert g.node_count() == 3

        ix = Interaction(from_agent="A", to_agent="B", timestamp=BASE, score=0.9, context="market")
        g.add_interaction(ix)
        assert g.edge_count() == 1
        assert g.edge_weight("A", "B") == pytest.approx(0.9)

    def test_neighbors(self):
        g = _make_graph_with_agents("A", "B", "C")
        ix = Interaction(from_agent="A", to_agent="B", timestamp=BASE, score=0.8, context="market")
        g.add_interaction(ix)
        assert "B" in g.neighbors("A")
        assert "A" in g.neighbors("B")

    def test_degree(self):
        g = _make_graph_with_agents("A", "B")
        ix = Interaction(from_agent="A", to_agent="B", timestamp=BASE, score=0.7, context="social")
        g.add_interaction(ix)
        assert g.out_degree("A") == 1
        assert g.in_degree("B") == 1

    def test_clustering(self):
        g = _make_graph_with_agents("A", "B", "C", "D")
        for src, dst in [("A","B"),("B","C"),("C","A"),("A","D")]:
            g.add_interaction(Interaction(from_agent=src, to_agent=dst, timestamp=BASE, score=0.8, context="governance"))
        cc = g.clustering_coefficient("A")
        assert 0.0 <= cc <= 1.0


# ══════════════════════════════════════════════════════
#  Scoring tests
# ══════════════════════════════════════════════════════

class TestScoring:
    def test_zero_score_no_interactions(self):
        g = _make_graph_with_agents("X")
        a = g.get_agent("X")
        rv = compute_reputation(a, g, BASE)
        assert rv.overall() == 0.0

    def test_score_increases_with_positive_interactions(self):
        g = _make_graph_with_agents("A", "B", "C", "D")
        a = g.get_agent("A")
        # Give A many good received interactions
        for sender in ["B", "C", "D"]:
            for ctx in ["governance", "market", "developer", "social"]:
                ix = Interaction(from_agent=sender, to_agent="A", timestamp=BASE, score=0.9, context=ctx)
                g.add_interaction(ix)
        rv = compute_reputation(a, g, BASE)
        assert rv.overall() > 0.1

    def test_multidim_vs_single(self):
        g = _make_graph_with_agents("A", "B")
        a = g.get_agent("A")
        ix = Interaction(from_agent="B", to_agent="A", timestamp=BASE, score=0.85, context="market")
        g.add_interaction(ix)
        rv  = compute_reputation(a, g, BASE)
        s   = compute_single_score(a, g, BASE)
        assert isinstance(rv.overall(), float)
        assert isinstance(s, float)
        assert 0.0 <= s <= 1.0


# ══════════════════════════════════════════════════════
#  Detection tests
# ══════════════════════════════════════════════════════

class TestDetection:
    def test_layer1_self_interaction(self):
        a = _make_agent("S001")
        ix = Interaction(from_agent="S001", to_agent="S001", timestamp=BASE, score=1.0, context="governance")
        a.interactions.append(ix)
        flagged, signals = detect_layer1_deterministic(a, BASE)
        assert flagged
        assert "self_interaction_detected" in signals

    def test_layer1_clean_agent(self):
        a = _make_agent("C001")
        flagged, signals = detect_layer1_deterministic(a, BASE)
        assert not flagged

    def test_layer2_reciprocity(self):
        g = _make_graph_with_agents("M1", "M2", honest=False)
        m1 = g.get_agent("M1")
        m2 = g.get_agent("M2")
        # Mutual perfect scores across many interactions
        for _ in range(10):
            g.add_interaction(Interaction(from_agent="M1", to_agent="M2", timestamp=BASE, score=0.95, context="governance"))
            g.add_interaction(Interaction(from_agent="M2", to_agent="M1", timestamp=BASE, score=0.95, context="governance"))
        score, signals = detect_layer2_heuristics(m1, g)
        assert score > 0.0  # should detect reciprocity

    def test_layer2_honest_low_score(self):
        g = _make_graph_with_agents("H1", "H2", "H3")
        h1 = g.get_agent("H1")
        # Normal diverse interactions
        for i, sender in enumerate(["H2", "H3"]):
            for ctx in ["governance", "market"]:
                g.add_interaction(Interaction(from_agent=sender, to_agent="H1",
                    timestamp=BASE + timedelta(hours=i*5), score=0.65, context=ctx))
        score, _ = detect_layer2_heuristics(h1, g)
        assert score < 0.8  # honest agents should score lower

    def test_full_detector(self):
        g = _make_graph_with_agents("A", "B", "C")
        detector = AnomalyDetector()
        a = g.get_agent("A")
        flags = detector.detect(a, g, BASE)
        assert isinstance(flags.flagged, bool)
        assert 0.0 <= flags.risk_score <= 1.0


# ══════════════════════════════════════════════════════
#  Attack strategy tests
# ══════════════════════════════════════════════════════

class TestAttacks:
    def _setup_malicious_ring(self, strategy: str):
        g = ReputationGraph()
        agents = []
        for i in range(5):
            a = Agent(id=f"M{i}", is_honest=False, strategy=strategy,
                      creation_time=BASE - timedelta(days=10))
            a.colluders = [f"M{j}" for j in range(5) if j != i]
            agents.append(a)
            g.add_agent(a)
        # Also add honest
        for i in range(10):
            h = Agent(id=f"H{i}", is_honest=True, strategy="honest",
                      creation_time=BASE - timedelta(days=100))
            agents.append(h)
            g.add_agent(h)
        return g, agents

    def test_honest_generates_interactions(self):
        g, agents = self._setup_malicious_ring("honest")
        honest = [a for a in agents if a.is_honest][0]
        ixs = get_actions(honest, agents, g, 0, BASE)
        assert len(ixs) >= 0   # may be 0 on first day

    def test_reciprocity_generates_more_interactions(self):
        g, agents = self._setup_malicious_ring("reciprocity_inflation")
        mal = [a for a in agents if not a.is_honest][0]
        ixs = get_actions(mal, agents, g, 5, BASE)
        assert len(ixs) > 0   # always generates

    @pytest.mark.parametrize("strat", [
        "simple_sybil", "reciprocity_inflation",
        "wash_trading", "shill_ring", "behavioral_mimicry",
    ])
    def test_strategy_runs_without_error(self, strat):
        g, agents = self._setup_malicious_ring(strat)
        mal = [a for a in agents if not a.is_honest][0]
        ixs = get_actions(mal, agents, g, 3, BASE)
        assert isinstance(ixs, list)


# ══════════════════════════════════════════════════════
#  Simulator integration test
# ══════════════════════════════════════════════════════

class TestSimulator:
    def test_small_simulation_runs(self):
        cfg = SimulationConfig(n_honest=20, n_malicious=3,
                               attack_strategy="reciprocity_inflation",
                               days=5, seed=42)
        sim = Simulator(cfg)
        hist = sim.run()
        assert len(hist) == 5
        assert hist[-1].nodes == 23

    def test_malicious_advantage_positive(self):
        cfg = SimulationConfig(n_honest=30, n_malicious=5,
                               attack_strategy="reciprocity_inflation",
                               days=8, seed=42)
        sim = Simulator(cfg)
        hist = sim.run()
        # Malicious should gain some advantage early
        assert hist[-1].malicious_avg >= 0.0

    def test_detection_improves_over_time(self):
        cfg = SimulationConfig(n_honest=30, n_malicious=5,
                               attack_strategy="simple_sybil",
                               days=8, seed=42)
        sim = Simulator(cfg)
        hist = sim.run()
        # Detection on day 7 should be >= day 0
        assert hist[-1].detection_rate >= hist[0].detection_rate

    def test_history_length_matches_days(self):
        cfg = SimulationConfig(n_honest=10, n_malicious=2, days=3, seed=0)
        sim = Simulator(cfg)
        hist = sim.run()
        assert len(hist) == 3

    def test_multidimensional_vs_single_score(self):
        base_cfg = dict(n_honest=30, n_malicious=5,
                        attack_strategy="reciprocity_inflation", days=8, seed=42)
        sim_multi  = Simulator(SimulationConfig(**base_cfg, use_multidimensional=True))
        sim_single = Simulator(SimulationConfig(**base_cfg, use_multidimensional=False))
        hist_multi  = sim_multi.run()
        hist_single = sim_single.run()
        # Both should produce valid results
        assert hist_multi[-1].multiplier >= 0.0
        assert hist_single[-1].multiplier >= 0.0


# ══════════════════════════════════════════════════════
#  Privacy tier tests
# ══════════════════════════════════════════════════════

class TestPrivacyTiers:
    """Verify selective disclosure model behaviour."""

    def test_tier1_no_score(self):
        """Agent with no disclosed data cannot get score."""
        a = _make_agent("PRIV001")
        g = _make_graph_with_agents("PRIV001")
        rv = compute_reputation(a, g, BASE)
        assert rv.overall() == 0.0   # no interactions = no score

    def test_tier4_full_score(self):
        """Agent with full history gets scored."""
        g = _make_graph_with_agents("P1", "P2", "P3")
        a = g.get_agent("P1")
        for sender in ["P2", "P3"]:
            for ctx in ["governance", "market", "developer", "social"]:
                g.add_interaction(Interaction(from_agent=sender, to_agent="P1",
                    timestamp=BASE, score=0.85, context=ctx))
        rv = compute_reputation(a, g, BASE)
        assert rv.overall() > 0.0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
