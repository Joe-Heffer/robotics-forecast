# Decision record: which model supplies each forecast

Decided on 29 December 2026 for [issue 32](https://github.com/Joe-Heffer/robotics-forecast/issues/32). It applies the [decision rule](decision-rule.md), which was written before any backtest was run. `src/robotics_forecast/decision.py` holds the same choices, and tests check that this table, the code and the backtests agree.

* **The full causal model does not supply either required output.** It has no backtest, so the rule excludes it. Matching it to history does not change that, because the history is too short to test it or to pin down its inputs.
* **Humanoid shipments move from the trend line to the cost and supply model.** This is rung 2, run with `simulate --model causal --supply-only`. The 2030 median falls from 293,000 to 251,000, and the 80% range narrows from 104,000–813,000 to 120,000–447,000.
* **Industrial installations stay with the trend line.**
* **The full causal model supplies only what no simpler model can,** such as `MTBI`, cost per useful hour and paid hours. Those figures are untested illustrations.

## Decision

| Output | Horizon | Rule picks | Default | Reason |
|---|---|---|---|---|
| Humanoid shipments | 1 year | cost and supply | cost and supply | Follows the rule |
| Humanoid shipments | 3 years | cost and supply | cost and supply | Follows the rule |
| Humanoid shipments | 5 years | no change | cost and supply | **Departs from the rule**, see below |
| Humanoid shipments | 8 years | cost and supply | cost and supply | Follows the rule |
| Industrial installations | 1 year | cost and supply | trend line | Same figures |
| Industrial installations | 3 years | cost and supply | trend line | Same figures |
| Industrial installations | 5 years | no change | trend line | **Departs from the rule**, see below |
| Industrial installations | 8 years | cost and supply | trend line | Same figures |
| Humanoid production cost | 1 year | trend line | cost and supply | No trend line exists |
| Humanoid production cost | 3 years | trend line | cost and supply | No trend line exists |
| Humanoid production cost | 5 years | cost and supply | cost and supply | Follows the rule |
| Humanoid production cost | 8 years | cost and supply | cost and supply | Follows the rule |
| Capability, cost of use and V1 | 1 year | no test | full causal | Only model with this output |
| Capability, cost of use and V1 | 3 years | no test | full causal | Only model with this output |
| Capability, cost of use and V1 | 5 years | no test | full causal | Only model with this output |
| Capability, cost of use and V1 | 8 years | no test | full causal | Only model with this output |

The first year is 2027. Years between the tested horizons use the same model as the rest of the series.

### Departures from the rule

* **Humanoids at 5 years.** Rung 2 cut the error against no change by 25% but won in only two of four domains, so the rule keeps no change. Using it would put 2031 at about 56,000, below the medians either side. One model therefore covers the whole path. At 5 years rung 2 beat the trend line in all four domains, with half the error.
* **Industrial robots.** The cost and supply model copies the trend line for this series, so the two give the same figures and the simpler one stays. At 5 years the rule picks no change on the average of four domains. On industrial robots alone, the trend line’s error there is 22% lower than no change, over three separate windows.

### Reasons to doubt the switch

* **The win rests mostly on running totals.** Three of the four volume series are totals or fleets, and humanoid shipments are yearly sales. On industrial robots, rung 2 is 0% to 2% better than the trend line. On yearly solar additions it was 10% worse at 1 year and 10% to 21% better later. That solar check was made after seeing the results, so it does not override the rule.
* **The tested model is not quite the one used.** The backtests used a fitted trend for demand. The forward run uses guessed growth in other uses, plus demand from payback for the 7% or so that go to V1 uses.
* **The range was too narrow, and has been widened.** In backtests at 5 years, rung 2’s 80% range held the outcome in 93% of industrial robot forecasts, 36% for solar thermal power, 19% for solar panels and none for fuel-cell cars. The trend line did no better, at 93%, 27%, 12% and none. The published range is now [at least as wide as past errors](backtest-results.md#correcting-the-ranges). That barely moves the far tail in 2030, because supply limits cap the fast runs. The published model still gives about a 0.1% chance of more than 890,000 humanoids in 2030. The logged judgement (F14) is 10%, and is the safer figure.

To go back to the trend line, change `DEFAULT` in `decision.py`, this table and the tests that name the default.

## History match

`robotics-forecast fit` matches the full causal model to evidence public by the cutoff, 29 December 2026. An earlier cutoff is refused, because the model starts from figures for January to September 2026. Targets and errors are in the `fit` section of `assumptions.yaml`.

**The model starts in 2026, so it cannot be run over 2022 to 2025.** The match uses what each run implies about 2025 and 2026.

**Prior check.** 0.6% of runs are rejected as absurd, nearly all for an `MTBI` above a year of non-stop work. The limits were set after seeing the model’s percentiles.

| Target | Observed | Model before (10%, 50%, 90%) | Model after | Effective runs, alone |
|---|---|---|---|---|
| Growth in humanoid shipments, 2025 to 2026 | 3.5× | 1.5, 2.0, 2.8 | 1.8, 2.3, 3.1 | 78% |
| Humanoids that would pay back, 2026 (thousands) | at most 3.0 | 0, 0, 0.1 | 0, 0, 0.1 | 100% |
| Fixed arms for V1 tasks, China (thousands) | at most 354 | 2.9, 15, 68 | 2.8, 14, 60 | 100% |
| Fixed arms for V1 tasks, US (thousands) | at most 38 | 1.1, 4.7, 19 | 1.1, 4.5, 17 | 98% |
| Fixed arms for V1 tasks, Europe (thousands) | at most 73 | 2.2, 9.0, 37 | 2.2, 8.7, 33 | 98% |

Together they leave 38,166 effective runs of 50,000.

**The model struggles to explain 2026.** Extended back one year, only 3% of runs grow as fast as shipments did. Either growth has already begun to slow sharply, as the model assumes, or `other_use_growth` is too low. Past series favour the first: [growth after a surge](causal-results.md#growth-after-a-surge) usually falls to about a third. The match assumes a steadier fade, which is one more reason not to use the fitted runs by default.

### Before and after

| Result (10%, 50%, 90%) | Before | After |
|---|---|---|
| Humanoid shipments, 2027 (thousands) | 63, 87, 111 | 68, 94, 114 |
| Humanoid shipments, 2030 | 126, 243, 413 | 156, 277, 447 |
| Humanoid shipments, 2035 | 347, 959, 2,756 | 465, 1,205, 3,368 |
| Paid hours, 2035 (millions) | 142, 1,448, 7,216 | 109, 1,179, 6,206 |
| US cost per useful hour, 2035 (US$) | 7.0, 12, 28 | 6.9, 12, 28 |
| `MTBI`, 2035 (hours) | 9, 107, 1,037 | 9, 104, 989 |

### The fitted runs are not the default

* **One figure does nearly all the work.** The 2025 total is an estimate from a secondary source, and the 2026 total comes from a different tracker.
* **The size of the shift is set by a guess.** With the assumed errors halved, the 2035 median is 1,600,000. With them doubled, it is 1,024,000.
* **The fitted version has no backtest either.**

Use `simulate --model causal --fit` as a sensitivity test. Matching would raise the published cost and supply forecast too, from 251,000 to 291,000 in 2030.

### What history says about the inputs

| Input | Before (10%, 50%, 90%) | After | Width kept |
|---|---|---|---|
| `other_use_growth` | 0.23, 0.45, 0.67 | 0.31, 0.52, 0.71 | 92% |
| `other_use_price_elasticity` | 0.30, 0.67, 1.51 | 0.34, 0.79, 1.76 | 117% |

These two move by a distance of 0.1 or more. Both shift upwards, and neither is narrowed much. **The other 41 uncertain inputs are left as judgement,** including everything on reliability, cost of use, adoption and supply. `robotics-forecast fit` lists them all.

### Evidence left out

* **Past `MTBI`.** The figures for 2022 to 2025 are this project’s own guesses, and fitting to them would add no evidence. As a what-if, they raise the 2035 median from 104 to 126 hours and leave shipments unchanged.
* **Long runs reported by vendors,** such as 20 hours at BMW. They are the best of many, and the reports do not say whether anyone stepped in.
* **Prices.** No series exists for one robot. The two parts-cost estimates cover different robots, and they already set the range for `humanoid_cost_2026`.
* **Industrial installations as a series.** The model copies them from the trend line.
* **Vendor operating hours.** The 65,000 hours claimed for Digit are a floor far below the 11 million paid hours in the median run for 2026.

## Who uses this

* **Forecast log (issue 19).** `robotics-forecast propose` marks the default model for each question. Every model is still logged and scored.
* **Website.** The headline and chart read the choice from `decision.py`.
* **Scenarios (`scenarios/`).** Use unfitted runs of the full causal model, because they need its paid hours and capability. Headline shipments come from the cost and supply model, and scenario probabilities are untested.

## When to revisit

* Counterpoint publishes 2026 and then 2027 totals. That gives the first test of each model’s growth.
* A backtest changes. A test fails if the rule’s picks no longer match this table.
* Anyone publishes interventions and hours from a working site.
