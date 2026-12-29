# robotics-forecast

A model of the development of advanced robotics technology and production.

The aim is a causal model, with uncertainty, of the forces that set the pace of robotics: capability, unit economics, demand, supply, capital and policy. Version 1 covers humanoids and mobile manipulators in factories and warehouses to 2035, for China, the US and Europe.

## Status

* **Working:** a trend-line baseline, a forecast log with 20 predictions, scoring, and one backtest of published forecasts.
* **Not built yet:** the causal model described in [docs/causal-model.md](docs/causal-model.md).

The baseline growth rates are guesses. The baseline exists so that the causal model has something to beat.

## Quick start

```sh
uv sync
uv run robotics-forecast simulate   # baseline quantiles
uv run robotics-forecast backtest   # errors in past published forecasts
uv run robotics-forecast score      # Brier scores for resolved predictions
uv run robotics-forecast build-site  # static site in _site/
uv run pytest
```

## Layout

| Path | Contents |
|---|---|
| `assumptions.yaml` | Every model input, with its status, source and rationale |
| `data/` | Observed figures, each with a source |
| `src/robotics_forecast/` | Model code |
| `backtests/` | Past published forecasts and what happened |
| `forecasts/` | Append-only prediction log and resolutions |
| `scenarios/` | Narratives drawn from simulation runs (empty for now) |
| `docs/` | [Vision and method](docs/README.md), [causal diagram and roadmap](docs/causal-model.md) |

## Site

`build-site` generates one page from the data in this repository. To publish it, set Settings → Pages → Source to “GitHub Actions”, then run the **Publish site** workflow by hand.

## Rules

1. Never edit or delete a row in `forecasts/predictions.csv`. Add a new row with a later date. CI checks this on pull requests.
2. Every assumption is labelled `measured`, `estimated` or `guess`.
3. Change assumptions through a pull request that gives the reason and the effect on results.
4. Do not commit copyrighted reports. Store individual figures with a citation.

## Licence

MIT. Figures in `data/` and `backtests/` belong to their cited sources.
