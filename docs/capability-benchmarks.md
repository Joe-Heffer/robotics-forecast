# Capability and reliability benchmarks (`H95`, `MTBI`, `TPH`)

This note documents the evidence in [data/capability_benchmarks.csv](../data/capability_benchmarks.csv) (issue #10) and addresses the open question in [causal-model.md](causal-model.md#open-questions):

> **Can capability be estimated from published success rates, given the differences between tests?**
>
> **Short answer: No, not reliably.** Single-episode lab success rates and simulation benchmarks cannot be converted into continuous-shift `MTBI` (mean operating hours between unplanned human interventions) without knowing task cycle time, failure severity, reset protocol, shift-length drift, and whether the test was independently audited. Until standardised continuous-run protocols exist, the causal model anchors `MTBI` directly on sparse deployment reports and keeps wide uncertainty bounds.

## Why published benchmarks do not translate directly to commercial `MTBI`

1. **Success rate vs. shift reliability:** Per [causal-model.md](causal-model.md#mtbi-and-h95), under constant failure rates `H95 = −ln(0.95) × MTBI ≈ 0.051 × MTBI`. Reaching an 8-hour shift at 95% unattended probability requires `MTBI ≈ 156 hours`. A single-episode 95% success rate on a 1-minute task corresponds to ~0.3 hours between failures (if every failure requires human help), far short of unattended shift viability.
2. **Simulation saturation and harness drift:** Plain `LIBERO` is saturated at ~97% (`OpenVLA-OFT` 97.1%, independent `π0.5` reproduction 97.5%). PolaRiS evaluations showed policies clustering tightly at 90–95% on LIBERO while spanning the full range on real robots. By contrast, long-horizon benchmarks remain far lower (`RoboCasa365` best baseline 20.0% across 300 tasks; one `BEHAVIOR-1K` challenge entry completed 22 of 50 tasks). Even when a simulator preserves ranking — `SimplerEnv` Visual Matching reached Pearson `r = 0.924` against real Google Robot evaluations (versus `0.308` for validation MSE) — it measures *relative ranking*, not commercial intervention rates.
3. **Failure-mode drift over multi-hour shifts:** Lab evaluations reset the scene between episodes and test isolated trials. Real factory and warehouse shifts accumulate thermal drift, battery depletion, gripper wear, packaging variation, lighting changes, and jammed totes/parts that single-episode tests hide.
4. **Vendor selection bias:** Most continuous-run and factory deployment numbers are published by the robot vendor without independent audit (`measured_by=vendor`, `independently_verified=no` in `data/capability_benchmarks.csv`). Vendors publish best runs (e.g., a single 13-hour espresso run or 20-hour shift) rather than fleet-wide distributions of interventions per operating hour.

## Evidence synthesis

A result counts as independently verified only if someone other than its authors ran or assessed the test. Academic papers reporting their own scores are marked “No”.

### Lab and real-world evaluation suites

| System / benchmark | Metric | Reported value | Measured by | Independently verified? | Forecasting use |
|---|---|---|---|---|---|
| Physical Intelligence `π0.5` (Apr 2025) | Physical Task Horizon (50% progress, 300+ unseen tasks) | 8 s | Vendor | No | Tracks rapid progress in *generality*, not repeated-task `MTBI` |
| Physical Intelligence `π0.7` (Apr 2026) | Physical Task Horizon | 39 s | Vendor | No | ~5× increase in 12 months |
| Physical Intelligence `π1` (Dec 2026) | Physical Task Horizon | ~420 s (~7 min) | Vendor | No | ~10× jump in 8 months; short-horizon `49.9` and long-horizon `9.8` successes/hr |
| `π*0.6` / RECAP (Nov 2025) | Continuous run (espresso / novel laundry) | 13 hr / 2 hr | Vendor | No | Strongest published evidence that on-robot RL cuts failure rates; headline best runs |
| `LIBERO` (`OpenVLA-OFT`, `π0.5`, `SmolVLA`) | 4-suite sim success rate | 86–97.5% | Academic / independent | Only `π0.5` (reproduced at 97.5%) | Saturated smoke test; not predictive of shift `MTBI` |
| `SimplerEnv` Visual Matching | Rank correlation vs. real Google Robot | Pearson `r = 0.924` | Academic (own paper) | No | Useful for ordering policies; not absolute reliability |
| `RoboCasa365` (best baseline) | 300-task long-horizon sim success | 20.0% | Academic (own paper) | No | Shows gap between saturated tabletop sim and long-horizon tasks |
| `RoboArena` (Jun 2025) | Distributed real-world pairwise evals | 600+ episodes (7 policies) | Independent | Yes | Highest-trust relative ranking of generalist policies; no `MTBI` or cost |

### Commercial pilot deployment reports & relative speed

| System / site | Metric | Value | Measured by | Independently verified? | Key caveat |
|---|---|---|---|---|---|
| Agility Digit, all sites (2026) | Cumulative operating hours | 65,000 hr | Vendor | No | Fleet total; no paid-vs-supervised split or intervention count |
| Agility Digit at GXO (Nov 2025) | Cumulative totes moved | 100,000 totes | Vendor | No | No intervention count or supervision ratio |
| Figure 02 at BMW Spartanburg (Nov 2025) | Runtime / implied throughput | 1,250+ hr / ~72 parts/hr | Vendor | No | 11 months, 90,000+ parts, 30,000+ vehicles; no intervention count |
| Figure 02 at BMW (May 2025) | Continuous run headline | 20 hr | Vendor | No | Single CEO-announced run; selection-bias risk |
| Figure Helix package sorting (Feb 2026) | Relative speed (1-hr uncut demo) | ~0.25× human (~4× slower) | Independent (Epoch AI) | Yes | >95% claimed accuracy on narrow task; no transfer demonstrated |
| Epoch AI synthesis (Feb 2026) | General autonomous manipulation speed | 0.10–0.33× human (3–10× slower) | Independent (Epoch AI) | Yes | Broad cross-task review |
| Warehouse humanoid tote-picking pilots (2026) | Relative speed (structured picks) | 0.40–0.60× human | Vendor / secondary | No | Unaudited; lower on unstructured picks |
| CATL battery connector humanoid (Feb 2026) | Task reliability (external ports) | 99% claimed | Vendor | No | Accessible ports; cited as vendor claim in Epoch AI Feb 2026 |

These speed observations directly anchor `causal.relative_speed_2026` in `assumptions.yaml` (`{low: 0.20, mode: 0.40, high: 0.60}`, `status: estimated`).

A few sources give both hours and interventions. [Pooling them](pooled-mtbi.md) does not settle `mtbi_2026`.

## Historical `MTBI` anchors (2022–2026)

Because **no audited `MTBI` or supervision-ratio time series exists**, the rows in `data/capability_benchmarks.csv` with `record_type=historical_anchor` are explicitly labelled `status=guess` and `measured_by=model_estimate`:

| Year | `MTBI` (hours) | Uncertainty range | Implied interventions / hr | Implied `H95` (hours) |
|---|---|---|---|---|
| 2022 | 0.15 | 0.05 – 0.50 | 6.7 (2.0 – 20.0) | ~0.008 (0.003 – 0.026) |
| 2024 | 0.50 | 0.10 – 2.0 | 2.0 (0.50 – 10.0) | ~0.026 (0.005 – 0.10) |
| 2025 | 1.2 | 0.30 – 5.0 | 0.83 (0.20 – 3.3) | ~0.061 (0.015 – 0.26) |
| 2026 | 2.0 | 0.50 – 8.0 | 0.50 (0.125 – 2.0) | ~0.10 (0.025 – 0.41) |

The 2026 prior matches `causal.mtbi_2026` (`{p10: 0.5, p90: 8.0}`) in `assumptions.yaml`. Reaching commercial parity across unattended shifts requires roughly a 15–80× rise from the 2026 median — explaining why `mtbi_annual_growth` (rank correlation `0.59` with 2035 `MTBI` and `−0.32` with US cost per useful hour) and `mtbi_ceiling` (`0.58`) sit at the top of the sensitivity ranking.
