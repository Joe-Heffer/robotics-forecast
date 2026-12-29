import copy
import csv
import io
import json
from pathlib import Path

import numpy as np
import pytest

from robotics_forecast import analysis, assumptions, causal, cli, fitting
from robotics_forecast.causal import Loops, simulate

ROOT = Path(__file__).parent.parent
REGISTER = ROOT / "assumptions.yaml"
N = 1500


@pytest.fixture(scope="module")
def register():
    return assumptions.load(REGISTER)


@pytest.fixture(scope="module")
def default(register):
    return simulate(register, n=N)


def economics(**changes):
    base = dict(
        wage=40.0, price=50000.0, integration=20000.0, hours=80.0, availability=0.9,
        mtbi=20.0, minutes=8.0, response=5.0, half_mtbi=1.0, speed=0.6, good=0.97,
        life=5.0, rate=0.1, maintenance=0.1, energy=0.07, supervisor_factor=1.3,
    )  # fmt: skip
    return causal.unit_economics(**(base | changes))


def test_unit_cost_matches_hand_calculation():
    got = economics(
        mtbi=1e12, minutes=0, response=0, good=1.0, energy=0.0, maintenance=0.0,
        availability=1.0, speed=1.0, life=1.0, rate=1e-9,
    )  # fmt: skip
    assert got["cost"] == pytest.approx(70000 / 52 / 80, rel=1e-4)
    assert got["payback"] == pytest.approx(70000 / (80 * 40 * 52 / 12), rel=1e-4)


@pytest.mark.parametrize(
    ("name", "values"),
    [
        ("price", [2e4, 5e4, 9e4]),
        ("integration", [0, 2e4, 9e4]),
        ("minutes", [1, 8, 30]),
        ("supervisor_factor", [1, 1.5, 3]),
        ("mtbi", [500, 20, 1]),
        ("speed", [1.2, 0.8, 0.4]),
    ],
)
def test_cost_and_payback_rise_with_each_burden(name, values):
    results = [economics(**{name: v}) for v in values]
    for key in ("cost", "payback"):
        series = [float(r[key]) for r in results]
        assert series == sorted(series) and series[0] < series[-1]


def test_higher_wage_shortens_payback():
    assert economics(wage=50.0)["payback"] < economics(wage=30.0)["payback"]
    assert np.isinf(economics(wage=1.0)["payback"])


def test_target_shares_never_exceed_the_work():
    rng = np.random.default_rng(0)
    shape = (200, 3, 3, 4)
    shares = causal.target_shares(
        rng.uniform(1, 100, shape), rng.uniform(1, 100, shape),
        rng.uniform(0, 1, shape), 24.0, 0.5, 2.0,
    )  # fmt: skip
    assert (shares >= 0).all() and (shares.sum(axis=2) <= 1 + 1e-9).all()
    never = np.full(shape, np.inf)
    assert (causal.target_shares(never, shares + 1, shares, 24, 0.5, 2) == 0).all()


def test_assembly_respects_capacity_and_passes_on_orders():
    orders = np.array([[10.0, 10.0]])
    sourcing = np.array([[[0.5, 0.5], [0.5, 0.5]]])
    made, _ = causal.assemble(orders, sourcing, np.array([[4.0, 100.0]]))
    np.testing.assert_allclose(made.sum(axis=1), [[4, 16]])
    made, _ = causal.assemble(orders, sourcing, np.array([[4.0, 5.0]]))
    np.testing.assert_allclose(made.sum(axis=1), [[4, 5]])


def test_outputs_are_reproducible_and_finite(register, default):
    again = simulate(register, n=N)
    np.testing.assert_array_equal(default.humanoid_shipments, again.humanoid_shipments)
    for name in ("humanoid_shipments", "v1_units", "paid_hours", "mtbi", "cost"):
        values = getattr(default, name)
        assert np.isfinite(values).all() and (values >= 0).all(), name


def test_large_2026_deliveries_stay_finite(register):
    r = simulate(register, n=50, overrides={"mobile_manipulators_2026": 40})
    assert np.isfinite(r.production_cost).all() and np.isfinite(r.cost).all()


def test_accounting(default):
    r = default
    assert (r.task_share.sum(axis=3) <= 1 + 1e-5).all()
    v1 = r.v1_units[..., 0].sum(axis=2)
    assert (v1 <= r.humanoid_shipments * (1 + 1e-5)).all()
    assert (r.v1_units <= r.v1_demand * (1 + 1e-5)).all()
    np.testing.assert_allclose(
        r.humanoid_shipments[:, 0], r.inputs["shipments_2026"], rtol=1e-5
    )
    # Shipments fit within the shared component ceilings.
    for i, name in enumerate(causal.COMPONENTS):
        use = r.inputs[f"component_intensity.humanoid.{name}"]
        used = r.humanoid_shipments[:, 1:] * use
        assert (used <= r.component_ceiling[:, 1:, i] * (1 + 1e-4)).all()


