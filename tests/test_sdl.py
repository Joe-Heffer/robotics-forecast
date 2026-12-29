import csv
import io
import json
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np
import pytest

from robotics_forecast import assumptions, causal, cli, diff, sdl

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def register():
    return assumptions.load(ROOT / "assumptions.yaml")


def test_sdl_simulate_shapes_finiteness_and_ceilings(register):
    n = 200
    res = sdl.simulate(register, n=n)
    ny, nd, ns, nst = (
        len(sdl.YEARS),
        len(sdl.DOMAINS),
        len(sdl.SECTORS),
        len(sdl.STAGES),
    )
    assert res.lab_mtbi.shape == (n, ny, nd)
    assert res.unattended_horizon.shape == (n, ny, nd)
    assert res.uptime.shape == (n, ny, nd)
    assert res.stage_capacity.shape == (n, ny, nd, nst)
    assert res.loop_hours.shape == (n, ny, nd, nst)
    assert res.raw_throughput.shape == (n, ny, nd)
    assert res.validated_throughput.shape == (n, ny, nd)
    assert res.cost_per_experiment.shape == (n, ny, nd)
    assert res.leverage.shape == (n, ny, nd)
    assert res.binding.shape == (n, ny, nd)
    assert res.installed_cells.shape == (n, ny, ns)
    assert res.cumulative_validated_exps.shape == (n, ny, nd)

    for arr in (
        res.lab_mtbi,
        res.unattended_horizon,
        res.uptime,
        res.raw_throughput,
        res.validated_throughput,
        res.cost_per_experiment,
        res.leverage,
        res.installed_cells,
        res.cumulative_validated_exps,
    ):
        assert np.all(np.isfinite(arr))
        assert np.all(arr > 0)

    ceiling = np.maximum(res.inputs["lab_mtbi_ceiling"], res.inputs["lab_mtbi_2026"])[
        :, None, None
    ]
    assert np.all(res.lab_mtbi <= ceiling * 1.0001)
    assert np.allclose(res.unattended_horizon, res.lab_mtbi * sdl.H95_FACTOR, rtol=1e-5)

    shares = sdl.binding_shares(res.binding)
    assert shares.shape == (ny, nd, len(sdl.BOTTLENECKS))
    assert np.allclose(shares.sum(axis=-1), 1.0)


def test_sdl_shifting_bottleneck_when_prepare_expands(register):
    n = 150
    base = sdl.simulate(register, n=n)
    mat_idx = sdl.DOMAINS.index("materials")
    prep_idx = sdl.BOTTLENECKS.index("prepare")

    # Strongly boost materials synthesis/prepare capacity in 2026.
    stage_2026 = {
        dom: dict(cfg)
        for dom, cfg in register["sdl"]["stage_throughput_2026"]["value"].items()
    }
    stage_2026["materials"]["prepare"] = 1000.0
    stage_ceil = {
        dom: dict(cfg) for dom, cfg in register["sdl"]["stage_ceiling"]["value"].items()
    }
    stage_ceil["materials"]["prepare"] = 5000.0

    boosted = sdl.simulate(
        register,
        n=n,
        overrides={
            "stage_throughput_2026": stage_2026,
            "stage_ceiling": stage_ceil,
        },
    )

    base_prep = sdl.binding_shares(base.binding)[0, mat_idx, prep_idx]
    boosted_prep = sdl.binding_shares(boosted.binding)[0, mat_idx, prep_idx]
    assert base_prep > 0.9
    assert boosted_prep == 0.0

    downstream = [
        sdl.BOTTLENECKS.index(name)
        for name in ("characterise", "reagents", "regulation")
    ]
    downstream_share = sdl.binding_shares(boosted.binding)[0, mat_idx, downstream].sum()
    assert np.isclose(downstream_share, 1.0)


def test_sdl_binding_constraint_sets_throughput(register):
    res = sdl.simulate(register, n=200)
    stage = res.stage_capacity * res.uptime[..., None]
    n, ny, nd = res.binding.shape
    growth = np.asarray(res.inputs["reagent_ceiling_growth"])[:, None]
    for d, dom in enumerate(sdl.DOMAINS):
        reagents = res.inputs[f"reagent_ceiling_2026.{dom}"] * growth ** np.arange(ny)
        regulation = np.full((n, ny), res.inputs[f"regulation_ceiling.{dom}"])
        caps = np.concatenate(
            [stage[:, :, d], reagents[..., None], regulation[..., None]], axis=-1
        )
        bound = np.take_along_axis(caps, res.binding[:, :, d, None].astype(int), -1)
        np.testing.assert_allclose(res.raw_throughput[:, :, d], bound[..., 0], 1e-5)


