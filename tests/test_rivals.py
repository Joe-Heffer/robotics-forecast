import csv
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from robotics_forecast import (
    analysis,
    assumptions,
    causal,
    cli,
    history,
    priorities,
    rivals,
    scoring,
)
from robotics_forecast.history import Kind, Series

ROOT = Path(__file__).parent.parent
INSTALLATIONS = ("industrial_robots", "installations")


@pytest.fixture(scope="module")
def register():
    return assumptions.load(ROOT / "assumptions.yaml")


@pytest.fixture(scope="module")
def series():
    return history.load(ROOT / "backtests")


@pytest.fixture(scope="module")
def scores(register, series):
    return rivals.backtest(register, series, n=500)


@pytest.fixture(scope="module")
def ranking(register):
    return analysis.sensitivity(register, causal.simulate(register, n=4000))


# --- Data ---


def test_history_covers_successes_and_failures(series):
    domains = {domain for domain, _ in series}
    assert {"industrial_robots", "solar_pv", "batteries", "commercial_drones"} < domains
    assert {"sequencing", "fuel_cell_cars", "solar_thermal"} < domains
    assert len(history.load_forecasts(series, ROOT / "backtests")) > 40


def test_known_figures_leave_out_later_revisions(series):
    robots = series[INSTALLATIONS]
    # 2019 was first published as 373,240 and later revised to 391,000.
    assert robots.known(2019)[0][2019] == 373240
    assert robots.actual()[2019] == 391000
    assert max(robots.known(2019)[0]) == 2019
    assert robots.known(2019)[1] is False
    assert robots.known(2010)[1] is True


def test_one_ifr_vintage_agrees_with_the_older_file(series):
    old = scoring.read_csv(ROOT / "backtests/ifr_2022_forecast.csv")
    new = {
        f["year"]: f
        for f in history.load_forecasts(series, ROOT / "backtests")
        if f["forecaster"] == "IFR" and f["made_in"] == 2022
    }
    for row in old:
        for key in ("forecast", "actual", "last_known"):
            assert new[int(row["year"])][key] == float(row[key])


@pytest.mark.parametrize(
    ("column", "value", "match"),
    [
        ("value", "-1", "positive"),
        ("value", "nan", "positive"),
        ("source", "a report", "https"),
        ("series", "unknown", "unknown series"),
        ("published", "1990", "published before"),
        ("source_type", "rumour", "source_type"),
        ("unit", "boxes", "unit differs"),
    ],
)
def test_bad_history_is_rejected(tmp_path, column, value, match):
    rows = scoring.read_csv(ROOT / "backtests/history.csv")
    rows[1][column] = value
    with open(tmp_path / "history.csv", "w", newline="") as file:
        writer = csv.DictWriter(file, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match=match):
        history.load(tmp_path)


def test_validate_checks_the_backtest_data(tmp_path, capsys):
    shutil.copy(ROOT / "assumptions.yaml", tmp_path)
    shutil.copytree(ROOT / "data", tmp_path / "data")
    shutil.copytree(ROOT / "backtests", tmp_path / "backtests")
    path = tmp_path / "backtests/forecasts.csv"
    path.write_text(path.read_text().replace("2025,575000", "2031,575000"))
    with pytest.raises(SystemExit):
        cli.main(["validate", "--assumptions", str(tmp_path / "assumptions.yaml")])
    assert "no outcome for 2031" in capsys.readouterr().err


def test_bad_forecast_figures_rejected(tmp_path, series):
    rows = scoring.read_csv(ROOT / "backtests/forecasts.csv")
    rows[0]["forecast"] = "nan"
    with open(tmp_path / "forecasts.csv", "w", newline="") as file:
        writer = csv.DictWriter(file, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="positive and finite"):
        history.load_forecasts(series, tmp_path)


# --- Scores ---


def test_crps():
    assert scoring.crps(np.array([3.0]), 5.0) == 2.0
    assert scoring.crps(np.array([0.0, 2.0]), 1.0) == pytest.approx(0.5)
    # Known value for a standard normal forecast of zero.
    draws = np.random.default_rng(0).normal(size=200_000)
    assert scoring.crps(draws, 0.0) == pytest.approx(0.2337, abs=0.002)
    with pytest.raises(ValueError, match="empty"):
        scoring.crps(np.array([]), 0.0)


