from datetime import date
from pathlib import Path

import numpy as np
import pytest
import yaml

from robotics_forecast import assumptions, cli

ROOT = Path(__file__).parent.parent


def _write_yaml(path: Path, data: dict) -> Path:
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def _copy_fixture(tmp_path: Path) -> tuple[Path, Path, dict]:
    data_dst = tmp_path / "data"
    data_dst.mkdir(parents=True, exist_ok=True)
    for src in (ROOT / "data").glob("*.csv"):
        (data_dst / src.name).write_text(
            src.read_text(encoding="utf-8"), encoding="utf-8"
        )
    obs_dst = data_dst / "observations.csv"
    data = yaml.safe_load((ROOT / "assumptions.yaml").read_text(encoding="utf-8"))
    a_dst = _write_yaml(tmp_path / "assumptions.yaml", data)
    return a_dst, obs_dst, data


@pytest.mark.parametrize(
    "spec",
    [
        {"type": "normal", "mean": 10.0, "sd": 2.0},
        {"type": "normal", "mean": 10.0, "sd": 0.0},
        {"type": "lognormal", "median": 5.0, "log_sd": 0.2},
        {"type": "lognormal", "log_mean": 1.0, "log_sd": 0.2},
        {"type": "triangular", "low": 1.0, "mode": 2.0, "high": 5.0},
        {"type": "triangular", "low": 3.0, "mode": 3.0, "high": 3.0},
        {"type": "beta", "alpha": 2.0, "beta": 5.0},
        {"type": "beta", "alpha": 2.0, "beta": 5.0, "low": 10.0, "high": 20.0},
    ],
)
def test_valid_distributions_sample(spec):
    assumptions.validate_distribution(spec, "test")
    samples = assumptions.sample_distribution(spec, np.random.default_rng(0), 2000)
    assert samples.shape == (2000,)
    assert np.all(np.isfinite(samples))
    if spec["type"] == "beta":
        low, high = spec.get("low", 0.0), spec.get("high", 1.0)
        assert np.all((samples >= low) & (samples <= high))
    if spec["type"] == "normal" and spec["sd"] == 0:
        np.testing.assert_array_equal(samples, spec["mean"])
    if spec["type"] == "triangular" and spec["low"] == spec["high"]:
        np.testing.assert_array_equal(samples, spec["low"])


@pytest.mark.parametrize(
    "spec",
    [
        {"type": "uniform", "low": 0, "high": 1},
        {"type": "normal", "mean": 0, "sd": -1},
        {"type": "normal", "mean": True, "sd": 1},
        {"type": "normal", "mean": 0},
        {"type": "lognormal", "median": 0, "log_sd": 0.1},
        {"type": "lognormal", "median": 1, "log_mean": 0, "log_sd": 0.1},
        {"type": "lognormal", "log_mean": 0, "log_sd": -0.1},
        {"type": "triangular", "low": 5, "mode": 3, "high": 6},
        {"type": "beta", "alpha": 0, "beta": 1},
        {"type": "beta", "alpha": 1, "beta": 1, "low": 0},
        {"type": "beta", "alpha": 1, "beta": 1, "low": 2, "high": 1},
        "not-a-dict",
    ],
)
def test_invalid_distributions_rejected(spec):
    with pytest.raises(ValueError):
        assumptions.validate_distribution(spec, "test")


def test_entry_cannot_have_both_value_and_distribution(tmp_path):
    a_dst, _, data = _copy_fixture(tmp_path)
    data["humanoid"]["shipped_q4_2026"]["value"] = 17
    _write_yaml(a_dst, data)
    with pytest.raises(ValueError, match="both"):
        assumptions.load(a_dst)


def test_estimated_input_requires_source(tmp_path):
    a_dst, _, data = _copy_fixture(tmp_path)
    data["humanoid"]["annual_log_sd"]["status"] = "estimated"
    _write_yaml(a_dst, data)
    with pytest.raises(ValueError, match="source"):
        assumptions.load(a_dst)


@pytest.mark.parametrize(
    ("source", "valid"),
    [
        ("US: https://example.com/us Europe: https://example.com/eu", True),
        ("Company annual report", False),
        ("ftp://example.com", False),
    ],
)
def test_source_may_label_several_urls(tmp_path, source, valid):
    a_dst, _, data = _copy_fixture(tmp_path)
    data["causal"]["wage"]["source"] = source
    _write_yaml(a_dst, data)
    if valid:
        assumptions.load(a_dst)
    else:
        with pytest.raises(ValueError, match="source"):
            assumptions.load(a_dst)


