# Causal model: first results

These results come from the first version of the [causal model](causal-model.md#implementation), run on 29 December 2026 with seed 42 and the [sourced inputs](empirical-data.md) added that day. Most inputs are guesses, so read them as consequences of the assumptions. They have not been tested against outcomes.

## Decision

**The full causal model does not supply the published forecasts.** It has no backtest on either required output. The [decision record](decision-record.md) names the model used for each output, and the results below are for the full causal model.

## Forecast

| Result (10%, 50%, 90%) | 2030 | 2035 |
|---|---|---|
| Humanoid shipments, all uses, thousands | 125, 243, 413 | 342, 951, 2,737 |
| Trend line, same series | 104, 293, 813 | 124, 959, 7,424 |

The causal range is narrower than the trend line’s because supply limits cap the fast runs. That is a disagreement between models and no sign that the causal model is more accurate.

* **Total shipments are mostly outside V1.** Humanoids for V1 uses in the three regions are about 7% of the total in the median run in 2030, and 11% in 2035.
* **Economic parity comes first in the US and Europe.** By 2030, a humanoid handling totes pays back within 24 months in 75% of runs in the US and 76% in Europe, but 4% in China. By 2035 the figure for China is 37%.
* **Mobile manipulators are slightly ahead of humanoids.** By 2028 they reach 24 months on tote handling in 46% of US runs, against 38% for humanoids, although both pass half in the same year. The table gives the first year in which at least half of runs reach 24 months, from `robotics-forecast parity`. No mobile robot gets there in China by 2035.

  | Task | US, mobile manipulator | US, humanoid | Europe, mobile manipulator | Europe, humanoid |
  |---|---|---|---|---|
  | Tote handling | 2029 | 2029 | 2029 | 2029 |
  | Palletising | 2029 | 2029 | 2029 | 2029 |
  | Machine tending | 2029 | 2029 | 2029 | 2029 |
  | Kitting and assembly | 2030 | 2030 | 2030 | 2030 |

* **Kitting and assembly come last.** In the US in 2030, 51% of runs reach 24 months for that work, against 69% to 75% for the other three groups.
* **Supply limits bind in most runs from 2028.** Assembly is the most common limit until 2031, and hands after that. Capacity figures for hands and roller screws are guesses.

## What each part adds

A part counts as material if removing or adding it moves humanoid shipments or paid hours, in 2030 or 2035, by a Kolmogorov–Smirnov distance of 0.1 or more. The scale runs from 0 (same distribution) to 1 (no overlap). The threshold was chosen during development, after seeing early medians for the capital loop and before measuring any distance.

| Change | Shipments | Paid hours | Material? |
|---|---|---|---|
| No supply limits | 0.28 | 0.17 | Yes |
| No cost loop | 0.19 | 0.10 | Yes |
| Supply only (capability held at 2026) | 0.10 | 0.73 | Yes, for paid hours |
| Capital loop in place of the random slump | 0.09 | 0.03 | No |
| No data loop | 0.01 | 0.06 | No |
| Cost time trend | 0.03 | 0.02 | No |
| No slump | 0.05 | 0.02 | No |
| Robot import ban and component export controls together | 0.02 | 0.10 | Borderline, for paid hours |
| Any other policy regime | up to 0.02 | up to 0.08 | No |

* **Capital:** the random slump stays the default, because the loop does not pass the test.
* **Data loop:** it does not pass either. It stays on because the comparison between rival models needs it. Its strength is a guess whose range includes zero.
* **Cost time trend:** crediting part of past cost falls to time lowers median shipments by 3% in 2030 and 4% in 2035, and paid hours by 3% and 4%. It is off by default. It halves the effect of extra output on 2035 shipments. See [the evidence](cost-time-trend.md).
* **Export controls:** withholding China’s components alone changes almost nothing, because buyers in the US and Europe switch to robots made in China. Combined with a ban on those robots, it cuts US deliveries to 2035 by 37% and European ones by 57%. The median year in which deliveries pass 10,000 is one year later in the US and two in Europe. The largest regional shift is 0.28, against 0.15 for the import ban alone. This rests on a guess about China’s share of components (50% of reducers and roller screws, 80% of hands). At 50% for all three, controls add little to the ban. At 95%, they cut deliveries in both regions by about 90%.
* **Component tariffs:** left out. A test that raised US and European production costs by 30%, equal to a 50% duty on components worth 60% of cost, moved no region’s deliveries by more than 5% (distance 0.015).
* **Policy:** regimes change where robots go more than how many are made. Barring robots made in China cuts US deliveries to 2035 by 16% and European ones by 39%, and raises China’s share from 57% to 65%. Late certification delays the median year in which China passes 10,000 a year from 2029 to 2030.

## Which inputs matter most

Rank correlation with the result, from `robotics-forecast sensitivity`:

| Result | Inputs that matter most |
|---|---|
| Humanoid shipments, 2035 | Growth in other uses (0.59), growth limit for components (0.27) |
| Paid autonomous hours, 2035 | Adoption without imitation (0.37), work available (0.29), yearly `MTBI` growth (0.26), integration cost (−0.25) |
| US cost per useful hour, 2035 | Scheduled hours (−0.33), yearly `MTBI` growth (−0.32), 2026 production cost (0.32) |
| `MTBI`, 2035 | Yearly growth (0.59), ceiling (0.58) |

Growth in other uses lowers V1 hours because those humanoids compete for the same parts. Better evidence would help most on other uses, component expansion, and `MTBI` over time. The rankings depend on the ranges given to each guess, and inputs with a single fixed value cannot appear. Those include the size of each task group, wages and tariffs. `sensitivity --fixed` tests them by moving each one 10%. See the [ranking by year](backtest-results.md#which-inputs-to-research-first).

## Check against history

Matching the model to 2025 and 2026 leaves 34 of 36 uncertain inputs as judgement. It raises the 2035 shipment median from 955,000 to 1,217,000, on the strength of one estimated figure for 2025. The fitted runs are not the default. See the [history match](decision-record.md#history-match).

In most runs the economics call for almost no humanoids in 2026. The model therefore treats that year’s deliveries as pilots bought for other reasons.

## Known faults

* 2026 has to be imposed, because payback does not explain it.
* Extended back a year, the model explains growth from 2025 to 2026 in only 3% of runs.
* Reliability has [too little published evidence](pooled-mtbi.md) to replace a guess, and it drives both cost and capability.
* Wages in China are an average for production staff. Large factories on the coast pay more, so parity there may come sooner.
* The model leaves out Japan and South Korea as makers.
* Fixed arms in China pay back within 24 months in under 1% of runs, although China installs more industrial robots than any other country. The model charges the same integration cost in every region, which is probably too high for China. This would also delay parity there for mobile robots.
* The US tariff on robots made in China comes from one unofficial source.
* Total employment is sourced, but the split by task is a guess.
