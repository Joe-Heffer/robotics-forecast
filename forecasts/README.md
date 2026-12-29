# Forecast log

* `predictions.csv` is append-only. To change your mind, add a row with the same `id`, a later `date` and a `reason`.
* `resolutions.csv` records results. `outcome` is 1 for yes and 0 for no. `evidence` is a link.
* `resolves_by` is the latest date by which the answer should be known, which can fall after the event because reports lag.
* Humanoid counts use Counterpoint's global tracker, or IDC if Counterpoint stops publishing.

The first 20 probabilities were set by Claude on 29 December 2026, using judgement and the baseline simulation. They have no track record.

F21 to F29 cover self-driving laboratories. Claude set them on the same day by judgement alone. The [plan](../docs/self-driving-labs.md#forecasts) gives their sources, what happens if a source stops publishing, and which questions are related. If there is no public evidence by `resolves_by`, the answer is no.

Scoring uses the last prediction made before each question resolved. After 20 or more have resolved, check calibration as well as the mean Brier score.
