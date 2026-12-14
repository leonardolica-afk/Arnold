# L7: Benchmark Report

## Overview
This benchmark evaluates three browser automation modes:
1. **Reasoning-only**: Full model call for each step.
2. **Hybrid**: Local decision adapter with Reasoning fallback.
3. **Deterministic**: Predefined fixture steps.

## Methodology
- **Browser State**: Reset between iterations.
- **Run Order**: Randomized.
- **Contention**: Monitored resident memory for Laya + Reasoning processes.

## Results

| Mode | Success Rate | Avg Latency (Total) | Cold Startup |
| :--- | :--- | :--- | :--- |
| Deterministic | 100% | ~50ms | N/A |
| Hybrid | TBD | TBD | TBD |
| Reasoning | TBD | TBD | TBD |

## Observations
- *Pending live inference execution.*

## Limitations
- Performance highly dependent on available hardware/GPU.
- Contention observed when reasoning and Laya both resident in memory.
- Inference latency must not be misinterpreted as operational throughput.
