from pathlib import Path

import pytest

from robotics_forecast import assumptions

ROOT = Path(__file__).parent.parent


def test_all_empirical_datasets_validate():
    datasets = assumptions.validate_all_datasets(ROOT / "data")
    assert set(datasets) == {
        "labor_market.csv",
        "deployments.csv",
        "component_bom.csv",
        "supply_chain_capacity.csv",
        "capability_benchmarks.csv",
        "interventions.csv",
        "sdl_observations.csv",
        "sdl_economics.csv",
    }
    for name, rows in datasets.items():
        assert len(rows) > 0, f"{name} is empty"


def test_labor_market_coverage():
    rows = assumptions.validate_dataset(ROOT / "data" / "labor_market.csv")
    v1_regions = {"china", "us", "europe"}
    v1_tasks = {"tote_handling", "palletising", "machine_tending", "kitting_assembly"}

    wage_regions = {r["region"] for r in rows if r["metric"] == "fully_loaded_v1_wage"}
    assert v1_regions <= wage_regions
    assert any(r["region"] == "eu" for r in rows)

    task_cells = {
        (r["region"], r["task_cluster"])
        for r in rows
        if r["metric"] == "addressable_workers"
    }
    assert task_cells == {(reg, task) for reg in v1_regions for task in v1_tasks}
    assert all(
        r["physical_requirements"].strip()
        for r in rows
        if r["metric"] == "addressable_workers"
    )
    metrics = {r["metric"] for r in rows}
    assert {
        "supervisor_wage_factor",
        "scheduled_robot_hours_week",
        "integration_cost_mobile_robot",
        "payback_threshold_amr",
    } <= metrics


def test_deployments_coverage_and_tier_separation():
    rows = assumptions.validate_dataset(ROOT / "data" / "deployments.csv")
    ind_regions = {
        r["region"]
        for r in rows
        if r["series"] == "industrial_installations" and r["period"] == "2025"
    }
    assert {"global", "china", "us", "europe", "eu"} <= ind_regions

    tiers = {r["deployment_tier"] for r in rows}
    assert {
        "production_installed",
        "all_shipments",
        "v1_manufacturing_logistics",
        "paid_production_v1",
        "pilot_demo_other",
    } <= tiers


def test_component_bom_and_supply_chain_coverage():
    bom = assumptions.validate_dataset(ROOT / "data" / "component_bom.csv")
    components = {r["component"] for r in bom}
    assert {
        "harmonic_reducer",
        "planetary_reducer",
        "cycloidal_rv_reducer",
        "planetary_roller_screw",
        "frameless_torque_motor",
        "dexterous_hand",
        "force_torque_tactile_sensors",
        "battery_pack",
        "onboard_compute",
        "total_bom",
    } <= components
    for bottleneck in (
        "harmonic_reducer",
        "planetary_roller_screw",
        "dexterous_hand",
    ):
        assert any(
            r["component"] == bottleneck
            and r["substitute_component"] not in ("", "none")
            for r in bom
        )

    cap = assumptions.validate_dataset(ROOT / "data" / "supply_chain_capacity.csv")
    assert {r["capacity_type"] for r in cap} == {"shared", "dedicated"}
    assert all(r["substitution_note"].strip() for r in cap)


def test_capability_benchmarks_provenance_and_anchors():
    rows = assumptions.validate_dataset(ROOT / "data" / "capability_benchmarks.csv")
    assert all(r["measured_by"] in assumptions.MEASURED_BY for r in rows)
    assert all(r["independently_verified"] in assumptions.YES_NO for r in rows)

    anchor_years = {
        r["period"]
        for r in rows
        if r["record_type"] == "historical_anchor" and r["metric"] == "mtbi_hours"
    }
    assert {"2022", "2024", "2025", "2026"} <= anchor_years
    int_years = {
        r["period"]
        for r in rows
        if r["record_type"] == "historical_anchor"
        and r["metric"] == "interventions_per_hour"
    }
    assert {"2022", "2024", "2025", "2026"} <= int_years


def test_leading_bottleneck_indicators_backed():
    reg = assumptions.load(ROOT / "assumptions.yaml")
    causal = reg["causal"]
    assert causal["humanoid_cost_2026"]["data_ref"]["series"] == "humanoid_bom_china"
    assert (
        causal["component_capacity_2026"]["data_ref"]["series"]
        == "humanoid_reducer_ceiling"
    )
    assert causal["monitoring_half_mtbi"]["status"] == "guess"
    for key in ("wage", "supervisor_wage_factor", "payback_limit"):
        assert causal[key]["status"] == "estimated"


def test_register_matches_labor_market_figures():
    causal = assumptions.load(ROOT / "assumptions.yaml")["causal"]
    rows = assumptions.validate_dataset(ROOT / "data" / "labor_market.csv")
    wages = {
        r["region"]: float(r["value"])
        for r in rows
        if r["metric"] == "fully_loaded_v1_wage"
    }
    ranges = {
        r["region"]: {
            "low": float(r["low"]),
            "mode": float(r["value"]),
            "high": float(r["high"]),
        }
        for r in rows
        if r["metric"] == "fully_loaded_v1_wage"
    }
    assert ranges == causal["wage"]["value"]
    workers = {region: {} for region in wages}
    for r in rows:
        if r["metric"] == "addressable_workers":
            workers[r["region"]][r["task_cluster"]] = float(r["value"])
    assert workers == causal["addressable_workers"]["value"]


