# Forecast log

Every CSV file here is append-only. CI rejects any change to an earlier row. Each push to `main` and a weekly run also compare the files with every earlier version, and fail until any changed row is restored. `uv run robotics-forecast check-log --audit` runs the same comparison.

| File | One row for each | Contents |
|---|---|---|
| `predictions.csv` | Forecast | Date, probability, question, due date and reason |
| `provenance.csv` | Forecast | Who or what made it, keyed by `id` and `date` |
| `questions.csv` | Question | Sources, resolution rules and group |
| `topics.csv` | Question | The metric or driver it tests |
| `resolutions.csv` | Result | Outcome, evidence and notes |
| `benchmarks.csv` | Outside forecast | What others predicted for the same question |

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
4. Add a row to `topics.csv`. `uv run robotics-forecast coverage` shows which topics lack questions at each horizon. Horizon runs from the first forecast to `resolves_by`: near is up to 24 months, medium up to 60, and long is beyond that.

Give each long-term question an earlier one that would show whether it is on track.

## Log what a model says

`uv run robotics-forecast propose` shows each model’s answer beside the logged forecast. An asterisk marks the model that the [decision record](../docs/decision-record.md) chooses for that output. Nothing is written to the log. Queries are in `src/robotics_forecast/translate.py`.

* **Direct answers** come from a series that the source also reports. `propose --rows` prints rows for `predictions.csv` and then `provenance.csv`. Review them and add them unchanged. The `id` is the question’s with a suffix: `F13-baseline`, `F13-supply` or `F13-causal`. They share the question’s rules, topic and result, so they need no other rows.
* **Related figures** are context for a judged forecast. A model can say how often `MTBI` passes 20 hours, but the question also needs someone to publish it. These are never logged as forecasts.
* Model probabilities are kept between 0.01 and 0.99, because a finite number of runs cannot support certainty.

## Record an outside forecast

Add a row to `benchmarks.csv` on the day you make or update our own forecast. One looked up later has the benefit of hindsight, so CI rejects a row dated on or after `known_on`.

* Use it only if the wording and the due date match the question. Expect few matches.
* `kind` is `probability` or `point`. For a point forecast, `value` is the figure and `implies` is the answer it gives: `1` for yes or `0` for no. A point forecast has no Brier score, so the report says only which side of the line it fell.
* Check the site’s terms first. Store single figures with a link.

## Update a forecast

Add rows to `predictions.csv` and `provenance.csv` with the same `id`, a later `date` and a `reason`. The question and due date must stay the same. If the wording was wrong, void the question and add a new one.

New rows must be dated between the commit your branch started from and today. If you merge `main` into a branch that has been open for some days, CI may ask you to update the date. Review the probability when you do.

## Resolve a question

Add a row to `resolutions.csv`.

* `known_on` is the first date on which the public could have known the answer. For a published figure, use the publication date. For an event, use the date it was first reported. If a deadline passed without the event, use the day after the deadline. It cannot be later than the day after `resolves_by`, because `no_evidence` settles any question still open then. **Only forecasts made before `known_on` are scored.**
* `recorded_on` is today’s date.
* `outcome` is `1` for yes, `0` for no or `void`.
* `evidence` is a link to the primary source. If the answer rests on finding nothing, link to a GitHub issue that records the search.
* `notes` says how the rules led to the outcome.

**Avoid bias.** Decide the outcome from `questions.csv` before looking at the probability. If you made the forecast, ask someone else to review the pull request. Resolve every question that is due, not only the ones that went well.

**Void** a question if its rules require it, if the wording has two reasonable readings that give different answers, or if the answer was known before the first forecast. A surprising result is no reason to void. Void questions are not scored.

**Correct** a result by adding a row with a later `recorded_on`. The latest row counts. A source’s later revision of its own figure is a correction only if the rules say so.

## Reminders and scores

* `uv run robotics-forecast due` lists questions that are overdue or due within 90 days. It also lists those where a model’s direct answer differs from the logged probability by 10 percentage points or more. The difference is a prompt to review, and nothing is changed automatically. A weekly GitHub Actions run fails if any question is overdue.
* `uv run robotics-forecast score` reports on judged forecasts, and compares them with the models and outside forecasts. Lower is better for every score.
    * **Brier score:** squared error of the last forecast before the answer was known. The daily version averages over every day the question was open, so early accuracy counts.
    * **Log score:** punishes confident mistakes more heavily.
    * **Intervals:** 90%, found by resampling whole groups of linked questions. None is shown for fewer than 5 groups.
    * **Calibration:** shown after 20 results, with the score split into reliability, resolution and uncertainty. Subsets need 10 results.
    * **Comparisons:** use the judged forecast in force on the day the other was made.

## Origin of the first forecasts

Claude set F01 to F20 on 29 December 2026, using judgement and the baseline simulation, and F21 to F29 on the same day by judgement alone. The model version was not recorded. They have no track record.

Claude set F30 to F67 on the same day, after a web search for most of them. Some of the facts given as reasons come from press reports that were not checked against the original filings. Rows with a model suffix are unadjusted simulation output from commit `aebc212`.

F68 to F70 were added on the same day with the [laboratory model](../docs/self-driving-labs.md). They are judgement, not output of that model. They are credited to the author of pull request 47, which does not say whether an AI model was used.

The five outside forecasts recorded that day are all point forecasts. One search found no prediction market or Metaculus question that matched ours in wording and date.

The rules in `questions.csv` were written after these forecasts were logged and before any had resolved. Those for F21 to F29 follow the [plan](../docs/self-driving-labs.md#forecasts).

Humanoid counts use Counterpoint’s global tracker, or IDC if Counterpoint stops publishing.
