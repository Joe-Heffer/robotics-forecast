# Causal model: first results

These results come from the first version of the [causal model](causal-model.md#implementation), run on 29 December 2026 with seed 42 and the [sourced inputs](empirical-data.md) added that day. Most inputs are guesses, so read them as consequences of the assumptions. They have not been tested against outcomes.

## Decision

**The full causal model does not supply the published forecasts.** It has no backtest on either required output. The [decision record](decision-record.md) names the model used for each output, and the results below are for the full causal model.

## Forecast

| Result (10%, 50%, 90%) | 2030 | 2035 |
|---|---|---|
| Humanoid shipments, all uses, thousands | 125, 243, 413 | 347, 959, 2,756 |
| Trend line, same series | 104, 293, 813 | 124, 959, 7,424 |

The causal range is narrower than the trend line’s because supply limits cap the fast runs. That is a disagreement between models and no sign that the causal model is more accurate.

* **Total shipments are mostly outside V1.** Humanoids for V1 uses in the three regions are about 7% of the total in the median run in 2030, and 11% in 2035. `simulate --model causal` now prints the two parts separately. In the median run, factories and warehouses take 18,000 humanoids in 2030 and 112,000 in 2035, and other uses take 209,000 and 727,000.
* **Economic parity comes first in the US and Europe.** By 2030, a humanoid handling totes pays back within 24 months in 73% of runs in the US and 76% in Europe, but 12% in China. By 2035 the figure for China is 62%.
* **Mobile manipulators are slightly ahead of humanoids.** By 2028 they reach 24 months on tote handling in 44% of US runs, against 36% for humanoids, although both pass half in the same year. The table gives the first year in which at least half of runs reach 24 months, from `robotics-forecast parity`. In China, mobile robots get there in 2034 or 2035, depending on the task.

  | Task | US, mobile manipulator | US, humanoid | Europe, mobile manipulator | Europe, humanoid |
  |---|---|---|---|---|
  | Tote handling | 2029 | 2029 | 2029 | 2029 |
  | Palletising | 2029 | 2029 | 2029 | 2029 |
  | Machine tending | 2029 | 2029 | 2029 | 2029 |
  | Kitting and assembly | 2030 | 2031 | 2030 | 2030 |

* **Kitting and assembly come last.** In the US in 2030, 50% of humanoid runs reach 24 months for that work, against 68% to 73% for the other three groups.
* **Supply limits bind in most runs from 2028.** Assembly is the most common limit until 2031, and hands after that. Capacity figures for hands and roller screws are guesses.

## What each part adds

A part counts as material if removing or adding it moves humanoid shipments or paid hours, in 2030 or 2035, by a Kolmogorov–Smirnov distance of 0.1 or more. The scale runs from 0 (same distribution) to 1 (no overlap). The threshold was chosen during development, after seeing early medians for the capital loop and before measuring any distance.

| Change | Shipments | Paid hours | Material? |
|---|---|---|---|
| No supply limits | 0.29 | 0.18 | Yes |
| No cost loop | 0.20 | 0.12 | Yes |
| Supply only (capability held at 2026) | 0.10 | 0.74 | Yes, for paid hours |
| Capital loop in place of the random slump | 0.09 | 0.03 | No |
| No data loop | 0.02 | 0.06 | No |
| Cost time trend | 0.04 | 0.02 | No |
| No slump | 0.05 | 0.03 | No |
| Robot import ban and component export controls together | 0.05 | 0.15 | Yes, for paid hours |
| Any other policy regime | up to 0.02 | up to 0.08 | No |

* **Capital:** the random slump stays the default, because the loop does not pass the test.
* **Data loop:** it does not pass either. It stays on because the comparison between rival models needs it. Its strength is a guess whose range includes zero.
* **Cost time trend:** crediting part of past cost falls to time lowers median shipments by 4% in 2030 and 2035, and paid hours by 4% and 6%. It is off by default. It halves the effect of extra output on 2035 shipments. See [the evidence](cost-time-trend.md).
* **Export controls:** withholding China’s components alone changes little, because buyers in the US and Europe switch to robots made in China. Combined with a ban on those robots, it cuts US deliveries to 2035 by 71% and European ones by 81%, and neither passes 10,000 a year in the median. The largest regional shift is 0.51, against 0.15 for the import ban alone. Magnets cause this. China makes nearly 95% of permanent magnets, so the model’s motor limit binds first outside China. If its share were 80% or less, hands would bind first and the cuts would be 39% and 57%. The result assumes that no other magnet plants are built for robots and that motors without rare earths are not used.
* **Component tariffs:** left out. A test that raised US and European production costs by 30%, equal to a 50% duty on components worth 60% of cost, moved no region’s deliveries by more than 6% (distance 0.02).
* **Policy:** regimes change where robots go more than how many are made. Barring robots made in China cuts US deliveries to 2035 by 17% and European ones by 41%, and raises China’s share from 60% to 67%. Late certification delays the median year in which China passes 10,000 a year from 2029 to 2030.

## Which inputs matter most

Rank correlation with the result, from `robotics-forecast sensitivity`:

| Result | Inputs that matter most |
|---|---|
| Humanoid shipments, 2035 | Growth in other uses (0.57), growth limit for components (0.27) |
| Paid autonomous hours, 2035 | Adoption without imitation (0.37), work available (0.30), yearly `MTBI` growth (0.26), growth in other uses (−0.24) |
| US cost per useful hour, 2035 | 2026 production cost (0.33), yearly `MTBI` growth (−0.31), scheduled hours (−0.30) |
| `MTBI`, 2035 | Yearly growth (0.59), ceiling (0.59) |

Growth in other uses lowers V1 hours because those humanoids compete for the same parts. Better evidence would help most on other uses, component expansion, and `MTBI` over time. The rankings depend on the ranges given to each guess, and inputs with a single fixed value cannot appear. Those include the size of each task group, wages and tariffs. `sensitivity --fixed` tests them by moving each one 10%. See the [ranking by year](backtest-results.md#which-inputs-to-research-first).

## Growth after a surge

Humanoid shipments grew about 3.5-fold in 2026. The model expects growth in other uses in 2027 of 0.45 in logs, about 36% of that surge. Matching the model backwards assumes that growth always fades by a steady 12% a year, so it finds 2026 surprising.

Past series fade much faster after a surge. In 18 cases where yearly volume grew at least 1.8-fold, growth the next year had a median of 35% of the surge, and an 80% range of −14% to 59%. The model’s most likely value is therefore in line with the record, and it has been left alone. Most cases are solar power and the same series appear more than once, so this is weak evidence. `robotics-forecast backtest` prints the figures.

## Check against history

Matching the model to 2025 and 2026 leaves 41 of 43 uncertain inputs as judgement. It raises the 2035 shipment median from 959,000 to 1,205,000, on the strength of one estimated figure for 2025. The fitted runs are not the default. See the [history match](decision-record.md#history-match).

In most runs the economics call for almost no humanoids in 2026. The model therefore treats that year’s deliveries as pilots bought for other reasons.

## Known faults

* 2026 has to be imposed, because payback does not explain it.
* Extended back a year, the model explains growth from 2025 to 2026 in only 3% of runs. This says more about the extension than about the forecast. See [growth after a surge](#growth-after-a-surge).
* Reliability has [too little published evidence](pooled-mtbi.md) to replace a guess, and it drives both cost and capability.
* Wages are ranges for a whole region, so one run cannot hold both cheap and dear plants. For China this matters less than expected. Pay in the eastern region was 2% above the national figure in 2025, and in foreign-invested plants 18% above. At the pay of foreign-invested plants, 17% of runs pay back on totes within 24 months in 2030, against 10% at average pay.
* Japan and South Korea are makers in the model and not buyers. They start with about 1.5% of capacity, and their costs, tariffs and appeal to buyers are guesses. No published figure was found for Japan.
* Total demand for other uses is one series. Counterpoint gives the split for early 2026 (entertainment and research above 60%, service and guidance about 19%), but no growth by use was found, so separate growth rates would only add guesses.
* AI chips and memory have no supply limit, because no capacity figure for robots was found.
* Integration cost by region is a guess (`integration_cost_factor`: China 0.35, US 1, Europe 0.85), and it matters for parity in China. Before it was added, fixed arms there paid back within 24 months in under 1% of runs, although China installs more industrial robots than any other country. With it, and with arms priced 20% lower in China, they do so in 32% of runs in 2026 and 78% in 2035. The median payback in 2026 is 28 months. Both were added to correct this, so the better fit is no evidence for their values.
* The US tariff on robots made in China comes from one unofficial source.
* Total employment is sourced, but the split by task is a guess.
