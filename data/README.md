# Empirical datasets (`data/`)

All files in this directory are validated automatically by `uv run robotics-forecast validate` and GitHub Actions CI (`assumptions.validate_all_datasets()`). Every row requires a valid `region` (when indexed by region), epistemic `status` (`measured` | `estimated` | `guess`), `source_type` (`primary` | `secondary`), ISO `retrieved_on` date, and `http(s)` source URL. Rows with the wrong number of fields and duplicate rows are rejected.

## Files

| File | Scope | Key columns | Linked issue / docs |
|---|---|---|---|
| `observations.csv` | Headline anchor time series referenced directly from `assumptions.yaml` via `data_ref` | `series, period, region, value, unit, status, source_type, retrieved_on, note, source` | #11, #2 |
| `labor_market.csv` | Regional fully loaded wages (China, US, EU-27 vs IFR Europe), shift hours, addressable workers across 4 V1 task clusters with physical requirements, and buyer payback/integration benchmarks | `metric, region, sector, task_cluster, value, low, high, unit, period, status, source_type, retrieved_on, physical_requirements, note, source` | #8, [empirical-data.md](../docs/empirical-data.md) |
| `deployments.csv` | Harmonised regional deployment series separating industrial robots, cobots, logistics service robots (AMRs), mobile manipulators, and humanoids (`production_installed`, `all_shipments`, `v1_manufacturing_logistics`, `paid_production_v1`, `pilot_demo_other`) | `series, form_factor, deployment_tier, region, period, value, low, high, unit, status, source_type, retrieved_on, note, source` | #8, [empirical-data.md](../docs/empirical-data.md) |
| `component_bom.csv` | Component-level BOM costs across form factors, Wright's law learning-rate ranges, and substitution options with cost penalties | `component, form_factor, units_per_robot, unit_cost_usd, low_usd, high_usd, bom_share_pct, learning_rate_pct, learning_rate_low, learning_rate_high, substitute_component, substitution_cost_penalty_pct, period, region, status, source_type, retrieved_on, note, source` | #9, [empirical-data.md](../docs/empirical-data.md) |
| `supply_chain_capacity.csv` | Global/regional manufacturing capacity, humanoid-equivalent ceilings, `shared` vs `dedicated` designation, regional shares, lead times, expansion rates, and substitution notes | `component, region, capacity_type, annual_component_capacity, humanoid_equiv_ceiling, low_ceiling, high_ceiling, china_share_pct, japan_share_pct, us_europe_share_pct, lead_time_months_china, lead_time_months_west, annual_expansion_rate_pct, capex_per_unit_capacity_usd, period, status, source_type, retrieved_on, substitution_note, source` | #9, [empirical-data.md](../docs/empirical-data.md) |
| `capability_benchmarks.csv` | Lab benchmarks, real-world evals, commercial pilot reports, and 2022–2026 `MTBI`/intervention historical anchors, recording `measured_by` and `independently_verified` | `record_type, system_or_model, benchmark_or_site, task_cluster, metric, value, low, high, unit, period, measured_by, independently_verified, status, source_type, retrieved_on, note, source` | #10, [capability-benchmarks.md](../docs/capability-benchmarks.md) |
| `interventions.csv` | Robot operating hours and interventions by site, with who counted them. `use` is `main` for manipulation and `check` for inspection robots | `system, site, robot_type, task_cluster, period, hours, interventions, measured_by, independently_verified, use, status, source_type, retrieved_on, note, source` | #56, [pooled-mtbi.md](../docs/pooled-mtbi.md) |
| `sdl_observations.csv` | Primary-sourced self-driving laboratory (SDL) observations across UK, US, China and Canada, tracking the North Star triad, autonomy levels (hardware 0–3, software 0–5), validation levels (E0–E3), and explicit `not_reported` gaps | `system, organisation, country, field, period, metric, value, unit, bound, validation_level, hardware_level, software_level, status, evidence_type, source_type, retrieved_on, note, source` | #6, #22, [self-driving-labs.md](../docs/self-driving-labs.md) |
| `sdl_economics.csv` | Wet-lab researcher compensation (BLS May 2025), SDL cell capex, analytical instrument utilisation, reagent costs, and discovery-value ROI benchmarks | `metric, region, sector, value, low, high, unit, period, status, source_type, retrieved_on, note, source` | #6, #22, [self-driving-labs.md](../docs/self-driving-labs.md) |

## Boundaries and accounting rules

Per [docs/causal-model.md](../docs/causal-model.md#scope-of-v1):

- **`china`**: Mainland China only (excludes Hong Kong, Macau, Taiwan).
- **`us`**: United States only (not IFR "Americas").
- **`europe`**: IFR Europe grouping (includes UK, Switzerland, Norway, Türkiye, and Russia in addition to the EU).
- **`eu`**: EU-27 only — kept explicitly distinct from `europe`. Do not treat `eu` rows as `europe` without an adjustment.
- **`amr` vs `mobile_manipulator`**: IFR Service Robots transport & logistics figures (`amr`) are supplier-survey shipments of mobile platforms and are **not** directly additive with IFR `industrial` installations or equivalent to armed `mobile_manipulator` units.
- **No copyrighted tables**: Only individual cited figures and derived estimates are stored.

## Open data gaps

- `component_bom.csv` mixes sources, so component costs do not sum to `total_bom` and `bom_share_pct` does not equal count × unit cost ÷ total.
- No audited `MTBI`, `H95`, or supervision-ratio time series exists.
- No vendor publishes an audited split between paid commercial production humanoids and unpaid/internal/subsidised pilots.
- Regional breakdown of Counterpoint's V1 manufacturing/logistics humanoid share is unpublished.
- Exact task-level headcount for China and non-EU IFR Europe remains an order-of-magnitude `guess`.
- No published census counts mobile manipulators under the V1 torso/arm definition.
- `sdl_observations.csv` captures widespread under-reporting: no published SDL baseline exists yet for cost per validated experiment, validated experiments per week per FTE (including support staff), or `Lab MTBI` from counted unplanned interventions.
