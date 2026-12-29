# Backtests

`robotics-forecast backtest` tests the rival models on these files. [Results](../docs/backtest-results.md) and the [decision rule](../docs/decision-rule.md) are in `docs/`.

| File | Contents |
|---|---|
| `history.csv` | Past series. `published` is the year a figure came out, so one year can have several rows. |
| `forecasts.csv` | Published forecasts whose outcomes are known, with the last figure available when each was made |
| `ifr_2022_forecast.csv` | One IFR vintage, used by the site and `backtest --file` |

## Series

| Domain | Figures | Weakness |
|---|---|---|
| Industrial robots | IFR installations, 2003–2025, in the versions published from 2016 | Several years are rounded to thousands |
| Solar panels | Module cost and capacity, 1975–2025 | Joined from several sources by Our World in Data. Only revised figures. |
| Batteries | BloombergNEF pack price, 2013–2025 | Only revised figures. No open yearly series for output was found, so cumulative electric car sales stand in for it. |
| Commercial drones | US registrations, 2018 and 2020–2024 | Too short for the models. Used for published forecasts only. Counts include inactive drones. |
| DNA sequencing | Cost per genome, 2001–2021 | Stands for laboratory hardware. No output figures, so Wright’s law cannot run. |
| Fuel-cell cars (fell short) | Cars registered in California, 2014–2025 | Counted each April and used for the end of the year before |
| Solar thermal power (fell short) | Installed capacity, 2006–2025 | Three IRENA editions, with small revisions |

The IEA figures are policy scenarios. The IEA does not call them forecasts.

## Adding data

Add a row with a source URL, and never overwrite an earlier publication’s figure. `robotics-forecast validate` checks the files. A new series also needs an entry in `KINDS` in `src/robotics_forecast/history.py`.

Technologies that failed belong here as much as those that succeeded. A set of winners favours models that predict growth.
