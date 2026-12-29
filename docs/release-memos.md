# Release memos

A memo is due twice a year, in January and July. An extra one is worth writing if a change moves a headline median by more than 20%. Save each as `docs/releases/YYYY-MM.md`, and link it here.

No memo has been published yet.

## Before writing

1. Resolve every question that is due, then run `robotics-forecast score`.
2. Record evidence on [signposts](../scenarios/README.md#recording-evidence).
3. Work through the [red-team checklist](red-team-checklist.md).
4. Run `robotics-forecast diff` against `assumptions.yaml` from the last memo.
5. Run `robotics-forecast publish`.

## Template

```markdown
# Release memo, MONTH YEAR

Commit: HASH. Previous memo: LINK.

## Summary

Three sentences at most. What changed in the forecast, and why.

## Changes to the model and its inputs

| Change | Reason | Effect on 2030 and 2035 medians | Pull request |
|---|---|---|---|

## Forecasts updated

| Question | Old | New | Reason |
|---|---|---|---|

## Post-mortem

For every question resolved since the last memo, including the ones we got right:

### ID: question

* **Probability and outcome:**
* **Brier score:**
* **Why:** a wrong input, a missing mechanism, bad data, or chance?
* **What the trend line said:**
* **What we changed as a result:**

## Scenarios

Probabilities now against the last memo, and the signposts that moved them.

## Challenges

| Challenge | Raised by | Decision |
|---|---|---|

## Thanks

Contributors who agreed to be named.
```
