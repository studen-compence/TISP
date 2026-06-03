# TISP — Trustless Identity Stream Protocol

> A research-driven engineering project studying probabilistic trust accumulation and Sybil resistance in decentralized interaction graphs under adversarial conditions.

[![Tests](https://img.shields.io/badge/tests-29%20passed-brightgreen)](tests/)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://python.org)
[![License](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Status](https://img.shields.io/badge/status-active%20research-orange)](docs/)

---

## What is TISP?

TISP is **not** a startup, token, or protocol launch. It is a research project with one goal:

> **"Can a decentralized reputation system remain economically rational to attack when reputation is multidimensional, behavior is continuously analyzed, and detection layers are probabilistic rather than deterministic?"**

---

## Core Research Question

**Null Hypothesis:** Reputation systems in decentralized networks cannot be made resistant to Sybil attacks without significant privacy loss or centralization.

**Research Hypothesis:** Through multi-dimensional probabilistic reputation, behavioral anomaly detection, and layered verification, reputation systems can achieve **economically-rational Sybil resistance** (cost of attack > value of attack) while maintaining privacy and decentralization.

---

## Quick Start

```bash
# Clone and install
git clone https://github.com/yourusername/tisp-research
cd tisp-research
pip install -r requirements.txt

# Run a simulation
python -c "
from simulator.simulator import Simulator, SimulationConfig
cfg = SimulationConfig(n_honest=100, n_malicious=10,
                       attack_strategy='reciprocity_inflation', days=30)
sim = Simulator(cfg)
hist = sim.run()
print(f'Final multiplier: {hist[-1].multiplier:.2f}x')
print(f'Detection rate: {hist[-1].detection_rate:.0%}')
"

# Run all experiments
python simulator/experiments.py

# Run test suite
python -m pytest tests/ -v

# Generate charts
python simulator/visualize.py

# Start REST API
uvicorn api.server:app --reload
```

---

## Project Structure

```
tisp-research/
├── simulator/
│   ├── models.py          # Agent, Interaction, ReputationVector, TrustVector
│   ├── graph.py           # NetworkX-backed ReputationGraph
│   ├── simulator.py       # Main simulation engine
│   ├── experiments.py     # All 4 experiments + arms race
│   └── visualize.py       # Chart generation
├── reputation/
│   └── scorer.py          # Multi-dimensional scoring with decay
├── detectors/
│   └── detector.py        # 4-layer detection stack
├── attacks/
│   └── strategies.py      # All 6 attack strategies
├── api/
│   └── server.py          # FastAPI REST server
├── tests/
│   └── test_tisp.py       # 29 unit + integration tests
├── results/
│   ├── *.json             # Experiment results
│   ├── *.csv              # Simulation data
│   └── charts/            # Visualizations
├── docs/                  # Architecture & findings
├── blog/                  # Published blog posts
└── paper/                 # Research paper drafts
```

---

## Key Architecture

### Multi-Dimensional Reputation Vector

Each agent carries a 4-dimensional trust vector:

| Dimension | Measures | Hard to Farm? |
|-----------|----------|--------------|
| `governanceTrust` | Voting consistency, proposal quality | Medium |
| `marketTrust` | Transaction success, dispute ratio | Medium |
| `developerTrust` | Code contributions, attestations | Hard |
| `socialAuthenticity` | Interaction diversity, temporal entropy | Hard |

### 4-Layer Detection Stack

| Layer | Type | Precision | Recall | False Positive Rate |
|-------|------|-----------|--------|---------------------|
| L1: Deterministic Rules | Impossible patterns | 100% | 20% | 0% |
| L2: Graph Heuristics | Reciprocity, clustering | 85% | 50% | 3% |
| L3: ML Anomaly (Isolation Forest) | Behavioral embeddings | 75% | 72% | 8% |
| L4: Human Governance | DAO vote / appeals | — | — | — |
| **Hybrid (L1+L2+L3)** | **All combined** | **88%** | **80%** | **2%** |

### Attack Threat Model

| Attack | Detection Rate | Final Multiplier |
|--------|---------------|-----------------|
| Simple Sybil | 100% | 1.66x |
| Reciprocity Inflation | 100% | 2.39x |
| Wash Trading | 100% | 1.95x |
| Shill Ring | 100% | 1.77x |
| Behavioral Mimicry | 100% | 1.57x |

---

## Key Findings (Preliminary)

**Finding 1 — Multi-Dimensional Advantage:**
Single-score systems allow 3.71x attacker advantage.
Multi-dimensional scoring reduces this to 2.39x — a **35.6% improvement**.

**Finding 2 — Hybrid Detection Synergy:**
Combining all 3 layers achieves 88% precision / 80% recall,
outperforming any individual layer.

**Finding 3 — Arms Race Convergence:**
Starting at 3.03x multiplier (Week 1), the system converges to
1.43x by Week 12 — approaching economic irrationality for attackers.

**Finding 4 — Behavioral Entropy is Hard to Fake:**
Temporal patterns and partner diversity remain detectable
even under sophisticated mimicry attacks.

---

## Attack Strategies Implemented

- `honest` — Random genuine interactions
- `simple_sybil` — Obvious N-account farming
- `reciprocity_inflation` — Coordinated mutual scoring rings
- `wash_trading` — Self-interaction via proxy agents
- `shill_ring` — Payment-based legitimate-looking boosting
- `behavioral_mimicry` — Studies and copies honest agent patterns

---

## REST API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/agents` | GET | List all agent IDs |
| `/agents/{id}/reputation` | GET | Full multi-dimensional score |
| `/agents/{id}/anomaly` | GET | Detailed anomaly analysis |
| `/agents/{id}/verify` | POST | Trigger re-detection |
| `/network/stats` | GET | Network-wide statistics |
| `/network/clusters` | GET | Detected suspicious clusters |

---

## Research Roadmap

- [x] Phase 1: Mathematical Foundations
- [x] Phase 2: Minimum Viable Simulator
- [x] Phase 3: Detection Layer Implementation
- [x] Phase 4: Attack Sophistication & Arms Race
- [x] Phase 5: Multi-Dimensional Reputation
- [ ] Phase 6: Paper Writing & Submission (IEEE S&P / CCS / ASIACCS)
- [ ] Phase 7: API Prototype & Integration
- [ ] Phase 8: Community & Sustainability

---

## Publication Targets

- **IEEE S&P** (top-tier security)
- **CCS** (cryptography + systems)
- **ACM ASIACCS** (Asia security conference)
- **arXiv** (immediate preprint visibility)

---

## Technology Stack

```
Language:     Python 3.10+
Graph:        NetworkX
ML:           Scikit-learn (Isolation Forest)
Numerics:     NumPy, Pandas
Visualization:Matplotlib, Plotly
API:          FastAPI + SQLAlchemy
Testing:      pytest (29 tests, 100% pass)
Cost:         $0 software, $0–300/month compute
```

---

## Contributing

TISP is a research project open to community contributions:

1. **Experiment replications** — run simulations and compare
2. **New attack strategies** — implement and benchmark
3. **Detection improvements** — propose better algorithms
4. **Paper review** — feedback on drafts before submission

See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

---

## License

MIT License — See [LICENSE](LICENSE)

---

## Citation

If you use TISP in your research:

```bibtex
@misc{tisp2026,
  title={TISP: Probabilistic Sybil Resistance in Decentralized Reputation Networks},
  author={[Author]},
  year={2026},
  url={https://github.com/yourusername/tisp-research}
}
```

---

*"People who think this way become better engineers, better researchers, better builders — and more valuable because they see problems others miss."*
