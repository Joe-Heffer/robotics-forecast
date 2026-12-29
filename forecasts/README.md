# Forecast log

Every CSV file here is append-only. CI rejects any change to an earlier row.

| File | One row for each | Contents |
|---|---|---|
| `predictions.csv` | Forecast | Date, probability, question, due date and reason |
| `provenance.csv` | Forecast | Who or what made it, keyed by `id` and `date` |
| `questions.csv` | Question | Sources, resolution rules and group |
| `resolutions.csv` | Result | Outcome, evidence and notes |

Run `uv run robotics-forecast check-log` before opening a pull request. All dates are in UTC.

## Add a question

1. Add a row to `predictions.csv` with a new `id` and today’s date. `resolves_by` is the latest date by which the answer should be known. It can fall after the event, because reports lag.
2. Add a row to `provenance.csv` with the same `id` and `date`.
    * `kind` is `person`, `ai` (judgement by an AI model) or `model` (output of a simulation).
    * `version` is required for a simulation. Give the model name and the commit it ran from. Use `not recorded` for the others if there is nothing to add.
3. Add a row to `questions.csv`.
    * `group` is shared by questions whose answers are linked, such as two thresholds for one figure. Questions in a group are not independent evidence of skill.
    * `source` settles the question. `fallback` is used if that source stops publishing.
    * `no_evidence` is the result if neither source has settled the question by `resolves_by`: `no` or `void`.
    * `rules` covers anything else that could be disputed. If only a literature search can show that the answer is no, give the databases, search terms, date range and who checks.

To log a simulation’s probability beside a judged one, give them separate `id`s and the same `group`.

## Update a forecast

Add rows to `predictions.csv` and `provenance.csv` with the same `id`, a later `date` and a `reason`. The question and due date must stay the same. If the wording was wrong, void the question and add a new one.

New rows must be dated between the commit your branch started from and today. If you merge `main` into a branch that has been open for some days, CI may ask you to update the date. Review the probability when you do.

## Resolve a question

Add a row to `resolutions.csv`.

* `known_on` is the first date on which the public could have known the answer. For a published figure, use the publication date. For an event, use the date it was first reported. If a deadline passed without the event, use the day after the deadline. **Only forecasts made before `known_on` are scored.**
* `recorded_on` is today’s date.
* `outcome` is `1` for yes, `0` for no or `void`.
* `evidence` is a link to the primary source. If the answer rests on finding nothing, link to a GitHub issue that records the search.
* `notes` says how the rules led to the outcome.

**Avoid bias.** Decide the outcome from `questions.csv` before looking at the probability. If you made the forecast, ask someone else to review the pull request. Resolve every question that is due, not only the ones that went well.

**Void** a question if its rules require it, if the wording has two reasonable readings that give different answers, or if the answer was known before the first forecast. A surprising result is no reason to void. Void questions are not scored.

**Correct** a result by adding a row with a later `recorded_on`. The latest row counts. A source’s later revision of its own figure is a correction only if the rules say so.

## Reminders and scores

* `uv run robotics-forecast due` lists questions that are overdue or due within 90 days. It also lists those where the trend line differs from the logged probability by 10 percentage points or more. The difference is a prompt to review, and nothing is changed automatically. A weekly GitHub Actions run fails if any question is overdue.
* `uv run robotics-forecast score` reports Brier scores. After 20 or more questions have resolved, check calibration as well as the mean.

## Origin of the first forecasts

Claude set F01 to F20 on 29 December 2026, using judgement and the baseline simulation, and F21 to F29 on the same day by judgement alone. The model version was not recorded. They have no track record.

The rules in `questions.csv` were written after these forecasts were logged and before any had resolved. Those for F21 to F29 follow the [plan](../docs/self-driving-labs.md#forecasts).

Humanoid counts use Counterpoint’s global tracker, or IDC if Counterpoint stops publishing.
