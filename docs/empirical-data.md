# Empirical data foundation (issues #8 and #9)

This document summarises the demand, deployment, BOM, and supply-chain datasets under [`data/`](../data/README.md) and documents how they anchor `assumptions.yaml`.

## Sensitivity-led prioritisation

Per Epic #2's phasing, empirical collection targeted the highest-leverage parameters identified by `uv run robotics-forecast sensitivity` on the causal model:

1. **Capability (#10):** `mtbi_annual_growth` (`0.59`), `mtbi_ceiling` (`0.58`), `monitoring_half_mtbi` (`0.27`), `mtbi_2026` (`0.27`), `relative_speed_limit` (`0.21`). See [capability-benchmarks.md](capability-benchmarks.md).
2. **Demand, labour and deployment (#8):** `other_use_growth` (`0.60`), `adoption_external` (`0.38`), `scheduled_hours` (`0.33`), `addressable_scale` (`0.29`), `integration_cost` (`0.28`), `service_life` (`0.19`), `payback_limit` (`0.09`), plus fixed regional `wage`, `supervisor_wage_factor` and `addressable_workers`.
3. **Supply chain and BOM (#9):** `humanoid_cost_2026` (`0.32`), `component_growth_limit` (`0.27`), `assembly_growth_limit` (`0.17`), `learning_rate` (`0.16`), `component_capacity_2026` (`0.01–0.10`).

Figures are the largest rank correlation with any reported result, after the changes to inputs described here.

## Regional definitions and comparable figures

This addresses the open question in [causal-model.md](causal-model.md#open-questions): *"Which regional figures exist for China, the US and Europe on the boundaries above?"*

| Region | Boundary rule | Primary wage source | Primary deployment source | Caveat |
|---|---|---|---|---|
| **US** (`us`) | United States only (not IFR "Americas") | BLS ECEC Table 4 (Sept 2026) | IFR *World Robotics 2026* (38,428 installs; density 323/10k) | Shop-floor production & material moving (`$38.66/hr`) is well below all-manufacturing (`$48.92/hr`) and transport/warehousing (`$50.27/hr`) |
| **Europe** (`europe`) | IFR Europe (EU-27 + UK, Switzerland, Norway, Türkiye, Russia) | Eurostat 2025 EU-27 (`€34.9/hr` whole economy; 24.8% non-wage) adjusted down ~12% | IFR *World Robotics 2026* (73,054 installs, −14% YoY) | Eurostat publishes **EU-27 only** (`eu`), not IFR Europe; `data/labor_market.csv` and `data/deployments.csv` keep `eu` and `europe` separate |
| **China** (`china`) | Mainland China only (excl. HK, Macau, Taiwan) | NBS 2025 production staff (`79,182 CNY` mfg; `80,739 CNY` all above-scale) × 1.30 on-costs / 2,300 hr | IFR *World Robotics 2026* (354,226 installs, 59% global; domestic brands 55%) | Coastal/foreign-invested plants pay more (`95,088 CNY` production staff). IFR density (193/10k) now uses NBS National Economic Census employment |

### Non-additivity of shipment and installation series

- **IFR industrial installations (`603,307` in 2025, stock `5,079,078`)** and **IFR professional service robots (`~250,000` total, `117,000` transport/logistics AMRs)** come from different methodologies (install census vs. 238-supplier survey). They **cannot be added together**.
- **Counterpoint humanoid shipments (`>38,000` Jan–Sep 2026)** include all uses; H1 2026 was 13% intelligent manufacturing + 5% warehousing/logistics (**18% V1**, **82% other uses**). No vendor publishes an audited split between paid commercial production and unpaid/internal/subsidised pilots (`paid_share_2026` remains a wide `guess`: `0.10–0.60`).

## Regional labour, task clusters, and buyer economics (`data/labor_market.csv`)

| Task cluster | Physical requirements | US (`k` FTE) | Europe (`k` FTE) | China (`k` FTE) |
|---|---|---|---|---|
| `tote_handling` | Low–medium dexterity; 5–20 kg; medium precision | 1,450 | 2,100 | 6,500 |
| `palletising` | Low dexterity; 15–30 kg; low–medium precision | 550 | 850 | 2,600 |
| `machine_tending` | Medium dexterity; 2–25 kg; high precision | 930 | 2,300 | 8,500 |
| `kitting_assembly` | High dexterity; 0.1–10 kg; high precision; variable | 2,100 | 5,800 | 22,000 |

US figures anchor to BLS OEWS May 2025 occupations (`SOC 53-7062`, `53-7064`, `51-9111`, `51-2090`). Europe scales from Eurostat SBS 2024 EU-27 industry employment (33.6M) with non-EU IFR Europe adjustment. The sources give total employment only. The split by task is judgement, so all of these figures are labelled `guess`, and those for Europe and China are orders of magnitude.

Key derived parameters in `assumptions.yaml`:
- `wage` (most likely values. Each now has the range in `labor_market.csv`): China `$6.4/hr`, US `$41.5/hr`, Europe `$35.0/hr` (the US figure was `$48.0`, an average for all workers. It now covers production and material moving, plus turnover overhead). Europe is €33.9 (EU industry, 2024) × 1.041 × 1.13 $/€, less a guessed 12%.
- `supervisor_wage_factor`: `1.35` (BLS ECEC manufacturing IMR technician `$52.33/hr` ÷ production/material moving `$38.66/hr`).
- `scheduled_hours`: `{low: 40, mode: 80, high: 140}` hrs/week (1-, 2-, 3-shift utilisation), a `guess`.
- `integration_cost`: `{p10: $10k, p90: $60k}` per mobile robot (vs. `$110k` fixed-arm cell), a `guess`. The source gives 50–100% of hardware cost and no figure per robot. Both are US figures, multiplied by `integration_cost_factor` (China 0.35, US 1, Europe 0.85), also a `guess` with no source.
- `payback_limit`: `{low: 15, mode: 24, high: 36}` months (commercial AMR benchmark 18–36 mo; fixed automation 24–60 mo).

## Component BOM, supply ceilings, and substitution (`data/component_bom.csv`, `data/supply_chain_capacity.csv`)

### Bill of materials & Wright's law

- **Total humanoid BOM:** Bank of America Institute (Mar 2026) estimates **~$35,000** for a China supply-chain unit; Morgan Stanley (Feb 2025) estimates **~$55,000** for a Tesla Optimus Gen 2-class teardown (actuators ~48–56%, hands ~$9,500/pair, battery ~$450). X.PIN's 2026 Chinese component split attributes ~21% to reducers, ~19% to motors, ~19% to screws, ~14% to sensors, and ~12% to controllers.
- **The rows do not sum to the total.** Unit costs, counts and shares come from different sources. For harmonic reducers, roller screws and motors, count × unit cost at the low Chinese prices listed gives about 3%, 2% and 10% of a $35,000 unit, against published shares of 14%, 19% and 19%. Use the `total_bom` rows for cost, as the model does.
- **Learning rate (`learning_rate`):** Triangular `{low: 5%, mode: 15%, high: 25%}` per doubling of cumulative output, spanning mature industrial automation (~10–15%) to Li-ion batteries and solar PV (~18–23%). Part of this may be due to time and not output. See [cost time trend](cost-time-trend.md).

### Supply ceilings and shared vs. dedicated capacity

Anchored primarily to **Epoch AI (Apr 2026)** ([How fast could robot production scale up?](https://epoch.ai/blog/how-fast-could-robot-production-scale-up)):

| Component | Capacity type | Gross humanoid ceiling (units/yr) | Net 2026 model range (`k` sets/yr) | Lead time (China / West) | Substitution pathway |
|---|---|---|---|---|---|
| Planetary reducers | `shared` | 500,000 | 150–450 (combined reducers) | 12 / 24 mo | Shares load with cycloidal/harmonic |
| Cycloidal / RV reducers | `shared` | 500,000 | (in combined reducers) | 12 / 24 mo | Planetary reducers in lighter joints |
| Harmonic reducers | `shared` | 1,000,000 | (in combined reducers) | 12 / 24 mo | Planetary reducers (backlash/mass penalty) |
| Planetary roller screws | `shared` | 1,500,000 | 100–450 | 12 / 24 mo | Ball screws or rotary actuators (mass/life penalty) |
| Dexterous hands | `dedicated` | 150,000 pairs (est.) | 70–300 | 9 / 18 mo | Parallel/suction grippers (−75% cost; sufficient for tote/pallet) |
| Torque sensors / encoders | `shared` | 1,250,000 each | Non-binding (2026–2028) | 9 / 18 mo | Motor-current sensing / magnetic encoders |
| Servo motors | `shared` | 4,545,000 | 450–1,800 | 6 / 18 mo | Standard industrial servos. China makes nearly 95% of permanent magnets |
| Controllers | `shared` | 3,750,000 | Non-binding (2026–2028) | 6 / 12–18 mo | Standard industrial servos |
| Final assembly | `dedicated` | 70,000–160,000 | 70–160 | 6–9 / 24+ mo (6–10 retrofit) | Auto-plant retrofitting in West |

**Which other parts could bind?**

* **Motors and magnets** are now in the model. They almost never limit world output, but they bind first for makers outside China if China withholds components.
* **Batteries** are left out. Even the low ceiling, 100 million humanoids a year, is about 40 times the 2035 shipments in a fast run (90% point).
* **Sensors and controllers** are left out. Their gross ceilings of 1.25 and 3.75 million are above median shipments in 2035. A fast run would need sensor output to grow about 2.2-fold in nine years, against the 40% a year in `supply_chain_capacity.csv`.
* **AI chips and memory** are left out because no figure for robots was found. Press reports describe tight memory supply and low priority for robot chips at foundries, so this is a gap.

**Substitution is a cost/capability penalty, not always a hard wall.** Treating reducers, roller screws, or dexterous hands as strictly non-substitutable understates potential supply during a demand shock. Chinese entrants (Shuanglin, Wuzhou Xinchun, Xinjian Transmission, Leaderdrive, Zhejiang Laifu) are already cutting unit prices sharply and expanding lines (Epoch AI baseline floor: 2× reducer capacity by 2028, 4× by 2030, i.e., ~41%/yr; up to 10–30× under a demand shock).

## Leading bottleneck indicators coverage

All four leading bottleneck indicators in [docs/README.md](README.md#3-leading-bottleneck-indicators) now have sourced anchor records:

1. **Unit production cost at volume:** `data/component_bom.csv` + `data/observations.csv` (`humanoid_bom_china`) + `causal.humanoid_cost_2026`.
2. **Binding component supply ceiling:** `data/supply_chain_capacity.csv` + `data/observations.csv` (`humanoid_reducer_ceiling`) + `causal.component_capacity_2026`.
3. **Supervision ratio baseline:** Explicitly documented as **unpublished** in `docs/capability-benchmarks.md` and `data/capability_benchmarks.csv`; retained as wide prior `causal.monitoring_half_mtbi`.
4. **Commercial payback inputs:** `data/labor_market.csv` + `causal.wage`, `causal.supervisor_wage_factor`, `causal.scheduled_hours`, `causal.integration_cost`, `causal.payback_limit`.

## Remaining empirical gaps

- Paid vs. pilot/demo humanoid deployments (no audited vendor reporting).
- Regional breakdown of Counterpoint's V1 humanoid shipments (China/US/Europe/RoW).
- Independent, audited `MTBI`, `H95`, and supervision-ratio measurements.
- Non-V1 ("other uses") humanoid demand growth (`other_use_growth`, highest leverage on 2035 total shipments).
- Exact task-level employment splits for China and non-EU IFR Europe.
- Formal Counterpoint wheeled-humanoid inclusion rule and IFR humanoid classification.