def test_pinball_and_coverage():
    assert scoring.pinball(10, 12, 0.9) == pytest.approx(1.8)
    assert scoring.pinball(10, 8, 0.9) == pytest.approx(0.2)
    assert scoring.coverage(1, 3, 3) and not scoring.coverage(1, 3, 4)


def test_windows_do_not_overlap():
    assert rivals.windows([2000, 2001, 2002, 2003], 1) == 4
    assert rivals.windows([2000, 2001, 2002, 2003], 3) == 2
    assert rivals.windows([], 3) == 0


# --- Models ---


def test_models_on_steady_growth():
    past, rng = 100 * 1.2 ** np.arange(12), np.random.default_rng
    ahead = np.median(rivals.trend(past, 3, rng(0), 4000), axis=0)
    assert ahead == pytest.approx(past[-1] * 1.2 ** np.arange(1, 4), rel=0.02)
    flat = np.median(rivals.no_change(past, 3, rng(0), 4000), axis=0)
    assert flat == pytest.approx([past[-1]] * 3, rel=0.03)


def test_supply_limit_only_lowers_the_trend():
    inputs = {
        "capacity_headroom": np.full(500, 1.1),
        "component_growth_limit": np.full(500, 0.1),
    }
    past = 100 * 1.6 ** np.arange(8)
    for stock in (False, True):
        free = rivals.trend(past, 5, np.random.default_rng(0), 500)
        held = rivals.supply_limited(
            past, 5, np.random.default_rng(0), 500, inputs, stock
        )
        assert (held <= free).all()
        assert np.median(held[:, -1]) < 0.5 * np.median(free[:, -1])


def test_wright_halves_the_variable_cost():
    inputs = {"learning_rate": np.array([0.2]), "cost_floor_share": np.array([0.25])}
    out = rivals.wright(np.array([10.0]), np.array([1.0]), np.array([[2.0]]), inputs)
    assert out[0, 0] == pytest.approx(10 * (0.25 + 0.75 * 0.8))


def test_learning_slope_recovers_a_known_rate():
    volume = 2.0 ** np.arange(8)
    slope, _, _ = rivals.learning_slope(0.8 ** np.arange(8), volume)
    assert 1 - 2**slope == pytest.approx(0.2)


# --- Backtest ---


def test_forecasts_ignore_the_future(register, series):
    inputs = rivals._supply_inputs(register, 200)
    before, _ = rivals.forecasts_at(series, INSTALLATIONS, 2018, inputs, 1)
    robots = series[INSTALLATIONS]
    changed = {
        y: [(p, v * (9 if p > 2019 else 1)) for p, v in versions]
        for y, versions in robots.versions.items()
    }
    other = {
        **series,
        INSTALLATIONS: Series(*INSTALLATIONS, robots.kind, robots.unit, changed),
    }
    after, _ = rivals.forecasts_at(other, INSTALLATIONS, 2018, inputs, 1)
    for model in before:
        assert np.array_equal(before[model], after[model])


def test_each_model_runs_only_where_its_inputs_exist(scores):
    used = {}
    for row in scores:
        used.setdefault((row["domain"], row["series"]), set()).add(row["model"])
    simple = {rivals.NO_CHANGE, rivals.SMOOTHED, rivals.TREND}
    assert used["sequencing", "cost_per_genome"] == simple
    assert used[INSTALLATIONS] == simple | {rivals.SUPPLY}
    assert used["batteries", "pack_price"] == simple | {rivals.SUPPLY, rivals.FITTED}
    assert not any(domain == "commercial_drones" for domain, _ in used)
    assert ("batteries", "cumulative_electric_cars") not in used
    assert all(rivals.FULL not in models for models in used.values())


def test_a_gap_in_a_series_ends_its_history():
    known = {2000: 1.0, 2001: 2.0, 2003: 4.0, 2004: 5.0}
    assert rivals._run_up(known, 2004).tolist() == [4.0, 5.0]


def _row(domain, model, cutoff, crps):
    keys = {"output": "volume", "horizon": 1, "series": "x"}
    return {**keys, "domain": domain, "model": model, "cutoff": cutoff, "crps": crps}


def _contest(cases):
    rows = []
    for domain, new, old in cases:
        for cutoff in range(3):
            rows.append(_row(domain, "new", cutoff, new))
            rows.append(_row(domain, "old", cutoff, old))
    return rivals.head_to_head(rows, "new", "old", "volume", 1)


