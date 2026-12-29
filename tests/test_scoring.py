import copy
import math
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from robotics_forecast import cli, forecast_log, reports, scoring, translate

ROOT = Path(__file__).parent.parent


def result(key, outcome="1", known="2027-06-01"):
    return {
        "id": key,
        "known_on": known,
        "recorded_on": known,
        "outcome": outcome,
        "evidence": "https://example.com",
        "notes": "Test",
    }


@pytest.fixture
def log():
    return copy.deepcopy(forecast_log.load(ROOT / "forecasts"))


def test_decomposition_is_exact():
    # Checked by hand: buckets of 0.2 (one yes in four) and 0.8 (three in four).
    pairs = [(0.2, 1), (0.2, 0), (0.2, 0), (0.2, 0)]
    pairs += [(0.8, 1), (0.8, 1), (0.8, 1), (0.8, 0)]
    parts = scoring.decompose(pairs)
    assert parts["reliability"] == pytest.approx(0.0025)
    assert parts["resolution"] == pytest.approx(0.0625)
    assert parts["uncertainty"] == pytest.approx(0.25)
    assert parts["within"] == pytest.approx(0)
    assert parts["score"] == pytest.approx(0.19)


def test_decomposition_adds_up_when_forecasts_differ_within_a_bucket():
    rng = np.random.default_rng(1)
    p = rng.uniform(0.01, 0.99, 500)
    pairs = [(float(x), int(y)) for x, y in zip(p, rng.random(500) < p, strict=True)]
    parts = scoring.decompose(pairs)
    total = parts["reliability"] - parts["resolution"] + parts["uncertainty"]
    assert parts["score"] == pytest.approx(total + parts["within"])
    assert parts["reliability"] < 0.01  # these forecasts are calibrated


@pytest.mark.parametrize(
    ("p", "expected"), [(0.01, 0), (0.2, 1), (0.6, 3), (0.8, 4), (0.99, 4)]
)
def test_bucket_edges(p, expected):
    assert scoring.bucket(p) == expected


def test_log_score():
    assert scoring.log_score(0.5, 0) == pytest.approx(math.log(2))
    assert scoring.log_score(0.9, 1) == pytest.approx(-math.log(0.9))
    for bad in (0, 1):
        with pytest.raises(ValueError):
            scoring.log_score(bad, 1)


def test_time_weighted_score_counts_days():
    rows = [
        {"id": "A", "date": "2027-01-01", "probability": "0.5"},
        {"id": "A", "date": "2027-01-31", "probability": "0.9"},
        {"id": "A", "date": "2027-02-10", "probability": "0.1"},
    ]
    (record,) = scoring.collect(rows, [result("A", known="2027-02-10")])
    assert record.time_weighted == pytest.approx((30 * 0.25 + 10 * 0.01) / 40)
    assert record.brier == pytest.approx(0.01)
    assert record.on(date(2027, 1, 30)) == 0.5
    assert record.on(date(2026, 12, 31)) is None


