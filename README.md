# Robotics Forecast

[![CI](https://github.com/Joe-Heffer/robotics-forecast/actions/workflows/ci.yml/badge.svg)](https://github.com/Joe-Heffer/robotics-forecast/actions/workflows/ci.yml)

**A model of the development of advanced robotics technology and production.**

> [!NOTE]
> Please [read the report](https://joe-heffer.github.io/robotics-forecast/) here.

The aim is a causal model, with uncertainty, of the forces that set the pace of robotics: capability, unit economics, demand, supply, capital and policy. It covers humanoids and mobile manipulators in factories and warehouses to 2035, for China, the US and Europe.

## Quick start

```sh
uv sync
uv run robotics-forecast validate   # check inputs, sources and references
uv run robotics-forecast simulate   # trend line (published industrial forecast)
uv run robotics-forecast simulate --model causal   # causal model (add --help for options)
uv run robotics-forecast simulate --model causal --supply-only   # published humanoid forecast
uv run robotics-forecast compare    # switch loops and policies one at a time
uv run robotics-forecast parity     # which tasks pay back first, and where
uv run robotics-forecast sensitivity   # rank the uncertain inputs and where to find evidence
uv run robotics-forecast fit        # match the causal model to history, before and after
uv run robotics-forecast pool-mtbi  # estimate reliability from published hours and interventions
uv run robotics-forecast diff old.yaml assumptions.yaml --model causal   # effect of changed inputs
uv run robotics-forecast backtest   # test the rival models on past series
uv run robotics-forecast tournament # apply the decision rule and compare runs to 2035
uv run robotics-forecast scenarios  # scenario probabilities and what would move them
uv run robotics-forecast publish    # regenerate scenarios/ and docs/open-unknowns.md
uv run robotics-forecast sdl        # V2 self-driving laboratories submodel (add --coupled or --gate-test)
uv run robotics-forecast score      # score resolved predictions against models and outside forecasts
uv run robotics-forecast propose    # what the models say about logged questions
uv run robotics-forecast coverage   # questions by topic and horizon
uv run robotics-forecast build-site # build the static website into _site/
uv run robotics-forecast check-log  # check the forecast log
uv run robotics-forecast due        # questions to resolve or reconsider
uv run pytest
```

The live website is published from `main` at [joe-heffer.github.io/robotics-forecast](https://joe-heffer.github.io/robotics-forecast/).

## Layout

| Path | Contents |
|---|---|
| `assumptions.yaml` | Every model input, with its status, source and rationale |
| `data/` | Observed figures, each with a source |
| `src/robotics_forecast/` | Model code |
| `backtests/` | Past series, published forecasts and what happened |
| `forecasts/` | Append-only [prediction log](forecasts/README.md), question rules and resolutions |
| `scenarios/` | [Four scenarios](scenarios/README.md) generated from simulation runs, with signposts |
| `docs/` | [Vision and method](docs/README.md), [causal diagram and roadmap](docs/causal-model.md), [causal model results](docs/causal-results.md), [self-driving labs (V2)](docs/self-driving-labs.md), [data sources](docs/empirical-data.md), [capability benchmarks](docs/capability-benchmarks.md), [pooled MTBI](docs/pooled-mtbi.md), [cost time trend](docs/cost-time-trend.md), [elicitation plan](docs/elicitation.md), [decision rule](docs/decision-rule.md), [decision record](docs/decision-record.md), [backtest results](docs/backtest-results.md), [open unknowns](docs/open-unknowns.md), [red-team checklist](docs/red-team-checklist.md), [release memos](docs/release-memos.md), [pre-publication review](docs/review.md), [review findings](docs/review-findings.md) |

## Rules

1. Never edit or delete a row in any CSV file in `forecasts/`. Add a new row with a later date. CI checks this.
2. Every assumption is labelled `measured`, `estimated` or `guess`.
3. Change assumptions through a pull request that gives the reason and the effect on results.
4. Run `robotics-forecast publish` after changing assumptions, the causal model or signpost evidence. CI fails if the generated pages are out of date.
5. Do not commit copyrighted reports. Store individual figures with a citation.

## Contributing

Outside criticism is welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to challenge an assumption and see its effect. The [Assumption Explorer](https://joe-heffer.github.io/robotics-forecast/explorer.html) runs the model in a browser with nothing to install.

## Licence

MIT. Figures in `data/` and `backtests/` belong to their cited sources.