def test_no_v1_demand_when_robots_can_do_nothing(register):
    none = dict.fromkeys(causal.TASKS, 0)
    r = simulate(
        register, n=N,
        overrides={
            "feasible_share": dict.fromkeys(causal.TYPES, none), "paid_share_2026": 0,
            "prior_stock_ratio": 0,
        },
    )  # fmt: skip
    # Only unpaid trials are left, with no robots from before 2026.
    assert (r.paid_hours == 0).all()


def test_unlimited_supply_means_demand_binds(register):
    r = simulate(register, Loops(supply_limits=False), N)
    assert (r.binding == 0).all() and (r.binding_world == 0).all()
    np.testing.assert_allclose(r.v1_units, r.v1_demand, rtol=1e-5)


def test_scarce_component_is_named(register):
    scarce = {"reducers": 1e6, "roller_screws": 1e6, "hands": 5, "motors": 1e6}
    r = simulate(register, n=N, overrides={"component_capacity_2026": scarce})
    assert (r.binding_world[:, 1] == causal.LIMITS.index("hands")).all()


def test_loops_switch_off(register, default):
    flat = simulate(register, Loops(cost=False), N).production_cost
    np.testing.assert_allclose(flat, flat[:, :1].repeat(10, axis=1))
    assert (np.diff(default.production_cost, axis=1) <= 0).all()

    no_data = simulate(register, Loops(data=False), N)
    assert (no_data.mtbi[:, 1] <= default.mtbi[:, 1] * 1.0001).all()
    assert no_data.mtbi[:, -1].mean() < default.mtbi[:, -1].mean()

    frozen = simulate(register, causal.SUPPLY_ONLY, N)
    np.testing.assert_allclose(frozen.mtbi[:, -1], frozen.mtbi[:, 0], rtol=1e-5)
    assert (frozen.funding == 1).all()

    moved = simulate(register, Loops(capital="loop"), N).funding
    assert moved.min() < 1 < moved.max()
    with pytest.raises(ValueError):
        Loops(capital="maybe")


def test_mtbi_stops_at_a_low_ceiling(register):
    r = simulate(register, n=N, overrides={"mtbi_ceiling": 30, "mtbi_2026": 2})
    top = r.mtbi[:, -1, 0, 0]
    assert (top <= 30 * 1.1).all() and np.median(top) > 20


def test_policies_act_in_the_expected_direction(register, default):
    us = causal.REGIONS.index("us")
    dear = simulate(register, n=N, overrides=causal.regime(register, "high-tariffs"))
    assert (dear.cost[:, -1, us, 0] >= default.cost[:, -1, us, 0] * 0.97).all()
    assert dear.cost[:, -1, us, 0].mean() > default.cost[:, -1, us, 0].mean()
    slow = simulate(
        register, n=N, overrides=causal.regime(register, "slow-certification")
    )
    hours = [r.paid_hours[:, 4, us, 0].mean() for r in (slow, default)]
    assert hours[0] < hours[1]
    for name in register["policy_regimes"]:
        causal.draw(register, 2, causal.regime(register, name))
    with pytest.raises(ValueError, match="unknown policy"):
        causal.regime(register, "nonsense")
    with pytest.raises(ValueError, match="unknown causal"):
        causal.draw(register, 2, {"nonsense": 1})


def test_shipments_split_into_v1_and_other_uses(default):
    v1 = default.humanoid_shipments - default.other_shipments
    regions = default.v1_units[:, :, :, 0].sum(axis=2)
    assert (default.other_shipments > 0).all()
    assert (v1 >= regions - 1e-3 * default.humanoid_shipments).all()


def test_small_makers_do_not_starve_the_others_of_orders(register):
    """Extra makers with little capacity must not lower total shipments."""
    split = {"china": 0.85, "us": 0.1, "europe": 0.047}
    tiny = {"south_korea": 0.0015, "japan": 0.0015}
    none = {"china": 1, "us": 1, "europe": 1, "south_korea": 1e-9, "japan": 1e-9}
    alone = simulate(
        register,
        n=N,
        overrides={"assembly_split": split | tiny, "origin_preference": none},
    )
    ratio = np.median(simulate(register, n=N).humanoid_shipments, 0) / np.median(
        alone.humanoid_shipments, 0
    )
    np.testing.assert_allclose(ratio, 1, atol=0.03)