def test_deployments_agree_with_observations():
    def read(rows):
        return {
            (r["series"], r["period"], r["region"]): float(r["value"]) for r in rows
        }

    observed = read(
        assumptions.validate_observations(ROOT / "data" / "observations.csv")
    )
    deployed = read(assumptions.validate_dataset(ROOT / "data" / "deployments.csv"))
    shared = observed.keys() & deployed.keys()
    assert len(shared) >= 8
    assert {k: observed[k] for k in shared} == {k: deployed[k] for k in shared}


@pytest.mark.parametrize(
    ("change", "match"),
    [
        (lambda row: row + ",stray", "wrong number of fields"),
        (lambda row: row.rsplit(",", 1)[0], "wrong number of fields"),
        (lambda row: row + "\n" + row, "duplicate row"),
    ],
)
@pytest.mark.parametrize("name", ["observations.csv", "supply_chain_capacity.csv"])
def test_malformed_and_duplicate_rows_are_rejected(tmp_path, name, change, match):
    lines = (ROOT / "data" / name).read_text(encoding="utf-8").splitlines()
    bad = tmp_path / name
    bad.write_text("\n".join([lines[0], change(lines[1])]) + "\n", encoding="utf-8")
    check = (
        assumptions.validate_observations
        if name == "observations.csv"
        else assumptions.validate_dataset
    )
    with pytest.raises(ValueError, match=match):
        check(bad)


