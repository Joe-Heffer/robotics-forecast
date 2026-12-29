# Cost time trend

The causal model credits every fall in production cost, above a floor, to cumulative output. This page records the evidence that part of the fall comes with time instead, and tests a variant of the model that allows for it (issue #56).

**The time trend is off by default.** Turning it on lowers median shipments in 2035 by 4%, which is not material. It roughly halves the effect that extra output has on 2035 shipments.

## Evidence

Lafond, Greenwald and Farmer studied US military production in the Second World War, when demand was set mainly by the war. Production rose and then fell, so output and time can be told apart. In most industries both grow steadily, and they cannot.

This page uses the full text of the [2020 working paper](https://mpra.ub.uni-muenchen.de/100823/1/MPRA_paper_100823.pdf). The [published version](https://doi.org/10.1017/S0022050722000249) (*Journal of Economic History* 82(3), 2022, pp. 727–764) is behind a paywall. Its abstract says that both effects mattered “in roughly similar proportions”. Its figures have not been checked against those below.

| Data | Series | Cost measure | Experience exponent, alone | Experience exponent, with time | Time trend, a month | Share due to time |
|---|---|---|---|---|---|---|
| Aircraft, ships, vehicles | 152 | Hours of labour per unit | −0.253 | −0.217 | −2.2% | 33% |
| Munitions of all kinds | 523 | Unit cost at two dates | −0.098 | −0.055 | −0.4% | 60% |
| War Department contracts | 10 (7 in the regression) | Price index | −0.189 | −0.106 | −0.4% | 54% |

Sources: Tables 1 and 3 to 6. The authors’ checks put the largest plausible share due to time at about 70%.

### What carries over to robots

* **The direction of the bias.** If output has grown steadily, a learning rate fitted to prices alone includes any time trend. The model’s learning rate comes from solar modules, batteries and industrial robots, whose output did grow steadily.
* **A wide range for the split.** The three datasets give 33% to 60%. The authors stress that the effect of experience differs greatly between products.

### What may not carry over

* **Designs were mostly fixed.** The authors say this limits how far the results apply to products that go through successive designs, as robots do.
* **The largest dataset by observations measures labour, not cost.** It is mainly aircraft, whose labour hours fell about eight times faster than the unit costs in the other two.
* **Contracts were unusual.** Many were renegotiated on the maker’s actual costs, which weakens the incentive to cut them.
* **The time trend has no explanation.** It may include research spending, investment and learning from other industries. Research on robots is partly paid for by sales, so some of the trend may depend on output after all.
* **The contract result is fragile.** Letting each branch have its own trend removes the effect of experience there, although the errors are wide.
* **The period is short.** It covers about five years of war.

## How the variant works

`L` is the exponent from `learning_rate`, `s` is `cost_trend_share` and `g` is `cost_trend_reference_growth`.

```text
default:     cost above the floor = (output / 2026 output) ^ −L
time trend:  cost above the floor = (output / 2026 output) ^ −L(1 − s) × exp(−s × L × g × years)
```

If output grows by `g` a year, the two give the same fall in cost, so nothing is counted twice. `g` is the growth in the industries behind the learning rate, 0.24 to 0.45 a year in logs. If robot output grows faster than that, cost falls more slowly than in the default model. If it grows more slowly, cost falls faster.

| Input | Range | Status | Basis |
|---|---|---|---|
| `cost_trend_share` | 0.3, 0.5, 0.7 | `estimated` | Table 6 and the 70% limit above. Applying it to robots is judgement. |
| `cost_trend_reference_growth` | 0.24, 0.31, 0.45 | `estimated` | Solar and battery series in `backtests/history.csv` |

The learning exponent falls by the full share `s`. In the wartime data it fell by only 14% to 44% when the trend was added, because output there did not grow steadily and the first estimate was less biased.

## Effect

Medians from 25,000 paired runs. Robots are in thousands and hours in millions.

| Case | Shipments 2030 | Shipments 2035 | Paid hours 2030 | Paid hours 2035 | Cost to make a humanoid, 2035 |
|---|---|---|---|---|---|
| Default | 243 | 966 | 129 | 1,445 | US$20,200 |
| Time trend | 234 | 923 | 124 | 1,357 | US$21,900 |
| Time trend, share fixed at 70% | 231 | 905 | 121 | 1,322 | US$22,600 |
| No effect of output on cost | 200 | 669 | 101 | 940 | US$38,800 |
| Time trend, no effect of output on cost | 213 | 780 | 110 | 1,117 | US$30,000 |

* **The variant is not material.** The largest shift in shipments or paid hours is a Kolmogorov–Smirnov distance of 0.04, against a threshold of 0.1.
* **It matters for the cost loop.** Removing the effect of output on cost lowers 2035 shipments by 297,000 in the default model and by 143,000 with the trend on. Claims that extra demand or subsidy lowers cost are therefore weaker than the default model suggests.
* **Cost ends higher** because the model’s robot output grows faster than solar or batteries did, and the trend does not speed up with it.

Run `robotics-forecast compare`, or `robotics-forecast simulate --model causal --time-trend`. `compare` uses 10,000 runs, so its medians differ slightly from these.

## Before turning it on

1. Check the figures against the published paper.
2. Look for the same split in an industry with successive designs and uneven growth in output.
3. Decide whether research paid for by robot sales belongs with output or with time.