def test_measured_and_estimated_require_last_verified(tmp_path):
    a_dst, obs_dst, data = _copy_fixture(tmp_path)
    del data["humanoid"]["shipped_jan_sep_2026"]["last_verified"]
    _write_yaml(a_dst, data)
    with pytest.raises(ValueError, match="last_verified"):
        assumptions.validate(a_dst, obs_dst)

    a_dst, obs_dst, data = _copy_fixture(tmp_path)
    data["humanoid"]["annual_log_sd"]["status"] = "estimated"
    data["humanoid"]["annual_log_sd"]["source"] = "https://example.com/est"
    del data["humanoid"]["annual_log_sd"]["last_verified"]
    _write_yaml(a_dst, data)
    with pytest.raises(ValueError, match="last_verified"):
        assumptions.validate(a_dst, obs_dst)


def test_invalid_metadata_fields_rejected(tmp_path):
    a_dst, _, data = _copy_fixture(tmp_path)
    data["humanoid"]["annual_log_sd"]["region"] = "mars"
    _write_yaml(a_dst, data)
    with pytest.raises(ValueError, match="region"):
        assumptions.load(a_dst)

    a_dst, _, data = _copy_fixture(tmp_path)
    data["humanoid"]["annual_log_sd"]["form_factor"] = "drone"
    _write_yaml(a_dst, data)
    with pytest.raises(ValueError, match="form_factor"):
        assumptions.load(a_dst)

    a_dst, _, data = _copy_fixture(tmp_path)
    data["humanoid"]["annual_log_sd"]["last_verified"] = "29-12-2026"
    _write_yaml(a_dst, data)
    with pytest.raises(ValueError, match="date"):
        assumptions.load(a_dst)


def test_filter_entries():
    reg = assumptions.load(ROOT / "assumptions.yaml")
    measured = assumptions.filter_entries(reg, status="measured")
    assert set(measured) == {
        "humanoid.shipped_jan_sep_2026",
        "industrial.installed_2025",
        "fit.installations_2025_china",
        "fit.installations_2025_us",
        "fit.installations_2025_europe",
    }
    ind = assumptions.filter_entries(reg, form_factor="industrial", region="global")
    assert set(ind) == {
        "industrial.installed_2025",
        "industrial.growth_2026",
        "industrial.growth_after_2026",
    }


def test_broken_data_refs_rejected(tmp_path):
    a_dst, obs_dst, data = _copy_fixture(tmp_path)
    data["humanoid"]["shipped_jan_sep_2026"]["data_ref"]["file"] = "data/missing.csv"
    _write_yaml(a_dst, data)
    with pytest.raises(ValueError, match="not found"):
        assumptions.validate(a_dst, obs_dst)

    a_dst, obs_dst, data = _copy_fixture(tmp_path)
    data["humanoid"]["shipped_jan_sep_2026"]["data_ref"]["period"] = "2099"
    _write_yaml(a_dst, data)
    with pytest.raises(ValueError, match="matched no rows"):
        assumptions.validate(a_dst, obs_dst)

    a_dst, obs_dst, data = _copy_fixture(tmp_path)
    data["humanoid"]["shipped_jan_sep_2026"]["value"] = 99
    _write_yaml(a_dst, data)
    with pytest.raises(ValueError, match="does not match"):
        assumptions.validate(a_dst, obs_dst)


def test_ambiguous_data_ref_rejected(tmp_path):
    a_dst, obs_dst, data = _copy_fixture(tmp_path)
    data["industrial"]["installed_2025"]["data_ref"].pop("region", None)
    _write_yaml(a_dst, data)
    rows = obs_dst.read_text(encoding="utf-8").splitlines()
    extra = next(r for r in rows if r.startswith("industrial_installations,2025"))
    rows.append(extra.replace(",global,", ",china,"))
    obs_dst.write_text("\n".join(rows) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="matched 2 rows"):
        assumptions.validate(a_dst, obs_dst)


