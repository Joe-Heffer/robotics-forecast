## What changed

## Why

<!-- For an assumption or a figure, link the source and give its status: measured, estimated or guess. -->

## Effect on results

<!-- CI posts a before-and-after table when assumptions.yaml changes. Say what moved, or that nothing did. -->

## Checks

* [ ] `uv run pytest` and `uv run robotics-forecast validate` pass
* [ ] `uv run robotics-forecast publish` has been run, if assumptions, the causal model or signposts changed
* [ ] No earlier row in `forecasts/` was edited or deleted, and `uv run robotics-forecast check-log` passes
* [ ] No copyrighted report is included