def test_decision_rule():
    assert _contest([("a", 0.5, 1), ("b", 0.5, 1)])["passes"]
    # A gain below 10%, one domain, or half the domains won is a tie.
    assert not _contest([("a", 0.95, 1), ("b", 0.95, 1)])["passes"]
    assert not _contest([("a", 0.5, 1)])["passes"]
    assert not _contest([("a", 0.1, 1), ("b", 1.1, 1)])["passes"]
    # A model with no forecasts in common cannot win.
    lone = rivals.head_to_head([_row("a", "old", 1, 1)], "new", "old", "volume", 1)
    assert lone["gain"] is None and not lone["passes"]


def test_the_full_model_never_wins_untested(scores):
    winners, contests = rivals.decide(scores)
    assert len(winners) == 2 * len(rivals.HORIZONS)
    assert rivals.FULL not in {w["model"] for w in winners}
    assert rivals.FITTED not in {c["challenger"] for c in contests}


def test_forward_runs(register):
    rows, causes = rivals.forward(register, 500)
    models = {r["model"] for r in rows if r["series"] == "humanoid"}
    assert {rivals.NO_CHANGE, rivals.TREND, rivals.SUPPLY, rivals.FULL} <= models
    assert {r["year"] for r in rows} == set(causal.YEARS)
    for row in rows:
        assert row["p10"] <= row["p50"] <= row["p90"]
        if row["model"] == rivals.TREND or row["copied"]:
            assert row["distance"] == 0
    assert len(causes) == 6


# --- Sensitivity ---


def test_variance_share():
    rng = np.random.default_rng(0)
    x, y = rng.normal(size=(2, 20_000))
    groups = analysis._group(x)
    share = analysis.variance_share
    assert share(groups, analysis._ranks(x)) > 0.99
    assert share(groups, analysis._ranks(y)) < 0.005
    assert share(groups, analysis._ranks(x + y)) == pytest.approx(0.48, abs=0.03)
    # A rank correlation misses this one.
    assert share(groups, analysis._ranks(x**2)) > 0.9


def test_top_ten_each_year(ranking):
    for year in analysis.KEY_YEARS:
        top = analysis.leading(ranking, year)
        assert len(top) == 10
        assert {row["status"] for row in top} <= {"guess", "estimated"}
        assert [r["mean"] for r in top] == sorted(r["mean"] for r in top)[::-1]
        for left in analysis.unexplained(ranking, year).values():
            assert -0.05 < left < 1
    assert analysis.leading(ranking, 2027)[0]["input"] == "mtbi_2026"
    assert "annual_log_sd" in {r["input"] for r in analysis.leading(ranking, 2027)}


def test_every_uncertain_input_has_a_lead(ranking):
    for row in ranking:
        assert priorities.lead(row["input"]).feasibility in {"high", "medium", "low"}


def test_fixed_inputs_leave_out_distributions(register):
    small = {**register, "causal": dict(register["causal"])}
    names = {row["input"] for row in analysis.fixed_inputs(small, n=20)}
    assert {"worker_hours", "origin_cost"} <= names
    assert (
        not {
            "mtbi_2026",
            "good_output_share",
            "availability",
            "wage",
            "other_use_growth_decay",
            "service_life",
            "import_ban",
        }
        & names
    )


def test_trend_variance_sums_to_one(register):
    for year in analysis.KEY_YEARS:
        rows = analysis.trend_variance(register, year)
        assert sum(row["share"] for row in rows) == pytest.approx(1)


def test_kinds_are_consistent():
    for (domain, _), kind in history.KINDS.items():
        assert isinstance(kind, Kind)
        if kind.volume:
            assert history.KINDS[domain, kind.volume].stock


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (["backtest"], "Published forecasts against no change"),
        (["tournament", "--samples", "200"], "Best supported model on past series"),
        (["sensitivity", "--samples", "500"], "Top 10 guesses and estimates, 2035"),
    ],
)
def test_reports_in_every_format(capsys, monkeypatch, command, expected):
    monkeypatch.chdir(ROOT)
    cli.main(command)
    assert expected in capsys.readouterr().out
    cli.main([*command, "--format", "markdown"])
    assert f"## {expected}" in capsys.readouterr().out
    cli.main([*command, "--format", "json"])
    assert json.loads(capsys.readouterr().out)
