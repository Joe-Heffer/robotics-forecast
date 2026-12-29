# Decision rule for rival models

This rule was written on 29 December 2026 and committed before the backtest harness existed, so no backtest score was known. The causal model’s forward results were already published in [causal-results.md](causal-results.md). They do not enter the rule.

## The ladder

| Rung | Model |
|---|---|
| 0 | No change, and simple exponential smoothing |
| 1 | Trend line |
| 2 | Wright’s law and supply limits, with no capability feedback |
| 3 | Full causal model |

## The rule

* **Metric:** CRPS of the logarithm of the outcome, so that series in different units can be averaged. Lower is better. Pinball loss, coverage of the 80% interval and MAPE are reported but do not decide.
* **Horizons:** 1, 3, 5 and 8 years ahead, each decided separately.
* **Outputs:** volume series and cost series, each decided separately.
* **Weights:** average over cutoffs within a series, then give every domain equal weight. A long series does not count for more than a short one.
* **Like for like:** two models are compared only on forecasts that both made.
* **Order:** start with no change as the incumbent and climb the ladder. A challenger replaces the incumbent if it passes all of these tests:
  1. Its average score is at least 10% lower.
  2. It scores better in more than half of the domains.
  3. The comparison covers at least two domains, and at least four cutoffs whose forecast windows do not overlap, counted over all domains.
* **Ties:** anything short of that is a tie, and the simpler model stays.
* **Untested models:** a model with no backtest on an output cannot replace the incumbent there. Agreement or disagreement between forward runs is no evidence of accuracy.

## What it decides

The rule names the best-supported kind of model for past series of each type. The [decision record](decision-record.md) applies it, and says which model supplies the published forecasts.