def test_hardware_boost_never_worsens_high_availability(register):
    n = 60
    inputs = {**causal.draw(register, n), "availability": 0.99}
    boost = causal.HardwareBoost(availability_mult=np.full((n, len(sdl.YEARS)), 1.1))
    plain = causal.simulate(register, n=n, inputs=inputs)
    boosted = causal.simulate(register, n=n, inputs=inputs, hardware_boost=boost)
    np.testing.assert_allclose(boosted.paid_hours, plain.paid_hours)


@pytest.mark.parametrize(
    "flags",
    [
        ["--no-feedback"],
        ["--coupled", "--gate-test"],
        ["--coupled", "--domain", "biology"],
    ],
)
def test_sdl_cli_rejects_flags_that_would_be_ignored(flags):
    with pytest.raises(SystemExit):
        cli.main(["sdl", "--samples", "10", *flags])


def test_sdl_needs_its_section():
    with pytest.raises(ValueError, match="no sdl section"):
        sdl.draw({"seed": 1}, 10)


def test_coupled_feedback_off_matches_v1_and_delay_controls_effect(register):
    n = 120
    v1_inputs = causal.draw(register, n)
    plain = causal.simulate(register, n=n, inputs=v1_inputs)
    coupled_off = sdl.simulate_coupled(register, feedback=False, n=n)
    np.testing.assert_allclose(
        coupled_off.v1_on.humanoid_shipments, plain.humanoid_shipments
    )
    np.testing.assert_allclose(coupled_off.v1_on.paid_hours, plain.paid_hours)
    assert coupled_off.comparison["max_ks_distance"] == 0.0
    assert coupled_off.comparison["material"] is False

    # Zero lab-to-fab delay must lower cost and raise availability, MTBI, and speed.
    sdl_zero = sdl.simulate(register, n=n, overrides={"lab_to_fab_delay_years": 0.0})
    boost_zero = sdl.build_hardware_boost(sdl_zero)
    v1_zero = causal.simulate(
        register, n=n, inputs=v1_inputs, hardware_boost=boost_zero
    )
    assert np.median(v1_zero.production_cost[:, -1, 0]) <= np.median(
        plain.production_cost[:, -1, 0]
    )
    assert np.median(v1_zero.mtbi[:, -1, 0, 0]) >= np.median(plain.mtbi[:, -1, 0, 0])
    assert (
        np.mean(boost_zero.cost_floor_mult[:, -1]) < 1.0
        and np.mean(boost_zero.availability_mult[:, -1]) > 1.0
        and np.mean(boost_zero.speed_limit_mult[:, -1]) > 1.0
        and np.mean(boost_zero.mtbi_ceiling_mult[:, -1]) > 1.0
        and np.mean(boost_zero.service_life_mult[:, -1]) > 1.0
    )

    # A 15-year delay means zero recursive hardware effect within 2026-2035.
    sdl_late = sdl.simulate(register, n=n, overrides={"lab_to_fab_delay_years": 15.0})
    boost_late = sdl.build_hardware_boost(sdl_late)
    v1_late = causal.simulate(
        register, n=n, inputs=v1_inputs, hardware_boost=boost_late
    )
    np.testing.assert_allclose(v1_late.humanoid_shipments, plain.humanoid_shipments)
    np.testing.assert_allclose(v1_late.production_cost, plain.production_cost)


def test_gate_test_and_reporting_summary(register):
    gate = sdl.gate_test(register, n=200)
    assert gate["start_year"] == sdl.GATE_START_YEAR
    assert gate["threshold_ks"] == 0.1
    assert set(gate["metrics"]) == {
        "shipments_2030",
        "shipments_2035",
        "paid_hours_2030",
        "paid_hours_2035",
        "production_cost_2035",
    }
    assert gate["max_ks_distance"] >= 0.0
    assert isinstance(gate["material"], bool)

    rep = sdl.reporting_summary(ROOT / "data" / "sdl_observations.csv")
    assert rep["total_rows"] >= 20
    assert rep["systems_count"] >= 10
    assert rep["not_reported_rows"] >= 5
    assert rep["metrics"]["cost_per_validated_experiment"]["reported"] == 0
    assert rep["metrics"]["survival_rate"]["reported"] >= 1


def test_sdl_cli_modes_and_diff_model(register):
    for argv in (
        ["sdl", "--samples", "60", "--domain", "materials"],
        ["sdl", "--samples", "60", "--coupled"],
        ["sdl", "--samples", "60", "--coupled", "--no-feedback"],
        ["sdl", "--samples", "60", "--gate-test"],
        ["validate"],
    ):
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(argv)
        assert buf.getvalue().strip()

    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.main(
            ["sdl", "--samples", "60", "--domain", "batteries", "--format", "json"]
        )
    rows = json.loads(buf.getvalue())
    assert rows and all(r["domain"] == "batteries" for r in rows)

    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.main(["sdl", "--samples", "60", "--format", "csv"])
    csv_rows = list(csv.DictReader(io.StringIO(buf.getvalue())))
    assert len(csv_rows) > 0
    assert "bottleneck" in csv_rows[0]

    assert "sdl" in diff.MODELS