@pytest.mark.parametrize(
    ("schema_name", "bad_csv", "match"),
    [
        (
            "labor_market.csv",
            "metric,region,sector\n",
            "missing required columns",
        ),
        (
            "labor_market.csv",
            "metric,region,sector,task_cluster,value,low,high,unit,period,status,source_type,retrieved_on,physical_requirements,note,source\n"
            "w,mars,mfg,all,10,5,15,US$/hr,2026,estimated,primary,2026-12-29,,,https://example.com\n",
            "region",
        ),
        (
            "labor_market.csv",
            "metric,region,sector,task_cluster,value,low,high,unit,period,status,source_type,retrieved_on,physical_requirements,note,source\n"
            "w,us,mfg,all,10,12,8,US$/hr,2026,estimated,primary,2026-12-29,,,https://example.com\n",
            "low",
        ),
        (
            "labor_market.csv",
            "metric,region,sector,task_cluster,value,low,high,unit,period,status,source_type,retrieved_on,physical_requirements,note,source\n"
            "w,us,mfg,all,10,5,15,US$/hr,2026,rumor,primary,2026-12-29,,,https://example.com\n",
            "status",
        ),
        (
            "labor_market.csv",
            "metric,region,sector,task_cluster,value,low,high,unit,period,status,source_type,retrieved_on,physical_requirements,note,source\n"
            "w,us,mfg,all,10,5,15,US$/hr,2026,estimated,blog,2026-12-29,,,https://example.com\n",
            "source_type",
        ),
        (
            "labor_market.csv",
            "metric,region,sector,task_cluster,value,low,high,unit,period,status,source_type,retrieved_on,physical_requirements,note,source\n"
            "w,us,mfg,all,10,5,15,US$/hr,2026,estimated,primary,2026/12/29,,,https://example.com\n",
            "date",
        ),
        (
            "labor_market.csv",
            "metric,region,sector,task_cluster,value,low,high,unit,period,status,source_type,retrieved_on,physical_requirements,note,source\n"
            "w,us,mfg,all,10,5,15,US$/hr,2026,estimated,primary,2026-12-29,,,ftp://example.com\n",
            "source",
        ),
        (
            "deployments.csv",
            "series,form_factor,deployment_tier,region,period,value,low,high,unit,status,source_type,retrieved_on,note,source\n"
            "s,humanoid,unknown_tier,global,2026,10,,,robots,measured,primary,2026-12-29,,https://example.com\n",
            "deployment_tier",
        ),
        (
            "supply_chain_capacity.csv",
            "component,region,capacity_type,annual_component_capacity,humanoid_equiv_ceiling,low_ceiling,high_ceiling,china_share_pct,japan_share_pct,us_europe_share_pct,lead_time_months_china,lead_time_months_west,annual_expansion_rate_pct,capex_per_unit_capacity_usd,period,status,source_type,retrieved_on,substitution_note,source\n"
            "c,global,hybrid,100,10,5,15,50,25,25,12,24,40,,2026,estimated,primary,2026-12-29,,https://example.com\n",
            "capacity_type",
        ),
        (
            "capability_benchmarks.csv",
            "record_type,system_or_model,benchmark_or_site,task_cluster,metric,value,low,high,unit,period,measured_by,independently_verified,status,source_type,retrieved_on,note,source\n"
            "tweet,m,b,all,mtbi,1,,,hours,2026,vendor,no,guess,primary,2026-12-29,,https://example.com\n",
            "record_type",
        ),
        (
            "capability_benchmarks.csv",
            "record_type,system_or_model,benchmark_or_site,task_cluster,metric,value,low,high,unit,period,measured_by,independently_verified,status,source_type,retrieved_on,note,source\n"
            "lab_benchmark,m,b,all,mtbi,1,,,hours,2026,pr_team,no,guess,primary,2026-12-29,,https://example.com\n",
            "measured_by",
        ),
        (
            "capability_benchmarks.csv",
            "record_type,system_or_model,benchmark_or_site,task_cluster,metric,value,low,high,unit,period,measured_by,independently_verified,status,source_type,retrieved_on,note,source\n"
            "lab_benchmark,m,b,all,mtbi,1,,,hours,2026,vendor,maybe,guess,primary,2026-12-29,,https://example.com\n",
            "independently_verified",
        ),
    ],
)
def test_validate_dataset_rejects_invalid_rows(tmp_path, schema_name, bad_csv, match):
    bad = tmp_path / schema_name
    bad.write_text(bad_csv, encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        assumptions.validate_dataset(bad, schema_name)


def test_validate_dataset_rejects_unknown_schema(tmp_path):
    bad = tmp_path / "other.csv"
    bad.write_text("a\n1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown dataset schema"):
        assumptions.validate_dataset(bad)


def test_sdl_datasets_coverage():
    obs = assumptions.validate_dataset(ROOT / "data" / "sdl_observations.csv")
    fields = {r["field"] for r in obs}
    assert {"materials", "chemistry", "batteries", "biology", "general"} <= fields
    countries = {r["country"] for r in obs}
    assert {"UK", "US", "China", "Canada"} <= countries
    assert any(r["value"] == "not_reported" for r in obs)
    assert any(
        r["system"] == "A-Lab"
        and r["period"] == "2026-01"
        and r["metric"] == "survival_rate"
        for r in obs
    )
    assert all(r["hardware_level"] in assumptions.SDL_HARDWARE_LEVELS for r in obs)
    assert all(r["software_level"] in assumptions.SDL_SOFTWARE_LEVELS for r in obs)

    econ = assumptions.validate_dataset(ROOT / "data" / "sdl_economics.csv")
    metrics = {r["metric"] for r in econ}
    assert {
        "chemist_median_annual_wage",
        "materials_scientist_median_annual_wage",
        "researcher_fully_loaded_hourly_cost",
        "sdl_cell_capex_usd",
        "reagent_cost_per_experiment",
    } <= metrics
    sectors = {r["sector"] for r in econ}
    assert {
        "pharma",
        "batteries_materials",
        "specialty_chemicals",
        "national_labs",
        "all",
    } <= sectors


@pytest.mark.parametrize(
    ("schema_name", "bad_csv", "match"),
    [
        (
            "sdl_observations.csv",
            "system,organisation,country,field,period,metric,value,unit,bound,validation_level,hardware_level,software_level,status,evidence_type,source_type,retrieved_on,note,source\n"
            "s,o,US,astronomy,2026,lab_mtbi_hours,8,hours,lower,E1,2,3,estimated,preprint,primary,2026-12-29,,https://example.com\n",
            "field",
        ),
        (
            "sdl_observations.csv",
            "system,organisation,country,field,period,metric,value,unit,bound,validation_level,hardware_level,software_level,status,evidence_type,source_type,retrieved_on,note,source\n"
            "s,o,US,chemistry,2026,lab_mtbi_hours,unknown,hours,not_reported,not_reported,2,3,measured,peer_reviewed,primary,2026-12-29,,https://example.com\n",
            "value must be numeric",
        ),
        (
            "sdl_observations.csv",
            "system,organisation,country,field,period,metric,value,unit,bound,validation_level,hardware_level,software_level,status,evidence_type,source_type,retrieved_on,note,source\n"
            "s,o,US,chemistry,2026,lab_mtbi_hours,8,hours,lower,E9,2,3,measured,peer_reviewed,primary,2026-12-29,,https://example.com\n",
            "validation_level",
        ),
        (
            "sdl_observations.csv",
            "system,organisation,country,field,period,metric,value,unit,bound,validation_level,hardware_level,software_level,status,evidence_type,source_type,retrieved_on,note,source\n"
            "s,o,US,chemistry,2026,lab_mtbi_hours,not_reported,hours,exact,E1,2,3,measured,peer_reviewed,primary,2026-12-29,,https://example.com\n",
            "both be not_reported",
        ),
        (
            "sdl_economics.csv",
            "metric,region,sector,value,low,high,unit,period,status,source_type,retrieved_on,note,source\n"
            "m,us,mining,10,5,15,US$/hr,2026,guess,secondary,2026-12-29,,https://example.com\n",
            "sector",
        ),
    ],
)
def test_validate_sdl_dataset_rejects_invalid_rows(
    tmp_path, schema_name, bad_csv, match
):
    bad = tmp_path / schema_name
    bad.write_text(bad_csv, encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        assumptions.validate_dataset(bad, schema_name)
