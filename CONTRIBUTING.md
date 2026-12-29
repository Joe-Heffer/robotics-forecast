# Contributing

The most useful thing you can do is show where this forecast is wrong. You do not need to write code.

## Challenge an assumption

1. **Find the input.** Browse the [register](https://joe-heffer.github.io/robotics-forecast/inputs.html), or start with the [open unknowns](docs/open-unknowns.md), which are the guesses that matter most.
2. **See what it does.** Change it in the [Assumption Explorer](https://joe-heffer.github.io/robotics-forecast/explorer.html). It runs the model in your browser.
3. **Say why.** [Open a challenge](https://github.com/Joe-Heffer/robotics-forecast/issues/new?template=challenge-assumption.yml) with your value or range and your evidence.

A challenge without a source is still welcome if you say it is judgement. To criticise an equation or something left out, use the same form, and see the [red-team checklist](docs/red-team-checklist.md).

## Submit an observation

[Send a published figure](https://github.com/Joe-Heffer/robotics-forecast/issues/new?template=submit-observation.yml) with a link and what it covers. Logs of robot hours and interventions from working sites are wanted most.

## Evidence rules

* Prefer the organisation that made the measurement to a report about it.
* Label each figure `measured`, `estimated` or `guess`.
* Quote single figures with a citation. Do not upload copyrighted reports.
* Say if you have a stake in the answer.

## Change it yourself

```sh
uv sync
cp assumptions.yaml old.yaml
# edit assumptions.yaml, including its status, source and rationale
uv run robotics-forecast validate
uv run robotics-forecast diff old.yaml assumptions.yaml --model causal
uv run robotics-forecast publish    # regenerate the scenarios and open unknowns
uv run pytest
rm old.yaml
```

Then open a pull request. CI adds a table of the effect on results. It fails if the generated pages are out of date, so commit those too.

## What happens next

The maintainer accepts the change, widens the range, or explains why not. Accepted challenges are credited in the next [release memo](docs/release-memos.md).
