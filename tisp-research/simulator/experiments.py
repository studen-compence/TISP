"""
TISP Experiment Runner
Executes all 4 experiments from the research methodology:
  Exp 1: Baseline Sybil Resistance
  Exp 2: Detection Layer Comparison
  Exp 3: Behavioral Mimicry
  Exp 4: Reputation Dimension Analysis
Saves results to /results/
"""

from __future__ import annotations
import json
import os
import csv
from dataclasses import asdict
from typing import Dict, List, Tuple

import numpy as np

from simulator.simulator import Simulator, SimulationConfig, DayRecord

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")
os.makedirs(RESULTS_DIR, exist_ok=True)


def _save_csv(filename: str, records: List[DayRecord]) -> str:
    path = os.path.join(RESULTS_DIR, filename)
    if not records:
        return path
    fieldnames = list(asdict(records[0]).keys())
    # Flatten nested dicts
    flat_records = []
    for r in records:
        d = asdict(r)
        for dim, val in d.pop("dim_honest", {}).items():
            d[f"dim_h_{dim}"] = val
        for dim, val in d.pop("dim_malicious", {}).items():
            d[f"dim_m_{dim}"] = val
        flat_records.append(d)

    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=flat_records[0].keys())
        writer.writeheader()
        writer.writerows(flat_records)
    return path


def _save_json(filename: str, data: dict) -> str:
    path = os.path.join(RESULTS_DIR, filename)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    return path


def _precision_recall(history: List[DayRecord]) -> Tuple[float, float, float]:
    """
    Compute precision/recall/F1 from final simulation state.
    TP = malicious flagged, FP = honest flagged, FN = malicious not flagged.
    """
    last = history[-1]
    tp = last.flagged_count
    fp = int(last.fp_rate * (last.nodes - last.total_malicious))
    fn = last.total_malicious - tp
    precision = tp / max(tp + fp, 1)
    recall    = tp / max(tp + fn, 1)
    f1        = 2 * precision * recall / max(precision + recall, 1e-9)
    return round(precision, 3), round(recall, 3), round(f1, 3)


# ══════════════════════════════════════════════════════════════
#  EXPERIMENT 1: Baseline Sybil Resistance
# ══════════════════════════════════════════════════════════════

def experiment1_baseline() -> dict:
    print("\n" + "█"*60)
    print("  EXPERIMENT 1: Baseline Sybil Resistance")
    print("█"*60)

    results = {}
    network_sizes  = [50, 100, 200]
    malicious_ratios = [0.05, 0.10, 0.20]
    strategies = ["simple_sybil", "reciprocity_inflation", "wash_trading"]

    for n in network_sizes:
        for ratio in malicious_ratios:
            n_mal = max(2, int(n * ratio))
            for strat in strategies:
                key = f"n{n}_r{int(ratio*100)}_s{strat}"
                cfg = SimulationConfig(
                    n_honest=n - n_mal,
                    n_malicious=n_mal,
                    attack_strategy=strat,
                    days=30,
                    seed=42,
                )
                sim = Simulator(cfg)
                hist = sim.run()
                prec, rec, f1 = _precision_recall(hist)
                last = hist[-1]
                results[key] = {
                    "network_size": n,
                    "malicious_ratio": ratio,
                    "strategy": strat,
                    "final_multiplier": last.multiplier,
                    "final_detection_rate": last.detection_rate,
                    "precision": prec,
                    "recall": rec,
                    "f1": f1,
                    "fp_rate": last.fp_rate,
                }
                _save_csv(f"exp1_{key}.csv", hist)

    path = _save_json("exp1_baseline_summary.json", results)
    print(f"\n✓ Experiment 1 complete → {path}")
    return results


# ══════════════════════════════════════════════════════════════
#  EXPERIMENT 2: Detection Layer Comparison
# ══════════════════════════════════════════════════════════════

