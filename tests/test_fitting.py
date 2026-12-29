import copy
import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from robotics_forecast import (
    assumptions,
    calibration,
    causal,
    cli,
    decision,
    fitting,
    history,
    rivals,
    translate,
)

ROOT = Path(__file__).parent.parent
REGISTER = ROOT / "assumptions.yaml"
N = 1500


@pytest.fixture(scope="module")
def register():
    return assumptions.load(REGISTER)


@pytest.fixture(scope="module")
def prior(register):
    return causal.simulate(register, n=N)


def test_fitted_runs_equal_a_fresh_simulation(register, prior):
    """Selecting runs must give what running the model on their inputs would."""
    fitted = fitting.fit(register, prior)
    again = causal.simulate(register, inputs=fitted.result.inputs)
    for name in ("humanoid_shipments", "paid_hours", "payback", "economic_demand_2026"):
        np.testing.assert_array_equal(
            getattr(fitted.result, name), getattr(again, name)
        )


def test_absurd_runs_are_rejected(register, prior):
    limits = assumptions.values(register, "fit")["prior_limits"]
    median = float(np.median(prior.humanoid_shipments.max(axis=1)))
    kept, rows = fitting.prior_check(prior, {**limits, "shipments": median})
    assert (prior.humanoid_shipments[kept] <= median).all()
    assert rows[0]["share"] == pytest.approx(0.5, abs=0.01)
    assert rows[-1]["share"] == pytest.approx(1 - kept.mean())
    weight = fitting.weights(kept, [])
    assert (weight[~kept] == 0).all() and weight.sum() == pytest.approx(1)


def test_one_sided_targets_ignore_runs_below_the_limit():
    t = fitting._at_most("x", np.array([0.0, 1.0, np.e]), 1.0, 0.5)
    np.testing.assert_allclose(t.z, [0, 0, 2])


def test_implied_growth_by_hand(prior):
    p = {
        "other_use_growth": np.array([0.44]), "other_use_growth_decay": 0.88,
        "other_use_price_elasticity": np.array([1.0]),
        "shipments_2026": np.array([60.0]), "cost_floor_share": np.array([0.0]),
        "learning_rate": np.array([0.5]),
    }  # fmt: skip
    run = copy.copy(prior)
    run.inputs = p
    # Cost halves with each doubling, from 21 - 8 = 13 thousand to 51 thousand.
    assert fitting.implied_growth(run, 16)[0] == pytest.approx(0.5 + np.log(51 / 13))
    run.loops = causal.Loops(cost=False)
    assert fitting.implied_growth(run, 16)[0] == pytest.approx(0.5)


def test_faster_growth_in_2025_raises_expected_growth(register, prior):
    """The match must follow the figure it is given, up or down."""

    def mean_growth(level):
        changed = copy.deepcopy(register)
        changed["fit"]["humanoids_2025"]["value"] = level
        index = fitting.fit(changed, prior).index
        return prior.inputs["other_use_growth"][index].mean()

    assert mean_growth(12) > mean_growth(25) > mean_growth(50)


def test_evidence_after_the_cutoff_is_not_used(register, prior):
    late = copy.deepcopy(register)
    late["fit"]["humanoids_2025"]["known_on"] = date(2027, 3, 1)
    fitted = fitting.fit(late, prior)
    assert fitted.skipped == ["Growth in humanoid shipments, 2025 to 2026"]
    # Its value then makes no difference at all.
    late["fit"]["humanoids_2025"]["value"] = 1
    np.testing.assert_array_equal(fitted.index, fitting.fit(late, prior).index)
    assert not fitting.fit(late, prior, date(2027, 3, 1)).skipped


def test_cutoff_cannot_precede_the_models_own_data(register, prior):
    with pytest.raises(ValueError, match="after the cutoff"):
        fitting.fit(register, prior, date(2026, 6, 30))


def test_impossible_history_is_an_error(register, prior):
    changed = copy.deepcopy(register)
    changed["fit"]["prior_limits"]["value"]["shipments"] = 1
    with pytest.raises(ValueError, match="every run"):
        fitting.fit(changed, prior)


def test_project_guesses_never_enter_the_match(register, prior):
    changed = copy.deepcopy(register)
    changed["fit"]["mtbi_anchors"]["value"] = {2025: {"p10": 500, "p90": 900}}
    np.testing.assert_array_equal(
        fitting.fit(register, prior).index, fitting.fit(changed, prior).index
    )