def test_makers_without_a_market_supply_the_others(register):
    alone = {
        "china": 0.85,
        "us": 0.1,
        "europe": 0.048,
        "south_korea": 0.001,
        "japan": 0.001,
    }
    more = {**alone, "europe": 0.001, "south_korea": 0.048}
    a, b = (
        simulate(register, n=N, overrides={"assembly_split": split})
        for split in (alone, more)
    )
    assert a.v1_units.shape[2] == len(causal.REGIONS)
    # Total capacity is the same, so shipments barely depend on who holds it.
    ratio = np.median(b.humanoid_shipments, 0) / np.median(a.humanoid_shipments, 0)
    np.testing.assert_allclose(ratio, 1, atol=0.05)


def test_component_controls_cap_makers_outside_china():
    assembly = np.array([[50.0, 30.0, 10.0]])
    components = np.array([[100.0, 100.0, 100.0]])
    share = np.array([[0.5, 0.5, 0.8]])
    load, ordered = np.array([[100.0, 50.0, 100.0]]), np.array([[100.0]])
    # Hands are scarcest: 20 are made outside China, enough for 20 robots.
    usable, held = causal.open_to_west(
        assembly, components, share, np.array([[1.0]]), load, ordered
    )
    np.testing.assert_allclose(usable, [[50, 15, 5]])
    assert held.all()
    usable, held = causal.open_to_west(
        assembly, components, share, np.array([[0.0]]), load, ordered
    )
    np.testing.assert_array_equal(usable, assembly)
    assert not held.any()


def test_decoupling_bites_harder_than_an_import_ban(register):
    ban, both = (
        simulate(register, n=N, overrides=causal.regime(register, name))
        for name in ("import-ban", "decoupling")
    )
    for region in ("us", "europe"):
        i = causal.REGIONS.index(region)
        assert both.v1_units[:, :, i].sum() < ban.v1_units[:, :, i].sum()
    named = causal.LIMITS.index("export_controls")
    china = causal.REGIONS.index("china")
    assert (both.binding == named).any() and not (ban.binding == named).any()
    assert not (both.binding[:, :, china] == named).any()


def test_parity_reports_the_first_year(default):
    rows = analysis.parity(default)
    assert len(rows) == 36
    years = [row["year"] or 9999 for row in rows]
    assert years == sorted(years)
    for row in rows:
        shares = list(row["shares"].values())
        assert shares == sorted(shares)
        assert row["year"] is None or row["shares"][row["year"]] >= 0.5


def test_changing_one_input_leaves_other_draws_alone(register):
    a, b = causal.draw(register, 50), causal.draw(register, 50, {"mtbi_2026": 1})
    np.testing.assert_array_equal(a["service_life"], b["service_life"])


def test_quantiles_allow_infinite_values():
    got = analysis.quantiles(np.array([1.0, 2.0, np.inf, np.inf, 3.0]))
    assert got.tolist() == [1.0, 3.0, np.inf]


def test_distance():
    x = np.arange(100.0)
    assert analysis.distance(x, x) == 0
    assert analysis.distance(x, x + 1000) == 1


def test_sensitivity_finds_the_driver(register, default):
    rows = {r["input"]: r for r in analysis.sensitivity(register, default)}
    assert rows["mtbi_annual_growth"]["mtbi_2035"] > 0.4
    assert "worker_hours.us" not in rows  # fixed inputs have no rank


def test_fit_drops_runs_with_too_much_demand_in_2026(register):
    keen = {"mtbi_2026": {"p10": 2, "p90": 100}, "adoption_external": 0.3}
    prior = simulate(register, n=N, overrides=keen)
    fitted = fitting.fit(register, prior)
    assert fitted.effective_runs < N
    after = fitted.result.economic_demand_2026.mean()
    assert after < prior.economic_demand_2026.mean()


def test_cli_formats(capsys):
    base = ["simulate", "--model", "causal", "--assumptions", str(REGISTER)]
    base += ["--samples", "200"]
    cli.main(base)
    out = capsys.readouterr().out
    assert "Humanoid shipments" in out and "What limits" in out

    cli.main([*base, "--format", "json", "--off", "data", "cost"])
    rows = json.loads(capsys.readouterr().out)
    metrics = {r["metric"] for r in rows}
    assert {"mtbi", "h95", "payback", "component_ceiling", "binding_limit"} <= metrics
    assert {"production_cost", "supervision_ratio", "parity"} <= metrics
    assert {r["year"] for r in rows} == set(range(2026, 2036))

    cli.main([*base, "--format", "csv", "--supply-only", "--fit"])
    table = list(csv.DictReader(io.StringIO(capsys.readouterr().out)))
    assert len(table) == len(rows)

    with pytest.raises(SystemExit):
        cli.main([*base, "--policy", "nonsense"])
    with pytest.raises(SystemExit):
        cli.main(["simulate", "--supply-only"])


