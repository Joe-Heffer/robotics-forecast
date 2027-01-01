# Pre-publication review

The review checks that the evidence, model, forecast log and published claims are sound before the January 2027 release memo and any promotion. It is planned in [#70](https://github.com/Joe-Heffer/robotics-forecast/issues/70). Findings go in the [findings log](review-findings.md).

## Version under review

| Tag | Commit |
|---|---|
| `review-2027-01` | `9bbad4b5c8689a5db905e8b26f75f0605fc6aee9` |

Findings are recorded against this version. Fixes are made on `main`, and the tag does not move.

## Severity of findings

| Level | Meaning |
|---|---|
| Blocker | Changes a headline median by more than 10%, or makes a published claim false |
| Major | Changes a secondary result or a stated conclusion |
| Minor | Everything else |

## Pass criteria

* No open blockers, and every major finding fixed or accepted in writing
* The rebuilt model matches medians within 2%, and the 10% and 90% points within 5%
* Every published number is reproducible
* Each headline conclusion survives the validity checks, or is reworded
* At least two outside reviewers have responded, and their challenges have been answered

The memo needs every criterion except the last. Promotion needs all of them.

## Limits

The review cannot show that the forecasts are accurate. The full causal model has no backtest, and few questions resolve before mid-2027.
