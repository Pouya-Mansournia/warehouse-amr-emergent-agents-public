#!/usr/bin/env python3
"""Reproducible lightweight-world scalability and hybrid-routing sweeps.

The scalability sweep runs the unchanged deterministic controller over fleet
sizes and seeds.  The hybrid-routing sweep uses the unchanged HybridAgent
ambiguity test but routes ambiguous cases to a RuleAgent surrogate.  It thus
measures *which decisions would escalate* without claiming LLM outcome or
latency performance.  This separation keeps the routing sensitivity study
large and reproducible while the embodied experiment remains the source of
navigation and failover evidence.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

PHASE2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PHASE2))

from world.interactions import InteractionLog  # noqa: E402
from world.reuse import HybridAgent, RuleAgent  # noqa: E402
from world.world import World  # noqa: E402


def parse_ints(spec: str):
    if ":" in spec:
        a, b = spec.split(":", 1)
        return list(range(int(a), int(b) + 1))
    return [int(x) for x in spec.split(",")]


def run_world(*, robots: int, seed: int, duration: int, margin: float | None):
    log = InteractionLog()
    if margin is None:
        factory = lambda _robot_id: RuleAgent()
    else:
        factory = lambda _robot_id: HybridAgent(
            deterministic=RuleAgent(), llm=RuleAgent(), ambiguity_margin=margin
        )
    world = World(
        num_robots=robots,
        seed=seed,
        backend_factory=factory,
        memory_enabled=False,
        interaction_log=log,
        stations_per_side=3,
    )
    for _ in range(duration):
        world.step()
    decisions = escalations = 0
    if margin is not None:
        for robot in world.robots.values():
            decisions += robot.backend.stats.deterministic_decisions + robot.backend.stats.llm_escalations
            escalations += robot.backend.stats.llm_escalations
    return {
        "fleet_size": robots,
        "seed": seed,
        "duration_sec": duration,
        "ambiguity_margin": margin,
        "tasks_completed": sum(r.tasks_completed for r in world.robots.values()),
        "resource_conflicts_blocked": sum(
            1 for e in log.events if e.get("result") in {"BLOCKED_NO_CANDIDATES", "LOST_CONTENTION"}
        ),
        "decisions": decisions,
        "llm_escalations": escalations,
        "llm_escalation_rate": round(escalations / decisions, 6) if decisions else None,
    }


def aggregate(rows, keys, metrics):
    groups = {}
    for row in rows:
        key = tuple(row[k] for k in keys)
        groups.setdefault(key, []).append(row)
    result = []
    for key, group in sorted(groups.items()):
        record = dict(zip(keys, key))
        record["n_seeds"] = len(group)
        for metric in metrics:
            values = [r[metric] for r in group if r[metric] is not None]
            record[f"mean_{metric}"] = round(statistics.mean(values), 6) if values else None
            record[f"sd_{metric}"] = round(statistics.stdev(values), 6) if len(values) > 1 else 0.0
        result.append(record)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", default="1:30")
    parser.add_argument("--fleet-sizes", default="2,4,8,16")
    parser.add_argument("--margins", default="0,0.01,0.05,0.1,0.2")
    parser.add_argument("--duration-sec", type=int, default=3000)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    seeds = parse_ints(args.seeds)
    fleet_sizes = parse_ints(args.fleet_sizes)
    margins = [float(x) for x in args.margins.split(",")]
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    scalability = [
        run_world(robots=n, seed=seed, duration=args.duration_sec, margin=None)
        for n in fleet_sizes for seed in seeds
    ]
    hybrid = [
        run_world(robots=n, seed=seed, duration=args.duration_sec, margin=margin)
        for n in fleet_sizes for margin in margins for seed in seeds
    ]
    output = {
        "design": {
            "seeds": seeds,
            "fleet_sizes": fleet_sizes,
            "ambiguity_margins": margins,
            "duration_sec": args.duration_sec,
            "hybrid_llm_branch": "RuleAgent surrogate; routing frequency only",
        },
        "scalability_raw": scalability,
        "scalability_summary": aggregate(
            scalability, ["fleet_size"], ["tasks_completed", "resource_conflicts_blocked"]
        ),
        "hybrid_raw": hybrid,
        "hybrid_summary": aggregate(
            hybrid,
            ["fleet_size", "ambiguity_margin"],
            ["tasks_completed", "resource_conflicts_blocked", "llm_escalation_rate"],
        ),
    }
    (out_dir / "scalability_hybrid_sweep.json").write_text(
        json.dumps(output, indent=2), encoding="utf-8"
    )
    print(json.dumps({
        "design": output["design"],
        "scalability_summary": output["scalability_summary"],
        "hybrid_summary": output["hybrid_summary"],
    }, indent=2))


if __name__ == "__main__":
    main()
