# Contributing to TISP

TISP is a research project — contributions that improve experimental rigor are especially welcome.

## Ways to Contribute

**Experiment Replications**
Run the simulator with different parameters and compare findings.
Open an issue with your results even if they contradict ours.

**New Attack Strategies**
Implement a new attack in `attacks/strategies.py`.
Run Experiment 1 with it and submit a PR with results CSV.

**Detection Improvements**
Propose and implement a new detection heuristic in `detectors/detector.py`.
Must include precision/recall benchmarks against existing layers.

**Paper Review**
Read `paper/tisp_paper_outline.md` and open issues with feedback.
We especially want feedback on related work we may have missed.

**Bug Reports**
Open an issue with the simulation config that triggers the bug.

## Code Standards

- Type hints on all public functions
- Docstrings on all classes and public methods
- Tests for any new functionality (`tests/test_tisp.py`)
- `python -m pytest tests/ -v` must pass before PR

## Reporting Findings

Open an issue titled "Finding: [description]" with:
- Simulation config (SimulationConfig parameters)
- Surprising or unexpected result
- What you think it means

Negative results are as valuable as positive ones.