def experiment2_detection_layers() -> dict:
    print("\n" + "█"*60)
    print("  EXPERIMENT 2: Detection Layer Comparison")
    print("█"*60)

    results = {}
    STRAT = "reciprocity_inflation"

    layer_configs = [
        ("rules_only",       True,  False, False),
        ("heuristics_only",  False, True,  False),
        ("ml_only",          False, False, True),
        ("hybrid",           True,  True,  True),
        ("no_detection",     False, False, False),
    ]

    for (name, use_l1, use_l2, use_l3) in layer_configs:
        # We simulate with detection_enabled=True and post-process
        # (full hybrid always runs; we read per-layer scores to evaluate each)
        cfg = SimulationConfig(
            n_honest=90,
            n_malicious=10,
            attack_strategy=STRAT,
            days=30,
            detection_enabled=(use_l1 or use_l2 or use_l3),
            seed=42,
        )
        sim = Simulator(cfg)
        hist = sim.run()

        # For layer-specific analysis, read final agent states
        malicious = sim.graph.malicious_agents()
        honest    = sim.graph.honest_agents()

        if name == "rules_only":
            tp = sum(1 for a in malicious if a.anomaly.layer_scores.get("layer1", 0) > 0.5)
            fp = sum(1 for a in honest    if a.anomaly.layer_scores.get("layer1", 0) > 0.5)
        elif name == "heuristics_only":
            tp = sum(1 for a in malicious if a.anomaly.layer_scores.get("layer2", 0) > 0.5)
            fp = sum(1 for a in honest    if a.anomaly.layer_scores.get("layer2", 0) > 0.5)
        elif name == "ml_only":
            tp = sum(1 for a in malicious if a.anomaly.layer_scores.get("layer3", 0) > 0.5)
            fp = sum(1 for a in honest    if a.anomaly.layer_scores.get("layer3", 0) > 0.5)
        elif name == "hybrid":
            tp = sum(1 for a in malicious if a.anomaly.flagged)
            fp = sum(1 for a in honest    if a.anomaly.flagged)
        else:
            tp = fp = 0

        fn = len(malicious) - tp
        precision = tp / max(tp + fp, 1)
        recall    = tp / max(tp + fn, 1)
        f1        = 2 * precision * recall / max(precision + recall, 1e-9)

        results[name] = {
            "tp": tp, "fp": fp, "fn": fn,
            "precision": round(precision, 3),
            "recall":    round(recall, 3),
            "f1":        round(f1, 3),
            "fp_rate":   round(fp / max(len(honest), 1), 3),
        }
        _save_csv(f"exp2_{name}.csv", hist)
        print(f"  {name:20s} → P={precision:.2f}  R={recall:.2f}  F1={f1:.2f}")

    path = _save_json("exp2_detection_metrics.json", results)
    print(f"\n✓ Experiment 2 complete → {path}")
    return results


# ══════════════════════════════════════════════════════════════
#  EXPERIMENT 3: Behavioral Mimicry
# ══════════════════════════════════════════════════════════════

def experiment3_mimicry() -> dict:
    print("\n" + "█"*60)
    print("  EXPERIMENT 3: Behavioral Mimicry Analysis")
    print("█"*60)

    results = {}
    strategies = [
        ("simple_sybil",        "simple"),
        ("reciprocity_inflation","medium"),
        ("behavioral_mimicry",   "high"),
    ]

    for strat, sophistication in strategies:
        cfg = SimulationConfig(
            n_honest=90, n_malicious=10,
            attack_strategy=strat,
            days=30, seed=42,
        )
        sim = Simulator(cfg)
        hist = sim.run()
        prec, rec, f1 = _precision_recall(hist)
        last = hist[-1]

        results[sophistication] = {
            "strategy": strat,
            "sophistication": sophistication,
            "detection_rate": last.detection_rate,
            "final_multiplier": last.multiplier,
            "precision": prec,
            "recall": rec,
            "f1": f1,
            "evasion_rate": round(1 - last.detection_rate, 3),
        }
        _save_csv(f"exp3_{sophistication}.csv", hist)
        print(f"  {sophistication:10s} ({strat:25s}) → det={last.detection_rate:.0%}  mult={last.multiplier:.2f}x")

    path = _save_json("exp3_mimicry_analysis.json", results)
    print(f"\n✓ Experiment 3 complete → {path}")
    return results


