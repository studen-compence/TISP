"""
TISP REST API (Phase 7)
FastAPI server exposing reputation queries, score lookup, and anomaly flags.
Run with: uvicorn api.server:app --reload
"""

from __future__ import annotations
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

# ─────────────────────────────────────────────
#  Pydantic schemas
# ─────────────────────────────────────────────

class ScoreQuery(BaseModel):
    agent_id: str
    context: Optional[str] = None          # filter by dimension


class AttestationInput(BaseModel):
    from_agent: str
    to_agent:   str
    att_type:   str
    claim:      str
    evidence:   str


class ReputationResponse(BaseModel):
    agent_id:          str
    overall_score:     float
    governance_trust:  float
    market_trust:      float
    developer_trust:   float
    social_authenticity: float
    risk_score:        float
    flagged:           bool
    signals:           List[str]
    last_updated:      str


class NetworkStatsResponse(BaseModel):
    total_agents:   int
    honest_agents:  int
    malicious_agents: int
    avg_honest_score: float
    avg_malicious_score: float
    reputation_multiplier: float
    detection_rate: float


# ─────────────────────────────────────────────
#  In-memory state (demo – swap for DB in prod)
# ─────────────────────────────────────────────

_graph  = None
_detector = None
_sim    = None


def _init_demo():
    """Bootstrap a small demo simulation for the API to serve."""
    global _graph, _detector, _sim
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

    from simulator.simulator import Simulator, SimulationConfig
    from detectors.detector import AnomalyDetector

    cfg = SimulationConfig(n_honest=20, n_malicious=5,
                           attack_strategy="reciprocity_inflation",
                           days=7, seed=42, ml_refit_interval=3)
    _sim = Simulator(cfg)
    _sim.run()
    _graph    = _sim.graph
    _detector = _sim.detector


# ─────────────────────────────────────────────
#  App
# ─────────────────────────────────────────────

app = FastAPI(
    title="TISP Reputation API",
    description="Trustless Identity Stream Protocol – Reputation Query Service",
    version="1.0.0",
)


@app.on_event("startup")
async def startup():
    _init_demo()


@app.get("/")
def root():
    return {"status": "ok", "service": "TISP Reputation API", "version": "1.0.0"}


@app.get("/agents", response_model=List[str])
def list_agents():
    """List all agent IDs in the network."""
    if _graph is None:
        raise HTTPException(503, "Graph not initialised")
    return [a.id for a in _graph.all_agents()]


@app.get("/agents/{agent_id}/reputation", response_model=ReputationResponse)
def get_reputation(agent_id: str):
    """Retrieve multi-dimensional reputation vector for an agent."""
    if _graph is None:
        raise HTTPException(503, "Graph not initialised")
    agent = _graph.get_agent(agent_id)
    if agent is None:
        raise HTTPException(404, f"Agent '{agent_id}' not found")

    rep = agent.reputation
    return ReputationResponse(
        agent_id=agent_id,
        overall_score=round(rep.overall(), 4),
        governance_trust=round(rep.governanceTrust.score, 4),
        market_trust=round(rep.marketTrust.score, 4),
        developer_trust=round(rep.developerTrust.score, 4),
        social_authenticity=round(rep.socialAuthenticity.score, 4),
        risk_score=round(agent.anomaly.risk_score, 4),
        flagged=agent.anomaly.flagged,
        signals=agent.anomaly.signals[:5],
        last_updated=agent.last_active.isoformat() if agent.last_active else datetime.utcnow().isoformat(),
    )


@app.get("/agents/{agent_id}/anomaly")
def get_anomaly(agent_id: str):
    """Detailed anomaly analysis for an agent."""
    if _graph is None:
        raise HTTPException(503, "Graph not initialised")
    agent = _graph.get_agent(agent_id)
    if agent is None:
        raise HTTPException(404, f"Agent '{agent_id}' not found")
    return {
        "agent_id": agent_id,
        "flagged": agent.anomaly.flagged,
        "risk_score": agent.anomaly.risk_score,
        "layer_scores": agent.anomaly.layer_scores,
        "detection_layer": agent.anomaly.detection_layer,
        "signals": agent.anomaly.signals,
        "strategy": agent.strategy,
        "is_honest": agent.is_honest,
    }


@app.get("/network/stats", response_model=NetworkStatsResponse)
def network_stats():
    """Network-wide reputation statistics."""
    if _graph is None:
        raise HTTPException(503, "Graph not initialised")

    honest    = _graph.honest_agents()
    malicious = _graph.malicious_agents()

    def avg(agents):
        if not agents:
            return 0.0
        import numpy as np
        return round(float(np.mean([a.reputation.overall() for a in agents])), 4)

    h_avg = avg(honest)
    m_avg = avg(malicious)
    mult  = round(m_avg / h_avg, 3) if h_avg > 1e-6 else 0.0
    det   = round(sum(1 for a in malicious if a.anomaly.flagged) / max(len(malicious), 1), 3)

    return NetworkStatsResponse(
        total_agents=_graph.node_count(),
        honest_agents=len(honest),
        malicious_agents=len(malicious),
        avg_honest_score=h_avg,
        avg_malicious_score=m_avg,
        reputation_multiplier=mult,
        detection_rate=det,
    )


@app.get("/network/clusters")
def network_clusters():
    """Return detected suspicious clusters."""
    if _graph is None:
        raise HTTPException(503, "Graph not initialised")
    clusters = _graph.detect_clusters(min_size=3)
    return {
        "cluster_count": len(clusters),
        "clusters": [sorted(list(c)) for c in clusters[:10]],
    }


@app.post("/agents/{agent_id}/verify")
def verify_agent(agent_id: str):
    """Trigger re-detection for a specific agent."""
    if _graph is None or _detector is None:
        raise HTTPException(503, "Graph not initialised")
    agent = _graph.get_agent(agent_id)
    if agent is None:
        raise HTTPException(404, f"Agent '{agent_id}' not found")
    flags = _detector.detect(agent, _graph, datetime.utcnow())
    return {
        "agent_id": agent_id,
        "flagged": flags.flagged,
        "risk_score": flags.risk_score,
        "signals": flags.signals,
    }