def test_interval_treats_linked_questions_as_one():
    values = [0.0, 1.0] * 10
    assert scoring.interval(values, ["a", "b"] * 10) is None
    apart = scoring.interval(values, [str(i) for i in range(20)])
    linked = scoring.interval(sorted(values), [str(i // 4) for i in range(20)])
    assert apart[0] < 0.5 < apart[1]
    assert linked[1] - linked[0] > apart[1] - apart[0]


def test_one_result_scores_the_judged_and_model_forecasts(log):
    records = scoring.collect(log["predictions.csv"], [result("F13")])
    assert [r.model for r in records] == [None, "baseline", "supply", "causal"]
    assert list(scoring.score(log["predictions.csv"], [result("F13")])) == ["F13"]


def test_small_report_hides_what_it_cannot_support(log):
    assert reports.score(log) == "No predictions have resolved yet."
    log["resolutions.csv"] = [result("F04", "0"), result("F09", "void")]
    text = reports.score(log)
    assert "1 questions in 1 independent groups" in text
    assert "no interval" in text
    assert "Shown once 20 questions have resolved." in text
    assert "baseline (n=1): judged 0.109, theirs 0.109" in text
    assert "IFR on F04: wrong side of the line; judged 33%, right side" in text


def test_full_report(log):
    ids = [r["id"] for r in log["questions.csv"]][:40]
    log["resolutions.csv"] = [
        result(k, "1" if i % 3 else "0") for i, k in enumerate(ids)
    ]
    # F09 is due before the date the other results share.
    next(r for r in log["resolutions.csv"] if r["id"] == "F09")["known_on"] = (
        "2027-03-31"
    )
    log["benchmarks.csv"].append(
        {
            **log["benchmarks.csv"][0],
            "forecaster": "Metaculus",
            "kind": "probability",
            "value": "0.5",
            "implies": "",
        }
    )
    assert forecast_log.errors(log) == []
    text = reports.score(log)
    assert "reliability" in text and "happened" in text
    assert "near term: " in text
    assert "causal (n=4)" in text
    assert "Metaculus (n=1): " in text


def test_later_updates_do_not_help_against_others(log):
    row = next(r for r in log["predictions.csv"] if r["id"] == "F04")
    log["predictions.csv"].append({**row, "date": "2027-05-01", "probability": "0.01"})
    log["resolutions.csv"] = [result("F04", "0")]
    assert "baseline (n=1): judged 0.109" in reports.score(log)


def test_updated_benchmarks_use_latest_and_even_judged_is_on_the_line(log):
    row = next(r for r in log["predictions.csv"] if r["id"] == "F04")
    log["predictions.csv"].append({**row, "date": "2027-02-01", "probability": "0.50"})
    log["benchmarks.csv"].append(
        {
            **log["benchmarks.csv"][0],
            "recorded_on": "2027-02-01",
            "published_on": "2027-02-01",
            "value": "640000",
            "implies": "0",
        }
    )
    log["benchmarks.csv"] += [
        {
            **log["benchmarks.csv"][0],
            "forecaster": "Metaculus",
            "kind": "probability",
            "value": "0.8",
            "implies": "",
        },
        {
            **log["benchmarks.csv"][0],
            "recorded_on": "2027-02-01",
            "published_on": "2027-02-01",
            "forecaster": "Metaculus",
            "kind": "probability",
            "value": "0.2",
            "implies": "",
        },
    ]
    log["resolutions.csv"] = [result("F04", "0")]
    text = reports.score(log)
    assert text.count("IFR on F04:") == 1
    assert "IFR on F04: right side of the line; judged 50%, on the line" in text
    assert "Metaculus (n=1): judged 0.250, theirs 0.040" in text


def test_queries_match_the_log(log):
    asked = {r["id"] for r in log["questions.csv"]}
    assert set(translate.QUERIES) <= asked
    logged = {r["id"] for r in log["provenance.csv"] if r["kind"] == "model"}
    expected = {
        f"{key}-{model}"
        for key, query in translate.QUERIES.items()
        if query.direct
        for model in translate.models_for(query, key in translate.SAME_2026)
    }
    assert logged == expected
    assert set(translate.MODELS) == set(scoring.MODEL_SUFFIXES)


def test_probabilities_come_from_runs():
    runs = {
        "humanoid": {y: np.array([10.0, 60.0, 300.0, 900.0]) for y in range(2026, 2035)}
    }
    ask = translate.QUERIES
    assert translate.probability(ask["F01"], "baseline", runs) == 0.75
    assert translate.probability(ask["F14"], "baseline", runs) == 0.25
    assert translate.probability(ask["F12"], "baseline", runs) == 0
    runs["humanoid"][2029] = np.array([5.0, 60.0, 300.0, 900.0])
    assert translate.probability(ask["F12"], "baseline", runs) == 0.25


def test_propose_and_coverage(capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    before = (ROOT / "forecasts/predictions.csv").read_bytes()
    cli.main(["propose", "--samples", "500"])
    text = capsys.readouterr().out
    assert "F13   causal" in text and "Related: MTBI" in text
    cli.main(["coverage"])
    assert "MTBI and H95" in capsys.readouterr().out
    monkeypatch.setattr(translate, "version", lambda: "abc1234")
    cli.main(["propose", "--samples", "500", "--rows"])
    predictions, provenance = capsys.readouterr().out.split("\n\n")
    assert predictions.count("\n") + 1 == provenance.count("\n")
    assert "causal abc1234" in provenance
    assert (ROOT / "forecasts/predictions.csv").read_bytes() == before