# ══════════════════════════════════════════════════════════════
#  EXPERIMENT 4: Reputation Dimension Analysis
# ══════════════════════════════════════════════════════════════

def experiment4_dimensions() -> dict:
    print("\n" + "█"*60)
    print("  EXPERIMENT 4: Multi-Dimensional vs Single-Score")
    print("█"*60)

    results = {}

    for use_multi in [False, True]:
        label = "multidimensional" if use_multi else "single_score"
        cfg = SimulationConfig(
            n_honest=90, n_malicious=10,
            attack_strategy="reciprocity_inflation",
            days=30, seed=42,
            use_multidimensional=use_multi,
        )
        sim = Simulator(cfg)
        hist = sim.run()
        last = hist[-1]
        prec, rec, f1 = _precision_recall(hist)

        results[label] = {
            "final_multiplier":  last.multiplier,
            "detection_rate":    last.detection_rate,
            "precision":         prec,
            "recall":            rec,
            "f1":                f1,
            "honest_avg":        last.honest_avg,
            "malicious_avg":     last.malicious_avg,
            "dim_honest":        last.dim_honest,
            "dim_malicious":     last.dim_malicious,
        }
        _save_csv(f"exp4_{label}.csv", hist)
        print(f"  {label:20s} → mult={last.multiplier:.2f}x  det={last.detection_rate:.0%}")

    # Compute advantage reduction
    if "single_score" in results and "multidimensional" in results:
        single_mult = results["single_score"]["final_multiplier"]
        multi_mult  = results["multidimensional"]["final_multiplier"]
        reduction   = round((single_mult - multi_mult) / max(single_mult, 1e-6), 3)
        results["advantage_reduction"] = reduction
        print(f"\n  Multiplier reduction: {single_mult:.2f}x → {multi_mult:.2f}x ({reduction:.0%} improvement)")

    path = _save_json("exp4_dimension_analysis.json", results)
    print(f"\n✓ Experiment 4 complete → {path}")
    return results


# ══════════════════════════════════════════════════════════════
#  ARMS RACE  (week-by-week equilibrium)
# ══════════════════════════════════════════════════════════════

def experiment_arms_race() -> dict:
    print("\n" + "█"*60)
    print("  ARMS RACE: Convergence Analysis (12 weeks)")
    print("█"*60)

    cfg = SimulationConfig(
        n_honest=90, n_malicious=10,
        attack_strategy="behavioral_mimicry",
        days=84,   # 12 weeks
        seed=42,
    )
    sim = Simulator(cfg)
    hist = sim.run()

    # Weekly checkpoints
    weekly = []
    for week in range(12):
        day_idx = min((week + 1) * 7 - 1, len(hist) - 1)
        r = hist[day_idx]
        weekly.append({
            "week": week + 1,
            "multiplier": r.multiplier,
            "detection_rate": r.detection_rate,
            "honest_avg": r.honest_avg,
            "malicious_avg": r.malicious_avg,
        })
        print(f"  Week {week+1:2d}: mult={r.multiplier:.2f}x  det={r.detection_rate:.0%}")

    path = _save_json("arms_race_convergence.json", {"weekly": weekly})
    _save_csv("arms_race_full.csv", hist)
    print(f"\n✓ Arms Race complete → {path}")
    return {"weekly": weekly}


# ══════════════════════════════════════════════════════════════
#  RUN ALL
# ══════════════════════════════════════════════════════════════

def run_all_experiments() -> dict:
    all_results = {}
    all_results["experiment1"] = experiment1_baseline()
    all_results["experiment2"] = experiment2_detection_layers()
    all_results["experiment3"] = experiment3_mimicry()
    all_results["experiment4"] = experiment4_dimensions()
    all_results["arms_race"]   = experiment_arms_race()

    summary_path = _save_json("FULL_RESULTS_SUMMARY.json", all_results)
    print(f"\n{'='*60}")
    print(f"  ALL EXPERIMENTS COMPLETE")
    print(f"  Full summary → {summary_path}")
    print(f"{'='*60}\n")
    return all_results


if __name__ == "__main__":
    run_all_experiments()
