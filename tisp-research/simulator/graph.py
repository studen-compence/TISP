"""
TISP Reputation Graph
NetworkX-backed graph with centrality, clustering, and attestation propagation.
"""

from __future__ import annotations
from datetime import datetime
from typing import Dict, FrozenSet, List, Optional, Set, Tuple

import networkx as nx
import numpy as np

from simulator.models import Agent, Attestation, Interaction


class ReputationGraph:
    """
    Core graph representation for the TISP trust network.
    Nodes = Agent IDs.  Edges = Interactions (directed, weighted by score).
    """

    def __init__(self) -> None:
        self._g:        nx.DiGraph             = nx.DiGraph()
        self._agents:   Dict[str, Agent]       = {}
        self._interactions: List[Interaction]  = []
        self._attestations: List[Attestation]  = []

        # Cached centrality (invalidated on new interactions)
        self._betweenness_cache: Optional[Dict[str, float]] = None
        self._closeness_cache:   Optional[Dict[str, float]] = None
        self._pagerank_cache:    Optional[Dict[str, float]] = None

    # ── agent management ─────────────────────────────────────────────────

    def add_agent(self, agent: Agent) -> None:
        self._agents[agent.id] = agent
        self._g.add_node(agent.id, is_honest=agent.is_honest, strategy=agent.strategy)

    def get_agent(self, agent_id: str) -> Optional[Agent]:
        return self._agents.get(agent_id)

    def all_agents(self) -> List[Agent]:
        return list(self._agents.values())

    def honest_agents(self) -> List[Agent]:
        return [a for a in self._agents.values() if a.is_honest]

    def malicious_agents(self) -> List[Agent]:
        return [a for a in self._agents.values() if not a.is_honest]

    # ── interaction management ────────────────────────────────────────────

    def add_interaction(self, ix: Interaction) -> None:
        self._interactions.append(ix)

        # Update agent records
        if ix.from_agent in self._agents:
            self._agents[ix.from_agent].interactions.append(ix)
            self._agents[ix.from_agent].last_active = ix.timestamp
        if ix.to_agent in self._agents:
            self._agents[ix.to_agent].received.append(ix)

        # Update graph edge (accumulate score)
        if self._g.has_edge(ix.from_agent, ix.to_agent):
            prev = self._g[ix.from_agent][ix.to_agent]["weight"]
            # Running average
            cnt  = self._g[ix.from_agent][ix.to_agent].get("count", 1)
            self._g[ix.from_agent][ix.to_agent]["weight"] = (prev * cnt + ix.score) / (cnt + 1)
            self._g[ix.from_agent][ix.to_agent]["count"]  = cnt + 1
        else:
            self._g.add_edge(ix.from_agent, ix.to_agent,
                             weight=ix.score, count=1, context=ix.context)

        # Invalidate caches
        self._betweenness_cache = None
        self._closeness_cache   = None
        self._pagerank_cache    = None

    def add_attestation(self, att: Attestation) -> None:
        self._attestations.append(att)
        if att.to_agent in self._agents:
            self._agents[att.to_agent].attestations.append(att)

    # ── graph queries ─────────────────────────────────────────────────────

    def neighbors(self, agent_id: str) -> List[str]:
        """All nodes with edges to/from agent_id."""
        preds = list(self._g.predecessors(agent_id))
        succs = list(self._g.successors(agent_id))
        return list(set(preds + succs))

    def out_neighbors(self, agent_id: str) -> List[str]:
        return list(self._g.successors(agent_id))

    def in_neighbors(self, agent_id: str) -> List[str]:
        return list(self._g.predecessors(agent_id))

    def degree(self, agent_id: str) -> int:
        return self._g.degree(agent_id)

    def in_degree(self, agent_id: str) -> int:
        return self._g.in_degree(agent_id)

    def out_degree(self, agent_id: str) -> int:
        return self._g.out_degree(agent_id)

    def edge_weight(self, src: str, dst: str) -> float:
        if self._g.has_edge(src, dst):
            return self._g[src][dst]["weight"]
        return 0.0

    def node_count(self) -> int:
        return self._g.number_of_nodes()

    def edge_count(self) -> int:
        return self._g.number_of_edges()

    # ── centrality ────────────────────────────────────────────────────────

    def betweenness_centrality(self, agent_id: str) -> float:
        if self._betweenness_cache is None:
            self._betweenness_cache = nx.betweenness_centrality(
                self._g, weight="weight", normalized=True
            )
        return self._betweenness_cache.get(agent_id, 0.0)

    def closeness_centrality(self, agent_id: str) -> float:
        if self._closeness_cache is None:
            self._closeness_cache = nx.closeness_centrality(self._g)
        return self._closeness_cache.get(agent_id, 0.0)

    def pagerank(self, agent_id: str) -> float:
        if self._pagerank_cache is None:
            try:
                self._pagerank_cache = nx.pagerank(self._g, weight="weight", max_iter=200)
            except nx.PowerIterationFailedConvergence:
                self._pagerank_cache = {n: 1.0 / max(len(self._agents), 1) for n in self._g.nodes}
        return self._pagerank_cache.get(agent_id, 0.0)

    # ── clustering ────────────────────────────────────────────────────────

    def clustering_coefficient(self, agent_id: str) -> float:
        """Local clustering on undirected projection."""
        ug = self._g.to_undirected()
        try:
            return nx.clustering(ug, agent_id)
        except Exception:
            return 0.0

    def detect_clusters(self, min_size: int = 3) -> List[Set[str]]:
        """Return strongly-connected components with >= min_size nodes."""
        sccs = list(nx.strongly_connected_components(self._g))
        return [c for c in sccs if len(c) >= min_size]

    def count_edges_within(self, node_set: List[str]) -> int:
        ns = set(node_set)
        return sum(1 for u, v in self._g.edges() if u in ns and v in ns)

    def count_edges_out(self, node_set: List[str]) -> int:
        ns = set(node_set)
        return sum(1 for u, v in self._g.edges() if u in ns and v not in ns)

    # ── trust propagation paths ───────────────────────────────────────────

    def compute_paths(self, src: str, dst: str, max_depth: int = 4) -> List[List[str]]:
        try:
            return list(nx.all_simple_paths(self._g, src, dst, cutoff=max_depth))
        except (nx.NodeNotFound, nx.NetworkXError):
            return []

    # ── snapshot helper ───────────────────────────────────────────────────

    def reputation_stats(self, now: datetime) -> Dict[str, float]:
        """Quick summary stats for logging."""
        honest = self.honest_agents()
        malicious = self.malicious_agents()

        def avg_overall(agents: List[Agent]) -> float:
            if not agents:
                return 0.0
            return float(np.mean([a.reputation.overall() for a in agents]))

        h_avg = avg_overall(honest)
        m_avg = avg_overall(malicious)
        multiplier = (m_avg / h_avg) if h_avg > 1e-6 else 0.0

        flagged = sum(1 for a in malicious if a.anomaly.flagged)
        detection_rate = flagged / max(len(malicious), 1)

        return {
            "honest_avg":     round(h_avg, 4),
            "malicious_avg":  round(m_avg, 4),
            "multiplier":     round(multiplier, 3),
            "detection_rate": round(detection_rate, 3),
            "nodes":          self.node_count(),
            "edges":          self.edge_count(),
        }
