<p align="center">
  <img src="assets/readme/hero.svg" alt="warehouse-amr-emergent-agents: decentralized, fault-tolerant coordination research for a multi-robot warehouse fleet, built on ROS 2 Jazzy and Gazebo Harmonic" width="100%">
</p>

# warehouse-amr-emergent-agents

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21961193.svg)](https://doi.org/10.5281/zenodo.21961193)
[![CI](https://github.com/Pouya-Mansournia/warehouse-amr-emergent-agents-public/actions/workflows/ci.yml/badge.svg)](https://github.com/Pouya-Mansournia/warehouse-amr-emergent-agents-public/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-BSD--3--Clause-blue.svg)](LICENSE)

A research platform for studying decentralized, fault-tolerant, agentic coordination in a multi-robot warehouse fleet, built on ROS 2 Jazzy and Gazebo Harmonic.

When a fleet loses its centralized manager, can the robots recover useful coordination on their own? That's the question I'm testing here. I compare three ways the robots might do it (deterministic peer-to-peer negotiation, LLM-based reasoning, and a hybrid of the two) against the centralized baseline. There's also a second, additive extension that asks a longer-horizon question: does repeated peer-to-peer interaction over many simulated hours produce structure nobody programmed in, like role specialization, peer preference, or resource-sharing conventions?

I built this on top of an earlier project of mine, [warehouse-amr-ros2](https://github.com/Pouya-Mansournia/warehouse-amr-ros2), adding experiment orchestration, robot health and fault modeling, five coordination modes, and a second isolated long-horizon world, all instrumented for reproducible measurement.

<p align="center">
  <img src="assets/readme/demo.gif" alt="Gazebo simulation of the multi-robot warehouse fleet navigating the grid during an experiment run" width="640">
</p>

## Architecture

```mermaid
flowchart TD
    A[Centralized Fleet Manager] -->|assigns tasks| B[Robot Fleet]
    A -.->|T_fail: manager killed| C{Failover Trigger}
    C --> D[Deterministic<br/>cost-based auction]
    C --> E[LLM-based<br/>local Ollama model]
    C --> F[Hybrid<br/>deterministic + LLM on ambiguity]
    D --> G[Schema / Safety Validator]
    E --> G
    F --> G
    G -->|validated Action| H[Nav2 Execution]
    G -.->|validation failure| D
    H --> B
```

The LLM never has a path to motor commands. Every backend, regardless of how it decides, returns the same validated `Action` object consumed by an unchanged Nav2 pipeline (see Safety below).

### Experiment lifecycle

```mermaid
sequenceDiagram
    participant FM as fleet_manager
    participant R as Robot Agent
    participant L as Logger / rosbag
    FM->>R: task assignment
    R->>L: telemetry, events
    Note over FM,R: T_fail: fleet_manager killed
    R--)R: heartbeat missing for manager_timeout_sec
    R->>R: activate backend (rule / LLM / hybrid)
    R->>L: decision + latency logged
    R->>FM: (no response, manager is dead)
    Note over R: recovery = task assigned AND completed after T_fail
```

## Coordination modes

| Mode | Description |
| --- | --- |
| Centralized | Single `fleet_manager` node assigns every task. No recovery if it dies. |
| Centralized then decentralized failover | Fleet starts centralized. Robots detect manager heartbeat loss and take over autonomously. |
| Decentralized, rule-based | No central node at any point. Robots bid for stations via a cost-based auction and converge through a shared claim protocol. No coordinator, no LLM. |
| Decentralized, LLM | Each robot's bidding decision is made by a local LLM (Ollama), with strict schema and safety validation plus a deterministic fallback. |
| Hybrid | Deterministic auction handles routine decisions. The LLM is consulted only when the auction is genuinely ambiguous. |

## Repository layout

```
src/
  amr_ros_dg/           Baseline AMR package (imported unmodified from
                         warehouse-amr-ros2): robot description, Gazebo
                         sim, per-robot SLAM + Nav2, fleet_manager, web
                         dashboard. See src/amr_ros_dg/NOTICE.md.
  amr_interfaces/        Shared ROS 2 message definitions (health, faults,
                         claims, negotiation, agent decisions, heartbeat).
  agent_core/             ROS-free, dependency-free agent backends:
                         RuleAgent, LLMAgent, HybridAgent, ReplayAgent,
                         behind a common AgentBackend interface.
  robot_health/           Per-robot health model (battery, mechanical,
                         sensor, navigation, comms, workload) and a
                         declarative fault-injection layer.
  fleet_coordination/     Peer-to-peer decentralized coordination:
                         station-claim protocol, task-transfer
                         negotiation, heartbeat-based failover.
  experiment_manager/     Experiment orchestration: seeding, event
                         logging, rosbag capture, run summaries, plots.
analysis/
  scripts/                Batch experiment runner and statistical
                         report generator (bootstrap CI, paired
                         differences, comparison tables).
  results/                Small, real, derived aggregate results
                         (e.g. resilience_summary.csv).
phase2/                   Isolated, additive long-horizon extension: a
                         lightweight tick-based world (no Gazebo/physics)
                         reusing the same agent backends, for
                         experiments needing many seeds and thousands of
                         simulated seconds per run. See phase2/README.md
                         for its own isolation rules.
docs/                     Short technical notes: architecture, metrics,
                         and known limitations.
```

`experiments/` and `phase2/experiments/` hold raw per-run evidence and are intentionally not tracked in this repository. See Getting Started below for how to regenerate them.

## Requirements

Tested configuration:

| Component | Version |
| --- | --- |
| OS | Ubuntu 24.04 under WSL2 |
| ROS 2 | Jazzy |
| Gazebo | Harmonic |
| Nav2 | bundled with ROS 2 Jazzy |
| Python | 3.12 |
| LLM backend | Local [Ollama](https://ollama.com) server; primary embodied campaign used `qwen2.5:7b` |

## Getting started

```bash
colcon build --symlink-install
source install/setup.bash

# Single run, centralized baseline, 2 robots
ros2 run experiment_manager run_experiment \
  --mode centralized_baseline --num-robots 2 --seed 1 --duration 90

# Centralized -> decentralized failover, simulated-time control
ros2 run experiment_manager run_experiment \
  --coordination centralized_then_failover --agent-backend rule \
  --num-robots 2 --seed 1 --time-source simulation \
  --duration 60 --t-fail 15 --manager-timeout-sec 5

# Batch sweep across modes and seeds
python3 analysis/scripts/run_batch.py \
  --modes centralized decentralized --seeds 1:5

# Comparison report from a batch manifest
python3 analysis/scripts/generate_report.py <batch_dir>
```

Every run produces an immutable directory under `experiments/<run_id>/` containing raw event logs, per-robot telemetry CSVs, a rosbag, and a computed `summary.json`, enough to reconstruct exactly what happened without re-running anything. Simulated-time control (`--time-source simulation`) is used throughout so timing-sensitive results don't depend on host wall-clock performance. See [`docs/notes.md`](docs/notes.md) for details.

### The long-horizon extension (`phase2/`)

```bash
python3 phase2/sim/run_experiment.py \
  --condition llm_memory --seed 1 --num-robots 4 --duration-sec 3000 \
  --out-dir phase2/experiments/example_run

python3 phase2/analysis/generate_phase2_report.py phase2/experiments/example_run \
  --out-dir phase2/analysis/results
```

This world is pure Python (no ROS, no Gazebo), so it runs at effectively unlimited speed for the deterministic backend, which makes long-horizon, many-seed experiments practical on ordinary hardware. See [`phase2/README.md`](phase2/README.md) for the isolation rules that keep it from ever touching the main platform's data or code.

## Running the test suite

```bash
source install/setup.bash
python3 -m pytest src analysis -q   # 210 tests, ROS-free logic
python3 -m pytest phase2/test -q    # 39 tests, the phase2/ extension
```

All coordination logic that doesn't require ROS or Gazebo (claim resolution, negotiation, health and fault effects, agent backends, run summarization, statistics) is implemented as plain Python classes specifically so it can be unit-tested without simulation.

## Results

The primary embodied comparison uses ten matched seeds (20--29) for each of five conditions. The centralized manager-failure baseline recovered in 0/10 runs; deterministic failover recovered in 10/10; Qwen 2.5:7b failover recovered in 3/10; hybrid failover recovered in 10/10 at ambiguity threshold `delta=0` and 5/10 at `delta=0.05`. Mean recovery times among recovered runs were 25.16 s, 30.64 s, 28.34 s, and 26.90 s, respectively.

<p align="center">
  <img src="docs/images/resilience_recovery.png" width="48%" alt="Post-failure recovery rate and mean recovery time by mode">
  <img src="docs/images/resilience_decision_latency.png" width="48%" alt="Mean per-decision latency by mode, log scale">
</p>

See [`analysis/results/final/embodied_resilience_summary.csv`](analysis/results/final/embodied_resilience_summary.csv) for the aggregate results. A separate three-seed legacy subset is retained only for diagnostic log audits and is not pooled with the primary campaign.

**Long-horizon pilot** (N=5 paired seeds, 4 robots, `phase2/`): none of the five evaluated collective-behavior patterns was established under the pre-specified criteria. This remains a non-embodied pilot, not evidence for or against emergence at larger scale.

**Scalability and routing study** (30 seeds per setting, lightweight world): deterministic coordination and hybrid-routing sensitivity were evaluated at 2, 4, 8, and 16 robots. This study measures decision-layer throughput, conflicts, and routing frequency; it is not an embodied ROS 2/Gazebo validation. Aggregate values are in [`analysis/results/final/scalability_hybrid_summary.csv`](analysis/results/final/scalability_hybrid_summary.csv).

<p align="center">
  <img src="docs/images/phase2_role_persistence.png" width="60%" alt="Top-robot role-persistence ratio by condition">
</p>

## Safety

Every LLM-backed decision (the LLM and hybrid modes) passes through the same schema and safety validator before it can become a robot action. A failed validation triggers a deterministic fallback instead of letting an unsafe or malformed action through. The LLM has no path to motor commands, see `src/agent_core/agent_core/` for the validator.

## Limitations

See [`docs/notes.md`](docs/notes.md) for what's implemented, validated, or not yet done. Embodied validation is limited to two robots and ten matched seeds per primary condition. The 4--16 robot and 30-seed study uses the separate lightweight world and must not be interpreted as physical or Gazebo validation. No collision-based outcome metric was recorded for the primary campaign; Nav2 `collision_monitor` interventions are not equivalent to measured collision outcomes.

## Roadmap

- Done: five coordination modes and a ten-seed matched embodied comparison on the main platform
- Done: isolated long-horizon world with role-formation, peer-preference, and resource-convention analysis (`phase2/`, pilot-scale)
- Done: 30-seed lightweight scalability and hybrid-routing sensitivity study at 2, 4, 8, and 16 robots
- Planned: larger embodied fleets and independently powered replication campaigns

## Documentation

- [`docs/notes.md`](docs/notes.md): architecture, metric definitions, reproducibility, and known limitations, in one place.
- [`phase2/README.md`](phase2/README.md): the long-horizon extension's own scope and isolation rules.

## Citation

This software is archived on Zenodo: [10.5281/zenodo.21961193](https://doi.org/10.5281/zenodo.21961193). See [`CITATION.cff`](CITATION.cff) for the software citation. Manuscript files and submission records are intentionally not distributed in this repository.

## Attribution and license

The `src/amr_ros_dg` package is copied from [warehouse-amr-ros2](https://github.com/Pouya-Mansournia/warehouse-amr-ros2), a project I also wrote. See [`src/amr_ros_dg/NOTICE.md`](src/amr_ros_dg/NOTICE.md) for details.

Licensed under the [BSD 3-Clause License](LICENSE), matching the license declared in each package's `package.xml`.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Security

See [`SECURITY.md`](SECURITY.md).

## Contact

Pouya Mansournia, p.mansournia@gmail.com
