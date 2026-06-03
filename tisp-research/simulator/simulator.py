"""
TISP Main Simulation Engine
Orchestrates agents, interactions, scoring, detection across N days.
"""

from __future__ import annotations
import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np

from simulator.models import Agent, Interaction, ReputationVector, REPUTATION_DIMENSIONS
from simulator.graph import ReputationGraph
from attacks.strategies import get_actions
from reputation.scorer import compute_reputation, compute_single_score
from detectors.detector import AnomalyDetector


BASE_TIME = datetime(2026, 1, 1, 0, 0, 0)


# ─────────────────────────────────────────────
#  DayRecord  (snapshot per simulation day)
# ─────────────────────────────────────────────

@dataclass
class DayRecord:
    day:            int
    honest_avg:     float
    malicious_avg:  float
    multiplier:     float
    detection_rate: float
    flagged_count:  int
    total_malicious:int
    fp_rate:        float          # false positives on honest agents
    interactions_today: int
    nodes:          int
    edges:          int
    # per-dimension averages
    dim_honest:     Dict[str, float] = field(default_factory=dict)
    dim_malicious:  Dict[str, float] = field(default_factory=dict)


# ─────────────────────────────────────────────
#  SimulationConfig
# ─────────────────────────────────────────────

@dataclass
class SimulationConfig:
    n_honest:           int   = 100
    n_malicious:        int   = 10
    attack_strategy:    str   = "reciprocity_inflation"
    days:               int   = 30
    colluder_group_size:int   = 5     # malicious agents per ring
    detection_enabled:  bool  = True
    ml_refit_interval:  int   = 5     # re-train ML every N days
    seed:               int   = 42
    use_multidimensional: bool = True


# ─────────────────────────────────────────────
#  Simulator
# ─────────────────────────────────────────────

class Simulator:

    def __init__(self, config: SimulationConfig) -> None:
        self.cfg = config
        random.seed(config.seed)
        np.random.seed(config.seed)

        self.graph    = ReputationGraph()
        self.detector = AnomalyDetector(contamination=0.10)
        self.history: List[DayRecord] = []
        self._now     = BASE_TIME

        self._build_network()

    # ── network construction ──────────────────────────────────────────────

    def _build_network(self) -> None:
        agents: List[Agent] = []

        # Honest agents
        for i in range(self.cfg.n_honest):
            a = Agent(
                id=f"H{i:04d}",
                is_honest=True,
                strategy="honest",
                creation_time=BASE_TIME - timedelta(days=random.randint(30, 365)),
            )
            agents.append(a)

        # Malicious agents – grouped into rings
        mal_agents: List[Agent] = []
        for i in range(self.cfg.n_malicious):
            a = Agent(
                id=f"M{i:04d}",
                is_honest=False,
                strategy=self.cfg.attack_strategy,
                creation_time=BASE_TIME - timedelta(days=random.randint(1, 30)),
            )
            mal_agents.append(a)

        # Assign colluder groups (rings)
        ring_size = self.cfg.colluder_group_size
        for idx, agent in enumerate(mal_agents):
            ring_start = (idx // ring_size) * ring_size
            ring_end   = min(ring_start + ring_size, len(mal_agents))
            ring       = [mal_agents[j].id for j in range(ring_start, ring_end) if j != idx]
            agent.colluders = ring

        agents.extend(mal_agents)

        for a in agents:
            self.graph.add_agent(a)

    # ── day simulation ────────────────────────────────────────────────────

    def simulate_day(self, day: int) -> DayRecord:
        self._now = BASE_TIME + timedelta(days=day)
        all_agents = self.graph.all_agents()
        ixs_today = 0

        # Generate interactions
        for agent in all_agents:
            ixs = get_actions(agent, all_agents, self.graph, day, BASE_TIME)
            for ix in ixs:
                self.graph.add_interaction(ix)
                ixs_today += 1

        # Recompute reputations
        for agent in all_agents:
            agent.refresh_behavioral(self._now)
            if self.cfg.use_multidimensional:
                compute_reputation(agent, self.graph, self._now)
            else:
                # Store single score in overall via a proxy
                s = compute_single_score(agent, self.graph, self._now)
                for dim in ["governanceTrust","marketTrust","developerTrust","socialAuthenticity"]:
                    getattr(agent.reputation, dim).score = s

        # Detection pass
        if self.cfg.detection_enabled:
            # Re-train ML every N days
            if day % self.cfg.ml_refit_interval == 0:
                self.detector.fit(all_agents, self.graph)

            for agent in all_agents:
                self.detector.detect(agent, self.graph, self._now)

        # Record snapshot
        record = self._snapshot(day, ixs_today)
        self.history.append(record)
        return record

    # ── full run ──────────────────────────────────────────────────────────

    def run(self) -> List[DayRecord]:
        print(f"\n{'='*60}")
        print(f"  TISP Simulation: {self.cfg.attack_strategy.upper()}")
        print(f"  Honest: {self.cfg.n_honest} | Malicious: {self.cfg.n_malicious} | Days: {self.cfg.days}")
        print(f"{'='*60}")
        print(f"{'Day':>4} | {'H_avg':>6} | {'M_avg':>6} | {'Mult':>5} | {'Det%':>5} | {'IXs':>5}")
        print("-"*40)

        for day in range(self.cfg.days):
            rec = self.simulate_day(day)
            if day % 5 == 0 or day == self.cfg.days - 1:
                print(f"{rec.day:>4} | {rec.honest_avg:>6.3f} | {rec.malicious_avg:>6.3f} | "
                      f"{rec.multiplier:>5.2f}x | {rec.detection_rate*100:>4.0f}% | {rec.interactions_today:>5}")

        print(f"{'='*60}\n")
        return self.history

    # ── snapshot ──────────────────────────────────────────────────────────

    def _snapshot(self, day: int, ixs_today: int) -> DayRecord:
        honest    = self.graph.honest_agents()
        malicious = self.graph.malicious_agents()

        def avg_overall(lst):
            if not lst:
                return 0.0
            return float(np.mean([a.reputation.overall() for a in lst]))

        def avg_dim(lst, dim):
            if not lst:
                return 0.0
            return float(np.mean([getattr(a.reputation, dim).score for a in lst]))

        h_avg = avg_overall(honest)
        m_avg = avg_overall(malicious)
        mult  = (m_avg / h_avg) if h_avg > 1e-6 else 0.0

        flagged       = sum(1 for a in malicious if a.anomaly.flagged)
        det_rate      = flagged / max(len(malicious), 1)

        # False positive rate on honest agents
        fp_flagged    = sum(1 for a in honest if a.anomaly.flagged)
        fp_rate       = fp_flagged / max(len(honest), 1)

        dim_h = {d: avg_dim(honest, d) for d in REPUTATION_DIMENSIONS}
        dim_m = {d: avg_dim(malicious, d) for d in REPUTATION_DIMENSIONS}

        return DayRecord(
            day=day,
            honest_avg=round(h_avg, 4),
            malicious_avg=round(m_avg, 4),
            multiplier=round(mult, 3),
            detection_rate=round(det_rate, 3),
            flagged_count=flagged,
            total_malicious=len(malicious),
            fp_rate=round(fp_rate, 3),
            interactions_today=ixs_today,
            nodes=self.graph.node_count(),
            edges=self.graph.edge_count(),
            dim_honest=dim_h,
            dim_malicious=dim_m,
        )
