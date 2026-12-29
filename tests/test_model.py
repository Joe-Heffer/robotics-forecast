import copy
from pathlib import Path

import numpy as np
import pytest

from robotics_forecast import assumptions, baseline, cli, scoring

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def register():
    return assumptions.load(ROOT / "assumptions.yaml")


@pytest.fixture(scope="module")
def paths(register):
    return baseline.run(register)


def test_simulation_is_reproducible(register, paths):
    again = baseline.run(register)
    np.testing.assert_array_equal(paths["humanoid"][2035], again["humanoid"][2035])


@pytest.mark.parametrize(
    ("series", "year", "median"),
    [("humanoid", 2027, 96), ("humanoid", 2030, 293), ("industrial", 2029, 733)],
)
def test_medians_match_first_published_forecast(paths, series, year, median):
    """Update these figures deliberately when assumptions change."""
    assert np.median(paths[series][year]) == pytest.approx(median, rel=0.02)


def test_both_series_run_to_2035(paths):
    for series in ("humanoid", "industrial"):
        assert list(paths[series]) == list(range(2026, 2036))


def test_certain_growth_without_noise(register):
    r = copy.deepcopy(register)
    r["samples"] = 100
    h = r["humanoid"]
    h["persistent_log_sd"]["value"] = h["annual_log_sd"]["value"] = 0
    h["slump"]["value"]["probability"] = 0
    result = baseline.humanoid(r, np.random.default_rng(0))
    np.testing.assert_allclose(result[2027], result[2026] * 1.75)


def test_unlabelled_assumption_is_rejected(tmp_path):
    text = (ROOT / "assumptions.yaml").read_text(encoding="utf-8")
    bad = tmp_path / "bad.yaml"
    bad.write_text(text.replace("status: guess", "status: fact", 1), encoding="utf-8")
    with pytest.raises(ValueError, match="status"):
        assumptions.load(bad)


def test_assumption_missing_value_or_source_is_rejected(tmp_path):
    text = (ROOT / "assumptions.yaml").read_text(encoding="utf-8")

    missing_source = tmp_path / "missing_source.yaml"
    missing_source.write_text(
        text.replace(
            "    source: https://counterpointresearch.com/en/insights/global-humanoid-robot-shipments-top-16000-units-in-q3-2026-as-service\n",
            "",
            1,
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="source"):
        assumptions.load(missing_source)

    missing_value = tmp_path / "missing_value.yaml"
    missing_value.write_text(text.replace("    value: 38\n", "", 1), encoding="utf-8")
    with pytest.raises(ValueError, match="value"):
        assumptions.load(missing_value)


def test_brier():
    assert scoring.brier(0.5, 1) == 0.25
    assert scoring.brier(1, 1) == 0
    with pytest.raises(ValueError):
        scoring.brier(1.2, 1)
    with pytest.raises(ValueError):
        scoring.brier(0.5, True)


def test_score_ignores_predictions_made_on_or_after_resolution():
    rows = [
        {"id": "A", "date": "2027-01-01", "probability": "0.6"},
        {"id": "A", "date": "2027-02-01", "probability": "0.8"},
        {"id": "A", "date": "2027-03-01", "probability": "1.0"},
    ]
    resolved = [{"id": "A", "resolved_on": "2027-03-01", "outcome": "1"}]
    assert scoring.score(rows, resolved)["A"] == pytest.approx(0.04)


def test_score_rejects_duplicate_and_unmatched_resolutions():
    rows = [{"id": "A", "date": "2027-01-01", "probability": "0.6"}]
    duplicate = [
        {"id": "A", "resolved_on": "2027-02-01", "outcome": "1"},
        {"id": "A", "resolved_on": "2027-03-01", "outcome": "0"},
    ]
    with pytest.raises(ValueError, match="duplicate"):
        scoring.score(rows, duplicate)

    unmatched = [{"id": "B", "resolved_on": "2027-02-01", "outcome": "1"}]
    with pytest.raises(ValueError, match="no prediction"):
        scoring.score(rows, unmatched)


def test_forecast_log_is_valid():
    rows = scoring.read_csv(ROOT / "forecasts/predictions.csv")
    keys = [(r["id"], r["date"]) for r in rows]
    assert len(keys) == len(set(keys))
    assert all(0 < float(r["probability"]) < 1 for r in rows)
    assert all(r["date"] < r["resolves_by"] and r["reason"] for r in rows)

    prediction_ids = {r["id"] for r in rows}
    resolutions = scoring.read_csv(ROOT / "forecasts/resolutions.csv")
    resolved_ids = [r["id"] for r in resolutions]
    assert len(resolved_ids) == len(set(resolved_ids))
    assert all(r["id"] in prediction_ids for r in resolutions)
    assert all(r["outcome"] in {"0", "1"} for r in resolutions)
    assert all(r["evidence"].startswith("https://") for r in resolutions)


def test_backtest_errors():
    rows = scoring.read_csv(ROOT / "backtests/ifr_2022_forecast.csv")
    error = scoring.mean_absolute_percentage_error
    assert error(rows, "forecast") == pytest.approx(0.128, abs=0.001)
    assert error(rows, "last_known") == pytest.approx(0.074, abs=0.001)
    with pytest.raises(ValueError, match="at least one row"):
        error([], "forecast")
    with pytest.raises(ValueError, match="non-zero"):
        error([{"forecast": "10", "actual": "0"}], "forecast")


def test_observations_have_sources():
    rows = scoring.read_csv(ROOT / "data/observations.csv")
    assert all(r["source"].startswith("https://") for r in rows)
    assert all(float(r["value"]) > 0 for r in rows)


def test_cli_commands(capsys):
    cli.main(["backtest", "--file", str(ROOT / "backtests/ifr_2022_forecast.csv")])
    out = capsys.readouterr().out
    assert "IFR 2022 forecast" in out
    assert "12.8%" in out

    cli.main(
        [
            "score",
            "--predictions",
            str(ROOT / "forecasts/predictions.csv"),
            "--resolutions",
            str(ROOT / "forecasts/resolutions.csv"),
        ]
    )
    assert "No predictions have resolved yet." in capsys.readouterr().out
