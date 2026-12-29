# Pooled estimate of `MTBI`

This page tests whether published counts of interventions can replace the guessed range for `mtbi_2026` (issue #56, building on [#10](capability-benchmarks.md)).

**They cannot yet, so `mtbi_2026` and `mtbi_annual_growth` keep their ranges.** The answer still depends too much on the prior and on vendors’ own claims. Every version of the fit does come out above the middle of the current range, which is a reason to look for better data soon.

## Evidence

Few sources give both operating hours and a count of interventions. These are in [`data/interventions.csv`](../data/interventions.csv).

| System | Site | Hours | Interventions | Counted by | Use |
|---|---|---|---|---|---|
| [AutoEval](https://arxiv.org/pdf/2503.24278), fixed arm | University lab, 2025 | 19 | 3 | Academic authors | Main |
| [TRI grocery robot](https://arxiv.org/pdf/2401.01474), mobile manipulator | Store at night, 2023 | 0.5 | 1.03 (derived) | Authors, at a company lab | Main |
| [Figure 03](https://interestingengineering.com/ai-robotics/figure-03-humanoid-robot-200-hour-shift), humanoid | Livestream, May 2026 | 200 | 0 (claimed) | Vendor | Main |
| [π\*0.6](https://arxiv.org/pdf/2511.14759), fixed two-armed robot | New home, 2025 | 2 | 0 | Vendor | Main |
| [AutoInspect](https://arxiv.org/pdf/2404.12785), inspection robot | Test facility, 2023 | 13 | 13 | Academic authors | Check |
| AutoInspect | Fusion reactor hall, 2024 | 19.5 | 6 | Academic authors | Check |

* **None is a paying customer’s site.** Nothing here covers a humanoid moving totes with interventions counted by an outsider.
* **The Figure claim is disputed.** It counts hours on the line, on which robots swapped places to recharge. Figure classed dropped and misplaced packages as handling errors and not failures.
* **The TRI figure is derived** from the share of runs that finished. The number of runs is not published, so it has the weight of one run.
* **AutoInspect reports an `MTBI` of 78 and 140 hours**, but these are not per operating hour. Divided by the hours spent on missions, they are 1 and 3.3 hours. The robot does no manipulation, so it is used only as a check.

Left out because hours or interventions are missing:

* Figure 02 at BMW: 1,250 hours, with no count of interventions.
* Digit: 65,000 hours, with no count.
* The 13-hour π\*0.6 espresso run: the paper does not say that nobody stepped in.
* A full packing shift by Ultra at a reported 96.4% autonomy: this is a share of time, so a count needs the length of each intervention.

## Model

```text
log MTBI at a site = level + growth × (year − 2026) + vendor bias, if a vendor counted + site difference
interventions      ~ Poisson(hours / MTBI)
```

`level` gives `mtbi_2026` and `growth` gives `mtbi_annual_growth`. The priors are wide: `mtbi_2026` runs from 0.15 to 26 hours (10% to 90%), vendors may overstate `MTBI` by up to about seven times, and sites differ by a similar amount. `growth` starts from its current range.

Differences between robots and tasks are treated as site differences. With one site for each kind, they cannot be separated.

The code is in `src/robotics_forecast/reliability.py`. It weights random draws by how well they fit, which works for so few sites and needs only `numpy`. No optional dependency was needed. The simulator does not use it.

## Result

From `robotics-forecast pool-mtbi`. Ranges are 10%, 50% and 90%. The current range for `mtbi_2026` is 0.5, 2 and 8 hours.

| Case | Sites | `mtbi_2026`, hours | `mtbi_annual_growth` |
|---|---|---|---|
| Wide prior | 4 | 6.6, 20, 56 | 1.4, 1.9, 2.6 |
| Prior centred on 0.5 hours | 4 | 4.9, 16, 44 | 1.3, 1.9, 2.6 |
| Prior centred on 8 hours | 4 | 8.8, 25, 73 | 1.4, 2.0, 2.7 |
| No allowance for vendor bias | 4 | 7.9, 29, 90 | 1.4, 1.9, 2.7 |
| Strong vendor bias | 4 | 4.7, 13, 37 | 1.3, 1.9, 2.6 |
| Sites differ more | 4 | 4.2, 17, 61 | 1.3, 1.8, 2.6 |
| Without vendors’ reports | 2 | 2.5, 8.1, 23 | 1.3, 1.7, 2.4 |
| With inspection robots | 6 | 7.2, 17, 36 | 1.6, 2.2, 2.9 |

The rule was written into the code before the first fit. It replaces the current range only if the median moves by less than a factor of two when the centre of the prior moves 16-fold, and when vendors’ reports are left out. The median moves by a factor of 3.0, mostly because of the vendors’ reports.

* **Growth is barely informed.** No site repeats a measurement, so its range stays close to the prior.
* **The level may be too low.** Even without vendors, the median is 8 hours, the top of the current range. That rests on a lab bench task and one grocery store. Both were chosen for publication, and a paying site is probably harder.

### What a higher range would do

If the wide-prior result (6.6 to 56 hours) replaced the current range, median paid hours would rise from 126 to 308 million in 2030 and from 1,353 to 2,202 million in 2035. Median shipments in 2035 would rise from 957,000 to 1,038,000. This is a what-if and not a forecast.

## What would settle it

* Hours and counted interventions from one customer’s site, over weeks
* The same system measured twice, a year apart
* A count by someone other than the maker