@pytest.mark.parametrize("command", ["compare", "parity", "sensitivity", "fit"])
def test_cli_reports(capsys, command):
    cli.main([command, "--assumptions", str(REGISTER), "--samples", "200"])
    assert len(capsys.readouterr().out.splitlines()) > 10


def test_named_distributions_drive_the_causal_model(register):
    changed = copy.deepcopy(register)
    entry = changed["causal"]["mtbi_annual_growth"]
    del entry["value"]
    entry["distribution"] = {"type": "normal", "mean": 1.7, "sd": 0.0}
    entry = changed["humanoid"]["shipped_q4_2026"]
    entry["distribution"] = {"type": "normal", "mean": 17, "sd": 0.0}
    causal.check(changed)
    drawn = causal.draw(changed, 10)
    assert (drawn["mtbi_annual_growth"] == 1.7).all()
    assert (drawn["shipments_2026"] == 55).all()


def test_regional_integration_cost_factor_lowers_china_cost_and_payback(register):
    china = causal.REGIONS.index("china")
    fixed = causal.TYPES.index("fixed_arm")
    uniform = simulate(
        register,
        n=200,
        overrides={"integration_cost_factor": {"china": 1.0, "us": 1.0, "europe": 1.0}},
    )
    regional = simulate(register, n=200)
    lower = regional.cost[:, :, china] < uniform.cost[:, :, china]
    # Later, extra demand in China can use up shared parts and slow learning.
    assert lower[:, 0].all() and lower.mean() > 0.999
    # The US is the baseline, so its costs can change only through later feedback.
    us = causal.REGIONS.index("us")
    np.testing.assert_array_equal(regional.cost[:, 0, us], uniform.cost[:, 0, us])
    # Exact dominance before endogenous feedback (2026) and for fixed arms in all years.
    for sel in (
        (slice(None), 0, china),
        (slice(None), slice(None), china, fixed),
    ):
        finite = np.isfinite(uniform.payback[sel])
        assert finite.any()
        assert (regional.payback[sel][finite] < uniform.payback[sel][finite]).all()
        assert (regional.payback[sel] <= uniform.payback[sel]).all()
    # Across all years/types/tasks, finite payback improves in the median.
    finite = np.isfinite(uniform.payback[:, :, china])
    diff = regional.payback[:, :, china][finite] - uniform.payback[:, :, china][finite]
    assert np.median(diff) < 0


def test_time_trend_is_off_by_default():
    assert not Loops().time_trend and not causal.SUPPLY_ONLY.time_trend


def test_time_trend_does_not_count_the_same_fall_twice(register):
    """At the growth behind the learning rate, both curves fall equally fast."""
    p = causal.draw(register, 50)
    exponent, none = causal.cost_curve(p, Loops())
    reduced, trend = causal.cost_curve(p, Loops(time_trend=True))
    assert (none == 0).all()
    assert (reduced < exponent).all() and (trend > 0).all()
    growth = p["cost_trend_reference_growth"]
    np.testing.assert_allclose(reduced * growth + trend, exponent * growth)


def test_time_trend_by_hand(register):
    fixed = {
        "learning_rate": 0.5, "cost_floor_share": 0.0, "cost_trend_share": 0.5,
        "cost_trend_reference_growth": 0.4,
    }  # fmt: skip
    # With no cost loop, only the trend is left: 0.5 x 1 x 0.4 = 0.2 a year in logs.
    cost = simulate(
        register, Loops(cost=False, time_trend=True), 20, overrides=fixed
    ).production_cost
    np.testing.assert_allclose(
        cost[:, 1:] / cost[:, :-1], np.exp(-0.2) * np.ones((20, 9, 2)), rtol=1e-5
    )


def test_unused_time_trend_inputs_are_not_ranked(register, default):
    def ranked(result):
        return {row["input"] for row in analysis.sensitivity(register, result)}

    unused = set(causal.TIME_TREND_INPUTS)
    assert not unused & ranked(default)
    assert unused <= ranked(simulate(register, Loops(time_trend=True), 200))
