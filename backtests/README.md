# Backtests

`ifr_2022_forecast.csv` compares the IFR's October 2022 forecasts of industrial robot installations with later results. `last_known` is the 2021 figure, which gives a no-change forecast to compare against. Sources are in `data/observations.csv`; the forecasts come from https://ifr.org/downloads/press2018/2022_WR_show_version.pdf

Results: the IFR's mean absolute error was 12.6%, against 8.4% for assuming no change. This is one forecast vintage and three years, so it is weak evidence. 2023 is left out until its result has a source.

Next: more IFR vintages, then cost and production histories for solar, batteries and drones.