@pytest.mark.parametrize(
    ("group", "name", "spec"),
    [
        ("causal", "mtbi_annual_growth", {"p10": 2.0, "p90": 1.0}),
        ("causal", "wage", {"china": 6.5}),
        ("humanoid", "slump", {"probability": 0.5}),
        ("policy_regimes", "free-trade", {"misspelt": 1}),
    ],
)
def test_cli_validate_rejects_inputs_the_models_cannot_use(
    tmp_path, capsys, group, name, spec
):
    a_dst, _, data = _copy_fixture(tmp_path)
    data[group][name]["value"] = spec
    _write_yaml(a_dst, data)
    with pytest.raises(SystemExit):
        cli.main(["validate", "--assumptions", str(a_dst)])
    assert "the models cannot use these inputs" in capsys.readouterr().err


def test_stale_measured_input_warns_without_failing(tmp_path):
    a_dst, obs_dst, data = _copy_fixture(tmp_path)
    data["humanoid"]["shipped_jan_sep_2026"]["last_verified"] = "2025-01-01"
    _write_yaml(a_dst, data)
    warnings_list = assumptions.validate(
        a_dst, obs_dst, stale_days=180, today=date(2026, 12, 29)
    )
    assert len(warnings_list) == 1
    assert "humanoid.shipped_jan_sep_2026" in warnings_list[0]


def test_validate_observations_repo_file():
    rows = assumptions.validate_observations(ROOT / "data/observations.csv")
    assert len(rows) == 20
    by_key = {(r["series"], r["period"], r["region"]): r for r in rows}
    assert (
        by_key[("humanoid_shipments", "2025", "global")]["source_type"] == "secondary"
    )
    assert by_key[("humanoid_shipments", "2025", "global")]["status"] == "estimated"
    assert (
        by_key[("humanoid_shipments", "2026-01/2026-09", "global")]["source_type"]
        == "primary"
    )
    assert (
        by_key[("humanoid_shipments", "2026-01/2026-09", "global")]["status"]
        == "measured"
    )
    assert by_key[("humanoid_bom_china", "2026", "china")]["status"] == "estimated"


@pytest.mark.parametrize(
    ("bad_csv", "match"),
    [
        ("series,period,value,unit,note,source\n", "missing required columns"),
        (
            "series,period,region,value,unit,status,source_type,retrieved_on,note,source\n"
            "s,2026,mars,1,robots,measured,primary,2026-12-29,,https://example.com\n",
            "region",
        ),
        (
            "series,period,region,value,unit,status,source_type,retrieved_on,note,source\n"
            "s,2026,global,1,robots,rumor,primary,2026-12-29,,https://example.com\n",
            "status",
        ),
        (
            "series,period,region,value,unit,status,source_type,retrieved_on,note,source\n"
            "s,2026,global,1,robots,measured,blog,2026-12-29,,https://example.com\n",
            "source_type",
        ),
        (
            "series,period,region,value,unit,status,source_type,retrieved_on,note,source\n"
            "s,2026,global,1,robots,measured,primary,2026/12/29,,https://example.com\n",
            "date",
        ),
        (
            "series,period,region,value,unit,status,source_type,retrieved_on,note,source\n"
            "s,2026,global,1,robots,measured,primary,2026-12-29,,ftp://example.com\n",
            "source",
        ),
    ],
)
def test_validate_observations_rejects_invalid_csv(tmp_path, bad_csv, match):
    bad = tmp_path / "obs.csv"
    bad.write_text(bad_csv, encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        assumptions.validate_observations(bad)


def test_cli_validate_warns_and_fails(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    a_dst, obs_dst, data = _copy_fixture(tmp_path)
    data["humanoid"]["shipped_jan_sep_2026"]["last_verified"] = "2020-01-01"
    _write_yaml(a_dst, data)
    cli.main(
        [
            "validate",
            "--assumptions",
            str(a_dst),
            "--observations",
            str(obs_dst),
            "--stale-days",
            "30",
        ]
    )
    captured = capsys.readouterr()
    assert "Validation passed (1 warning(s))." in captured.out
    assert "WARNING: humanoid.shipped_jan_sep_2026" in captured.err

    data["humanoid"]["shipped_jan_sep_2026"]["value"] = 123
    _write_yaml(a_dst, data)
    with pytest.raises(SystemExit) as excinfo:
        cli.main(
            [
                "validate",
                "--assumptions",
                str(a_dst),
                "--observations",
                str(obs_dst),
            ]
        )
    assert excinfo.value.code == 1