def test_fit_report(capsys):
    base = ["fit", "--assumptions", str(REGISTER), "--samples", "300"]
    cli.main([*base, "--format", "json"])
    data = json.loads(capsys.readouterr().out)
    assert data["cutoff"] == "2026-12-29"
    assert {"prior_check", "targets", "results", "cases", "inputs"} <= set(data)
    assert all({"before", "after"} <= set(row) for row in data["results"])
    with pytest.raises(SystemExit):
        cli.main([*base, "--cutoff", "2026-01-01"])
    with pytest.raises(SystemExit):
        cli.main(["simulate", "--model", "causal", "--cutoff", "2026-12-29"])


def test_recorded_rule_matches_the_backtests(register):
    """If a backtest changes the outcome of the rule, the record must be revisited."""
    winners, _ = rivals.decide(
        rivals.backtest(register, history.load(ROOT / "backtests"))
    )
    found = {(w["output"], w["horizon"]): w["model"] for w in winners}
    recorded = {(o, h): m for o, row in decision.RULE.items() for h, m in row.items()}
    assert found == recorded


def test_recorded_errors_match_the_backtests(register):
    rows = rivals.calibration(
        rivals.backtest(register, history.load(ROOT / "backtests"))
    )
    found = {row["horizon"]: row["needed"] for row in rows}
    assert found == pytest.approx(calibration.ERROR_80, abs=0.02)
    # Ranges set by the other domains hold far more than the model's own.
    for row in rows:
        assert row["left_out"] > row["own"] and 0.7 < row["left_out"] < 0.9


def test_calibration_widens_only_what_is_too_narrow(register):
    raw = causal.simulate(register, causal.SUPPLY_ONLY, N)
    wide = calibration.widen(raw)
    a, b = (np.log(r.humanoid_shipments) for r in (raw, wide))
    np.testing.assert_allclose(
        wide.other_shipments / wide.humanoid_shipments,
        raw.other_shipments / raw.humanoid_shipments,
        rtol=1e-4,
    )
    np.testing.assert_allclose(a[:, 0], b[:, 0], rtol=1e-5)
    for y in range(1, len(causal.YEARS)):
        before, after = (np.quantile(x[:, y], (0.1, 0.5, 0.9)) for x in (a, b))
        assert after[1] == pytest.approx(before[1], rel=1e-4)
        need = np.interp(
            y, list(calibration.ERROR_80), list(calibration.ERROR_80.values())
        )
        for was, now in zip(np.diff(before), np.diff(after), strict=True):
            assert now == pytest.approx(max(was, need), rel=1e-3)


def test_surges_are_followed_by_slower_growth():
    found = rivals.after_surges(history.load(ROOT / "backtests"))
    assert len(found) > 10
    assert 0.2 < np.median([row["ratio"] for row in found]) < 0.5


def test_document_states_the_same_decision():
    text = (ROOT / "docs/decision-record.md").read_text(encoding="utf-8")
    table = text.split("## Decision\n")[1].split("\n## ")[0].lower()
    for output in decision.DEFAULT:
        rows = [
            [cell.strip() for cell in line.strip("| ").split("|")]
            for line in table.splitlines()
            if line.startswith(f"| {output.lower()} ")
        ]
        stated = [(int(r[1].split()[0]), r[2], r[3]) for r in rows]
        expected = [
            (c.horizon, c.rule or "no test", c.model)
            for c in decision.record()
            if c.output == output
        ]
        assert stated == expected


def test_each_question_has_one_default_model():
    for key, query in translate.QUERIES.items():
        early = key in translate.SAME_2026
        assert translate.default_model(query, early) in translate.models_for(
            query, early
        )
    chosen = {k: translate.default_model(q) for k, q in translate.QUERIES.items()}
    assert chosen["F13"] == chosen["F62"] == "supply"
    assert chosen["F04"] == "baseline" and chosen["F51"] == "causal"


def test_implied_growth_with_a_time_trend(register):
    """Turning the trend on moves some of the 2025 cost fall from output to time."""
    run = causal.simulate(register, causal.Loops(time_trend=True, cost=False), 200)
    p = run.inputs
    _, trend = causal.cost_curve(p, run.loops)
    floor = p["cost_floor_share"]
    cost_2025 = floor + (1 - floor) * np.exp(trend)
    want = p["other_use_growth"] / p["other_use_growth_decay"]
    want = want + p["other_use_price_elasticity"] * np.log(cost_2025)
    np.testing.assert_allclose(fitting.implied_growth(run, 16), want)
